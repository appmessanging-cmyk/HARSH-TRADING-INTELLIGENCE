import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import os, sys, copy, numpy as np, pandas as pd, pytest
os.environ["SL_TEST_MODE"] = "1"
sys.path.insert(0, _SLR + "system")
import common, run, m5_selector, card
from common import guard

@pytest.fixture(scope="module")
def rep_eod():
    return run.main(live=False, refresh=False)

def test_guard_blocks_failed_methods():
    for k in ["weekly_iron_condor", "weekly_short_strangle", "stock_momentum_selection", "model_ev_or_pop_as_trade_selector", "direction_forecast_primary"]:
        with pytest.raises(PermissionError): guard.check(k)
    assert guard.check("volatility_forecast")

def test_iv_roundtrip():
    F, K, T, s = 25000.0, 25500.0, 30 / 365, 0.15
    for cp in (1, -1):
        p = common.b76(F, K, T, s, cp); assert abs(float(common.implied_vol(np.array([p]), F, K, T, cp)[0]) - s) < 1e-4

def test_payoff_maxloss_breakeven():
    Row = lambda typ, k, px: pd.Series(dict(type=typ, strike=k, px=px))
    legs = [(1, Row("CE", 100, 5.0)), (-1, Row("CE", 110, 2.0))]   # debit 3, max profit 7
    ST = np.array([90.0, 100, 103, 110, 130]); v = card.payoff(legs, ST) - 3.0
    assert list(v) == [-3, -3, 0, 7, 7]

def test_no_trade_is_default_and_cards_withhold_without_live(rep_eod):
    for u, c in rep_eod["decision_cards"].items():
        assert c["final"] in ("NO TRADE", "FUTURES PAPER POSITION")
        assert any("bid/ask" in m for m in c["data_freshness"]["missing"])
        assert c["trade"] is None

def test_direction_cannot_override_option_decision():
    r = run.main(live=False, refresh=False)
    # rerun selector with the trend state flipped: decisions must be identical
    import m1_market, m2_options, m3_futures, m4_risk
    spot = {u: common.load_daily(u) for u in common.CFG["underlyings"]}; asof = min(s.index[-1] for s in spot.values())
    P = {u: pd.read_parquet(common.DATA + f"opt_{u}.parquet") for u in spot}; futs = pd.read_parquet(common.DATA + "futs.parquet")
    m1s = {u: m1_market.analyse(u, spot[u], asof) for u in spot}; m2s, m3s = {}, {}
    for u in spot:
        day = P[u][P[u].date == P[u].date.max()]; ch = {e: g for e, g in day.groupby("expiry")}
        m2s[u] = m2_options.analyse(u, ch, P[u], m1s[u], day.date.iloc[0]); m3s[u] = m3_futures.analyse(u, spot[u], futs, m1s[u], asof, 2500000)
    m4 = m4_risk.analyse(m1s, m2s, m3s, 2500000); t = P["NIFTY"].date.max()
    a = m5_selector.select(m1s, m2s, m3s, m4, t)
    for u in m1s:
        m1s[u]["trend"]["value"]["f1_state"] = "UP" if m1s[u]["trend"]["value"]["f1_state"] != "UP" else "NOT UP"
        m1s[u]["base_rate_not_a_forecast"]["value"]["share_up_20d_history_pct"] = 99.0
    b = m5_selector.select(m1s, m2s, m3s, m4, t)
    strip = lambda d: [(x["underlying"], x["final"], [(c["id"], c["decision"]) for c in x["candidates"]]) for x in d["decisions"]]
    assert strip(a) == strip(b)

def test_every_output_carries_evidence(rep_eod):
    m1 = rep_eod["module1_market"]["NIFTY"]
    for k in ["trend", "volatility", "expected_range", "large_move", "downside", "touch_20d", "conditions"]:
        assert m1[k]["evidence_category"] in ("A", "B", "C", "D", "context", "C-context")

def test_withdrawn_labels_not_shown(rep_eod):
    for u, c in rep_eod["decision_cards"].items():
        assert "withdrawn" in c["market_condition"]["market_state"].lower()
        assert "observed rate on 2024-07+ holdout" in c["market_condition"]["large_move_probability"]

def test_strike_table_has_oi_greeks(rep_eod):
    e = list(rep_eod["module2_options"]["NIFTY"]["expiries"]["value"].values())[0]["strike_probabilities"][0]
    for k in ["ce_oi", "pe_oi", "ce_chg_oi", "ce_delta", "gamma", "ce_theta", "vega"]: assert k in e

def test_ranking_has_all_lists_and_components(rep_eod):
    R = rep_eod["opportunity_ranking"]
    for k in ["best_options_to_buy", "best_defined_risk_sells", "best_futures_opportunities", "best_underlying_opportunities", "best_volatility_opportunities", "best_no_trade_candidates"]: assert k in R
    r = R["best_options_to_buy"][0]
    for k in ["expected_return", "probability_of_profit", "expected_loss", "risk_reward", "max_drawdown_contribution", "liquidity", "iv_vs_expected_rv", "probability_adverse", "forecast_reliability", "capital", "strategy_specific_risk"]: assert k in r
    assert all(x["evidence"].startswith(("BLOCKED", "not offered")) for x in R["best_no_trade_candidates"])

def test_ledger_tamper_evident_and_resolver(tmp_path, monkeypatch):
    import ledger, json
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/")
    f = dict(record_type="forecast", underlying="NIFTY", data_timestamp=dict(daily_as_of="2026-10-01", chain_date="2026-10-01"),
             items=[dict(item="vol_5d", horizon=5, predicted=15.0, naive_rv20=14.0), dict(item="big_move_20d", horizon=20, p_raw=40.0, p_calibrated_holdout=30.0, p_vol_only=35.0)])
    ledger.append("forecasts", f)
    spot = {u: common.load_daily(u) for u in common.CFG["underlyings"]}
    assert ledger.resolve(spot) == 2
    assert all(v["chain_intact"] for v in ledger.verify().values())
    p = tmp_path / "forecasts.jsonl"; txt = p.read_text().replace('"predicted":15.0', '"predicted":19.0'); p.write_text(txt)
    assert not ledger.verify()["forecasts.jsonl"]["chain_intact"]

def test_consumed_data_cannot_be_reused():
    with pytest.raises(PermissionError): guard.assert_forward_only("2024-07-01")
    assert guard.assert_forward_only("2026-12-01")

def test_dashboard_never_labels_experimental_as_validated(rep_eod):
    import dashboard, re
    html = dashboard.render(rep_eod)
    for tab in ["v-today", "v-rulebook", "v-overview", "v-options", "v-futures", "v-forecast", "v-risk", "v-research"]: assert f'id="{tab}"' in html
    # every VALIDATED label must sit next to the volatility model or a data-quality PASS, never next to a trade candidate
    for m in re.finditer(r'lb-val[^>]*title="([^"]*)"', html):
        assert ("C2" in m.group(1)) or ("pass" in m.group(1).lower()) or ("live" in m.group(1).lower()) or ("validated" in m.group(1).lower()), m.group(1)
    assert "Best validated opportunities today" in html and "<b>None.</b>" in html
    for row in re.findall(r"<tr><td class='l'>[A-Z]+</td><td class='l'>[^<]*</td><td>[^<]*</td><td class='l'>(.*?)</td>", html):
        assert "lb-val" not in row

def test_horizons_never_forecast_direction(rep_eod):
    for u, H in rep_eod["forecast_horizons"].items():
        for k, x in H.items(): assert str(x.get("direction", "no forecast")).startswith("no forecast")

def test_data_quality_gates(rep_eod):
    dq = rep_eod["data_quality"]
    comps = {r["component"]: r for r in dq["checks"]}
    assert comps["NIFTY live option chain"]["status"] == "FAIL"          # EOD run must flag missing live chain
    assert comps["MCX commodity contracts"]["status"] == "FAIL" and comps["MCX commodity contracts"]["requirement"]
    assert dq["overall"] in ("PASS", "WARN", "FAIL")

def test_ledger_records_are_marked_provisional_when_needed():
    import ledger
    for f in ledger.read("forecasts")[2:]:
        assert "provisional_daily" in f["data_timestamp"]

