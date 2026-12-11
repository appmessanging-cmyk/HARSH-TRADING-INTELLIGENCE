"""Smart alerts for the trading system (H-61). Generates actionable alerts from
paper trading data — strategy health, risk gates, drawdown, and milestones.

Shown on the app home page. Read-only, never edits ledger. Paper only."""
import common

FORWARD_START = common.guard.FORWARD_START


def generate(paper_state):
    """Return a list of alert dicts sorted by severity (critical > warning > info)."""
    common.guard.check("alerts")
    alerts = []
    closed = [c for c in paper_state.get("closed", [])
              if not c.get("exit", {}).get("void") and not c.get("manual")
              and str(c.get("entry_date", "")) >= FORWARD_START]
    opened = paper_state.get("open", [])
    scorecard = paper_state.get("scorecard", {})
    health = paper_state.get("strategy_health", {})
    ra = (paper_state.get("risk_assessment") or {}).get("summary", {})
    totals = paper_state.get("totals", {})

    # 1. Strategy demotion alerts
    for s in (health.get("strategies") or []):
        if s["status"] == "DEMOTE":
            alerts.append(dict(
                severity="critical", category="strategy",
                title="%s needs review" % s["id"],
                detail="; ".join(s["flags"]),
                action="Consider reducing size or pausing this strategy"
            ))
        elif s["status"] == "REVIEW":
            alerts.append(dict(
                severity="warning", category="strategy",
                title="%s underperforming" % s["id"],
                detail="; ".join(s["flags"]),
                action="Monitor closely"
            ))

    # 2. Probability model alert
    cal = health.get("calibration", {})
    if cal.get("model_suspect"):
        inv = [s["id"] for s in (cal.get("strategies") or []) if s.get("inverted")]
        alerts.append(dict(
            severity="critical", category="model",
            title="Probability model appears inverted",
            detail="%d strategies show actual win rate far below claimed: %s" % (len(inv), ", ".join(inv)),
            action="Do not trust claimed win rates for trade sizing"
        ))

    # 3. Drawdown proximity
    capital = common.CFG.get("capital_rs", 2500000)
    if closed:
        cum_pnl = sum(c.get("exit", {}).get("pnl_rs", 0) for c in closed)
        dd_pct = abs(min(cum_pnl, 0)) / capital * 100 if capital else 0
        if dd_pct >= 2.0:
            alerts.append(dict(
                severity="critical" if dd_pct >= 2.5 else "warning",
                category="drawdown",
                title="Drawdown at %.1f%% of capital" % dd_pct,
                detail="Cumulative loss Rs %s. Circuit breaker at 3.0%%." % format(int(abs(min(cum_pnl, 0))), ","),
                action="Reduce position sizes" if dd_pct >= 2.5 else "Watch closely"
            ))

    # 4. Portfolio heat
    if ra.get("total_risk_pct") and ra["total_risk_pct"] > 3.5:
        alerts.append(dict(
            severity="warning", category="risk",
            title="Portfolio heat %.1f%% (limit 5%%)" % ra["total_risk_pct"],
            detail="Total open risk Rs %s" % format(ra.get("total_risk_rs", 0), ","),
            action="No new large positions until heat drops"
        ))

    # 5. Consecutive losses on any strategy
    for s in (health.get("strategies") or []):
        if s["consec_losses"] == 2 and s["status"] != "DEMOTE":
            alerts.append(dict(
                severity="warning", category="strategy",
                title="%s: 2 consecutive losses" % s["id"],
                detail="One more loss triggers kill switch",
                action="Check if conditions changed before next trade"
            ))

    # 6. Milestones (positive alerts)
    if closed:
        cum_pnl = sum(c.get("exit", {}).get("pnl_rs", 0) for c in closed)
        n = len(closed)
        if cum_pnl > 0:
            alerts.append(dict(
                severity="info", category="milestone",
                title="Net positive: Rs %s from %d trades" % (format(int(cum_pnl), ","), n),
                detail="Forward paper trading is profitable",
                action="Keep collecting data toward 30-trade threshold"
            ))
        for s in (health.get("strategies") or []):
            if s["wins"] >= 3 and s["win_pct"] >= 60:
                alerts.append(dict(
                    severity="info", category="milestone",
                    title="%s: %.0f%% win rate (%d wins)" % (s["id"], s["win_pct"], s["wins"]),
                    detail="Strong early performance",
                    action="Continue forward testing"
                ))

    # 7. Strategy fired today / new open trades
    for sid, sc_data in scorecard.items():
        n_open = sc_data.get("open", 0)
        if n_open > 0:
            alerts.append(dict(
                severity="info", category="signal",
                title="%s has %d open trade%s" % (sid, n_open, "s" if n_open > 1 else ""),
                detail=sc_data.get("name", sid),
                action="Monitor for exit signal"
            ))
    sigs = paper_state.get("pending", [])
    for s in (sigs if isinstance(sigs, list) else []):
        alerts.append(dict(
            severity="warning", category="signal",
            title="Pending entry: %s" % (s.get("id") or s.get("strategy", "?")),
            detail=s.get("instrument", s.get("name", "")),
            action="Place paper trade at next market open"
        ))

    # 8. No trades alert
    if not closed and not opened:
        alerts.append(dict(
            severity="info", category="system",
            title="No forward trades yet",
            detail="System is running but no trades have been placed",
            action="Wait for signals"
        ))

    # 9. Too few trades for any conclusion
    n_strats = len(health.get("strategies") or [])
    n_30 = sum(1 for s in (health.get("strategies") or []) if s["trades"] >= 30)
    if n_strats > 0 and n_30 == 0:
        alerts.append(dict(
            severity="info", category="system",
            title="Small sample: 0 of %d strategies have 30 trades" % n_strats,
            detail="All conclusions are preliminary",
            action="Keep paper trading; decisions at 30+ trades per strategy"
        ))

    # 10. Gate with high rejection saving
    for g in (health.get("gate_effectiveness") or []):
        if g.get("net_value_rs", 0) > 20000:
            alerts.append(dict(
                severity="info", category="gate",
                title="Gate '%s' would save Rs %s" % (g["gate"], format(int(g["net_value_rs"]), ",")),
                detail="Rejected %d trades, saved Rs %s, missed Rs %s profit" % (
                    g["would_reject"], format(int(g["saved_rs"]), ","), format(int(g["missed_profit_rs"]), ",")),
                action="Strong candidate for enforcement after 30+ trades"
            ))

    ORDER = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: (ORDER.get(a["severity"], 9), a["category"]))
    return alerts
