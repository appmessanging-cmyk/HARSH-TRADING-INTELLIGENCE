"""Daily Risk Assessment + Open-Trade Action Meter.
ACTIONABLE — produces HOLD / EXIT / PARTIAL_EXIT / TRAIL_STOP per open trade.
Calculates: target pace, time decay cost, expected value of holding, action.
Research basis: H-50 (stop-loss), H-66 (disposition effect), H-65 (ATR stops).
guard.check('daily_risk_assessment') called at import-time validation."""
import json, os, math, datetime
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "output")


def _days_between(d1, d2):
    try:
        return (pd.Timestamp(str(d2)[:10]) - pd.Timestamp(str(d1)[:10])).days
    except Exception:
        return 0


def _risk_level(score):
    if score <= 25: return "LOW"
    if score <= 50: return "MODERATE"
    if score <= 75: return "HIGH"
    return "CRITICAL"


def _assess_trade(trade, config):
    now = datetime.date.today()
    entry_date = str(trade.get("entry_date", ""))[:10]
    days_held = max(0, _days_between(entry_date, now))

    is_option = trade.get("expiry") is not None
    entry = trade.get("entry", 0) or 0
    ltp = trade.get("ltp") or entry
    pnl = trade.get("open_pnl_rs", 0) or 0
    worst = trade.get("worst_open_rs", 0) or 0
    capital = trade.get("capital_rs", 1) or 1
    target = trade.get("target")
    stop = trade.get("stop")
    qty = trade.get("qty", 1) or 1
    side = trade.get("side", "BUY")
    family = trade.get("family", "")
    prob = trade.get("prob_pct", 50) or 50

    if is_option and trade.get("expiry"):
        total_days = max(1, _days_between(entry_date, trade["expiry"]))
        days_remaining = max(0, _days_between(now, trade["expiry"]))
    elif trade.get("hold_till"):
        total_days = max(1, _days_between(entry_date, trade["hold_till"]))
        days_remaining = max(0, _days_between(now, trade["hold_till"]))
    else:
        total_days = max(1, days_held + 30)
        days_remaining = 30

    bd = {}

    # --- TIME RISK ---
    if is_option:
        frac = 1 - math.sqrt(days_remaining / total_days) if total_days > 0 else 1
        bd["time_risk"] = round(min(100, frac * 100))
        bd["time_detail"] = f"{days_remaining}d left of {total_days}d"
        if days_remaining > 0 and entry > 0:
            theta_today = (math.sqrt(days_remaining / total_days) - math.sqrt(max(0, days_remaining - 1) / total_days))
            bd["est_daily_theta_rs"] = round(abs(theta_today * entry * qty))
        else:
            bd["est_daily_theta_rs"] = 0
    else:
        frac = days_held / total_days if total_days > 0 else 0
        bd["time_risk"] = round(min(100, frac * 100))
        bd["time_detail"] = f"{days_held}d held, {days_remaining}d remaining"

    # --- P&L RISK ---
    rules = config.get("strategy_risk_rules", {}).get(family, {})
    max_loss = rules.get("max_loss_rs", capital * 0.025)
    bd["pnl_risk"] = round(min(100, abs(pnl) / max(1, max_loss) * 100)) if pnl < 0 else 0
    bd["pnl_detail"] = f"Rs {pnl:+,.0f} (loss budget Rs {max_loss:,.0f})"

    # --- PEAK DRAWDOWN ---
    range_rs = abs(worst - pnl) if worst != pnl else abs(pnl)
    peak_est = max(0, pnl + range_rs)
    if peak_est > 0 and pnl < peak_est:
        dd = (peak_est - pnl) / max(1, peak_est) * 100
        bd["peak_drawdown"] = round(min(100, dd))
        bd["peak_est_rs"] = round(peak_est)
        bd["peak_detail"] = f"Est peak ~Rs {peak_est:,.0f}, now Rs {pnl:+,.0f} (gave back Rs {peak_est - pnl:,.0f})"
    else:
        bd["peak_drawdown"] = 0
        bd["peak_est_rs"] = max(0, round(pnl))
        bd["peak_detail"] = "At or near peak"

    # --- TARGET REACHABILITY ---
    if target is not None and entry > 0 and ltp > 0:
        if side == "BUY":
            pct_to_target = (target - ltp) / ltp * 100
            remaining_frac = max(0, (target - ltp) / max(0.01, target - entry))
        else:
            pct_to_target = (ltp - target) / ltp * 100
            remaining_frac = max(0, (ltp - target) / max(0.01, entry - target))
        remaining_frac = min(1, remaining_frac)
        time_left_frac = days_remaining / total_days if total_days > 0 else 0.01
        difficulty = remaining_frac / max(0.01, time_left_frac)
        bd["target_risk"] = round(min(100, difficulty * 50))
        bd["target_detail"] = f"Need {pct_to_target:+.1f}% in {days_remaining}d"
        bd["pct_to_target"] = round(pct_to_target, 1)
        bd["daily_pct_needed"] = round(pct_to_target / max(1, days_remaining), 2) if days_remaining > 0 else None
    else:
        bd["target_risk"] = 0
        bd["target_detail"] = "No target set"
        bd["pct_to_target"] = None
        bd["daily_pct_needed"] = None

    # --- STOP PROXIMITY ---
    if stop is not None and ltp > 0:
        if side == "BUY":
            dist = (ltp - stop) / ltp * 100
        else:
            dist = (stop - ltp) / ltp * 100
        if dist < 0:
            bd["stop_status"] = f"BREACHED by {abs(dist):.1f}%"
            bd["stop_breached"] = True
        elif dist < 5:
            bd["stop_status"] = f"NEAR ({dist:.1f}% away)"
            bd["stop_breached"] = False
        else:
            bd["stop_status"] = f"{dist:.1f}% away"
            bd["stop_breached"] = False
    else:
        bd["stop_status"] = "No stop"
        bd["stop_breached"] = False

    # --- COMPOSITE SCORE ---
    if is_option:
        w = {"time_risk": 0.35, "pnl_risk": 0.20, "peak_drawdown": 0.15, "target_risk": 0.30}
    else:
        w = {"time_risk": 0.15, "pnl_risk": 0.30, "peak_drawdown": 0.35, "target_risk": 0.20}
    composite = sum(bd.get(k, 0) * v for k, v in w.items())
    composite = round(min(100, max(0, composite)))

    # === EXPECTED VALUE OF HOLDING ===
    ev = _expected_value(trade, bd, days_remaining, is_option, prob, entry, ltp, target, stop, qty, side, pnl)

    # === ACTION RECOMMENDATION ===
    action = _decide_action(trade, bd, composite, ev, is_option, days_remaining, pnl, peak_est, family, rules)

    return {
        "id": trade.get("id"), "symbol": trade.get("symbol"), "family": family,
        "risk_score": composite, "risk_level": _risk_level(composite),
        "action": action["action"], "action_reason": action["reason"],
        "action_detail": action.get("detail", ""),
        "expected_value": ev,
        "breakdown": bd, "days_held": days_held, "days_remaining": days_remaining,
    }