def test_user_scenario_big_move_expensive_iv_gives_no_trade(rep_eod):
    """Big move likely + direction uncertain + IV expensive + model EV negative + short strangle unacceptable -> NO TRADE, with each module's view in the trace."""
    import copy, m5_selector
    from types import SimpleNamespace
    d = rep_eod["module5_decision"]["decisions"][0]
    tr = {t["module"]: t for t in d["decision_trace"]}
    assert not tr["M1 large move"]["used_for_decision"] and not tr["M1 direction"]["used_for_decision"]
    assert tr["M4 short strangle tail risk"]["view"].startswith("unacceptable")
    # force the scenario on the selector inputs and re-run it
    import run, common, m1_market, m2_options, m3_futures, m4_risk
    spot = {u: common.load_daily(u) for u in common.CFG["underlyings"]}; asof = min(s.index[-1] for s in spot.values())
    P = {u: pd.read_parquet(common.DATA + f"opt_{u}.parquet") for u in spot}; futs = pd.read_parquet(common.DATA + "futs.parquet")
    m1s = {u: m1_market.analyse(u, spot[u], asof) for u in spot}; m2s, m3s = {}, {}
    for u in spot:
        day = P[u][P[u].date == P[u].date.max()]; ch = {e: g for e, g in day.groupby("expiry")}
        m2s[u] = m2_options.analyse(u, ch, P[u], m1s[u], day.date.iloc[0]); m3s[u] = m3_futures.analyse(u, spot[u], futs, m1s[u], asof, 2500000)
        m1s[u]["large_move"]["value"].update(in_top_tercile=True, holdout_observed_rate_for_this_prediction_level_pct=60.0)
        m2s[u]["implied_vol"]["value"]["iv_minus_forecast_pts"] = 8.0
    m4 = m4_risk.analyse(m1s, m2s, m3s, 2500000)
    out = m5_selector.select(m1s, m2s, m3s, m4, P["NIFTY"].date.max())
    for d in out["decisions"]:
        assert not any(c["decision"].startswith("PAPER TRADE") and c["family"] != "long_volatility_straddle" for c in d["candidates"])
        assert all(c["family"] != "short_volatility" for c in d["candidates"])
        t = {x["module"]: x for x in d["decision_trace"]}
        assert "expensive" in t["M2 implied vol"]["view"] and t["M1 large move"]["view"].endswith("(high)")
    assert out["decisions"][0]["final"] == "NO TRADE"      # NIFTY: no evidence-backed candidate on this day


# ---------------- SYS-4.0 audit tests
def test_truth_registry_complete_and_honest():
    import json
    t = json.load(open(common.ROOT + "research/results/results_h39_truth.json"))
    for k in ["SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #4", "I7", "I8", "I9", "BUY-80", "FOREX", "LOST-NIFTY"]:
        assert k in t and t[k]["status"] in ("APPROVED", "CONDITIONAL", "REJECTED", "INSUFFICIENT"), k
    assert t["meta"]["approved_count"] == 0                     # nothing approved without a forward record
    assert t["BUY-80"]["status"] == "INSUFFICIENT"             # model prices only
    for k in ["SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #4"]:
        assert t[k]["slippage"]["1.0"]["win_pct"] <= t[k]["rule"]["win_pct"] and t[k]["crash_stress_rs"] < 0

def test_export_signals_carry_instrument_key_and_evidence():
    import json, glob
    d = json.load(open(common.ROOT + "system/output/signals.json"))
    assert d["signals"], "no signals exported"
    for s in d["signals"]:
        assert s["instrument_key"] and s["lot"] and s["side"] in ("BUY", "SELL") and s.get("evidence")

def test_futures_stop_shown_from_futures_price():
    html = open(common.ROOT + "system/output/DASHBOARD.html").read()
    assert "Risk per lot at the stop" in html and "Stop if bought at" in html and "Options look CHEAP" not in html

def test_strategy_ledger_records_all_dedups_and_detects_missing(tmp_path, monkeypatch):
    """SYS-4.1: every strategy (incl. waiting) recorded once per date+status, manifest per run, missing lines detectable."""
    import importlib, json, ledger
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/")
    sig = dict(nifty=1, vix=2, generated_at="x", signals=[dict(id="A", symbol="NIFTY 2026-12-08 24850 PUT", side="SELL", price=50.0, lot=65)],
               all_strategies=[dict(id="A", family="F", status="WAITING"), dict(id="B", family="F", status="FIRES")])
    cfg = dict(version="t")
    assert ledger.record_strategies(sig, cfg, "2026-11-27") == 2
    assert ledger.record_strategies(sig, cfg, "2026-11-27") == 0          # same statuses -> no duplicates
    assert ledger.verify_completeness()["complete"]
    p = tmp_path / "strategy_signals.jsonl"; lines = p.read_text().splitlines(); p.write_text(lines[0] + "\n")   # delete one line
    assert not ledger.verify_completeness()["complete"]

def test_round4_risk_verdicts_and_open_loss():
    import json
    t = json.load(open(common.ROOT + "research/results/results_h39_truth.json")); r = json.load(open(common.ROOT + "research/results/results_h40_round4.json"))
    for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3"):
        assert t[k]["status"] == "REJECTED" and r[k]["B"]["worst_intraday_loss_rs"] < -25000 and r[k]["B"]["risk_budget_check"] == "FAIL"
        assert not r[k]["A"]["statistics"]["survives_bonferroni_mean"]      # honest: not significant after the search correction

def test_phone_orders_gated_to_firing_strategies():
    w = open(common.ROOT + "phone_app/worker.js").read()
    assert 'ok.status !== "FIRES"' in w and 'on=a.status==="FIRES"' in w and 'if(s.status!=="FIRES"){alert2' in w

def test_star_rating_rule_and_order():
    import json
    d = json.load(open(common.ROOT + "research/results/results_h42_stars.json")); S = d["strategies"]
    assert len(S) == 31 and sum(d["counts"].values()) == 31 and S["BUY-80 #6"]["stars"] >= 3 and S["I3"]["stars"] == 3 and S["SWING #1"]["stars"] == 2
    for k, m in S.items():
        w, rr, pf = m["win"], (m["rr"] if m["rr"] is not None else 1e9), (m["pf"] if m["pf"] is not None else 1e9)
        exp = 5 if (w >= 90 and rr >= 20 and pf >= 5) else 4 if (w >= 80 and rr >= 20 and pf >= 5) else 3 if (w >= 85 and rr >= 3 and pf >= 3) else 2 if ((w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2)) else 1
        assert m["stars"] == exp, k
    ranks = sorted(S.values(), key=lambda m: m["rank"]); assert all(a["stars"] >= b["stars"] for a, b in zip(ranks, ranks[1:]))

def test_paper_trading_cycle(tmp_path, monkeypatch):
    """Paper engine: opens one paper trade per firing strategy, never twice, settles a short put at expiry from the underlying close, chain intact."""
    import ledger, paper, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=21.0, bid=20.0, ask=22.0))
    monkeypatch.setattr(paper, "candles", lambda k, since: pd.DataFrame(columns=["t", "o", "h", "l", "c"]))
    monkeypatch.setattr(paper, "underlying_close", lambda sym, day: 25349.65)
    sig = dict(signals=[dict(id="S", name="S", family="SELL-80", status="FIRES", side="SELL", symbol="NIFTY 2026-11-24 25000 PUT", instrument_key="K", lot=65, price=21, target=0.0, stop=None, hold_till="expiry")],
               all_strategies=[dict(id="S", family="SELL-80", status="FIRES", name="S"), dict(id="W", family="X", status="FIRES", name="W")])
    t0 = pd.Timestamp("2026-11-19 15:34", tz="Asia/Kolkata")
    assert paper.open_new(sig, t0) == 1 and paper.open_new(sig, t0) == 0          # one trade, no duplicate
    t = ledger.read("paper_trades")[0]; assert t["entry"] == 20.0 and t["entry_basis"] == "bid" and t["target"] is None
    assert ledger.read("paper_skips")[0]["id"] == "W"                               # firing without a contract is logged, not hidden
    n, _ = paper.update(pd.Timestamp("2026-11-28 10:00", tz="Asia/Kolkata")); e = ledger.read("paper_exits")[0]
    assert n == 1 and e["exit"] == 0 and e["pnl_rs"] == 20 * 65 - 200 and e["reason"].startswith("expiry")
    assert all(v["chain_intact"] for v in ledger.verify().values())

def test_paper_enters_only_in_closing_window(tmp_path, monkeypatch):
    import ledger, paper, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=21.0, bid=20.0, ask=22.0))
    sig = dict(signals=[dict(id="S", name="S", family="SELL-80", status="FIRES", side="SELL", symbol="NIFTY 2026-12-08 24850 PUT", instrument_key="K", lot=65, price=21, target=0.0, stop=None, hold_till="expiry")],
               all_strategies=[dict(id="S", family="SELL-80", status="FIRES", name="S")])
    assert paper.open_new(sig, pd.Timestamp("2026-11-30 09:20", tz="Asia/Kolkata")) == 0      # morning: closing-price rule must not enter
    assert paper.open_new(sig, pd.Timestamp("2026-11-30 15:20", tz="Asia/Kolkata")) == 0      # 3:20 PM: prices frozen by the closing auction - no entry
    assert paper.open_new(sig, pd.Timestamp("2026-11-30 15:47", tz="Asia/Kolkata")) == 0      # after options stop trading: logged as missed
    assert ledger.read("paper_skips")[0]["reason"].startswith("signal still firing after options stopped")
    assert paper.open_new(sig, pd.Timestamp("2026-12-01 15:34", tz="Asia/Kolkata")) == 1      # 3:34 PM: official close known, options trading: enters

