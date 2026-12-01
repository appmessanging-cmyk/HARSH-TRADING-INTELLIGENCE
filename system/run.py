"""One integrated daily run: refresh data -> M1..M4 -> M5 decision -> report + paper log.
Usage: python run.py [--live] [--asof YYYY-MM-DD]"""
import argparse, json, os, numpy as np, pandas as pd
import common, data_fo, data_quality, m7_horizons, m8_crash_watch, m9_pattern_scanner, m10_rulebook, m11_fx, m12_predict, m13_s80b80, m14_swing, m15_market_meter, m1_market, m2_options, m3_futures, m4_risk, m5_selector, card, card_html, m6_ranking, ledger, scorecard
from common import CFG, SYS
LOG = SYS + "output/paper_log.csv"
COLS = ["entry_date", "id", "underlying", "kind", "expiry", "legs", "entry_pts", "lots", "lot", "max_loss_rs", "status", "exit_date", "exit_pts", "pnl_rs", "note"]

def settle(spot):
    if not os.path.exists(LOG): return 0
    L = pd.read_csv(LOG); n = 0
    for i, r in L[L.status == "OPEN"].iterrows():
        if r.kind != "straddle": continue
        e = pd.Timestamp(r.expiry); s = spot[r.underlying]
        if e not in s.index: continue
        ST = float(s.c.loc[e]); legs = json.loads(r.legs); K = legs[0]["strike"]; val = abs(ST - K)
        cost = 0.00125 * val + 35 / r.lot
        L.loc[i, ["status", "exit_date", "exit_pts"]] = ["CLOSED", str(e.date()), round(val, 2)]
        L.loc[i, "pnl_rs"] = round((val - r.entry_pts - cost) * r.lot * r.lots, 0); n += 1
    L.to_csv(LOG, index=False); return n

def log_entries(dec, asof):
    rows = []
    for d in dec["decisions"]:
        for c in d["candidates"]:
            if c["decision"].startswith("PAPER") and c["lots"] > 0 and c["family"] != "futures_f7":
                x = c["detail"]; rows.append([asof, c["id"], d["underlying"], "straddle", c["expiry"], json.dumps(x["legs"]), x["premium_pts"] + 0, c["lots"], x["lot"], x["max_loss_rs_per_lot"] * c["lots"], "OPEN", "", "", "", "Category B controlled"])
    for f in dec["forward_tests"]:
        if f["id"].startswith("H-") and f["rule_met"]:
            x = f["detail"]; rows.append([asof, f["id"], f["id"].split()[1], "straddle", f["expiry"], json.dumps(x["legs"]), x["premium_pts"], 1, x["lot"], x["max_loss_rs_per_lot"], "OPEN", "", "", "", "H-02 forward test"])
    if not rows: return 0
    new = pd.DataFrame(rows, columns=COLS)
    if os.path.exists(LOG):
        old = pd.read_csv(LOG); new = new[~new.set_index(["entry_date", "id"]).index.isin(old.set_index(["entry_date", "id"]).index)]; new = pd.concat([old, new])
    new.to_csv(LOG, index=False); return len(rows)

