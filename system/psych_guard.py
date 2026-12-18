"""H-67 Psychology Guard: behavioural actions + Fear-Greed composite from price data.
ACTIONABLE — produces daily re-assessed risk/return/action per open trade.
Every pipeline run re-calculates: risk score, expected value, theta decay, action recommendation.
Writes system/output/psych_guard.json; uploaded to KV key 'psych_guard' by cloud_run.sh."""
import json, os, datetime
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "output")


def _load_csv(name):
    p = os.path.join(ROOT, "data", name + ".csv")
    return pd.read_csv(p, parse_dates=["t"])


def fear_greed_score(nifty, vix):
    """4-factor Fear-Greed composite (0=extreme fear, 100=extreme greed).
    Factors: VIX percentile (inverted), momentum 20d, 52-week proximity, realised vol 20d.
    Research basis: H-64 VIX contrarian + H-66 Fear-Greed composite (both passed holdout)."""
    if len(nifty) < 252 or len(vix) < 60:
        return None, {}

    close = nifty["c"].values
    vix_c = vix["c"].values

    # 1. VIX percentile (inverted: high VIX = fear = low score)
    vix_now = vix_c[-1]
    vix_pct = (vix_c[-252:] < vix_now).sum() / min(252, len(vix_c[-252:])) * 100
    vix_score = 100 - vix_pct  # invert: high VIX → low score

    # 2. Momentum: 20-day return percentile over 1 year
    ret20 = (close[-1] / close[-21] - 1) * 100 if len(close) > 21 else 0
    rets_1y = [(close[i] / close[i - 20] - 1) * 100 for i in range(max(20, len(close) - 252), len(close))]
    mom_score = (np.array(rets_1y) < ret20).sum() / max(1, len(rets_1y)) * 100

    # 3. 52-week high proximity (closer to high = more greed)
    hi52 = close[-252:].max()
    lo52 = close[-252:].min()
    prox_score = (close[-1] - lo52) / max(1, hi52 - lo52) * 100

    # 4. Realised vol 20d percentile (inverted: high vol = fear)
    log_ret = np.diff(np.log(close[-253:]))
    rv20 = np.std(log_ret[-20:]) * np.sqrt(252) * 100
    rv_all = [np.std(log_ret[i - 20:i]) * np.sqrt(252) * 100 for i in range(20, len(log_ret))]
    rv_score = 100 - (np.array(rv_all) < rv20).sum() / max(1, len(rv_all)) * 100

    composite = round(0.35 * vix_score + 0.25 * mom_score + 0.25 * prox_score + 0.15 * rv_score)
    composite = max(0, min(100, composite))

    details = {
        "vix": round(vix_now, 1), "vix_score": round(vix_score),
        "momentum_20d_pct": round(ret20, 2), "momentum_score": round(mom_score),
        "proximity_52w_score": round(prox_score),
        "realised_vol_20d": round(rv20, 1), "vol_score": round(rv_score),
    }
    return composite, details


def _zone(score):
    if score is None:
        return "unknown"
    if score <= 20:
        return "extreme_fear"
    if score <= 40:
        return "fear"
    if score <= 60:
        return "neutral"
    if score <= 80:
        return "greed"
    return "extreme_greed"


def _load_config():
    cfg_path = os.path.join(HERE, "config.json")
    try:
        return json.load(open(cfg_path))
    except Exception:
        return {}