def test_cas_timetable_and_stale_option_quote(tmp_path, monkeypatch):
    """Closing auction (Aug-2026): entry only after the official close and only while the option still trades."""
    import ledger, paper, common, pandas as pd
    assert common.cas("2026-12-01")["close_known"] == (15, 30) and common.cas("2026-12-08")["deriv_close"] == (15, 44) and common.cas("2026-07-01")["close_known"] == (15, 15)
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/")
    monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=21.0, bid=20.0, ask=22.0, ltt="2026-12-01 15:20:00+05:30"))
    sig = dict(signals=[dict(id="S", name="S", family="SELL-80", status="FIRES", side="SELL", symbol="NIFTY 2026-12-08 24850 PUT", instrument_key="K", lot=65, price=21, target=0.0, stop=None, hold_till="expiry")],
               all_strategies=[dict(id="S", family="SELL-80", status="FIRES", name="S")])
    assert paper.open_new(sig, pd.Timestamp("2026-12-01 15:34", tz="Asia/Kolkata")) == 0      # last option trade 14 min old: no fill

def test_paper_manual_morning_request(tmp_path, monkeypatch):
    import ledger, paper, json, pandas as pd, common
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=27.0, bid=26.5, ask=27.5))
    monkeypatch.setattr(common, "SYS", str(tmp_path) + "/"); json.dump([dict(id="S", date="2026-12-01")], open(str(tmp_path) + "/paper_requests.json", "w"))
    sig = dict(signals=[dict(id="S", name="S", family="REV-SIG", status="FIRES", side="SELL", symbol="NIFTY 2026-12-08 24600 PE", instrument_key="K", lot=65, price=27, target=None, stop=None, hold_till="expiry")],
               all_strategies=[dict(id="S", family="REV-SIG", status="FIRES", name="S")])
    assert paper.open_new(sig, pd.Timestamp("2026-12-01 09:20", tz="Asia/Kolkata")) == 1
    t = ledger.read("paper_trades")[0]; assert t["manual"] is True and t["entry"] == 26.5

def test_paper_one_trade_per_strategy_even_if_strike_changes(tmp_path, monkeypatch):
    import ledger, paper, json, pandas as pd, common
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=18.0, bid=18.0, ask=19.0))
    monkeypatch.setattr(common, "SYS", str(tmp_path) + "/"); json.dump([dict(id="I10", date="2026-11-30")], open(str(tmp_path) + "/paper_requests.json", "w"))
    mk = lambda k, sym: dict(signals=[dict(id="I10", name="I10", family="REV-SIG", status="FIRES", side="SELL", symbol=sym, instrument_key=k, lot=65, price=18, target=None, stop=None, hold_till="expiry")],
                             all_strategies=[dict(id="I10", family="REV-SIG", status="FIRES", name="I10")])
    assert paper.open_new(mk("K1", "NIFTY 2026-12-08 24800 PE"), pd.Timestamp("2026-11-30 09:22", tz="Asia/Kolkata")) == 1
    assert paper.open_new(mk("K2", "NIFTY 2026-12-08 24850 PE"), pd.Timestamp("2026-11-30 12:22", tz="Asia/Kolkata")) == 0   # new strike, same strategy: no second trade
    ledger.append("paper_trades", dict(id="I10", symbol="NIFTY 2026-12-08 24850 PE", instrument_key="K2", side="SELL", entry=14.15, qty=65, entry_time="2026-11-30 12:22:00+05:30", entry_date="2026-11-30"))
    assert paper.void_duplicates(pd.Timestamp("2026-11-30 13:20", tz="Asia/Kolkata")) == 1
    e = ledger.read("paper_exits")[0]; assert e["void"] and e["pnl_rs"] == 0 and "24850" in e["symbol"]

def test_paper_no_false_skip_after_close(tmp_path, monkeypatch):
    import ledger, paper, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=500.0, bid=499.0, ask=501.0))
    sig = dict(signals=[dict(id="I7", name="I7", family="INDEX-OPT", status="FIRES", side="BUY", symbol="NIFTY 2026-12-29 25950 CE", instrument_key="K1", lot=65, price=500, target=700, stop=400, hold_till="2026-12-11"),
                        dict(id="S-TCS", name="S", family="STOCK 1:2", status="FIRES", side="BUY", symbol="TCS 2026-12-29 2600 CE", instrument_key="K3", lot=175, price=96, target=192, stop=48, hold_till="2026-12-28", today="close -> buy next session")],
               all_strategies=[dict(id="I7", family="INDEX-OPT", status="FIRES", name="I7"), dict(id="S-TCS", family="STOCK 1:2", status="FIRES", name="S")])
    assert paper.open_new(sig, pd.Timestamp("2026-11-30 15:33", tz="Asia/Kolkata")) == 2
    sig["signals"][0]["symbol"] = "NIFTY 2026-12-29 26150 CE"; sig["signals"][0]["instrument_key"] = "K2"      # strike moved by 3:47 PM
    sig["signals"].append(dict(id="S-INFY", name="S", family="STOCK 1:2", status="FIRES", side="BUY", symbol="INFY 2026-12-29 1180 CE", instrument_key="K4", lot=400, price=45, target=90, stop=22.5, hold_till="2026-12-28"))
    paper.open_new(sig, pd.Timestamp("2026-11-30 15:47", tz="Asia/Kolkata"))
    assert [x["id"] for x in ledger.read("paper_skips") if x["id"] != "I7S"] == ["S-INFY"]          # entered ones: no false skip; a stock signal confirmed after the close: real skip
    assert paper.open_new(sig, pd.Timestamp("2026-12-01 09:20", tz="Asia/Kolkata")) == 0                     # no next-morning entry

def test_paper_capital_and_margin(monkeypatch):
    """BUY = premium paid; SELL = Upstox margin calculator; API down = labelled 9%-of-strike estimate."""
    import paper, json
    assert paper.margin("K", 65, "BUY", "NIFTY 2026-12-29 25950 CE", 503.6) == (32734, "premium paid (entry x qty)")
    monkeypatch.setattr(paper, "curl", lambda *a, **k: json.dumps(dict(status="success", data=dict(margins=[dict(span_margin=80000, exposure_margin=33000, total_margin=113000)]))))
    m, b = paper.margin("K", 65, "SELL", "NIFTY 2026-12-08 24800 PE", 18.6); assert m == 113000 and "Upstox" in b
    monkeypatch.setattr(paper, "curl", lambda *a, **k: "")
    m, b = paper.margin("K", 65, "SELL", "NIFTY 2026-12-08 24800 PE", 18.6); assert m == round((0.09 * 24800 + 18.6) * 65) and "estimate" in b

def test_why_moved_split_adds_up():
    """Black-Scholes split of an option trade: market move + time decay + IV change = price change x qty (sign by side)."""
    import paper, pandas as pd
    t = dict(symbol="NIFTY 2026-12-29 25950 CE", side="BUY", qty=65, entry=503.6, entry_time="2026-11-30 15:22:00+05:30")
    now = pd.Timestamp("2026-12-01 15:30", tz="Asia/Kolkata"); t["ltp"] = 459.0
    w = paper.why_moved(t, 25971.55, 25893.25, now)
    assert abs(w["move_rs"] + w["time_rs"] + w["iv_rs"] - (459.0 - 503.6) * 65) < 5 and w["move_rs"] < 0 and w["time_rs"] < 0
    s = dict(t, side="SELL"); ws = paper.why_moved(s, 25971.55, 25893.25, now); assert ws["move_rs"] == -w["move_rs"]

def test_worker_cas_lock_and_meter_present():
    """App: stock-option orders are locked during the closing auction (client + server); real-market meter shown."""
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    assert w.count("if (casLock(b.symbol))") == 2 and "casLockC(s.symbol)" in w and "meterBox(g.market_meter)" in w and '"2026-12-07" ? [930, 940] : [915, 930]' in w

def test_fut_key_for_index_option_only():
    import paper
    assert paper.fut_key("ADANIENT 2026-12-29 2700 CE") is None
    k = paper.fut_key("NIFTY 2026-12-29 25950 CE"); assert k is None or k.startswith("NSE_FO|")

def test_stop_gap_fills_at_open_and_correction(tmp_path, monkeypatch):
    """A gap through the stop fills at the minute's open; an old exit booked at the stop gets an appended correction."""
    import ledger, paper, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/")
    C = pd.DataFrame(dict(t=[pd.Timestamp("2026-12-02 09:15", tz="Asia/Kolkata")], o=[385.0], h=[417.25], l=[320.9], c=[325.75]))
    monkeypatch.setattr(paper, "candles", lambda k, since: C)
    ledger.append("paper_trades", dict(id="I7", symbol="NIFTY 2026-12-29 25950 CE", instrument_key="K", side="BUY", entry=503.6, qty=65, stop=400.68, target=700,
                                       entry_time="2026-11-30 15:22:00+05:30", entry_date="2026-11-30", expiry="2026-12-29"))
    t = ledger.read("paper_trades")[0]
    ledger.append("paper_exits", dict(trade_hash=t["hash"], id="I7", symbol=t["symbol"], side="BUY", entry=503.6, exit=400.68, reason="stop-loss", exit_time="2026-12-02 09:15:00+05:30", pnl_rs=-6890))
    assert paper.correct_gap_fills() == 1 and paper.correct_gap_fills() == 0
    _, ex = paper.state(); e = ex[t["hash"]]; assert e["exit"] == 385.0 and e["pnl_rs"] == round((385.0 - 503.6) * 65 - 200)

