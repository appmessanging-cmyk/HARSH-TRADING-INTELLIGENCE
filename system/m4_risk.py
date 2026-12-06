"""Module 4 - Risk Intelligence: uncertainty, vol expansion, large-move and downside risk, stops, sizing, exposure, max loss, drawdown state, strategy suitability."""
import os, json, numpy as np, pandas as pd
from common import CFG, SYS, tag, guard
LOG = SYS + "output/paper_log.csv"

def portfolio_state(capital):
    """Paper portfolio for the dashboard: from the forward paper ledger state (paper_state.json, 6-Dec-2026 audit: paper_log.csv no
    longer exists, so the dashboard showed Rs 0 and 0% while the ledger had -39,016). Drawdown = worst cumulative booked P&L vs capital."""
    try:
        P = json.load(open(SYS + "output/paper_state.json")); T = P.get("totals") or {}
        cl = sorted([c for c in P.get("closed", []) if not c["exit"].get("void")], key=lambda c: str(c["exit"]["exit_time"]))
        eq = capital + pd.Series([c["exit"]["pnl_rs"] for c in cl]).cumsum() if cl else pd.Series([capital])
        eq = pd.concat([pd.Series([capital]), eq]); dd = float((eq / eq.cummax() - 1).min() * 100)
        risk = sum(abs(o.get("worst_open_rs") or 0) for o in P.get("open", []))
        return dict(open_positions=int(T.get("open", 0)), capital_at_risk_rs=float(T.get("capital_in_use_rs") or risk), realised_pnl_rs=float(T.get("realised_pnl_rs", 0)), drawdown_pct=round(dd, 2), source="paper ledger")
    except Exception: pass
    if not os.path.exists(LOG): return dict(open_positions=0, capital_at_risk_rs=0.0, realised_pnl_rs=0.0, drawdown_pct=0.0)
    L = pd.read_csv(LOG); op = L[L.status == "OPEN"]; cl = L[L.status == "CLOSED"]
    eq = capital + cl.sort_values("exit_date").pnl_rs.cumsum() if len(cl) else pd.Series([capital])
    dd = float((eq / eq.cummax() - 1).min() * 100) if len(eq) else 0.0
    return dict(open_positions=int(len(op)), capital_at_risk_rs=float(op.max_loss_rs.sum()) if len(op) else 0.0, realised_pnl_rs=float(cl.pnl_rs.sum()) if len(cl) else 0.0, drawdown_pct=round(dd, 2))

FAMILIES = {   # family -> (blocked-method key for guard, evidence category, description)
 "long_volatility_straddle": (None, "B", "BN monthly long straddle: positive full period and holdout (PF 4.27, 15 trades)"),
 "weekly_long_straddle": ("weekly_long_straddle_unconditional", "D", "only via registered H-2026-11-26-02 forward test"),
 "short_volatility": ("monthly_short_premium_unfiltered", "C", "negative expectancy with tail losses; no validated gate"),
 "weekly_short_volatility": ("weekly_short_strangle", "C", "blocked"),
 "directional_long_options": ("long_atm_call_as_options_edge", "C", "no edge beyond drift (H-2026-11-26-01)"),
 "long_put_unconditional": ("weekly_long_put_unconditional", "C", "blocked"),
 "credit_spreads": ("bull_put_credit_spread_weekly", "C", "high win rate, negative expectancy"),
 "debit_spreads": (None, "C", "tested 2016-26 on real prices: average about zero after costs (bull call / bear put spreads), and 0 of 12 regime pairs passed (Part 6)"),
 "futures_trend_overlay": ("risk_overlay_ATR3_VT18_as_validated", "D", "prospective forward test only"),
 "stock_momentum": ("stock_momentum_selection", "C", "failed sealed C6"),
}

def analyse(m1s, m2s, m3s, capital):
    ps = portfolio_state(capital); out = {"portfolio": ps}
    dd = ps["drawdown_pct"]; mult = 0.0 if dd <= CFG["risk"]["portfolio_dd_stop_pct"] else 0.5 if dd <= CFG["risk"]["portfolio_dd_halve_pct"] else 1.0
    budget_left = capital * CFG["risk"]["max_capital_at_risk_pct"] / 100 - ps["capital_at_risk_rs"]
    out["limits"] = dict(risk_per_trade_rs=round(capital * CFG["risk"]["risk_per_trade_pct"] / 100 * mult), max_loss_per_options_trade_rs=round(capital * CFG["risk"]["max_loss_per_options_trade_pct"] / 100 * mult), capital_at_risk_budget_left_rs=round(max(0, budget_left)),
                         drawdown_size_multiplier=mult, rule=f"halve size below {CFG['risk']['portfolio_dd_halve_pct']}% paper drawdown, stop below {CFG['risk']['portfolio_dd_stop_pct']}%")
    per = {}
    for u in m1s:
        m1 = m1s[u]; v = m1["volatility"]["value"]; lm = m1["large_move"]["value"]; dn = m1["downside"]["value"]; cond = m1["conditions"]["value"]
        stale = (pd.Timestamp.today().normalize() - pd.Timestamp(m1["as_of"])).days
        unc_flags = []
        if m1["calibration_gate"] and not m1["calibration_gate"]["gate_pass"]: unc_flags.append("distribution calibration gate FAILED (3y causal coverage) - distribution-based EV not trusted")
        if stale > 4: unc_flags.append(f"data {stale} days old")
        if v["forecast_80pct_interval_20d"][1] / v["forecast_80pct_interval_20d"][0] > 2.5: unc_flags.append("wide volatility forecast interval")
        fut = m3s[u]["trend_vol_sizing"]["value"]
        per[u] = dict(
            uncertainty=tag(dict(flags=unc_flags, vol_interval_80=v["forecast_80pct_interval_20d"]), "A/B", "C2 residual s.e.; calibration gate I6"),
            volatility_expansion=tag(dict(forecast_over_realised=v["expansion_ratio"], regime=v["regime"], cusum_alarm=cond["vol_expansion_alarm_last_60d"]), "A/B", "C2 + P2-cusum"),
            large_move=tag(dict(p_big_20d_pct_raw=lm["p_big_move_20d_pct_raw_model"], holdout_observed_pct=lm["holdout_observed_rate_for_this_prediction_level_pct"], top_tercile=lm["in_top_tercile"]), "B", "C3a"),
            downside=tag(dict(p_tail_20d_pct=dn["p_drawdown_beyond_1_5sigma_20d_pct"], evt_var99_1d_pct=dn["evt_var99_1d_pct"], evt_es99_1d_pct=dn["evt_es99_1d_pct"]), "B", "vol-only + EVT"),
            futures_stop_and_size=tag(dict(stop_distance_pts=fut["stop_distance_pts"], suggested_lots_if_long=int(fut["suggested_lots_if_long"] * mult), max_loss_at_stop_rs=fut["max_loss_at_stop_rs"]), "D", "experimental overlay"),
            labels_status=cond.get("labels_status"))
    out["per_underlying"] = per
    suit = {}
    for fam, (key, cat, why) in FAMILIES.items():
        try:
            if key: guard.check(key)
            allowed = cat in ("A", "B")
            suit[fam] = dict(allowed=allowed, status="eligible (controlled, paper)" if allowed else f"not offered ({cat})", evidence=why)
        except PermissionError as e:
            suit[fam] = dict(allowed=False, status="BLOCKED by guard", evidence=why)
    suit["weekly_long_straddle"]["status"] = "forward-test only under H-2026-11-26-02 when its pre-registered rule is met"
    out["strategy_suitability"] = suit
    return out