def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, list): return [clean(v) for v in o]
    if isinstance(o, (np.floating,)): return float(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o

def main(live=False, asof=None, refresh=True, record=None):
    record = live if record is None else record
    U = list(CFG["underlyings"])
    if refresh:
        for u in U: common.refresh_daily(u); common.make_provisional(u)
        try: common.refresh_vix()
        except Exception: pass
    spot = {u: common.load_daily(u) for u in U}
    added = data_fo.update(spot) if refresh else []
    asof = pd.Timestamp(asof) if asof else min(spot[u].index[-1] for u in U)
    P = {u: pd.read_parquet(common.DATA + f"opt_{u}.parquet") for u in U}; futs = pd.read_parquet(common.DATA + "futs.parquet")
    m1s, m2s, m3s = {}, {}, {}; chain_time = None; all_chains = {}
    for u in U:
        m1s[u] = m1_market.analyse(u, spot[u], asof)
        if live:
            allx = data_fo.live_expiries(u); mset = {str(x.date()) for x in m1s[u]['_monthly_expiries']}; exps = allx[:2] + [x for x in allx if x in mset][:2]; exps = sorted(set(exps)); chains = {e: data_fo.live_chain(u, e) for e in exps}; chains = {e: c for e, c in chains.items() if len(c)}
            t_eval = pd.Timestamp.today().normalize(); chain_time = str(pd.Timestamp.now().floor('s'))
        else:
            day = P[u][P[u].date == P[u].date[P[u].date <= asof].max()]; chains = {e: g for e, g in day.groupby("expiry")}; t_eval = day.date.iloc[0]
        import regime_flags as RG
        m2s.setdefault(u, None)
        all_chains[u] = chains if live else {}
        m2s[u] = m2_options.analyse(u, chains, P[u][P[u].date <= asof], m1s[u], t_eval, live=live)
        m3s[u] = m3_futures.analyse(u, spot[u], futs, m1s[u], asof, CFG["capital_rs"])
        iv30 = (m2s[u]['implied_vol']['value']['iv30_pct'] or 0) / 100
        m1s[u]['_regimes'] = RG.flags(spot[u][spot[u].index <= asof], m1s[u]['_fc20'], iv30); m1s[u]['regimes'] = dict(value={k: v for k, v in m1s[u]['_regimes'].items()}, evidence_category='B', evidence='H-2026-11-26-04 definitions'); m1s[u]['regime_matrix'] = RG.matrix(u, m1s[u]['_regimes'])
    now_ist = pd.Timestamp.now(tz='UTC').tz_convert('Asia/Kolkata'); in_session = now_ist.weekday() < 5 and (9, 15) <= (now_ist.hour, now_ist.minute) < common.cas(now_ist.date())["close_known"]
    horizons = {u: m7_horizons.horizons(u, spot[u], asof, m1s[u], live and in_session) for u in U}
    patterns = m9_pattern_scanner.scan(live=live, refresh=refresh)
    crash = m8_crash_watch.status(spot['NIFTY'][spot['NIFTY'].index <= asof], live)
    dq = data_quality.check(spot, all_chains, live, futs)
    risk_extra = {}
    for u in U:
        Z = m1s[u]['_unit'][:, :20]; P = np.exp(np.cumsum(Z * m1s[u]['_sigma'][20] / np.sqrt(252), axis=1)); P = np.concatenate([np.ones((len(P), 1)), P], axis=1)
        dd = (P / np.maximum.accumulate(P, axis=1) - 1).min(axis=1) * 100
        risk_extra[u] = dict(long_1x_20d_drawdown_median_pct=round(float(np.median(dd)), 2), worst_5pct_pct=round(float(np.percentile(dd, 5)), 2), p_dd_worse_than_5pct=round(float((dd < -5).mean()) * 100, 1), p_dd_worse_than_10pct=round(float((dd < -10).mean()) * 100, 1))
    m4 = m4_risk.analyse(m1s, m2s, m3s, CFG["capital_rs"])
    dec = m5_selector.select(m1s, m2s, m3s, m4, t_eval)
    rulebook = m10_rulebook.build(spot, m1s, crash, patterns, dec, live)
    try: s80 = m13_s80b80.build(spot, live)
    except Exception as e_: s80 = common.tag(dict(sell80=[], buy80=[], error=str(e_)[:160]), "INSUFFICIENT DATA", "sell80/buy80")
    try: meter = m15_market_meter.build(live and not os.environ.get("SL_TEST_MODE"))
    except Exception as e: meter = dict(value=dict(meter={}, error=str(e)[:150]))
    try: swing = m14_swing.build(live and not os.environ.get("SL_TEST_MODE"))
    except Exception as e: swing = dict(value=dict(swing=[], error=str(e)[:150]))
    try: pred95 = m12_predict.build(spot)
    except Exception as e_: pred95 = common.tag(dict(predictions=[], error=str(e_)[:120]), "INSUFFICIENT DATA", "predict95")
    try: fx = m11_fx.scan(refresh_data=refresh)
    except Exception as e_: fx = common.tag(dict(firing=[], watch=[], error=str(e_)[:120]), "INSUFFICIENT DATA", "forex")
    cards = card.build_cards(m1s, m2s, m3s, m4, dec, t_eval, live, chain_time)
    ranking = m6_ranking.rank(cards, m3s, CFG['capital_rs'])
    test_mode = bool(os.environ.get("SL_TEST_MODE"))
    settled = 0 if test_mode else settle(spot); logged = 0 if test_mode else log_entries(dec, str(pd.Timestamp(t_eval).date()))
    resolved = ledger.resolve({u: common.load_daily(u, allow_provisional=False) for u in U}) if record and not test_mode else 0   # outcomes only from official candles
    wrote = ledger.record_run(dict(module3_futures=m3s, crash_watch=crash), m1s, cards, CFG, live) if record and not test_mode else []
    sc = scorecard.build()
    rep = clean(dict(version=CFG["version"], run_at=str(pd.Timestamp.now()), as_of=str(asof.date()), live_chain=live, data_added=added,
                     module1_market=m1s, module2_options=m2s, module3_futures=m3s, module4_risk=m4, module5_decision=dec, decision_cards=cards, opportunity_ranking=ranking, forecast_horizons=horizons, crash_watch=crash, pattern_scanner=patterns, rulebook=rulebook, forex=fx, predict95=pred95, s80b80=s80, swing=swing, market_meter=meter, data_quality=dq, risk_extra=risk_extra, provisional_daily=dict(common.PROVISIONAL), paper_log=dict(settled=settled, logged=logged), ledger=dict(new_records=len(wrote), outcomes_resolved=resolved), forward_scorecard=sc))
    if os.environ.get("SL_TEST_MODE"): return rep          # tests never overwrite the real outputs
    d = SYS + f"output/{pd.Timestamp(t_eval).date()}/"; os.makedirs(d, exist_ok=True)
    json.dump(rep, open(d + "decision.json", "w"), indent=1, default=str)
    open(d + "report.md", "w").write(render(rep)); open(d + "DATA_QUALITY_REPORT.md", "w").write(data_quality.to_markdown(dq)); open(SYS + "output/DATA_QUALITY_REPORT.md", "w").write(data_quality.to_markdown(dq))
    import dashboard; html = dashboard.render(rep); open(d + "dashboard.html", "w").write(html); open(SYS + "output/DASHBOARD.html", "w").write(html)
    try:
        import export_signals; _sg = export_signals.write(rep, SYS + "output/")
        if not test_mode:   # forward record for every strategy, every run (status changes intraday are evidence too; dedup by date+id+status) (SYS-4.0): one hash-chained line per signal per day, outcomes resolved later
            import ledger as _lg
            _lg.record_strategies(_sg, common.CFG, rep["as_of"])          # SYS-4.1: all strategies + run manifest
            try: _lg.resolve_strategies({u: common.load_daily(u) for u in ("NIFTY", "BANKNIFTY")})
            except Exception as e2: print("strategy outcomes:", str(e2)[:120])
            _lg.anchor(SYS + "output/LEDGER_ANCHOR.json")
    except Exception as e_: print("signals export failed:", str(e_)[:150])
    open(d + "cards.html", "w").write(card_html.render(rep)); open(SYS + "output/latest_cards.html", "w").write(card_html.render(rep)); return rep

def render(r):
    L = [f"# Daily analysis — {r['as_of']} ({'live chain' if r['live_chain'] else 'bhavcopy'}) · {r['version']}", "", "**Live money: NOT APPROVED — all entries are paper.**", ""]
    for d in r["module5_decision"]["decisions"]:
        u = d["underlying"]; m1 = r["module1_market"][u]; v = m1["volatility"]["value"]; lm = m1["large_move"]["value"]; rg = m1["expected_range"]["value"]["20d"]["price"]
        L += [f"## {u}: **{d['final']}**", f"- Price {m1['price']} · vol forecast 20d {v['forecast_annual_pct'][20]}% ({v['regime']}, realised {v['realised_20d_pct']}%) [A]",
              f"- 20d range 5–95%: {rg['q05']} – {rg['q95']} [B; calibration gate pass={m1['calibration_gate'] and m1['calibration_gate']['gate_pass']}]",
              f"- P(big move 20d) observed-on-holdout {lm['holdout_observed_rate_for_this_prediction_level_pct']}% (raw model {lm['p_big_move_20d_pct_raw_model']}%, uncalibrated), top tercile={lm['in_top_tercile']} [B, no direction]",
              f"- Downside: EVT 99% 1-day VaR {m1['downside']['value']['evt_var99_1d_pct']}% · P(>1.5σ drawdown 20d) {m1['downside']['value']['p_drawdown_beyond_1_5sigma_20d_pct']}% [B]",
              f"- IV30 {r['module2_options'][u]['implied_vol']['value']['iv30_pct']}% vs forecast {r['module2_options'][u]['implied_vol']['value']['system_forecast_20d_pct']}% · IV rank {r['module2_options'][u]['implied_vol']['value']['iv_rank_1y']}"]
        for c in d["candidates"]:
            x = c["detail"]
            if c["family"] == "futures_f7":
                L.append(f"- Candidate {c['id']}: {x['lots']} lot(s) (full {x['full_lots']}, R7 active={x['r7_active']}) → **{c['decision']}** [{x['evidence']}]"); continue
            L.append(f"- Candidate {c['id']} ({c['expiry']}): premium {x['premium_pts']} vs system E|move| {x['system_expected_abs_move_pts']} → EV {x['ev_pts_realistic']} pts (flat ₹200: {x['ev_pts_flat200']}) → **{c['decision']}**" + (f" — {'; '.join(c['reasons'])}" if c["reasons"] else ""))
        if d["why_no_trade"]: L.append(f"- Why NO TRADE: {'; '.join(d['why_no_trade'])}")
        L.append("")
    L.append("## Forward tests (pre-registered, not recommendations)")
    for f in r["module5_decision"]["forward_tests"]: L.append(f"- {f['id']}: {f['action']}" + (f" (forecast move / straddle = {f.get('forecast_move_over_straddle')})" if "forecast_move_over_straddle" in f else ""))
    L += ["", "## Blocked / not offered", ", ".join(f"{k}: {v}" for k, v in r["module5_decision"]["decisions"][0]["blocked_or_not_offered"].items())]
    return "\n".join(L)

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--live", action="store_true"); a.add_argument("--asof"); a.add_argument("--no-refresh", action="store_true"); x = a.parse_args()
    r = main(live=x.live, asof=x.asof, refresh=not x.no_refresh); print(render(r))