def test_app_rely_label_never_on_rejected_or_untradable():
    """Home/Trade: 'TRADEABLE' only for 3-star+ strategies that are not HIGH CRASH RISK by audit and are tradable; trust line present."""
    import subprocess
    w = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")
    src = open(w).read(); i = src.index("function relyOf"); fn = src[i:src.index("\n", i)]
    js = fn + ';const t=(s,e,st)=>relyOf({rating:{stars:s},evidence:e,status:st||"WAITING"})[0];console.log([t(5,"HIGH CRASH RISK"),t(3,"NOT TRADABLE"),t(2,"TOO FEW TRADES"),t(3,"TOO FEW TRADES"),t(4,"NEEDS CONDITION","NOT TRADABLE")].join(","))'
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True).stdout.strip()
    assert out == "false,false,false,true,false" and "Only cards marked TRADEABLE (3 stars and above)" in src

def test_app_blocks_orders_for_audit_failed():
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    assert "high crash risk (or cannot be traded)" in w and "crash risk is too high for real money - paper tracking only" in w and "Passed history - but not for real money yet" in w

def test_app_publish_readiness_items():
    """UI audit (3-Dec-2026): disclaimer footer on tabs, privacy/terms pages, hash aliases (#trade), SEO title/meta, high-risk cards demoted."""
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    for x in ('role="contentinfo"', 'p === "/privacy" || p === "/terms"', 'ALIAS={trade:"signals"', 'addEventListener("hashchange"', '<meta name="description"', 'og:title',
              '<title>TP</title>', "article.sc.dem", "not shown as a rating because one crash"):
        assert x in w, x
    assert "<h3" not in w and "Harsh_Trading_Intelligence</title>" not in w

def test_app_tap_through_navigation():
    """Every headline number is a shortcut: P&L -> closed paper trades, signals -> firing list, brand -> other site, strategy bars -> its paper card."""
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    for x in ('async function go(spec)', 'data-go="paper#p-closed"', 'data-go="signals?f=now"', 'class="brand" href="https://harshgangradefinance', 'data-go="paper#ps-', 'id="p-closed"', 'id="p-score"', 'id="meter"', "id=\"c-'+slug(a.id)"):
        assert x in w, x

def test_provisional_close_from_quote_at_close_known(monkeypatch):
    """5-Dec-2026 bug: the 3:31 PM entry run must see TODAY's official close (built from the index quote once the close is known)."""
    import common, json, os, pandas as pd
    class FakeNow(pd.Timestamp): pass
    real_now = pd.Timestamp.now
    monkeypatch.setattr(pd.Timestamp, "now", staticmethod(lambda tz=None: pd.Timestamp("2026-12-04 10:01", tz="UTC") if tz == "UTC" else real_now(tz)))
    ltt = str(int(pd.Timestamp("2026-12-04 15:30", tz="Asia/Kolkata").timestamp() * 1000))
    monkeypatch.setattr(common, "curl", lambda url, **k: json.dumps(dict(data={"NSE_INDEX:Nifty 50": dict(last_price=25698.9, last_trade_time=ltt, ohlc=dict(open=25677.65, high=25802.65, low=25457.15, close=25698.9))})))
    monkeypatch.setattr(common, "load_daily", lambda u, allow_provisional=True: pd.DataFrame(dict(c=[25613.65]), index=[pd.Timestamp("2026-12-03")]))
    p = common.DATA + "provisional_NIFTY.csv"; had = os.path.exists(p); old = open(p).read() if had else None
    try:
        assert common.make_provisional("NIFTY") == "2026-12-04"
        assert float(pd.read_csv(p).c.iloc[0]) == 25698.9
    finally:
        if had: open(p, "w").write(old)
        elif os.path.exists(p): os.remove(p)

def test_i10_exactly_seven_sessions_and_openkey_per_expiry():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../m10_rulebook.py")).read()
    assert "if k == 7: wk, ses = x, k; break" in src and "6 <= k <= 8" not in src
    ps = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../paper.py")).read()
    assert 'openkey = {(t["id"], _und(t["symbol"]), t.get("expiry"))' in ps and "def reconstruct_missed" in ps


def _sig(i, sym, key, price=14.0, side="SELL", target=None, stop=None, fam="REV-SIG", lot=65):
    return dict(signals=[dict(id=i, name=i, family=fam, status="FIRES", side=side, symbol=sym, instrument_key=key, lot=lot, price=price, target=target, stop=stop, hold_till="expiry")],
                all_strategies=[dict(id=i, family=fam, status="FIRES", name=i)])

def test_behaviour_next_expiry_opens_while_old_one_open(tmp_path, monkeypatch):
    """A rule's next-week trade (new expiry) opens even while last week's trade of the same rule is still open; same expiry never twice."""
    import ledger, paper, common, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=14.0, bid=13.9, ask=14.1))
    monkeypatch.setattr(common, "close_confirmed", lambda d=None: True)
    t = pd.Timestamp("2026-12-04 15:34", tz="Asia/Kolkata")
    assert paper.open_new(_sig("I10", "NIFTY 2026-12-08 24800 PE", "K1"), pd.Timestamp("2026-12-01 15:34", tz="Asia/Kolkata")) == 1
    assert paper.open_new(_sig("I10", "NIFTY 2026-12-15 24650 PE", "K2"), t) == 1          # new expiry: opens
    assert paper.open_new(_sig("I10", "NIFTY 2026-12-15 24700 PE", "K3"), pd.Timestamp("2026-12-07 15:34", tz="Asia/Kolkata")) == 0   # same expiry still open: no second

def test_behaviour_index_entry_waits_for_official_close(tmp_path, monkeypatch):
    import ledger, paper, common, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(paper, "quote", lambda k: dict(ltp=900.0, bid=899.0, ask=901.0))
    monkeypatch.setattr(common, "close_confirmed", lambda d=None: False)
    t = pd.Timestamp("2026-12-04 15:33", tz="Asia/Kolkata")
    # Use I7 (BUY CALL, R:R 1:2) instead of I9 (SELL PUT, R:R 1:0.33 — blocked by entry risk since 24-Dec-2026)
    assert paper.open_new(_sig("I7", "NIFTY 2027-01-05 25900 CE", "K", price=901.4, target=1261.96, stop=721.12, fam="INDEX-OPT", lot=25), t) == 0
    monkeypatch.setattr(common, "close_confirmed", lambda d=None: True)
    assert paper.open_new(_sig("I7", "NIFTY 2027-01-05 25900 CE", "K", price=901.4, target=1261.96, stop=721.12, fam="INDEX-OPT", lot=25), t) == 1
    x = ledger.read("paper_trades")[0]                                                   # target/stop scaled from signal_price to fill price
    assert abs(x["target"] - 901.0 * 1.4) < 5.0 and abs(x["stop"] - 901.0 * 0.8) < 5.0

def test_behaviour_reconstruct_once_and_skip_superseded(tmp_path, monkeypatch):
    import ledger, paper, common, json, pandas as pd
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/"); monkeypatch.setattr(common, "SYS", str(tmp_path) + "/")
    json.dump([dict(id="I9", date="2026-12-04", time="15:35", side="SELL", symbol="BANKNIFTY 2026-12-29 64100 PE", instrument_key="K", lot=30, target_pct=-20, stop_pct=60, hold_till="2026-12-11", why="bug")],
              open(str(tmp_path) + "/paper_reconstruct.json", "w"))
    C = pd.DataFrame(dict(t=[pd.Timestamp("2026-12-04 15:35", tz="Asia/Kolkata")], o=[876.3], h=[880.15], l=[873.4], c=[876.4]))
    monkeypatch.setattr(paper, "candles", lambda k, since: C)
    ledger.append("paper_skips", dict(id="I9", date="2026-12-04", reason="signal still firing after options stopped trading (3:40 PM) - no paper entry was possible"))
    assert paper.reconstruct_missed() == 1 and paper.reconstruct_missed() == 0
    t = ledger.read("paper_trades")[0]; assert t["entry"] == 873.4 and t["reconstructed"] and t["manual"] and abs(t["stop"] - 873.4 * 1.6) < 0.01
    assert paper.correct_skips() == 1 and paper._live_skips() == []


def test_provisional_rejects_early_or_frozen_print(monkeypatch):
    """A 15:29 print, or a print equal to the 3:15 PM frozen value, is not accepted as the official close (re-audit 5-Dec-2026)."""
    import common, json, os, pandas as pd
    real_now = pd.Timestamp.now
    monkeypatch.setattr(pd.Timestamp, "now", staticmethod(lambda tz=None: pd.Timestamp("2026-12-03 10:01", tz="UTC") if tz == "UTC" else real_now(tz)))
    monkeypatch.setattr(common, "load_daily", lambda u, allow_provisional=True: pd.DataFrame(dict(c=[25670.0]), index=[pd.Timestamp("2026-12-02")]))
    def fake(ltt_hm, price):
        ltt = str(int(pd.Timestamp("2026-12-03 " + ltt_hm, tz="Asia/Kolkata").timestamp() * 1000))
        def c(url, **k):
            if "intraday" in url: return json.dumps(dict(data=dict(candles=[["2026-12-03T15:14:00+05:30", 1, 1, 1, 25613.65, 0, 0]])))
            return json.dumps(dict(data={"x": dict(last_price=price, last_trade_time=ltt, ohlc=dict(open=25600.0, high=25700.0, low=25500.0, close=price))}))
        return c
    p = common.DATA + "provisional_NIFTY.csv"; had = os.path.exists(p); old = open(p).read() if had else None
    try:
        monkeypatch.setattr(common, "curl", fake("15:28", 25648.5)); assert common.make_provisional("NIFTY") is None          # before the close minute
        monkeypatch.setattr(common, "curl", fake("15:29", 25613.65)); assert common.make_provisional("NIFTY") is None         # 15:29 but still the frozen value (3-Dec case)
        monkeypatch.setattr(common, "curl", fake("15:30", 25613.65)); assert common.make_provisional("NIFTY") is None         # frozen 3:15 PM value
        monkeypatch.setattr(common, "curl", fake("15:30", 25648.5)); assert common.make_provisional("NIFTY") == "2026-12-03"  # official close
    finally:
        if had: open(p, "w").write(old)
        elif os.path.exists(p): os.remove(p)

