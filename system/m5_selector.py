"""Module 5 - Strategy Selection. Combines validated outputs; a trade must show positive expected value after BOTH cost models,
pass liquidity and risk limits, and rest only on Category A/B evidence. NO TRADE is the default.
Directional outputs (trend state, base rate) are deliberately NOT inputs to option selection."""
import numpy as np, pandas as pd
from common import CFG, option_leg_cost, flat_cost_pts, lot
from m2_options import m1_paths

def straddle_ev(u, t, ch, S0, sigma, days, m1, spread_ok_pct):
    F = float(ch.F.iloc[0]); c = ch[ch.type == "CE"]; K = float(c.iloc[(c.strike - F).abs().argsort().iloc[0]].strike)
    ce = ch[(ch.type == "CE") & (ch.strike == K)].iloc[0]; pe = ch[(ch.type == "PE") & (ch.strike == K)].iloc[0]
    prem = float(ce.px + pe.px); sp_c = ce.get("spread_pct", np.nan); sp_p = pe.get("spread_pct", np.nan)
    paths = m1_paths(m1, days, sigma, S0); ST = S0 * np.exp(paths[:, -1]) * F / S0        # forward-adjusted terminal
    payoff = np.abs(ST - K); L = lot(u, t)
    cost_real = option_leg_cost(u, t, ce.px, ce.delta, False, sp_c) + option_leg_cost(u, t, pe.px, pe.delta, False, sp_p) + float(np.mean(0.00125 * payoff)) + 35 / L
    cost_flat = flat_cost_pts(u, t)
    ev_real = float(payoff.mean() - prem - cost_real); ev_flat = float(payoff.mean() - prem - cost_flat); maxloss = prem + cost_real
    se = float(payoff.std() / np.sqrt(len(payoff)))
    liq_ok = not (sp_c == sp_c and max(sp_c, sp_p) > spread_ok_pct)
    return dict(strike=K, premium_pts=round(prem, 2), system_expected_abs_move_pts=round(float(payoff.mean()), 1), ev_pts_realistic=round(ev_real, 2), ev_pts_flat200=round(ev_flat, 2),
                ev_mc_se_pts=round(se, 2), max_loss_pts=round(maxloss, 2), ev_to_maxloss=round(ev_real / maxloss, 3), lot=L, max_loss_rs_per_lot=round(maxloss * L),
                spread_pct=[None if sp_c != sp_c else round(float(sp_c), 2), None if sp_p != sp_p else round(float(sp_p), 2)], liquidity_ok=bool(liq_ok),
                legs=[dict(side="BUY", type="CE", strike=K, px=round(float(ce.px), 2)), dict(side="BUY", type="PE", strike=K, px=round(float(pe.px), 2))])