def _trade_risk_warnings(opens, cfg):
    """Per-trade risk warnings based on strategy_risk_rules. DISPLAY-ONLY."""
    warns = []
    rules = cfg.get("strategy_risk_rules", {})
    capital = cfg.get("capital_rs", 2500000)
    for o in opens:
        family = o.get("family", "")
        rule = rules.get(family)
        if not rule:
            continue
        trade_id = o.get("id", "?")
        entry = o.get("entry") or 0
        pnl = o.get("open_pnl_rs") or 0
        cap = o.get("capital_rs") or 1
        max_loss_rs = rule.get("max_loss_rs", capital * rule.get("max_loss_pct_of_capital", 2.5) / 100)

        if rule.get("type") in ("option_sell_hold_to_expiry", "option_sell_with_stop") and entry > 0:
            ltp = o.get("ltp")
            if ltp is not None and o.get("side") == "SELL" and ltp > 0:
                multiple = ltp / entry
                alert_mult = rule.get("alert_at_premium_multiple", 3.0)
                warn_mult = rule.get("warn_at_premium_multiple", 2.0)
                if multiple >= alert_mult:
                    warns.append({"id": "trade_risk_alert", "severity": "critical",
                        "title": f"{trade_id}: premium {multiple:.1f}x against you",
                        "detail": f"Sold at {entry}, now at {ltp} ({multiple:.1f}x). Max loss budget: Rs {max_loss_rs:,.0f}.",
                        "action": f"Risk rule ({family}): {rule.get('stop_reason', 'review')}"})
                elif multiple >= warn_mult:
                    warns.append({"id": "trade_risk_warn", "severity": "warning",
                        "title": f"{trade_id}: premium {multiple:.1f}x against you",
                        "detail": f"Sold at {entry}, now at {ltp}. Approaching risk limit.",
                        "action": f"Risk rule ({family}): {rule.get('stop_reason', 'monitor')}"})

        if pnl < 0 and abs(pnl) > max_loss_rs:
            warns.append({"id": "trade_max_loss_breach", "severity": "critical",
                "title": f"{trade_id}: loss Rs {abs(pnl):,.0f} exceeds budget Rs {max_loss_rs:,.0f}",
                "detail": f"Individual trade loss ({rule.get('max_loss_pct_of_capital', 2.5)}% of capital) exceeded.",
                "action": f"Risk rule ({family}): {rule.get('stop_reason', 'review')}"})

        if rule.get("type") == "stock_swing_no_stop" and cap > 0:
            pnl_pct = pnl / cap * 100
            if pnl_pct <= rule.get("alert_at_pnl_pct", -30.0):
                warns.append({"id": "trade_risk_alert", "severity": "critical",
                    "title": f"{trade_id}: down {abs(pnl_pct):.0f}%",
                    "detail": f"Swing drawdown exceeds alert threshold.",
                    "action": f"Risk rule ({family}): {rule.get('stop_reason', 'review')}"})
            elif pnl_pct <= rule.get("warn_at_pnl_pct", -15.0):
                warns.append({"id": "trade_risk_warn", "severity": "warning",
                    "title": f"{trade_id}: down {abs(pnl_pct):.0f}%",
                    "detail": f"Approaching swing risk threshold.",
                    "action": f"Risk rule ({family}): {rule.get('stop_reason', 'monitor')}"})

        if rule.get("type") == "stock_with_stop" and o.get("stop") is not None:
            ltp = o.get("ltp")
            if ltp is not None and o.get("side", "BUY") == "BUY" and ltp < o["stop"]:
                warns.append({"id": "stop_breached", "severity": "critical",
                    "title": f"{trade_id}: LTP {ltp} below stop {o['stop']}",
                    "detail": "Price below the defined stop-loss.",
                    "action": "Exit per the 1:2 R:R rule. Holding past stop = disposition effect (H-66)."})
    return warns


def warnings_from_paper(paper_path):
    """Generate behavioural warnings from paper trading state."""
    warns = []
    try:
        P = json.load(open(paper_path))
    except Exception:
        return warns

    closed = [c for c in (P.get("closed") or []) if not (c.get("exit") or {}).get("void")]
    opens = P.get("open") or []

    # 1. Consecutive losses
    recent = sorted(closed, key=lambda c: c.get("exit", {}).get("exit_time", ""))[-10:]
    streak = 0
    for c in reversed(recent):
        if (c.get("exit", {}).get("pnl_rs") or 0) < 0:
            streak += 1
        else:
            break
    if streak >= 3:
        warns.append({
            "id": "consecutive_loss", "severity": "warning",
            "title": f"{streak} consecutive losses",
            "detail": "After 3+ losses in a row, the urge to 'recover' leads to oversized or impulsive trades. Stick to 1-lot rule trades only.",
            "action": "Do not increase position size. Wait for the next rule signal."
        })

    # 2. Overtrading: too many open positions
    if len(opens) > 6:
        warns.append({
            "id": "overtrading", "severity": "warning",
            "title": f"{len(opens)} open positions",
            "detail": "More than 6 simultaneous positions increases risk and reduces attention per trade.",
            "action": "Consider not adding new positions until some close."
        })

    # 3. Hold too long: options open > 10 days
    now = datetime.datetime.now(datetime.timezone.utc)
    for o in opens:
        entry_str = str(o.get("entry_time", ""))[:19]
        try:
            entry_dt = datetime.datetime.fromisoformat(entry_str.replace(" ", "T"))
        except Exception:
            continue
        days = (now - entry_dt.replace(tzinfo=datetime.timezone.utc)).days
        if days > 10 and "EQ" not in str(o.get("symbol", "")):
            warns.append({
                "id": "hold_too_long", "severity": "info",
                "title": f"{o.get('id', '?')} open {days} days",
                "detail": "Options lose value over time (theta decay). This option has been open more than 10 days.",
                "action": "Review whether the thesis still holds."
            })

    # 4. Disposition effect: holding losers
    for o in opens:
        pnl = o.get("open_pnl_rs") or 0
        capital = o.get("capital_rs") or 1
        if capital > 0 and pnl / capital < -0.30:
            warns.append({
                "id": "disposition_loser", "severity": "warning",
                "title": f"{o.get('id', '?')} down {abs(round(pnl / capital * 100))}%",
                "detail": "Holding a loser past -30% hoping for recovery is the disposition effect (H-66 research confirmed this hurts returns).",
                "action": "If the stop-loss was hit, the rule says exit. Do not hold hoping."
            })

    return warns