def test_phone_app_client_script_is_valid_javascript():
    """The browser script embedded in the app page must parse (node --check on worker.js misses errors inside the template)."""
    import subprocess
    r = subprocess.run(["node", os.path.join(os.path.dirname(os.path.abspath(__file__)), "client_check.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-600:]

def test_stock_signals_recorded_in_signal_ledger(tmp_path, monkeypatch):
    """Audit E4: per-stock STOCK 1:2 signals are written to the signal ledger and the run manifest."""
    import ledger
    monkeypatch.setattr(ledger, "LEDGER", str(tmp_path) + "/")
    sig = dict(all_strategies=[dict(id="I9", family="INDEX-OPT", status="WAITING", evidence="X", today="")],
               signals=[dict(id="S-HCLTECH", family="STOCK 1:2", status="FIRES", symbol="HCLTECH 2026-12-29 1440 CE", side="BUY", price=44.2, lot=400, instrument_key="K")])
    ledger.record_strategies(sig, common.CFG, "2026-12-04"); ledger.record_strategies(sig, common.CFG, "2026-12-04")      # twice: no duplicate line
    assert sum(1 for r in ledger.read("strategy_signals") if r["id"] == "S-HCLTECH" and r["status"] == "FIRES") == 1
    assert ledger.verify_completeness()["complete"]
    assert "S-HCLTECH=FIRES" in ledger.read("strategy_runs")[-1]["statuses"]

def test_app_hindi_mode_summary_and_compact_card():
    """UI 9/10 items: language switch (English / हिंदी), today's summary card, 4-line essentials on every card (full plan folded, nothing removed)."""
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    for x in ('const LANG="en";try{localStorage.removeItem("hti_lang")}', 'const HI={', "function sumCard(R,NT)", "function ess(p)", "More: rating, today, full plan &amp; proof", "keyLine(a.plan||{})+planH(a.plan||{})"):
        assert x in w, x

def test_daily_report_check_uses_last_trading_day():
    """6-Dec-2026 auditor: no paper report on weekends/holidays, so the audit must look for the last trading day's report, not today's."""
    a = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../audit_system.py")).read()
    assert 'reports/{common.expected_session(ist).date()}.json' in a and 'reports/{ist.date()}.json' not in a
    import common, pandas as pd
    assert str(common.expected_session(pd.Timestamp("2026-12-12 10:00", tz="Asia/Kolkata")).date()) == "2026-12-11"   # Saturday -> Friday
    assert str(common.expected_session(pd.Timestamp("2026-12-25 18:00", tz="Asia/Kolkata")).date()) == "2026-12-24"   # NSE holiday -> day before
    p = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../paper.py")).read()
    assert "if common.is_trading_day(now.date()): rep = daily_report(" in p

def test_ledger_fork_guard_keeps_lines(tmp_path, monkeypatch):
    """SA 240 (6-Dec-2026): a KV restore must never silently drop a repo-only ledger line."""
    import importlib, json as _j
    import ledger_fork_guard as G
    snap = tmp_path / "snap"; cur = tmp_path / "cur"; snap.mkdir(); cur.mkdir()
    a = _j.dumps({"hash": "a" * 64, "x": 1}); b = _j.dumps({"hash": "b" * 64, "x": 2})
    (snap / "strategy_runs.jsonl").write_text(a + "\n" + b + "\n"); (cur / "strategy_runs.jsonl").write_text(a + "\n")
    monkeypatch.setattr(G, "ORPH", str(tmp_path / "orph") + "/")
    assert G.check(str(snap) + "/", str(cur) + "/") == 1 and G.check(str(snap) + "/", str(cur) + "/") == 0     # kept once, no duplicates
    assert "b" * 64 in (tmp_path / "orph" / "strategy_runs.jsonl").read_text()
    assert "ledger_fork_guard.py check" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../cloud_run.sh")).read()

def test_paper_tab_shows_audit_disclosures():
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    p = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../paper.py")).read()
    assert "disclosures=_disclosures()" in p and "Audit note (SA 450)" in w

def test_audit_last_session_is_holiday_aware():
    """6-Dec-2026 auditor: audit_system used bdate_range + 15:35, so 25-Dec counted as a session and 26-28 Dec would FAIL the data checks."""
    a = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../audit_system.py")).read()
    assert "last_session = common.expected_session(ist)" in a and "bdate_range(end=pd.Timestamp(ist.date())" not in a
    import common, pandas as pd
    for t in ("2026-12-25 16:00", "2026-12-26 10:00", "2026-12-27 12:00", "2026-12-28 09:00"):
        assert str(common.expected_session(pd.Timestamp(t, tz="Asia/Kolkata")).date()) == "2026-12-24", t
    assert str(common.expected_session(pd.Timestamp("2026-12-07 15:37", tz="Asia/Kolkata")).date()) == "2026-12-04"   # CAS phase 2: close known only at 15:40
    c = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../cloud_run.sh")).read()
    assert "common.cas(now.date())['close_known']" in c and "ledger ledger_orphans" in c

def test_entry_corrections_are_append_only_and_once():
    """6-Dec-2026 (user-approved, after the SA audit): 30-Nov entries taken before the official close are corrected by appended lines only."""
    import json as _j
    here = os.path.dirname(os.path.abspath(__file__))
    C = _j.load(open(os.path.join(here, "../paper_entry_corrections.json")))
    assert {c["id"]: c["action"] for c in C} == {"S-ADANIENT": "void", "I7": "rebook", "I8": "rebook", "I9": "rebook", "SWING #1": "rebook"}   # SWING #1 added 8-Dec-2026 (auction-price rebook)
    p = open(os.path.join(here, "../paper.py")).read()
    assert "reconstruct_missed(); correct_entries(); correct_gap_fills();" in p
    assert 'done_void = {e["trade_hash"] for e in ex if e.get("entry_correction")}' in p and 'done_new = {t.get("corrects_trade")' in p   # idempotent
    assert "if not len(C): continue          # no candle yet" in p        # never void without the replacement

def test_split_bonus_guard_wired():
    """6-Dec-2026 SA 500 finding: TECHM history was not adjusted after its 30-Nov action (fake -50% day)."""
    m = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../m9_pattern_scanner.py")).read()
    assert "def adjust_corporate_actions(" in m and "def refresh_stock(sym, key):\n    adjust_corporate_actions(sym, key)" in m
    import pandas as pd
    t = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../data/stk/TECHM.csv"), parse_dates=["t"]).set_index("t").c
    assert abs(t.loc["2026-11-30"] / t.loc["2026-11-27"] - 1) < 0.10       # no fake -50% day after the bonus/split

def test_method_map_covers_every_card():
    """CLAUDE.md rule 2 (6-Dec-2026): every strategy card is mapped to its nearest blocked method; 'exact' ones are guarded."""
    import json as _j
    here = os.path.dirname(os.path.abspath(__file__))
    M = _j.load(open(os.path.join(here, "../method_map.json")))["cards"]
    S = _j.load(open(os.path.join(here, "../output/signals.json")))["all_strategies"]
    assert all(a["id"] in M for a in S) and all(v["match"] in ("exact", "related", "none") for v in M.values())
    B = _j.load(open(os.path.join(here, "../../research/registry/blocked_methods.json")))["blocked"]
    assert all(v["nearest_blocked"] in B for v in M.values() if v["nearest_blocked"])
    assert 'if _mm.get("match") == "exact"' in open(os.path.join(here, "../export_signals.py")).read()


def test_cas_probe_window_follows_cas_phase():
    # 7-Dec-2026: the closing run is at 3:42 PM (close known 3:40); the old fixed 3:41 cut-off skipped the probe at the close
    src = open(os.path.join(os.path.dirname(__file__), "..", "m15_market_meter.py")).read()
    assert '<= C_["deriv_close"]' in src and "(15, 41)" not in src


def test_config_version_matches_history():
    import re, json
    cfg = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.json")))
    hist = open(os.path.join(os.path.dirname(__file__), "..", "..", "research", "archive", "MODEL_VERSION_HISTORY.md")).read()
    vs = re.findall(r"^\| (SYS-4\.\d+) \|", hist, re.M)
    latest = max(vs, key=lambda v: int(v.split(".")[1]))
    assert cfg["version"] == latest

def test_no_hardcoded_close_times_in_entry_path():
    # 8-Dec-2026: a fixed 15:45 in refresh_stock made the 3:42 PM run use the previous close (SWING #1 missed); times must follow common.cas()
    import re
    for f in ("m9_pattern_scanner.py", "paper.py", "data_quality.py"):
        src = open(os.path.join(os.path.dirname(__file__), "..", f)).read()
        assert not re.search(r"\(15, ?(3[0-9]|4[0-9])\)", src), f

def test_stock_close_uses_auction_print_and_stale_signal_guard():
    # 8-Dec-2026 audit: 1-minute candles stop at 15:39 with zero volume (no auction print); today's stock close must come from the quote,
    # and paper.py must not act on a signals.json from another day (it wrote false skips)
    d = os.path.dirname(__file__)
    m9 = open(os.path.join(d, "..", "m9_pattern_scanner.py")).read(); pp = open(os.path.join(d, "..", "paper.py")).read()
    assert "_quote_close_bar" in m9 and 'C_["auction_start"]' in m9 and "off.t < today" in m9
    assert "[:10] != str(now.date())" in pp and "did NOT fire" in pp

def test_cas_expiring_index_and_vwap_settlement():
    # 8-Dec-2026: revised CAS (Kotak Neo summary; Upstox volume on the expiring NIFTY weekly is zero from 3:30)
    import sys; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    import common
    c = common.cas("2026-12-08"); assert c["expiring_index_close"] == (15, 29) and c["settlement"] == "vwap_1500_1530" and c["deriv_close"] == (15, 44)
    assert common.cas("2026-12-04")["settlement"] == "close"
    pp = open(os.path.join(os.path.dirname(__file__), "..", "paper.py")).read()
    assert "settlement_price(t[\"symbol\"], e)" in pp and 'C_["expiring_index_close"]' in pp

def test_app_design_and_segment_pnl():
    # 8-Dec-2026 user feedback: neutral professional look, no emoji/Hinglish on the home page, P&L split index vs stock with probability and method
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    assert "IBM+Plex+Sans" in w and "function segTables(P)" in w and "backtest win rate" in w and "#splash{display:none!important}" in w
    home = w[w.index("async function homeTab(){"):w.index("function sumCard(R,NT){")]
    for bad in ("📈", "🧪", "🧾", "📊", "Aaj koi", "kijiye", "hhero"):
        assert bad not in home, bad
    assert home.index("segTables(P)") < home.index('<div class="notes">')        # notes come last
    pp = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../paper.py")).read()
    assert "def _method_meta(t, sig)" in pp and "prob_pct" in pp

def test_shadow_spreads_rules_and_app(monkeypatch, tmp_path):
    """H-54 (8-Dec-2026): spread versions of the +0.80 paper trades - closes-only rules from H-53, no ledger use, shown in the app."""
    import types, pandas as pd, shadow_spreads as SS
    monkeypatch.setattr(SS, "FILE", str(tmp_path / "s.json"))
    def mk(vals, start="2026-12-10"):
        ts = [pd.Timestamp(d + " 15:29", tz="Asia/Kolkata") for d in pd.bdate_range(start, periods=len(vals)).strftime("%Y-%m-%d")]
        return pd.DataFrame(dict(t=[pd.Timestamp("2026-12-09 15:36", tz="Asia/Kolkata")] + ts, o=0, h=0, l=0, c=[vals[0]] + list(vals)))
    paths = {"MAIN": mk([300, 330, 420]), "HEDGE": mk([100, 100, 100])}     # spread 200 -> 230 -> 320 (>= 1.6 x 200 = stop on the 2nd close)
    P = types.SimpleNamespace(parse=lambda s: ("NIFTY", pd.Timestamp("2026-12-29"), 26000.0, "PE"), underlying_close=lambda s, d: 26000.0,
                              _UK={"NIFTY": "NSE_INDEX|Nifty 50"}, _get=lambda u: {"data": [{"strike_price": 25200.0, "put_options": {"instrument_key": "HEDGE"}}]},
                              candles=lambda k, since: paths[k])
    t = dict(id="I8", hash="h1", symbol="NIFTY 2026-12-29 26000 PE", instrument_key="MAIN", entry=300.0, qty=65, entry_date="2026-12-09",
             entry_time="2026-12-09 15:36:00+05:30", underlying_at_entry=26000.0, open_pnl_rs=-500)
    r = SS.compute([t], P, pd.Timestamp("2026-12-14 16:00", tz="Asia/Kolkata"))[0]
    assert r["hedge"].endswith("25200 PE") and r["net"] == 200 and r["status"] == "closed" and r["reason"].startswith("stop")
    assert r["pnl_rs"] == round(-(320 - 200) * 65 - 400) and r["counted_h54"] and r["max_loss_rs"] == round((800 - 200) * 65 + 400)
    # I7 (call buyer sells a higher call): debit 300-100=200, target 1.4x = 280 on the 1st close; manual trade -> not counted
    paths.update(C7=mk([300, 400, 400]), H7=mk([100, 120, 120]))
    P7 = types.SimpleNamespace(**{**vars(P), "parse": lambda s: ("NIFTY", pd.Timestamp("2026-12-29"), 26000.0, "CE"),
                                  "_get": lambda u: {"data": [{"strike_price": 26800.0, "call_options": {"instrument_key": "H7"}}]}})
    t7 = dict(t, id="I7", hash="h7", instrument_key="C7", manual=True)
    r7 = SS.compute([t7], P7, pd.Timestamp("2026-12-14 16:00", tz="Asia/Kolkata"))[0]
    assert r7["hedge_side"] == "SELL" and r7["hedge"].endswith("26800 CE") and r7["reason"].startswith("target")
    assert r7["pnl_rs"] == round((280 - 200) * 65 - 400) and not r7["counted_h54"] and r7["max_loss_rs"] == round(200 * 65 + 400)
    # stale hedge price (first hedge candle a day later) -> no spread; a broken trade -> error row, the others still computed
    paths["STALE"] = mk([100, 100], start="2026-12-11").iloc[1:]
    PS = types.SimpleNamespace(**{**vars(P), "_get": lambda u: {"data": [{"strike_price": 25200.0, "put_options": {"instrument_key": "STALE"}}]}})
    assert SS.compute([dict(t, hash="h9")], PS, pd.Timestamp("2026-12-14 16:00", tz="Asia/Kolkata"))[0]["status"].startswith("no hedge price within")
    rows = SS.compute([dict(t, hash="hx", qty=None), dict(t, hash="h2")], P, pd.Timestamp("2026-12-14 16:00", tz="Asia/Kolkata"))
    assert rows[0]["status"].startswith("error") and rows[1]["status"] == "closed"
    w = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../phone_app/worker.js")).read()
    assert "illustration, not evidence" in w and "did not pass the profit rule" in w and "bought hedge" not in w and "not available (" in w
    assert "function spreadBox(P)" in w and "spreadLine(P,t.hash)" in w and "Shadow only, never an order" in w
    p = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../paper.py")).read()
    assert "shadow_spreads" in p and "ledger" not in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../shadow_spreads.py")).read().split('"""')[2]

def test_i7s_spread_paper_trade(monkeypatch):
    """8-Dec-2026 (user): the I7 spread version (H-53 C1) is paper-traded as I7S - entry with I7, closes-only exit, Rs 200 per leg."""
    import paper, ledger, shadow_spreads as SS
    book = []
    monkeypatch.setattr(ledger, "append", lambda name, rec: book.append((name, rec)))
    monkeypatch.setattr(ledger, "model_version", lambda cfg: "test")
    monkeypatch.setattr(SS, "_key", lambda sym, exp, tgt, typ, P: (26800.0, "HK"))
    monkeypatch.setattr(paper, "quote", lambda k: {"bid": 100.0, "ltp": 101.0})
    o = dict(id="I7", symbol="NIFTY 2026-12-29 26000 CE", instrument_key="MK", lot=65, family="INDEX-OPT")
    now = pd.Timestamp("2026-12-09 15:34", tz="Asia/Kolkata"); ps = paper.parse(o["symbol"])
    assert paper.open_spread(o, 300.0, "ask", {}, {"ltp": 26020.0}, ps, now, False, [], {}) == 1
    t = [r for n_, r in book if n_ == "paper_trades"][0]
    assert t["id"] == "I7S" and t["entry"] == 200.0 and t["target"] == 280.0 and t["stop"] == 160.0 and t["legs"][1]["side"] == "SELL"
    assert t["max_loss_rs"] == 200 * 65 + 400 and t["max_profit_rs"] == (800 - 200) * 65 - 400 and t["cost_rs"] == 400
    # closes: entry day excluded; 10-Dec spread 230 (hold), 11-Dec 290 >= 280 -> target at the close
    def mk(vals):
        ts = [pd.Timestamp("2026-12-09 15:34", tz="Asia/Kolkata")] + [pd.Timestamp(d + " 15:29", tz="Asia/Kolkata") for d in ["2026-12-10", "2026-12-11"]]
        return pd.DataFrame(dict(t=ts, o=0, h=0, l=0, c=vals))
    C = {"MK": mk([300, 330, 390]), "HK": mk([100, 100, 100])}
    monkeypatch.setattr(paper, "candles", lambda k, since: C[k])
    t["hash"] = "x"; t["entry_time"] = str(now)
    ex, mk_ = paper.update_spread(t, pd.Timestamp("2026-12-11 12:00", tz="Asia/Kolkata"))
    assert ex is None, "today's close is not final before the official close is known (3:40 PM)"
    ex, mk_ = paper.update_spread(t, pd.Timestamp("2026-12-11 15:50", tz="Asia/Kolkata"))
    assert ex["reason"].startswith("target") and ex["price"] == 290 and (ex["price"] - t["entry"]) * 65 - t["cost_rs"] == 90 * 65 - 400
    src = open(os.path.join(_SLR, "system/paper.py")).read()
    assert 'common.guard.check("i7_bull_call_spread")' in src

def test_min_profit_gate():
    """24-Dec-2026: star-based minimum + current trade profit (not just history average)."""
    import min_profit as MP
    assert MP.MIN_RS() == 1400        # default (no stars)
    assert MP.MIN_RS(5) == 400 and MP.MIN_RS(4) == 700 and MP.MIN_RS(1) == 1400
    i7 = MP.expected("I7", "BUY", 500, 65, 65)          # pct_premium: ~7.3% x 500 x 65 - 200 = ~2,180
    assert i7["gate"] == "EXECUTE" and 1500 < i7["rs"] < 3000
    # SELL-80 #1: sell at 6, lot 65, target 0 -> current = (6-0)*65 - 200 = Rs 190
    s1 = MP.expected("SELL-80 #1", "SELL", 6, 65, 65, target=0.0, stars=3)
    assert s1["rs"] == 190 and s1["gate"] == "BELOW" and s1["min_rs"] == 1000
    # higher premium: (80-0)*65 - 200 = Rs 5000 -> EXECUTE for 3-star (min 1000)
    s1h = MP.expected("SELL-80 #1", "SELL", 80, 65, 65, target=0.0, stars=3)
    assert s1h["gate"] == "EXECUTE" and s1h["rs"] == 5000
    # SELL-80 #5: 4-star, sell at 80, lot 15 -> (80)*15-200 = 1000 >= 700 -> EXECUTE
    s5 = MP.expected("SELL-80 #5", "SELL", 80, 15, 15, target=0.0, stars=4)
    assert s5["gate"] == "EXECUTE" and s5["rs"] == 1000 and s5["min_rs"] == 700
    assert MP.expected("SWING #1", "BUY", 12700, 100, 100)["gate"] == "EXECUTE"
    assert MP.expected("I6", "BUY", 500, 30, 30)["gate"] == "NOT CONFIRMED"
    assert MP.expected("I7", "BUY", None, 65, 65)["gate"] == "NOT CONFIRMED"
    w = open(common.ROOT + "phone_app/worker.js", encoding="utf-8").read()
    assert 'ok.exp_profit.gate !== "EXECUTE"' in w and "epOk(o.exp_profit)" in w and "min_profit_book" in w

def test_oi_walls_on_the_right_side(rep_eod):
    """10-Dec-2026: ceiling = biggest call OI at/above the shown price, floor = biggest put OI at/below it; OI chart centred on the price."""
    for u, m in rep_eod["module2_options"].items():
        spot = float(rep_eod["module1_market"][u]["price"])
        for x in (m["expiries"]["value"] or {}).values():
            w = x["oi_walls"]
            if w.get("call_wall") is not None: assert w["call_wall"] >= spot
            if w.get("put_wall") is not None: assert w["put_wall"] <= spot
    import tabs_simple
    rows = [dict(strike=float(k), ce_oi=1, pe_oi=1) for k in range(50000, 70000, 100)]
    svg = tabs_simple._oi_chart(rows, 64300)
    assert ">64300<" in svg or ">64200<" in svg or ">64400<" in svg      # labels around the price are on the chart

def test_paper_analysis():
    """10-Dec-2026 user: detailed paper result analysis. Lessons are computed from the numbers; readiness needs 30 forward trades."""
    import paper_analysis as PA
    def cl(i, d, pnl, reason, worst=None):
        return dict(id=i, entry_date=d, side="BUY", entry=100, stop=90, qty=65, signal_price=98,
                    exit=dict(reason=reason, pnl_rs=pnl, worst_open_rs=worst))
    st = dict(closed=[cl("I7", "2026-11-30", -5000, "stop-loss"), cl("I8", "2026-11-30", -4000, "stop-loss"),
                      cl("I9", "2026-12-01", 3000, "target hit", -2000)],
              open=[], skips=[dict(reason="signal confirmed after 3:30 PM")],
              scorecard={"I7": dict(history_win=46, open=0), "I8": dict(history_win=84, open=0), "I9": dict(history_win=80, open=0)})
    a = PA.analyse(st)
    assert a["exit_reasons"]["stop-loss"] == dict(n=2, pnl_rs=-9000) and a["exit_reasons"]["target"]["n"] == 1
    assert a["worst_day"]["date"] == "2026-11-30" and a["worst_day"]["pnl_rs"] == -9000
    assert all(s["rs"] == 130 for s in a["slippage"])          # paid 2 above the signal x 65
    assert a["missed"] == {"signal confirmed after options stopped trading": 1}
    r = {x["id"]: x for x in a["readiness"]}
    assert r["I7"]["status"].startswith("collecting data (1 of 30") and r["I7"]["checks"]["trades"] is False
    assert any(l.startswith("Correlation:") for l in a["lessons"]) and any("Paper only" in l for l in a["lessons"])
    src = open(os.path.join(_SLR, "phone_app/worker.js")).read()
    assert "What the paper trades teach" in src and "Ready for real money? (paper check only)" in src and "Paper only: nothing is approved" in src
    assert PA._paper_only(dict(evidence="REJECTED", exp_profit=dict(gate="BELOW"))) == "high crash risk, below the minimum probable profit"
    assert PA._paper_only(dict(evidence="CONDITIONAL", exp_profit=dict(gate="EXECUTE"))) is None
    old = dict(st, closed=[dict(c, entry_date="2026-11-20") for c in st["closed"]])        # before the forward start: not counted
    assert PA.analyse(old)["exit_reasons"] == {}


def test_shadow_exec():
    """H-56 (user 10-Dec-2026): daily risk cap, equal-risk sizing, limit order - shadow arithmetic on the same paper trades."""
    import shadow_exec as SE
    def tr(h, d, tm, sp, en, stop, qty, pnl, side="BUY"):
        return dict(id="X", hash=h, entry_date=d, entry_time=d + " " + tm + "+05:30", side=side, signal_price=sp, entry=en, stop=stop, qty=qty, lot=qty,
                    instrument_key="K", exit=dict(pnl_rs=pnl))
    T = [tr("a", "2026-12-11", "15:31", 100, 100, 50, 600, -30200),      # risk 30,000
         tr("b", "2026-12-11", "15:32", 100, 100, 50, 500, 4800),        # risk 25,000 -> over the 50,000 day cap: skipped
         tr("c", "2026-12-12", "15:31", 100, 103, 93, 65, 1100)]         # entry 3% above the signal: outside the limit band
    class P:
        @staticmethod
        def candles(k, since):
            import pandas as pd
            return pd.DataFrame(dict(t=[pd.Timestamp("2026-12-12 15:40", tz="Asia/Kolkata")], o=[101.0], h=[101.0], l=[100.2], c=[100.5]))
    import os as _o, tempfile; SE.FILE = _o.path.join(tempfile.mkdtemp(), "se.json")
    rows = {r["hash"]: r for r in SE.compute(T, P)}
    assert rows["a"]["daily"]["taken"] and not rows["b"]["daily"]["taken"] and rows["b"]["daily"]["rs"] == 0
    e = rows["c"]["equal_risk"]; assert e["lots"] == 15 and e["rs"] == round((1100 + 200) / 65 * 975 - 200)   # risk per lot 650 -> 15 lots
    L = rows["c"]["limit"]; assert L["filled"] and L["fill"] == 100.5 and L["rs"] == round(1100 + (103 - 100.5) * 65)
    assert SE.summary(list(rows.values()))["counted"]["trades"] == 3
    assert "Shadow: the same trades, executed 4 other ways" in open(os.path.join(_SLR, "phone_app/worker.js")).read()

    T2 = [tr("p", "2026-12-13", "15:31", 100, 100, 50, 600, -1), tr("q", "2026-12-13", "15:31", 100, 100, 50, 500, -1)]   # same time
    for order in (T2, T2[::-1]):
        d = SE.daily_limit(order); assert d["q"]["taken"] and not d["p"]["taken"]   # smaller risk first, whatever the list order

def test_group_cap():
    """H-57 (user 10-Dec-2026): same-direction trades of one day are one bet, combined risk capped at Rs 25,000."""
    import shadow_exec as SE
    def tr(h, sym, side, en, stop, qty, pnl):
        return dict(id=h, hash=h, entry_date="2026-12-11", entry_time="2026-12-11 15:31+05:30", symbol=sym, side=side, entry=en, stop=stop, qty=qty, exit=dict(pnl_rs=pnl))
    T = [tr("c", "NIFTY X 26000 CE", "BUY", 100, 80, 650, -13000),    # risk 13,000, market up
         tr("p", "NIFTY X 25500 PE", "SELL", 100, 160, 300, -18000),   # risk 18,000, market up (sold put)
         tr("b", "NIFTY X 25500 PE", "BUY", 100, 80, 100, 500)]        # market down: its own group
    G = SE.group_cap(T)
    assert SE.direction(T[1]) == 1 and SE.direction(T[2]) == -1
    assert G["c"]["group_risk_rs"] == 31000 and abs(G["c"]["scale"] - 25000 / 31000) < 1e-3 and G["b"]["scale"] == 1
    assert G["c"]["rs"] + G["p"]["rs"] == round(-13000 * 25000 / 31000) + round(-18000 * 25000 / 31000)

def test_risk_assessment():
    """H-58/H-59: 13-gate risk assessment layer on every trade."""
    import risk_assessment as RA
    buy_with_stop = dict(id="T1", hash="h1", entry=100, stop=80, target=140, qty=50, lot=50, side="BUY",
                         entry_date="2026-12-01", prob_pct=60,
                         exp_profit=dict(rs=800, gate="BELOW"), instrument_key="NSE_FO|123")
    a = RA.assess(buy_with_stop)
    assert a["risk_rs"] == (100 - 80) * 50 + 200   # 1200
    assert a["reward_rs"] == (140 - 100) * 50 - 200  # 1800
    assert abs(a["ratio"] - 800 / 1200) < 0.01
    assert a["verdict"] == "ACCEPT"
    assert a["recommended_qty"] > 0
    assert a["slippage_rs"] >= 0
    assert len(a["gates"]) == 13

    high_risk = dict(id="T2", hash="h2", entry=500, stop=850, qty=30, lot=30, side="SELL",
                     exp_profit=dict(rs=900, gate="BELOW"), instrument_key="NSE_FO|456")
    a2 = RA.assess(high_risk)
    assert a2["risk_rs"] == (850 - 500) * 30 + 200   # 10700
    assert a2["ratio"] is not None and a2["ratio"] < 0.35
    assert a2["verdict"] == "REJECT"

    no_stop_sold = dict(id="T3", hash="h3", entry=10, stop=None, qty=65, lot=65, side="SELL",
                        exp_profit=dict(rs=300, gate="BELOW"), instrument_key="NSE_FO|789")
    a3 = RA.assess(no_stop_sold)
    assert a3["risk_rs"] == 25000
    assert a3["risk_basis"].startswith("sold option")

    equity = dict(id="T4", hash="h4", entry=1000, stop=None, qty=100, lot=100, side="BUY",
                  exp_profit=dict(rs=5000, gate="EXECUTE"), instrument_key="NSE_EQ|ABC")
    a4 = RA.assess(equity)
    assert a4["risk_rs"] == 1000 * 100 * 0.10 + 200  # 10200
    assert "equity" in a4["risk_basis"]

    # Gate 8: drawdown breaker — 3 losses = cumulative loss triggers halt
    loser1 = dict(id="T1", hash="l1", entry=100, stop=80, qty=50, lot=50, side="BUY", exp_profit=dict(rs=100), instrument_key="NSE_FO|1",
                  exit=dict(pnl_rs=-50000))  # -2% of 25L capital
    loser2 = dict(id="T1", hash="l2", entry=100, stop=80, qty=50, lot=50, side="BUY", exp_profit=dict(rs=100), instrument_key="NSE_FO|2",
                  exit=dict(pnl_rs=-30000))  # cumulative -80000 = 3.2% DD -> FAIL
    a_dd = RA.assess(buy_with_stop, closed_trades=[loser1, loser2])
    dd_gate = next(g for g in a_dd["gates"] if g["gate"] == "drawdown_breaker")
    assert dd_gate["status"] == "FAIL"
    assert dd_gate["dd_pct"] >= 3.0

    # Gate 9: strategy kill switch — 3 consecutive losses
    losers = [dict(id="T1", hash="k%d" % i, exit=dict(pnl_rs=-1000, exit_time="2026-12-%02d" % (i+1))) for i in range(3)]
    a_kill = RA.assess(buy_with_stop, closed_trades=losers)
    kill_gate = next(g for g in a_kill["gates"] if g["gate"] == "strategy_kill_switch")
    assert kill_gate["status"] == "FAIL" and kill_gate["consecutive_losses"] == 3

    # Gate 10: max open trades
    many_open = [dict(hash="o%d" % i, entry=10, qty=50, side="BUY", instrument_key="NSE_FO|%d" % i) for i in range(10)]
    a_mo = RA.assess(buy_with_stop, open_trades=many_open)
    mo_gate = next(g for g in a_mo["gates"] if g["gate"] == "max_open_trades")
    assert mo_gate["status"] == "FAIL" and mo_gate["value"] == 10

    # Gate 13: probability check — big drift
    strat_cl = [dict(id="T1", hash="p%d" % i, exit=dict(pnl_rs=-100, exit_time="2026-12-%02d" % (i+1))) for i in range(5)]
    a_prob = RA.assess(buy_with_stop, closed_trades=strat_cl)  # claimed 60% but 0% actual
    prob_gate = next(g for g in a_prob["gates"] if g["gate"] == "probability_check")
    assert prob_gate["status"] == "FAIL" and prob_gate["drift_pp"] < -20

    batch = RA.assess_all([buy_with_stop, high_risk], open_trades=[buy_with_stop], closed_trades=[])
    assert len(batch) == 2
    s = RA.summary(batch)
    assert s["trades"] == 2 and s["accept"] == 1 and s["reject"] == 1
    assert s["thresholds"]["max_concentration"] == 3
    assert s["thresholds"]["dd_halt_pct"] == 3.0
    assert RA.label(a) == "risk OK (Rs 1,200, ratio 0.67)"
    assert "HIGH RISK" in RA.label(a2)


def test_strategy_health():
    import strategy_health as SH
    paper_state = dict(
        closed=[
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-01",
                 exit=dict(pnl_rs=-500, reason="stop-loss", void=False)),
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-02",
                 exit=dict(pnl_rs=-400, reason="stop-loss", void=False)),
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-03",
                 exit=dict(pnl_rs=-300, reason="stop-loss", void=False)),
            dict(id="I8", entry=300, stop=350, target=250, qty=10, side="SELL", entry_date="2026-12-01",
                 exit=dict(pnl_rs=500, reason="target", void=False)),
            dict(id="I8", entry=300, stop=350, target=250, qty=10, side="SELL", entry_date="2026-12-02",
                 exit=dict(pnl_rs=-200, reason="stop-loss", void=False)),
        ],
        open=[],
        scorecard=dict(I7=dict(name="Strategy I7", history_win=80, open=0),
                       I8=dict(name="Strategy I8", history_win=84, open=0))
    )
    rpts = SH.strategy_report(paper_state)
    assert len(rpts) >= 2
    i7 = next(r for r in rpts if r["id"] == "I7")
    assert i7["status"] == "DEMOTE"
    assert i7["consec_losses"] == 3
    assert any("KILL_SWITCH" in f for f in i7["flags"])
    assert any("ZERO_WIN" in f for f in i7["flags"])

    cal = SH.probability_calibration(paper_state)
    assert cal["inverted_count"] >= 1
    i7c = next(c for c in cal["strategies"] if c["id"] == "I7")
    assert i7c["inverted"] is True
    assert i7c["drift_pp"] < -20

    h = SH.full_health(paper_state)
    assert "strategies" in h
    assert "calibration" in h
    assert "ratio_tuning" in h
    assert "gate_effectiveness" in h