def _expected_value(trade, bd, days_remaining, is_option, prob, entry, ltp, target, stop, qty, side, pnl):
    """Calculate expected value of continuing to hold vs exiting now."""
    ev = {}

    # Current value if exit now
    ev["exit_now_rs"] = round(pnl)

    if target is not None and entry > 0 and ltp > 0:
        if side == "BUY":
            gain_if_target = (target - ltp) * qty
            loss_if_stop = (ltp - (stop if stop else 0)) * qty if stop else abs(pnl) + capital_at_risk(trade)
        else:
            gain_if_target = (ltp - target) * qty
            loss_if_stop = ((stop if stop else ltp * 2) - ltp) * qty if stop else abs(pnl) + capital_at_risk(trade)

        p_win = prob / 100.0
        ev["gain_if_target_rs"] = round(gain_if_target)
        ev["loss_if_stop_rs"] = round(loss_if_stop)
        ev["ev_hold_rs"] = round(p_win * gain_if_target - (1 - p_win) * loss_if_stop)
    else:
        ev["gain_if_target_rs"] = None
        ev["loss_if_stop_rs"] = None
        ev["ev_hold_rs"] = None

    # Time decay cost for options
    if is_option:
        theta_per_day = bd.get("est_daily_theta_rs", 0)
        ev["theta_cost_remaining_rs"] = round(theta_per_day * days_remaining)
        ev["theta_per_day_rs"] = theta_per_day
        # Theta-adjusted EV
        if ev["ev_hold_rs"] is not None:
            ev["ev_hold_after_theta_rs"] = round(ev["ev_hold_rs"] - theta_per_day * days_remaining * 0.5)
        else:
            ev["ev_hold_after_theta_rs"] = None
        # Breakeven: how many days before theta eats current profit
        if pnl > 0 and theta_per_day > 0:
            ev["days_before_theta_eats_profit"] = round(pnl / theta_per_day, 1)
        else:
            ev["days_before_theta_eats_profit"] = None
    else:
        ev["theta_cost_remaining_rs"] = 0
        ev["theta_per_day_rs"] = 0
        ev["ev_hold_after_theta_rs"] = ev.get("ev_hold_rs")
        ev["days_before_theta_eats_profit"] = None

    return ev