def run():
    """Main entry point: compute Fear-Greed + warnings, write JSON."""
    nifty = _load_csv("NIFTY")
    vix = _load_csv("VIX")
    score, details = fear_greed_score(nifty, vix)
    zone = _zone(score)

    cfg = _load_config()
    paper_path = os.path.join(OUT, "paper_state.json")
    warns = warnings_from_paper(paper_path)

    try:
        P = json.load(open(paper_path))
        warns.extend(_trade_risk_warnings(P.get("open", []), cfg))
    except Exception:
        pass

    # VIX contrarian signal (H-64: VIX ≥90th pct → bullish 20d)
    if details.get("vix_score") is not None and details["vix_score"] >= 90:
        warns.append({
            "id": "vix_contrarian", "severity": "info",
            "title": "VIX contrarian: extreme fear",
            "detail": f"VIX at {details['vix']}, 90th+ percentile. Research (H-64) shows this is statistically bullish over 20 days (+5.1% avg).",
            "action": "Market fear is elevated. History says this is a buying zone, not a selling zone."
        })

    # False breakout warning (H-65: 69-86% of breakouts fail)
    if details.get("momentum_score") is not None and details["momentum_score"] > 90:
        warns.append({
            "id": "false_breakout_risk", "severity": "info",
            "title": "Extreme momentum: false breakout risk",
            "detail": "Market near 20-day highs. Research (H-65) shows 69-86% of breakouts fail within 5 days.",
            "action": "If chasing a breakout, use a tight stop-loss."
        })

    rules = cfg.get("strategy_risk_rules", {})
    trade_risk = []
    try:
        P2 = json.load(open(paper_path))
        for o in P2.get("open", []):
            fam = o.get("family", "")
            rule = rules.get(fam, {})
            trade_risk.append({
                "id": o.get("id", "?"), "family": fam,
                "stop": o.get("stop") if o.get("stop") is not None else rule.get("stop"),
                "stop_reason": rule.get("stop_reason", ""),
                "max_loss_rs": rule.get("max_loss_rs"),
                "current_pnl_rs": o.get("open_pnl_rs", 0),
                "type": rule.get("type", "unknown"),
            })
    except Exception:
        pass

    # Daily Risk Assessment + Open-Trade Psychology (SYS-4.58)
    import risk_meter
    risk_assessments, risk_psych = risk_meter.assess_all(paper_path, cfg)
    warns.extend(risk_psych)

    result = {
        "fear_greed": score, "zone": zone, "details": details,
        "warnings": warns, "trade_risk": trade_risk,
        "open_trade_risk": risk_assessments,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "note": "ACTIONABLE: daily re-assessed risk, return, theta, and action per open trade. Run every pipeline cycle."
    }

    os.makedirs(OUT, exist_ok=True)
    out_path = os.path.join(OUT, "psych_guard.json")
    json.dump(result, open(out_path, "w"), indent=1)
    print(f"[psych_guard] Fear-Greed={score} ({zone}), {len(warns)} warnings -> {out_path}")
    return result


if __name__ == "__main__":
    run()