def test_alerts():
    import alerts as AL
    paper_state = dict(
        closed=[
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-01",
                 exit=dict(pnl_rs=-500, reason="stop-loss", void=False)),
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-02",
                 exit=dict(pnl_rs=-400, reason="stop-loss", void=False)),
            dict(id="I7", entry=500, stop=450, target=600, qty=10, side="BUY", entry_date="2026-12-03",
                 exit=dict(pnl_rs=-300, reason="stop-loss", void=False)),
        ],
        open=[], scorecard=dict(I7=dict(name="Strategy I7", history_win=80, open=0)),
        strategy_health=dict(
            strategies=[dict(id="I7", name="I7", trades=3, wins=0, losses=3, win_pct=0, history_win_pct=80,
                             drift_pp=-80, total_pnl=-1200, consec_losses=3, open_count=0, status="DEMOTE",
                             flags=["KILL_SWITCH: 3 consecutive losses", "ZERO_WIN: 0 wins in 3 trades"])],
            calibration=dict(model_suspect=True, strategies=[dict(id="I7", inverted=True)], inverted_count=1),
            gate_effectiveness=[dict(gate="max_risk_per_trade", would_reject=2, saved_rs=30000, missed_profit_rs=5000, net_value_rs=25000)]
        ),
        risk_assessment=dict(summary=dict(total_risk_pct=1.0)),
        totals=dict(), alerts=[]
    )
    alts = AL.generate(paper_state)
    assert len(alts) >= 2
    assert any(a["severity"] == "critical" and "I7" in a["title"] for a in alts)
    assert any(a["category"] == "model" for a in alts)
    assert alts[0]["severity"] == "critical"