def capital_at_risk(trade):
    """Fallback max loss estimate."""
    return trade.get("capital_rs", 10000) * 0.025


def _decide_action(trade, bd, composite, ev, is_option, days_remaining, pnl, peak_est, family, rules):
    """Produce actionable recommendation based on all metrics."""

    # 1. STOP BREACHED → EXIT immediately
    if bd.get("stop_breached"):
        return {"action": "EXIT", "reason": "Stop-loss breached",
                "detail": f"Price below stop. {bd['stop_status']}. Exit per rule."}

    # 2. Option expiring in ≤2 days with loss → EXIT
    if is_option and days_remaining <= 2 and pnl <= 0:
        return {"action": "EXIT", "reason": "Expiry imminent + in loss",
                "detail": f"Only {days_remaining}d to expiry, PnL Rs {pnl:+,.0f}. Theta maximum. Exit to save remaining value."}

    # 3. Option expiring in ≤2 days with small profit → EXIT (book it)
    if is_option and days_remaining <= 2 and pnl > 0:
        return {"action": "EXIT", "reason": "Expiry imminent — book profit",
                "detail": f"{days_remaining}d to expiry, PnL Rs {pnl:+,.0f}. Book now, theta will eat it."}

    # 4. Theta eating profit faster than target approach
    if is_option and ev.get("days_before_theta_eats_profit") is not None:
        days_to_zero = ev["days_before_theta_eats_profit"]
        if days_to_zero < 5 and pnl > 500:
            return {"action": "PARTIAL_EXIT", "reason": f"Theta eats profit in ~{days_to_zero:.0f} days",
                    "detail": f"Profit Rs {pnl:+,.0f}, theta Rs {ev.get('theta_per_day_rs', 0)}/day. Book 50-75% now."}

    # 5. Option: time decay > expected remaining gain
    if is_option and ev.get("ev_hold_after_theta_rs") is not None:
        if ev["ev_hold_after_theta_rs"] < 0 and ev.get("ev_hold_rs", 0) > 0:
            return {"action": "EXIT", "reason": "Theta exceeds expected gain",
                    "detail": f"EV of hold Rs {ev['ev_hold_rs']:+,.0f} but theta cost Rs {ev.get('theta_cost_remaining_rs', 0):,.0f} wipes it out."}

    # 6. Target nearly unreachable (need >5% daily for options, >2% for stocks)
    daily_needed = bd.get("daily_pct_needed")
    if daily_needed is not None:
        threshold = 5.0 if is_option else 2.0
        if daily_needed > threshold and days_remaining > 3:
            if pnl > 0:
                return {"action": "PARTIAL_EXIT", "reason": f"Target needs {daily_needed:.1f}%/day — unlikely",
                        "detail": f"Need {bd.get('pct_to_target', '?')}% in {days_remaining}d. Book partial profit Rs {pnl:+,.0f}."}
            elif pnl < -1000:
                return {"action": "EXIT", "reason": f"Target needs {daily_needed:.1f}%/day — unreachable",
                        "detail": f"In loss Rs {pnl:+,.0f} and target needs improbable daily move. Cut loss."}

    # 7. Peak drawdown > 80% and trade in loss → EXIT (gave back all profit + now losing)
    if bd.get("peak_drawdown", 0) >= 80 and pnl < 0 and peak_est > 5000:
        return {"action": "EXIT", "reason": "Gave back all profit, now in loss",
                "detail": f"Was +Rs {peak_est:,.0f}, now Rs {pnl:+,.0f}. Anchoring bias — this trade is done."}

    # 8. Profitable + peak drawdown rising → TRAIL STOP (protect profits)
    if pnl > 2000 and bd.get("peak_drawdown", 0) >= 50 and bd.get("peak_drawdown", 0) < 80:
        return {"action": "TRAIL_STOP", "reason": "Protect remaining profit",
                "detail": f"Profit Rs {pnl:+,.0f} (was +Rs {peak_est:,.0f}). Move stop to breakeven or trail."}

    # 9. Option: EV negative → EXIT
    if is_option and ev.get("ev_hold_after_theta_rs") is not None and ev["ev_hold_after_theta_rs"] < -1000:
        return {"action": "EXIT", "reason": "Negative expected value",
                "detail": f"EV after theta: Rs {ev['ev_hold_after_theta_rs']:+,.0f}. Math says exit."}

    # 10. Option expiring ≤5 days → MONITOR closely
    if is_option and days_remaining <= 5:
        return {"action": "MONITOR", "reason": f"Theta accelerating — {days_remaining}d to expiry",
                "detail": f"Theta Rs {ev.get('theta_per_day_rs', 0)}/day. Review daily. PnL Rs {pnl:+,.0f}."}

    # 11. COMPOSITE CRITICAL → REVIEW for exit
    if composite >= 75:
        return {"action": "EXIT", "reason": "Risk score CRITICAL",
                "detail": f"Composite risk {composite}/100. Multiple factors elevated."}

    # 12. COMPOSITE HIGH → MONITOR
    if composite >= 50:
        return {"action": "MONITOR", "reason": "Risk score HIGH — watch closely",
                "detail": f"Composite risk {composite}/100. PnL Rs {pnl:+,.0f}, {days_remaining}d remaining."}

    # 13. On track → HOLD
    return {"action": "HOLD", "reason": "On track",
            "detail": f"Risk {composite}/100 [{_risk_level(composite)}]. PnL Rs {pnl:+,.0f}, {days_remaining}d remaining."}


