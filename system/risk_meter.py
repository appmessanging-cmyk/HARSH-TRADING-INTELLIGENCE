"""Daily Risk Assessment + Open-Trade Psychology Meter.
DISPLAY-ONLY — does not affect paper trading, signals, or strategies.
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
    else:
        bd["target_risk"] = 0
        bd["target_detail"] = "No target set"

    # --- STOP PROXIMITY ---
    if stop is not None and ltp > 0:
        if side == "BUY":
            dist = (ltp - stop) / ltp * 100
        else:
            dist = (stop - ltp) / ltp * 100
        if dist < 0:
            bd["stop_status"] = f"BREACHED by {abs(dist):.1f}%"
        elif dist < 5:
            bd["stop_status"] = f"NEAR ({dist:.1f}% away)"
        else:
            bd["stop_status"] = f"{dist:.1f}% away"
    else:
        bd["stop_status"] = "No stop"

    # --- COMPOSITE SCORE ---
    if is_option:
        w = {"time_risk": 0.35, "pnl_risk": 0.20, "peak_drawdown": 0.15, "target_risk": 0.30}
    else:
        w = {"time_risk": 0.15, "pnl_risk": 0.30, "peak_drawdown": 0.35, "target_risk": 0.20}
    composite = sum(bd.get(k, 0) * v for k, v in w.items())
    composite = round(min(100, max(0, composite)))

    return {
        "id": trade.get("id"), "symbol": trade.get("symbol"), "family": family,
        "risk_score": composite, "risk_level": _risk_level(composite),
        "breakdown": bd, "days_held": days_held, "days_remaining": days_remaining,
    }


def _trade_psychology(trade):
    """Behavioural psychology warnings specific to one open trade."""
    warns = []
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

    # 1. ANCHORING TO PEAK PROFIT
    if peak_est > 5000 and pnl < peak_est * 0.3:
        warns.append({
            "id": "anchoring_to_peak", "trade": tid, "severity": "warning",
            "title": f"{tid}: was ~Rs {peak_est:,.0f} profit, now Rs {pnl:+,.0f}",
            "detail": "Anchoring to past profit clouds judgment. Would you enter this trade at today's price?",
            "action": "Judge from current price and remaining time, not from what it once was."
        })

    # 2. SUNK COST FALLACY
    if days_held > 15 and pnl < 0 and not is_option:
        warns.append({
            "id": "sunk_cost", "trade": tid, "severity": "info",
            "title": f"{tid}: held {days_held}d in loss",
            "detail": "Time already spent is gone. The question is: given today's price, is the remaining upside worth the capital locked?",
            "action": "Re-evaluate the thesis from scratch, ignoring time already invested."
        })

    # 3. TIME URGENCY (options near expiry)
    if is_option and trade.get("expiry"):
        days_left = _days_between(now, trade["expiry"])
        if days_left <= 5:
            warns.append({
                "id": "time_urgency", "trade": tid, "severity": "critical",
                "title": f"{tid}: {days_left}d to expiry — theta is maximum",
                "detail": "Options lose most value in the last 5 days. Unless deep ITM, holding is very costly.",
                "action": "Book profit/loss. Don't hope for a miracle move."
            })
        elif days_left <= 10:
            warns.append({
                "id": "time_urgency", "trade": tid, "severity": "warning",
                "title": f"{tid}: {days_left}d to expiry — theta accelerating",
                "detail": "Time decay picks up speed. Each day costs more than the last.",
                "action": "If not on track for target, consider partial exit."
            })

    # 4. DISPOSITION EFFECT (holding loser too long)
    if pnl < 0 and capital > 0 and abs(pnl / capital) > 0.30:
        warns.append({
            "id": "disposition_loser", "trade": tid, "severity": "warning",
            "title": f"{tid}: down {abs(pnl / capital * 100):.0f}% — disposition effect risk",
            "detail": "Research (H-66): holding losers past -30% hoping for recovery destroys returns.",
            "action": "If stop was hit, exit. Don't hold because 'it might come back'."
        })

    # 5. AVERAGING DOWN WARNING (user's biggest pattern)
    if pnl < -5000:
        warns.append({
            "id": "anti_averaging", "trade": tid, "severity": "warning",
            "title": f"{tid}: DO NOT average down",
            "detail": "Your biggest loss pattern is averaging down on losing options (November 2026). Adding to losers increases exposure to the same wrong thesis.",
            "action": "NEVER add to this position while in loss. Take the small loss, don't make it a big one."
        })

    return warns


def assess_all(paper_path=None, config=None):
    """Assess all open trades. Returns list of assessments + psychology warnings."""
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
    psych_warns = []
    for t in opens:
        psych_warns.extend(_trade_psychology(t))

    return assessments, psych_warns


def run():
    """Standalone entry: print risk report."""
    assessments, psych = assess_all()
    for a in assessments:
        lvl = a["risk_level"]
        print(f"[risk_meter] {a['id']} ({a['symbol']}): score={a['risk_score']} [{lvl}]")
        for k, v in a["breakdown"].items():
            print(f"  {k}: {v}")
    for w in psych:
        print(f"[psych] {w['severity'].upper()}: {w['title']}")
    return assessments, psych


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(ROOT, "research", "code"))
    import guard
    guard.check("daily_risk_assessment")
    run()