def select(m1s, m2s, m3s, m4, asof):
    S = CFG["selector"]; decisions = []; forward_tests = []
    suit = m4["strategy_suitability"]; lim = m4["limits"]
    for u in m1s:
        m1, m2, risk = m1s[u], m2s[u], m4["per_underlying"][u]
        cands = []
        gate_fail = any("calibration gate FAILED" in f for f in risk["uncertainty"]["value"]["flags"])
        chains = m2["_chains"]; exps = sorted(chains); S0 = float(next(iter(chains.values())).S.iloc[0]); t = pd.Timestamp(asof)
        # Candidate A: monthly long straddle on its TESTED rule only (enter first trading day after the previous monthly expiry, hold to expiry).
        # Model EV/POP are displayed but are NOT decision inputs (H-2026-11-26-03 failed; guard key model_ev_or_pop_as_trade_selector).
        mset = set(pd.Timestamp(x) for x in m1.get('_monthly_expiries', [])); monthly = [e for e in exps if pd.Timestamp(e) in mset and 15 <= (pd.Timestamp(e) - t).days <= 50]
        if monthly:
            e = monthly[0]; ch = chains[e]; days = max(1, int(np.busday_count(t.date(), pd.Timestamp(e).date())))
            ev = straddle_ev(u, t, ch, S0, m1["_sigma"][20], days, m1, S["max_spread_pct_of_premium"])
            ev["model_estimates_status"] = "UNVALIDATED (H-2026-11-26-03 failed) - not used for the decision"; ev["max_loss_pct_capital_per_lot"] = round(ev["max_loss_rs_per_lot"] / CFG["capital_rs"] * 100, 2)
            prev = [x for x in m1.get("_monthly_expiries", []) if x < t]; entry_day = None
            if prev:
                after = m1["_trading_days"][m1["_trading_days"] > prev[-1]]; entry_day = after[0] if len(after) else t
            reasons = []
            if not suit["long_volatility_straddle"]["allowed"]: reasons.append("family not allowed")
            if u != "BANKNIFTY": reasons.append("no Category A/B evidence for this underlying's monthly straddle (only BANKNIFTY is B)")
            if entry_day is None or t.normalize() != pd.Timestamp(entry_day).normalize():
                reasons.append(f"tested entry rule: enter only on the first trading day after the monthly expiry (last expiry {prev[-1].date() if prev else '?'}; next entry day is the day after {pd.Timestamp(e).date()})")
            if not ev["liquidity_ok"]: reasons.append("bid-ask too wide")
            if ev["max_loss_rs_per_lot"] > lim["max_loss_per_options_trade_rs"]: reasons.append(f"one lot max loss Rs{ev['max_loss_rs_per_lot']:,} exceeds per-trade max-loss budget Rs{lim['max_loss_per_options_trade_rs']:,}")
            if ev["max_loss_rs_per_lot"] > lim["capital_at_risk_budget_left_rs"]: reasons.append("capital-at-risk budget exhausted")
            lots = int(min(lim["max_loss_per_options_trade_rs"], lim["capital_at_risk_budget_left_rs"]) // max(ev["max_loss_rs_per_lot"], 1))
            cands.append(dict(id=f"{u}_monthly_long_straddle", family="long_volatility_straddle", expiry=str(pd.Timestamp(e).date()), detail=ev, lots=lots if not reasons else 0,
                              decision="PAPER TRADE (controlled experiment, Category B)" if not reasons else "REJECTED", reasons=reasons))
        # Candidate B: H-02 weekly long straddle forward test (NIFTY weekly only), rule fixed at registration
        if CFG["underlyings"][u]["weekly_options"]:
            wk = [e for e in exps if 1 <= (pd.Timestamp(e) - t).days <= 8]
            if wk:
                e = wk[0]; ch = chains[e]; days = max(1, int(np.busday_count(t.date(), pd.Timestamp(e).date())))
                ev = straddle_ev(u, t, ch, S0, m1["_sigma"][5], days, m1, S["max_spread_pct_of_premium"])
                ratio = m1["_sigma"][5] * np.sqrt(days / 252) * np.sqrt(2 / np.pi) * S0 / ev["premium_pts"]
                rule = ratio >= S["h02_ratio_threshold"] and (m1["conditions"]["value"]["vol_expansion_alarm_last_60d"] is not None or m1["large_move"]["value"]["in_top_tercile"])
                forward_tests.append(dict(id=f"H-2026-11-26-02 {u} weekly long straddle", expiry=str(pd.Timestamp(e).date()), forecast_move_over_straddle=round(float(ratio), 3),
                                          cusum_alarm=m1["conditions"]["value"]["vol_expansion_alarm_last_60d"], bigmove_top_tercile=m1["large_move"]["value"]["in_top_tercile"],
                                          rule_met=bool(rule), action="LOG PAPER ENTRY (forward test, not a recommendation)" if rule else "no entry (rule not met)", detail=ev))
        # Candidate C: futures trend overlay - prospective forward test only (Category D), never from a direction model
        fut = m3s[u]["trend_vol_sizing"]["value"]
        on = fut["f1_state"] == "UP" and fut["suggested_lots_if_long"] > 0
        forward_tests.append(dict(id=f"OVERLAY-ATR2.5xVT18 {u} futures", rule_met=bool(on), action="LOG PAPER LONG (prospective test)" if on else ("flat (F1 state NOT UP)" if fut["f1_state"] != "UP" else f"flat: F1 is UP but one lot's stop risk (Rs{fut['stop_distance_pts'] * fut['lot_size']:,.0f}) exceeds the 1% risk budget (Rs{CFG['capital_rs'] * CFG['risk']['risk_per_trade_pct'] / 100:,.0f})"),
                                  lots=int(fut["suggested_lots_if_long"] * lim["drawdown_size_multiplier"]) if on else 0, stop_level=fut["stop_level_if_long_today"] if on else None))
        # Candidate D: F7 - always-long index futures, exposure halved in R7 (H-2026-11-26-04: PASSED on BANKNIFTY only; NIFTY failed)
        rg = m1.get("_regimes", {}); r7 = bool(rg.get("R7 high tail risk"))
        if u == "BANKNIFTY":
            sleeve = CFG["risk"].get("f7_sleeve_pct", 15) / 100; notional = fut["notional_per_lot_rs"]
            lots_full = int((CFG["capital_rs"] * sleeve * lim["drawdown_size_multiplier"]) // notional); lots = int(lots_full * (0.5 if r7 else 1.0))
            cands.append(dict(id="BANKNIFTY_F7_long_futures_halve_in_R7", family="futures_f7", expiry=m3s[u]["basis_and_roll"]["value"]["near_expiry"],
                              detail=dict(lots=lots, full_lots=lots_full, r7_active=r7, notional_per_lot_rs=notional, sleeve_pct=sleeve * 100, stop="none in tested rule (exposure halving is the risk control)",
                                          evidence="H-2026-11-26-04 F7: Calmar dev 0.29 vs 0.17 always-long, holdout 0.72 vs 0.52; excess CAGR over cash dev 5.5%, holdout 3.4%; failed on NIFTY"),
                              lots=lots, decision="PAPER POSITION (controlled, Category B)" if lots > 0 else "REJECTED", reasons=[] if lots > 0 else ([f"R7 active halves exposure to {lots_full * 0.5:.1f} lot - below one lot"] if r7 and lots_full > 0 else ["capital too small for one lot at 1x notional"])))
        # blocked families are listed for transparency
        blocked = {k: v["status"] for k, v in suit.items() if not v["allowed"]}
        trades = [c for c in cands if c["decision"].startswith("PAPER")]
        opt_trades = [c for c in trades if c["family"] != "futures_f7"]
        # ---- decision trace: each module's view in plain words, then how the decision layer combined them
        iv = m2["implied_vol"]["value"]; lmv = m1["large_move"]["value"]; ev_s = next((c["detail"] for c in cands if c["family"] == "long_volatility_straddle"), None)
        trace = [
          dict(module="M1 large move", view=f"{lmv.get('holdout_observed_rate_for_this_prediction_level_pct', lmv.get('p_big_move_20d_pct_raw_model'))}% chance of a big move in 20 sessions" + (" (high)" if lmv.get("in_top_tercile") else ""), evidence="B", used_for_decision=False, why_not="ranks well but does not say which way; a big-move forecast alone does not make a long-vol trade profitable"),
          dict(module="M1 direction", view="uncertain - no validated direction forecast", evidence="C (failed)", used_for_decision=False, why_not="blocked: direction_forecast_primary"),
          dict(module="M2 implied vol", view=f"IV30 {iv['iv30_pct']}% vs forecast {iv['system_forecast_20d_pct']}% -> {'expensive' if (iv['iv_minus_forecast_pts'] or 0) > 2 else 'cheap' if (iv['iv_minus_forecast_pts'] or 0) < -2 else 'fair'}", evidence="B (descriptive)", used_for_decision=False,
               why_not="the 'buy only when IV is cheap' filter was tested and made BANKNIFTY straddles worse (+19,919 -> -2,548 pts); richness is shown, not used, until a forward test (H-2026-11-26-08) decides"),
          dict(module="M5 long straddle EV (model)", view=(f"{ev_s['ev_pts_realistic']} pts after costs" if ev_s else "n/a"), evidence="C (H-03 failed)", used_for_decision=False, why_not="model EV ranked trades backwards (EV<0 trades returned +40% vs +5.5%)"),
          dict(module="M4 short strangle tail risk", view="unacceptable: rare losses erase 20-51% of profits; failed in every tested form", evidence="C", used_for_decision=True, why_not=None),
          dict(module="M5 tested rules", view="; ".join(f"{c['id']}: {c['decision']}" for c in cands) or "no candidate", evidence="A/B only", used_for_decision=True, why_not=None),
          dict(module="M4 budget & data", view=f"options max-loss budget Rs{lim['max_loss_per_options_trade_rs']:,}; live data gate", evidence="rule", used_for_decision=True, why_not=None)]
        decisions.append(dict(underlying=u, final="NO TRADE" if not trades else "PAPER TRADE", decision_trace=trace, options_final="NO TRADE" if not opt_trades else "PAPER TRADE", candidates=cands, blocked_or_not_offered=blocked,
                              why_no_trade=None if trades else sorted({r for c in cands for r in c["reasons"]}) or ["no eligible candidate"],
                              why_no_options_trade=None if opt_trades else sorted({r for c in cands if c["family"] != "futures_f7" for r in c["reasons"]}) or ["no eligible options candidate"]))
    return dict(decisions=decisions, forward_tests=forward_tests, live_money="NOT APPROVED - paper only")