def _trade_psychology(trade):
    """Actionable psychology flags per open trade — not just warnings, real recommendations."""
    actions = []
    now = datetime.date.today()
    pnl = trade.get("open_pnl_rs", 0) or 0
    worst = trade.get("worst_open_rs", 0) or 0
    capital = trade.get("capital_rs", 1) or 1
    entry_date = str(trade.get("entry_date", ""))[:10]
    days_held = _days_between(entry_date, now)
    tid = trade.get("id", "?")
    is_option = trade.get("expiry") is not None

    range_rs = abs(worst - pnl) if worst != pnl else abs(pnl)
    peak_est = max(0, pnl + range_rs)

    # 1. ANCHORING TO PEAK PROFIT → action: judge from current price
    if peak_est > 5000 and pnl < peak_est * 0.3:
        actions.append({
            "id": "anchoring_to_peak", "trade": tid, "severity": "action_required",
            "title": f"{tid}: was ~Rs {peak_est:,.0f} profit, now Rs {pnl:+,.0f}",
            "detail": "You're anchored to peak profit. Would you enter this trade fresh at today's price?",
            "action": "RE-EVALUATE NOW: If you wouldn't enter at today's price, EXIT. The past profit is gone.",
            "psychology": "anchoring_bias"
        })

    # 2. SUNK COST FALLACY → action: re-evaluate thesis
    if days_held > 15 and pnl < 0 and not is_option:
        actions.append({
            "id": "sunk_cost", "trade": tid, "severity": "action_required",
            "title": f"{tid}: held {days_held}d in loss — sunk cost trap",
            "detail": f"Rs {pnl:+,.0f} after {days_held} days. Time spent is a sunk cost.",
            "action": "DECIDE TODAY: Write down your thesis in 1 line. If you can't, EXIT.",
            "psychology": "sunk_cost_fallacy"
        })

    # 3. TIME URGENCY (options near expiry) → action: exit or accept loss
    if is_option and trade.get("expiry"):
        days_left = _days_between(now, trade["expiry"])
        if days_left <= 3:
            actions.append({
                "id": "time_urgency", "trade": tid, "severity": "exit_signal",
                "title": f"{tid}: {days_left}d to expiry — EXIT WINDOW",
                "detail": "Options lose most value in last 3 days. Each hour costs money.",
                "action": f"EXIT TODAY unless deep ITM. PnL Rs {pnl:+,.0f} — this is what you get.",
                "psychology": "hope_bias"
            })
        elif days_left <= 7:
            actions.append({
                "id": "time_urgency", "trade": tid, "severity": "action_required",
                "title": f"{tid}: {days_left}d to expiry — theta accelerating",
                "detail": "Time decay picks up exponentially. Each day costs more than the last.",
                "action": "SET A DEADLINE: If not at target by tomorrow, book what you have.",
                "psychology": "time_decay_awareness"
            })

    # 4. DISPOSITION EFFECT (holding loser too long) → action: exit
    if pnl < 0 and capital > 0 and abs(pnl / capital) > 0.30:
        actions.append({
            "id": "disposition_loser", "trade": tid, "severity": "exit_signal",
            "title": f"{tid}: down {abs(pnl / capital * 100):.0f}% — disposition effect",
            "detail": "Research (H-66): holding losers past -30% destroys returns. This IS the pattern.",
            "action": "EXIT NOW. The loss is real whether you book it or not.",
            "psychology": "disposition_effect"
        })

    # 5. AVERAGING DOWN WARNING → action: never add
    if pnl < -3000:
        actions.append({
            "id": "anti_averaging", "trade": tid, "severity": "action_required",
            "title": f"{tid}: DO NOT average down (Rs {pnl:+,.0f})",
            "detail": "Your biggest loss pattern: averaging down on losing trades (Nov 2026 data).",
            "action": "RULE: NEVER add to this position. If you feel the urge, that IS the bias talking.",
            "psychology": "averaging_down_bias"
        })

    # 6. PROFIT BOOKING HESITATION → action: book partial
    if pnl > 5000 and peak_est > 0 and pnl > peak_est * 0.5:
        # Still near peak with good profit — but hesitating to book
        if is_option:
            actions.append({
                "id": "profit_hesitation", "trade": tid, "severity": "info",
                "title": f"{tid}: Rs {pnl:+,.0f} profit — greed check",
                "detail": "Options profit evaporates fast. Rs in hand > Rs in hope.",
                "action": "CONSIDER: Book 50% now, let rest ride with a mental stop at breakeven.",
                "psychology": "greed_bias"
            })

    return actions


