"""Decision cards (Part 5): one card per instrument answering the 15 practical questions.
Every number comes from live/fresh data or from Modules 1-5; anything missing is shown as unavailable and the recommendation is withheld."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
import common
from common import CFG, guard, option_leg_cost, flat_cost_pts, lot
from m2_options import m1_paths
TR = pd.read_csv(_SLR + "research/results/s3_trades.csv").rename(columns={"Unnamed: 0": "strat"}); TR["t0"] = pd.to_datetime(TR.t0)
WTR = pd.read_csv(_SLR + "research/results/p6_weekly_trades.csv").rename(columns={"Unnamed: 0": "strat"}); WTR["t0"] = pd.to_datetime(WTR.t0)
WEEKLY = json.load(open(_SLR + "research/results/results_s3_options.json"))["B_strategies"]
GAP = {"NIFTY": 300, "BANKNIFTY": 700}

STRUCTS = {  # name -> (family key in m4 suitability, research trade-list name, builder)
 "Buy ATM call": ("directional_long_options", "Long ATM call"),
 "Buy 25-delta call": ("directional_long_options", "Long 25-delta call"),
 "Buy ATM put": ("long_put_unconditional", "Long ATM put"),
 "Bull call debit spread": ("debit_spreads", "Bull call spread (ATM / +gap)"),
 "Bear put debit spread": ("debit_spreads", "Bear put spread (ATM / -gap)"),
 "Sell put spread (bull put credit)": ("credit_spreads", "Bull put credit spread (25d / -gap)"),
 "Sell call spread (bear call credit)": ("credit_spreads", "Bear call credit spread (25d / +gap)"),
 "Buy straddle": ("long_volatility_straddle", "Long straddle (ATM)"),
 "Buy strangle": ("long_volatility_straddle", "Long strangle (25d)"),
 "Sell strangle": ("short_volatility", "Short strangle (16d)"),
 "Iron condor": ("credit_spreads", "Iron condor (16d short / +-gap wings)"),
 "Iron butterfly": ("credit_spreads", "Iron butterfly (ATM short / +-gap wings)"),
}
def _atm(ch, typ):
    c = ch[ch.type == typ]; F = ch.F.iloc[0]; return c.iloc[(c.strike - F).abs().argsort().iloc[0]]
def _dl(ch, typ, d):
    c = ch[(ch.type == typ) & ch.delta.notna()]; return c.iloc[(c.delta.abs() - d).abs().argsort().iloc[0]]
def _off(ch, typ, ref, pts):
    c = ch[ch.type == typ]; return c.iloc[(c.strike - (ref.strike + pts)).abs().argsort().iloc[0]]
def legs_for(name, ch, u):
    g = GAP[u]
    if name == "Buy ATM call": return [(1, _atm(ch, "CE"))]
    if name == "Buy 25-delta call": return [(1, _dl(ch, "CE", .25))]
    if name == "Buy ATM put": return [(1, _atm(ch, "PE"))]
    if name == "Bull call debit spread": a = _atm(ch, "CE"); return [(1, a), (-1, _off(ch, "CE", a, g))]
    if name == "Bear put debit spread": a = _atm(ch, "PE"); return [(1, a), (-1, _off(ch, "PE", a, -g))]
    if name == "Sell put spread (bull put credit)": s = _dl(ch, "PE", .25); return [(-1, s), (1, _off(ch, "PE", s, -g))]
    if name == "Sell call spread (bear call credit)": s = _dl(ch, "CE", .25); return [(-1, s), (1, _off(ch, "CE", s, g))]
    if name == "Buy straddle": a = _atm(ch, "CE"); return [(1, a), (1, ch[(ch.type == "PE") & (ch.strike == a.strike)].iloc[0])]
    if name == "Buy strangle": return [(1, _dl(ch, "CE", .25)), (1, _dl(ch, "PE", .25))]
    if name == "Sell strangle": return [(-1, _dl(ch, "CE", .16)), (-1, _dl(ch, "PE", .16))]
    if name == "Iron condor": sc, sp = _dl(ch, "CE", .16), _dl(ch, "PE", .16); return [(-1, sc), (1, _off(ch, "CE", sc, g)), (-1, sp), (1, _off(ch, "PE", sp, -g))]
    if name == "Iron butterfly": a = _atm(ch, "CE"); p = ch[(ch.type == "PE") & (ch.strike == a.strike)].iloc[0]; return [(-1, a), (-1, p), (1, _off(ch, "CE", a, g)), (1, _off(ch, "PE", p, -g))]

def payoff(legs, ST):
    v = np.zeros_like(ST)
    for q, r in legs: v += q * (np.maximum(ST - r.strike, 0) if r.type == "CE" else np.maximum(r.strike - ST, 0))
    return v

def validation(u, strat, expiry_kind):
    """Historical evidence for this exact structure from the research trade lists (real NSE prices, realistic costs)."""
    if expiry_kind == "weekly":
        if u != "NIFTY": return dict(sample=0, note="no weekly research for this index")
        T = WTR[WTR.strat == f"NIFTY|{strat}"]
        if T.empty: return dict(sample=0, note="no weekly research for this structure")
    else:
        T = TR[TR.strat == f"{u}|{strat}"]
    if T.empty: return dict(sample=0, note="not tested")
    def st(x):
        if len(x) < 3: return dict(n=int(len(x)))
        rng = np.random.default_rng(0); b = [x.pnl.values[rng.integers(0, len(x), len(x))].mean() for _ in range(3000)]
        return dict(n=int(len(x)), mean_pts=round(float(x.pnl.mean()), 1), ci95=[round(float(np.percentile(b, 2.5)), 1), round(float(np.percentile(b, 97.5)), 1)], win_rate=round(float((x.pnl > 0).mean()) * 100, 1))
    return dict(sample=int(len(T)), full_2016_26=st(T), holdout_jul2024_on=st(T[T.t0 >= "2024-07-01"]), period=("2019-2026 weekly" if expiry_kind == "weekly" else "2016-2026 monthly"))

def evaluate(u, name, legs, ch, t, S0, sigma, days, m1, live):
    L = lot(u, t); F = float(ch.F.iloc[0])
    mid = sum(q * float(r.px) for q, r in legs)
    have_ba = live and all(("bid" in r and r.bid == r.bid and r.bid > 0 and r.ask == r.ask and r.ask > 0) for _, r in legs)
    natural = sum(q * float(r.ask if q > 0 else r.bid) for q, r in legs) if have_ba else None
    spreads = [float(r.spread_pct) for _, r in legs if "spread_pct" in r and r.spread_pct == r.spread_pct] if live else []
    paths = m1_paths(m1, days, sigma); ST = S0 * np.exp(paths[:, -1]) * F / S0
    pay = payoff(legs, ST)
    cost = sum(option_leg_cost(u, t, float(r.px), float(r.delta), q < 0, (float(r.spread_pct) if live and "spread_pct" in r else None)) for q, r in legs) + float(np.mean(0.00125 * np.maximum(pay, 0))) + 35 / L
    pnl = pay - mid - cost; pnl_flat = pay - mid - flat_cost_pts(u, t)
    grid = np.linspace(S0 * 0.4, S0 * 1.8, 6001); pg = payoff(legs, grid) - mid
    slope_hi = (pg[-1] - pg[-2]); slope_lo = (pg[1] - pg[0])
    maxp = "unlimited" if slope_hi > 1e-9 else round(float(pg.max()), 2)
    maxl_v = float(pg.min()); maxl = "unlimited" if slope_lo > 1e-9 or (slope_hi < -1e-9) else round(-maxl_v + cost, 2)
    be = [round(float(grid[i] + (grid[i + 1] - grid[i]) * (-pg[i]) / (pg[i + 1] - pg[i])), 1) for i in range(len(grid) - 1) if pg[i] == 0 or pg[i] * pg[i + 1] < 0]
    ml = maxl if isinstance(maxl, float) else None
    capital = round(mid, 2) if mid > 0 else (round(-maxl_v, 2) if ml else round(0.12 * F, 0))
    return dict(structure=name, legs=[dict(side="BUY" if q > 0 else "SELL", type=r.type, strike=float(r.strike), mid=round(float(r.px), 2),
                                           bid=(round(float(r.bid), 2) if have_ba else None), ask=(round(float(r.ask), 2) if have_ba else None), delta=round(float(r.delta), 3), iv_pct=round(float(r.iv) * 100, 2)) for q, r in legs],
                net_premium_pts=round(mid, 2), entry_range_pts=([round(mid, 2), round(natural, 2)] if natural is not None else None), max_loss_pts=maxl, max_profit_pts=maxp, breakevens=be,
                costs_pts_realistic=round(cost, 2), model_pop_pct=round(float((pnl > 0).mean()) * 100, 1), model_ev_pts=round(float(pnl.mean()), 2), model_ev_flat200_pts=round(float(pnl_flat.mean()), 2),
                model_ev_rs_per_lot=round(float(pnl.mean()) * L), p_loss_over_half_max_pct=(round(float((pnl <= -0.5 * ml).mean()) * 100, 1) if ml else None),
                worst5pct_pnl_pts=round(float(np.percentile(pnl, 5)), 1), capital_per_lot_rs=round(capital * L), max_loss_rs_per_lot=(round(ml * L) if ml else None), lot=L,
                max_leg_spread_pct=(round(max(spreads), 2) if spreads else None), min_leg_oi=float(min(r.oi for _, r in legs)))

def build_cards(m1s, m2s, m3s, m4, dec, t_eval, live, chain_time):
    cards = {}
    suit = m4["strategy_suitability"]
    for d in dec["decisions"]:
        u = d["underlying"]; m1, m2 = m1s[u], m2s[u]; chains = m2["_chains"]; t = pd.Timestamp(t_eval)
        S0 = float(next(iter(chains.values())).S.iloc[0]); missing = []
        now_ist = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); in_session = now_ist.weekday() < 5 and (now_ist.hour, now_ist.minute) >= (9, 15) and (now_ist.hour, now_ist.minute) < common.cas(now_ist.date())["close_known"]
        session = ("LIVE (market open)" if in_session else "AFTER-HOURS SNAPSHOT (market closed; bid/ask may be stale - re-check at open)") if live else "END-OF-DAY"
        if not live: missing.append("live bid/ask (using end-of-day bhavcopy close) - contract recommendation withheld")
        if live and not in_session: missing.append("market closed: quotes are a post-close snapshot, not executable prices")
        if pd.Timestamp(m1["as_of"]) < t.normalize() and in_session: missing.append(f"daily candle for {t.date()} not yet final - Module 1 uses the {m1['as_of']} close")
        elif pd.Timestamp(m1["as_of"]) < t.normalize(): missing.append(f"Module 1 uses the {m1['as_of']} daily close (today's candle not yet in Upstox history)")
        missing.append("futures price: last NSE bhavcopy close (" + m3s[u]["futures_data_date"] + "); live forward is implied from the option chain")
        exps = sorted(chains); pick = []
        wk = [e for e in exps if 1 <= (pd.Timestamp(e) - t).days <= 8] if CFG["underlyings"][u]["weekly_options"] else []
        mset = set(pd.Timestamp(x) for x in m1.get('_monthly_expiries', [])); mo = [e for e in exps if pd.Timestamp(e) in mset and 15 <= (pd.Timestamp(e) - t).days <= 50]
        if wk: pick.append((wk[0], "weekly"))
        if mo: pick.append((mo[0], "monthly"))
        grid = []
        for e, kind in pick:
            ch = chains[e]; ch = ch[ch.iv.notna()]
            if ch.empty: missing.append(f"IV/Greeks for {pd.Timestamp(e).date()}"); continue
            days = max(1, int(np.busday_count(t.date(), pd.Timestamp(e).date()))); sig = m1["_sigma"][5 if days <= 7 else 20]
            for name, (fam, strat) in STRUCTS.items():
                try: legs = legs_for(name, ch, u)
                except Exception: continue
                ev = evaluate(u, name, legs, ch, t, S0, sig, days, m1, live)
                s = suit.get(fam, {}); val = validation(u, strat, kind)
                status = "eligible (Category B, tested rule)" if s.get("allowed") else s.get("status", "not offered")
                if fam == "long_volatility_straddle":
                    if kind == "weekly": status = "forward test only (H-2026-11-26-02)" if (u == "NIFTY" and name == "Buy straddle") else "not offered (no categorised evidence)"
                    elif not (u == "BANKNIFTY" and name == "Buy straddle"): status = "not offered (Category B evidence exists only for the BANKNIFTY monthly straddle)"
                ev.update(expiry=str(pd.Timestamp(e).date()), expiry_kind=kind, trading_days_to_expiry=days, family=fam, evidence_status=status, history=val)
                grid.append(ev)
        # model-only rank (information): EV per unit max loss, tail-penalised; never a decision input (guard: model_ev_or_pop_as_trade_selector)
        for g in grid:
            ml = g["max_loss_pts"] if isinstance(g["max_loss_pts"], float) else abs(g["worst5pct_pnl_pts"]) * 2
            g["model_score_info_only"] = round(g["model_ev_pts"] / max(ml, 1e-6), 3)
        buys = [g for g in grid if g["net_premium_pts"] > 0]; sells = [g for g in grid if g["net_premium_pts"] < 0]
        best_buy_model = max(buys, key=lambda g: g["model_score_info_only"]) if buys else None
        best_sell_model = max(sells, key=lambda g: g["model_score_info_only"]) if sells else None
        trade = next((c for c in d["candidates"] if c["decision"].startswith("PAPER")), None)
        m1v = m1["volatility"]["value"]; rg = m1["expected_range"]["value"]; dn = m1["downside"]["value"]; lm = m1["large_move"]["value"]
        hist = validation(u, "Long straddle (ATM)", "monthly")
        reasons_nt = d["why_no_trade"] or []
        card = dict(
            title=f"{u} — OPTIONS & FUTURES INTELLIGENCE", timestamp=str(pd.Timestamp.now().floor("s")), chain_source="live Upstox option chain" if live else "NSE bhavcopy (end of day)",
            chain_time=chain_time, underlying_price=round(S0, 2), daily_close_used=f"{m1['price']} ({m1['as_of']})", data_freshness=dict(status=session, missing=missing),
            market_condition=dict(volatility=f"forecast {m1v['forecast_annual_pct'][20]}% annual (20d), {m1v['forecast_annual_pct'][5]}% (5d); realised {m1v['realised_20d_pct']}%; regime {m1v['regime']} [A: validated]",
                                  expected_move={k: f"{v['price']['q05']} – {v['price']['q95']} (5–95%), ±1σ {v['one_sigma_pct']}%" for k, v in rg.items()},
                                  expected_move_status="calibration gate " + ("PASSED" if (m1["calibration_gate"] or {}).get("gate_pass") else f"FAILED ({m1['calibration_gate']}) - bands are slightly too wide; treat as approximate"),
                                  large_move_probability=f"{lm['holdout_observed_rate_for_this_prediction_level_pct']}% (observed rate on 2024-07+ holdout at this model level; raw model {lm['p_big_move_20d_pct_raw_model']}% is uncalibrated) over 20 sessions [B: ranks well, sealed AUC 0.573; not a direction call]",
                                  downside_risk=f"P(drawdown beyond 1.5σ in 20d) {dn['p_drawdown_beyond_1_5sigma_20d_pct']}% [{dn['calibration']}]; EVT 99% one-day loss {dn['evt_var99_1d_pct']}% (ES {dn['evt_es99_1d_pct']}%) [B]",
                                  market_state=f"No validated state classification exists: range-bound and adverse-risk labels were withdrawn (H-2026-11-26-05). Vol regime {m1v['regime']} (descriptive); vol alarm {m1['conditions']['value']['vol_expansion_alarm_last_60d'] or 'none'}; regime flags below are risk context only.",
                                  iv=f"IV30 {m2['implied_vol']['value']['iv30_pct']}%, IV rank {m2['implied_vol']['value']['iv_rank_1y']}, IV − forecast {m2['implied_vol']['value']['iv_minus_forecast_pts']} pts [richness alone has NOT been a profitable selector]"),
            decision=("BUY STRADDLE" if trade else "NO TRADE"),
            trade=None, grid=grid, best_buy_model_only=best_buy_model, best_sell_model_only=best_sell_model, futures=m3s[u], forward_tests=[f for f in dec["forward_tests"] if u in f["id"]],
            no_trade_reasons=reasons_nt, final=("TRADE (PAPER)" if trade else "NO TRADE"))
        if trade and live and trade.get("family") != "futures_f7":
            x = trade["detail"]
            gx = next((g for g in grid if g["structure"] == "Buy straddle" and g["expiry"] == trade["expiry"]), {})
            card["trade"] = dict(instrument=f"{u} {trade['expiry']} {x['strike']:.0f} CE + PE", expiry=trade["expiry"], strike=x["strike"], entry=x["premium_pts"], entry_range=gx.get("entry_range_pts"), lots=trade["lots"],
                                 max_loss=f"{x['max_loss_pts']} pts = Rs{x['max_loss_rs_per_lot'] * trade['lots']:,}", max_profit="unlimited", breakevens=gx.get("breakevens"),
                                 probability_of_profit=f"historical win rate {hist['full_2016_26'].get('win_rate')}% (n={hist['full_2016_26'].get('n')}); model POP uncalibrated",
                                 expected_value=f"model {x['ev_pts_realistic']} pts (UNVALIDATED - H-03 failed); historical mean {hist['full_2016_26'].get('mean_pts')} pts (CI {hist['full_2016_26'].get('ci95')})",
                                 target_1="not tested - the validated rule holds to expiry", target_2="not tested",
                                 stop="none - the tested rule holds to expiry; maximum loss is the premium paid", target="none tested - hold to expiry", time_exit=f"settle at expiry {trade['expiry']}",
                                 position_size=f"{trade['lots']} lot(s) within max-loss budget", validation=hist)
        elif trade and not live:
            card["decision"] = "NO TRADE"; card["final"] = "NO TRADE"; card["no_trade_reasons"] = reasons_nt + ["live bid/ask unavailable - recommendation withheld"]
        if card["trade"] and live and not in_session:
            card["final"] = "PAPER TRADE PLAN - confirm prices at the open"; card["trade"]["note"] = "quotes are a post-close snapshot; re-run with --live during market hours before acting"
        card["regime"] = dict(flags={k: v for k, v in m1["_regimes"].items() if not k.startswith("_")}, inputs=m1["_regimes"]["_inputs"], matrix=m1["regime_matrix"])
        f7 = next((c for c in d["candidates"] if c["family"] == "futures_f7"), None)
        card["futures_candidate"] = f7
        if f7 and f7["decision"].startswith("PAPER"): card["final"] = card["final"] if card["trade"] else "FUTURES PAPER POSITION"
        card["_m1"] = m1; card["_m2"] = m2
        card["answers"] = answers(card, u, m1, hist)
        cards[u] = card
    return cards

def answers(c, u, m1, hist):
    bb, bs = c["best_buy_model_only"], c["best_sell_model_only"]
    def desc(g): return f"{g['structure']} {g['expiry']} " + " / ".join(f"{l['side']} {l['strike']:.0f}{l['type']}" for l in g["legs"]) + f" (model EV {g['model_ev_pts']} pts, evidence: {g['evidence_status']})"
    t = c["trade"]; dn = m1["downside"]["value"]
    return {
     "1 Best option to buy": (t["instrument"] if t else "No evidence-backed buy today.") + (f" Model-only leader (not a recommendation): {desc(bb)}" if bb else ""),
     "2 Best option/spread to sell": "None. Every selling structure (short strangle/straddle, credit spreads, iron condor) failed validation and is blocked." + (f" Model-only leader (blocked): {desc(bs)}" if bs else ""),
     "3 Call / put / spread / volatility / stay out": c["decision"] + (f" (options). Futures: {c['futures_candidate']['decision']} - {c['futures_candidate']['detail']['lots']} lot(s), R7 active={c['futures_candidate']['detail']['r7_active']}" if c.get("futures_candidate") else " (options). Futures: no validated futures rule for this index"),
     "4 Expiry": t["expiry"] if t else "n/a (no trade)",
     "5 Strike": t["strike"] if t else "n/a",
     "6 Entry range": t["entry"] if t else "n/a",
     "7 Stop-loss": t["stop"] if t else "n/a",
     "8 Profit booking": t["target"] if t else "n/a",
     "9 Maximum loss": "premium paid (see trade)" if t else "zero (no position)",
     "10 Probability of profit": (f"historical win rate of this exact rule {hist['full_2016_26'].get('win_rate')}% (n={hist['full_2016_26'].get('n')}); model POP is NOT calibrated (H-2026-11-26-03 failed)") if hist.get("sample") else "n/a",
     "11 Probability of significant adverse move": f"{dn['p_drawdown_beyond_1_5sigma_20d_pct']}% chance of a >1.5σ drawdown within 20 sessions; 1% chance of a one-day loss beyond {dn['evt_var99_1d_pct']}%",
     "12 Holding period": t["time_exit"] if t else "n/a",
     "13 Exit conditions": "expiry settlement; immediate review if portfolio paper drawdown < -8% (halve) or < -15% (stop)" if t else "n/a",
     "Regime today": ", ".join(k for k, v in c["regime"]["flags"].items() if v) + " — every regime-conditional options strategy FAILED validation (H-2026-11-26-04), so the regime changes risk context, not the trade",
     "Large-move probability (calibrated)": f"{m1['large_move']['value']['holdout_observed_rate_for_this_prediction_level_pct']}% observed on holdout at today's model level (raw model {m1['large_move']['value']['p_big_move_20d_pct_raw_model']}% overstates)",
     "14 Why this beats alternatives": "Only Category A/B evidence may trigger a trade; the comparison grid shows every alternative with its EV, tail loss, costs, liquidity and evidence status." if t else "Staying out beats every alternative: none has validated evidence that passes the tested entry rule, budget and data checks today.",
     "15 When NO TRADE is correct": "; ".join(c["no_trade_reasons"]) or "n/a",
    }
