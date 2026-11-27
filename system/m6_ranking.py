"""Part 7 - Opportunity ranking. Components for every candidate; a combined score only where H-2026-11-26-06 allows it (S1 as a holdout-calibrated quintile, never its raw value).
Rankings are sort orders, stated explicitly: evidence status first, then S1 quintile, then holdout record."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, pickle, numpy as np, pandas as pd
from common import CFG
RES = _SLR + "research/results/"
TR = pd.read_csv(RES + "p6_trades_with_regimes.csv", parse_dates=["t0"])
H6 = json.load(open(RES + "results_h06_opportunity_score.json"))
try: S1 = pickle.load(open(_SLR + "system/cache/opportunity_score_S1.pkl", "rb"))
except Exception: S1 = None   # unavailable or incompatible: ranking falls back to evidence + holdout order
P6 = json.load(open(RES + "results_p6_regimes.json"))
STRAT = {"Buy ATM call": "Long ATM call", "Buy 25-delta call": "Long 25-delta call", "Buy ATM put": "Long ATM put", "Bull call debit spread": "Bull call spread (ATM / +gap)",
         "Bear put debit spread": "Bear put spread (ATM / -gap)", "Sell put spread (bull put credit)": "Bull put credit spread (25d / -gap)", "Sell call spread (bear call credit)": "Bear call credit spread (25d / +gap)",
         "Buy straddle": "Long straddle (ATM)", "Buy strangle": "Long strangle (25d)", "Sell strangle": "Short strangle (16d)", "Iron condor": "Iron condor (16d short / +-gap wings)", "Iron butterfly": "Iron butterfly (ATM short / +-gap wings)"}
KIND = {"Buy ATM call": "buy", "Buy 25-delta call": "buy", "Buy ATM put": "buy", "Bull call debit spread": "buy", "Bear put debit spread": "buy", "Buy straddle": "buy", "Buy strangle": "buy",
        "Sell put spread (bull put credit)": "sell_defined", "Sell call spread (bear call credit)": "sell_defined", "Iron condor": "sell_defined", "Iron butterfly": "sell_defined", "Sell strangle": "sell_naked"}
VOL = {"Buy straddle", "Buy strangle", "Sell strangle", "Iron condor", "Iron butterfly"}
RELIAB = {"buy_dir": "relies on direction - no validated direction forecast (C4 failed); IV/vol inputs A", "vol": "relies on vol forecast (A, sealed-validated) and move distribution (range gate marginal, touch uncalibrated)",
          "sell": "relies on vol forecast (A) and tail model (P(tail) calibrated NIFTY/pooled); rare-loss risk dominates"}
EV_ORDER = {"eligible": 0, "forward": 1, "not offered": 2, "BLOCKED": 3}
def ev_rank(status):
    for k, v in EV_ORDER.items():
        if status.startswith(k): return v
    return 2
def history(u, kind, strat, lot_now):
    T = TR[(TR.u == u) & (TR.cycle == kind) & (TR.s == strat)].sort_values("t0")
    if T.empty: return None
    ho = T[T.t0 >= "2024-07-01"]; los, win = T[T.pnl <= 0], T[T.pnl > 0]; cum = T.pnl.cumsum(); dd_pts = float((cum - cum.cummax()).min())
    return dict(n=int(len(T)), mean_pts=round(float(T.pnl.mean()), 1), win_rate=round(float((T.pnl > 0).mean()) * 100, 1), avg_loss_pts=round(float(los.pnl.mean()), 1) if len(los) else 0.0,
                avg_win_pts=round(float(win.pnl.mean()), 1) if len(win) else 0.0, max_dd_pts=round(dd_pts, 0), max_dd_rs_per_lot_now=round(dd_pts * lot_now), max_dd_pct_capital_1lot=round(dd_pts * lot_now / CFG["capital_rs"] * 100, 2),
                holdout_n=int(len(ho)), holdout_mean_pts=round(float(ho.pnl.mean()), 1) if len(ho) else None, worst_trade_pts=round(float(T.pnl.min()), 1))
def specific_risk(u, kind, name, g, decay):
    k = KIND[name]; x = [o for o in P6["options"] if o["strategy"] == STRAT[name] and o["instrument"] == f"{u} {kind}"]; rk = x[0]["risk_in_regime_full"] if x else {}
    if k.startswith("sell"):
        return f"rare large losses: worst 5% of trades erased {rk.get('worst5pct_erase_share_of_profits', '?')}% of profits; worst loss {rk.get('worst_loss_x_median_win', '?')}x median win; IV +3pts → {rk.get('mean_ret_when_iv_rose_3pts', '?')}% of capital; gap risk; margin about {g['capital_per_lot_rs']:,} Rs/lot" + ("; UNLIMITED loss" if g["max_loss_pts"] == "unlimited" else "")
    s = f"theta: {decay}%/day of premium at ATM; IV contraction hurt {rk.get('losers_with_iv_contraction_pct', '?')}% of losers; moves < 0.5σ lost {rk.get('mean_ret_when_move_below_half_sigma_pct', '?')}% of capital"
    if "directionally_right_but_lost_pct_of_right" in rk: s += f"; right on direction but lost {rk['directionally_right_but_lost_pct_of_right']}% of the time"
    return s
def s1_quintile(u, kind, name, m1, m2):
    if S1 is None: return 0, None
    fam = S1["fam"].get(STRAT[name], "other"); iv = (m2["implied_vol"]["value"]["iv30_pct"] or 0) / 100; fc = m1["volatility"]["value"]["forecast_annual_pct"][20] / 100
    rg = m1.get("_regimes", {}); row = {"vrp": iv - fc, "ivr": m2["implied_vol"]["value"]["iv_rank_1y"], "weekly": float(kind == "weekly"), "bank": float(u == "BANKNIFTY")}
    for i, r in enumerate(["R1", "R2", "R3", "R4", "R5", "R6", "R7"]): row[r] = float(bool([v for k, v in rg.items() if k.startswith(r + " ")][0])) if rg else 0.0
    for c in S1["cols"]:
        if c.startswith("fam_"): row[c] = float(c == f"fam_{fam}")
    sc = float(S1["model"].predict(pd.DataFrame([row])[S1["cols"]])[0]); q = int(np.searchsorted(S1["edges"], sc)); real = S1["quintiles"][q]["realised"]
    return q + 1, real

def rank(cards, m3s, capital):
    out = {"methodology": dict(score="PROVISIONAL (Part 8: the Jul-2024+ holdout was already consumed by earlier tests, so this is not clean validation; status becomes validated only after the forward ledger confirms it). S1 learned score passed the pre-registered holdout test (H-2026-11-26-06: Spearman 0.065, p 0.029; top quintile +3.6 bp vs bottom -2.8 bp of notional) but is WEAK, would not survive Bonferroni over the 2 scores tested, and its raw scale is uncalibrated (predicted -26..+13 bp vs realised -3..+4). It is therefore shown only as a quintile 1-5 with the holdout realised mean of that quintile. The history-based score S2 FAILED.",
                                sort_order="Within each list: (1) evidence status (eligible > forward test > not offered > blocked), (2) S1 quintile (higher first), (3) holdout mean P&L. This is a sort order, not a combined score; no arbitrary weights.",
                                trade_rule="Ranking never creates a trade: trades still require Module 5 (Category A/B evidence on its tested rule, budget, live data).")}
    rows = []
    for u, c in cards.items():
        m1, m2 = c["_m1"], c["_m2"]; fc = m1["volatility"]["value"]["forecast_annual_pct"][20]
        decay = next(iter(m2["expiries"]["value"].values()))["decay_share_per_day_pct"] if m2["expiries"]["value"] else None
        for g in c["grid"]:
            name = g["structure"]; kind = g["expiry_kind"]; h = history(u, kind, STRAT[name], g["lot"]); q, qreal = s1_quintile(u, kind, name, m1, m2)
            iv_legs = np.mean([l["iv_pct"] for l in g["legs"]]); ml = g["max_loss_pts"]; mp = g["max_profit_pts"]
            rr = ("unlimited/" + str(ml)) if mp == "unlimited" else (round(mp / ml, 2) if isinstance(ml, float) and ml > 0 else "unlimited loss")
            fam_r = RELIAB["vol"] if name in ("Buy straddle", "Buy strangle") else RELIAB["sell"] if KIND[name].startswith("sell") else RELIAB["buy_dir"]
            rows.append(dict(underlying=u, structure=name, kind=KIND[name], is_vol=name in VOL, expiry=g["expiry"], legs=" ".join(f"{l['side'][0]}{l['strike']:.0f}{l['type'][0]}" for l in g["legs"]),
                             evidence=g["evidence_status"], s1_quintile=q, s1_quintile_holdout_mean_bp=qreal,
                             expected_return=dict(historical_mean_pts=h and h["mean_pts"], historical_ci=g["history"].get("full_2016_26", {}).get("ci95"), holdout_mean_pts=h and h["holdout_mean_pts"], model_ev_pts_unvalidated=g["model_ev_pts"]),
                             probability_of_profit=dict(historical_pct=h and h["win_rate"], model_pct_uncalibrated=g["model_pop_pct"]),
                             expected_loss=dict(historical_avg_loss_pts=h and h["avg_loss_pts"], worst_trade_pts=h and h["worst_trade_pts"], model_worst5pct_pts=g["worst5pct_pnl_pts"]),
                             risk_reward=dict(max_profit_over_max_loss=rr, historical_avg_win_over_avg_loss=(round(h["avg_win_pts"] / abs(h["avg_loss_pts"]), 2) if h and h["avg_loss_pts"] else None)),
                             max_drawdown_contribution=dict(historical_max_dd_rs_1lot=h and h["max_dd_rs_per_lot_now"], pct_of_capital=h and h["max_dd_pct_capital_1lot"]),
                             liquidity=dict(max_leg_spread_pct=g["max_leg_spread_pct"], min_leg_oi=g["min_leg_oi"], grade=("good" if (g["max_leg_spread_pct"] or 99) <= 1.5 else "fair" if (g["max_leg_spread_pct"] or 99) <= 3 else "poor") if g["max_leg_spread_pct"] is not None else "unknown (no bid/ask)"),
                             iv_vs_expected_rv=dict(legs_iv_pct=round(float(iv_legs), 2), forecast_rv_pct=fc, gap_pts=round(float(iv_legs - fc), 2)),
                             probability_adverse=dict(p_loss_over_half_max_pct_model=g["p_loss_over_half_max_pct"], p_underlying_drawdown_1_5sigma_pct=m1["downside"]["value"]["p_drawdown_beyond_1_5sigma_20d_pct"]),
                             forecast_reliability=fam_r, capital=dict(per_lot_rs=g["capital_per_lot_rs"], pct_of_capital=round(g["capital_per_lot_rs"] / capital * 100, 2)),
                             strategy_specific_risk=specific_risk(u, kind, name, g, decay), history_n=h and h["n"]))
    def srt(rs): return sorted(rs, key=lambda r: (ev_rank(r["evidence"]), -r["s1_quintile"], -(r["expected_return"]["holdout_mean_pts"] or -1e9)))
    out["best_options_to_buy"] = srt([r for r in rows if r["kind"] == "buy"])
    out["best_defined_risk_sells"] = srt([r for r in rows if r["kind"] == "sell_defined"])
    out["best_volatility_opportunities"] = srt([r for r in rows if r["is_vol"]])
    fut = []
    for u, c in cards.items():
        f = m3s[u]["trend_vol_sizing"]["value"]; fc_ = c.get("futures_candidate"); res = P6["futures"]
        for mode, desc in [("F7", "long, exposure halved in R7"), ("F3", "long only when bullish"), ("F4", "short only when bearish")]:
            v = res[f"{u} {mode}"]; status = "eligible (Category B)" if (v["verdict"] == "PASSED") else "BLOCKED (failed H-2026-11-26-04)"
            fut.append(dict(underlying=u, rule=f"{mode}: {desc}", evidence=status, today=(fc_["decision"] + f" ({fc_['detail']['lots']} lots)") if (mode == "F7" and fc_) else "n/a",
                            dev_excess_cagr=v["dev"]["excess_CAGR_over_cash"], holdout_excess_cagr=v["holdout"]["excess_CAGR_over_cash"], holdout_maxdd=v["holdout"]["maxDD"], holdout_calmar=v["holdout"]["Calmar"],
                            gap_days_dev=v["dev"]["gap_days_in_position"], notional_per_lot_rs=f["notional_per_lot_rs"], margin_per_lot_rs=f["margin_per_lot_rs_est"], atr_stop_pts=f["stop_distance_pts"]))
    out["best_futures_opportunities"] = sorted(fut, key=lambda r: (ev_rank(r["evidence"]), -(r["holdout_excess_cagr"] or -99)))
    und = []
    for u, c in cards.items():
        m1 = c["_m1"]; v7 = P6["futures"][f"{u} F7"]
        und.append(dict(underlying=u, evidence="eligible (Category B: F7)" if v7["verdict"] == "PASSED" else "no validated rule", trend_state=m1["trend"]["value"]["f1_state"], vol_forecast_pct=m1["volatility"]["value"]["forecast_annual_pct"][20],
                        regime=", ".join(k for k, v in c["regime"]["flags"].items() if v), holdout_excess_cagr_F7=v7["holdout"]["excess_CAGR_over_cash"], evt_var99_1d_pct=m1["downside"]["value"]["evt_var99_1d_pct"]))
    out["best_underlying_opportunities"] = sorted(und, key=lambda r: (ev_rank(r["evidence"]), -(r["holdout_excess_cagr_F7"] or -99)))
    avoid = [r for r in rows if r["evidence"].startswith(("BLOCKED", "not offered"))]
    out["best_no_trade_candidates"] = sorted(avoid, key=lambda r: ((r["expected_return"]["holdout_mean_pts"] if r["expected_return"]["holdout_mean_pts"] is not None else 0), r["expected_loss"]["worst_trade_pts"] or 0))[:12]
    out["no_trade_note"] = "Listed first = most clearly avoid: blocked or unevidenced, with the worst holdout record and worst historical trade."
    return out