def assess_all(paper_path=None, config=None):
    """Assess all open trades. Returns list of assessments + psychology actions."""
    if paper_path is None:
        paper_path = os.path.join(OUT, "paper_state.json")
    if config is None:
        try:
            config = json.load(open(os.path.join(HERE, "config.json")))
        except Exception:
            config = {}

    try:
        P = json.load(open(paper_path))
    except Exception:
        return [], []

    opens = P.get("open", [])
    assessments = [_assess_trade(t, config) for t in opens]
    psych_actions = []
    for t in opens:
        psych_actions.extend(_trade_psychology(t))

    return assessments, psych_actions


def run():
    """Standalone entry: print actionable risk report."""
    assessments, psych = assess_all()
    for a in assessments:
        lvl = a["risk_level"]
        act = a["action"]
        print(f"\n[RISK] {a['id']} ({a['symbol']}): score={a['risk_score']} [{lvl}] → ACTION: {act}")
        print(f"  Reason: {a['action_reason']}")
        if a.get("action_detail"):
            print(f"  Detail: {a['action_detail']}")
        ev = a.get("expected_value", {})
        if ev.get("ev_hold_rs") is not None:
            print(f"  EV hold: Rs {ev['ev_hold_rs']:+,}")
        if ev.get("theta_per_day_rs"):
            print(f"  Theta: Rs {ev['theta_per_day_rs']}/day")
        if ev.get("days_before_theta_eats_profit") is not None:
            print(f"  Profit eaten by theta in: {ev['days_before_theta_eats_profit']}d")
        for k, v in a["breakdown"].items():
            print(f"  {k}: {v}")
    print()
    for w in psych:
        sev = w.get("severity", "info").upper()
        print(f"[PSYCH {sev}] {w['title']}")
        print(f"  → {w['action']}")
    return assessments, psych


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(ROOT, "research", "code"))
    import guard
    guard.check("daily_risk_assessment")
    run()
