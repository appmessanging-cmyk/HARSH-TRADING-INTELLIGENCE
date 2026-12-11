"""Strategy health monitor (H-60). Tracks per-strategy performance, probability calibration,
and auto-generates demotion/promotion flags based on forward paper data.

User, 11-Dec-2026: "Sb issue implement kro" — probability model inverted, strategy performance
review, forward gate tracking, MIN_RATIO tuning prep.

READ-ONLY view of paper data. Never edits ledger files. Paper only, nothing for live money."""
import common

FORWARD_START = common.guard.FORWARD_START
DEMOTE_CONSEC_LOSSES = 3
DEMOTE_DRIFT_PP = 20
MIN_TRADES_FOR_REVIEW = 3


def _pnl(c):
    return c.get("exit", {}).get("pnl_rs", 0)


def _is_valid(c):
    return not c.get("exit", {}).get("void") and not c.get("manual")


def strategy_report(paper_state):
    """Per-strategy health report from paper state."""
    common.guard.check("strategy_health")
    closed = [c for c in paper_state.get("closed", [])
              if _is_valid(c) and str(c.get("entry_date", "")) >= FORWARD_START]
    opened = paper_state.get("open", [])
    scorecard = paper_state.get("scorecard", {})

    strategies = {}
    for c in closed:
        sid = c.get("id", "")
        if not sid:
            continue
        s = strategies.setdefault(sid, dict(
            id=sid, name="", history_win=None, trades=[], wins=0, losses=0,
            total_pnl=0, consec_losses=0, open_count=0
        ))
        pnl = _pnl(c)
        s["trades"].append(pnl)
        s["total_pnl"] += pnl
        if pnl > 0:
            s["wins"] += 1
        else:
            s["losses"] += 1

    for sid in strategies:
        sc = scorecard.get(sid, {})
        strategies[sid]["name"] = sc.get("name", sid)
        strategies[sid]["history_win"] = sc.get("history_win")
        strategies[sid]["open_count"] = sc.get("open", 0)

    for sid, s in strategies.items():
        consec = 0
        for pnl in reversed(s["trades"]):
            if pnl <= 0:
                consec += 1
            else:
                break
        s["consec_losses"] = consec

    reports = []
    for sid, s in sorted(strategies.items()):
        n = s["wins"] + s["losses"]
        actual_win = round(s["wins"] / n * 100, 1) if n else 0
        hw = s["history_win"] or 0
        drift = round(actual_win - hw, 1) if hw is not None else None

        flags = []
        status = "OK"

        if s["consec_losses"] >= DEMOTE_CONSEC_LOSSES:
            flags.append("KILL_SWITCH: %d consecutive losses (>= %d)" % (s["consec_losses"], DEMOTE_CONSEC_LOSSES))
            status = "DEMOTE"

        if drift is not None and abs(drift) > DEMOTE_DRIFT_PP and n >= MIN_TRADES_FOR_REVIEW:
            direction = "INVERTED" if drift < -DEMOTE_DRIFT_PP else "OUTPERFORMING"
            flags.append("PROB_DRIFT: claimed %.0f%% actual %.0f%% (%+.0fpp, %s)" % (hw, actual_win, drift, direction))
            if drift < -DEMOTE_DRIFT_PP:
                status = "DEMOTE"

        if n >= MIN_TRADES_FOR_REVIEW and s["total_pnl"] < -15000:
            flags.append("HEAVY_LOSS: Rs %s in %d trades" % (format(int(s["total_pnl"]), ","), n))
            if status != "DEMOTE":
                status = "REVIEW"

        if actual_win == 0 and n >= MIN_TRADES_FOR_REVIEW:
            flags.append("ZERO_WIN: 0 wins in %d trades" % n)
            status = "DEMOTE"

        reports.append(dict(
            id=sid, name=s["name"],
            trades=n, wins=s["wins"], losses=s["losses"],
            win_pct=actual_win, history_win_pct=hw,
            drift_pp=drift,
            total_pnl=int(s["total_pnl"]),
            consec_losses=s["consec_losses"],
            open_count=s["open_count"],
            status=status, flags=flags
        ))

    reports.sort(key=lambda r: ({"DEMOTE": 0, "REVIEW": 1, "OK": 2}.get(r["status"], 3), r["id"]))
    return reports


def probability_calibration(paper_state):
    """Check if probability model is inverted: compare claimed vs actual win rates."""
    common.guard.check("strategy_health")
    closed = [c for c in paper_state.get("closed", [])
              if _is_valid(c) and str(c.get("entry_date", "")) >= FORWARD_START]
    scorecard = paper_state.get("scorecard", {})

    rows = []
    by_id = {}
    for c in closed:
        sid = c.get("id", "")
        if not sid:
            continue
        g = by_id.setdefault(sid, dict(wins=0, total=0))
        g["total"] += 1
        if _pnl(c) > 0:
            g["wins"] += 1

    for sid, g in sorted(by_id.items()):
        if g["total"] < 2:
            continue
        sc = scorecard.get(sid, {})
        hw = sc.get("history_win")
        if not hw:
            continue
        actual = round(g["wins"] / g["total"] * 100, 1)
        drift = round(actual - hw, 1)
        inverted = drift < -DEMOTE_DRIFT_PP
        rows.append(dict(
            id=sid, claimed_pct=hw, actual_pct=actual,
            drift_pp=drift, trades=g["total"],
            inverted=inverted
        ))

    n_inverted = sum(1 for r in rows if r["inverted"])
    return dict(
        strategies=rows,
        inverted_count=n_inverted,
        total_checked=len(rows),
        model_suspect=n_inverted > len(rows) / 2 if rows else False,
        note="Probability model appears inverted on early data" if n_inverted > len(rows) / 2 else "Calibration within tolerance (small sample)"
    )


def ratio_vs_outcome(paper_state):
    """Log risk:reward ratio vs actual outcome for future MIN_RATIO tuning."""
    common.guard.check("strategy_health")
    closed = [c for c in paper_state.get("closed", [])
              if _is_valid(c) and str(c.get("entry_date", "")) >= FORWARD_START]

    rows = []
    for c in closed:
        ra = c.get("risk_assessment") or {}
        ratio = ra.get("ratio")
        risk_rs = ra.get("risk_rs", 0)
        pnl = _pnl(c)
        if ratio is not None:
            rows.append(dict(id=c.get("id", ""), ratio=ratio, risk_rs=risk_rs, pnl_rs=pnl, won=pnl > 0))

    if not rows:
        return dict(rows=[], note="No trades with risk assessment yet")

    winners = [r for r in rows if r["won"]]
    losers = [r for r in rows if not r["won"]]
    return dict(
        rows=rows,
        total=len(rows),
        winners=len(winners),
        losers=len(losers),
        avg_winner_ratio=round(sum(r["ratio"] for r in winners) / len(winners), 2) if winners else None,
        avg_loser_ratio=round(sum(r["ratio"] for r in losers) / len(losers), 2) if losers else None,
        note="Collect 30+ trades before tuning MIN_RATIO"
    )


def gate_effectiveness(paper_state):
    """Which gates would have saved money if enforced (retrospective on closed trades)."""
    common.guard.check("strategy_health")
    import risk_assessment as RA

    closed = [c for c in paper_state.get("closed", [])
              if _is_valid(c) and str(c.get("entry_date", "")) >= FORWARD_START]
    opened = paper_state.get("open", [])

    gate_stats = {}
    for i, c in enumerate(closed):
        a = RA.assess(c, open_trades=opened, closed_trades=closed[:i], all_trades=closed[:i + 1])
        pnl = _pnl(c)
        for g in a["gates"]:
            gn = g["gate"]
            gs = gate_stats.setdefault(gn, dict(gate=gn, would_reject=0, saved_rs=0, missed_profit_rs=0, total=0))
            gs["total"] += 1
            if g["status"] == "FAIL":
                gs["would_reject"] += 1
                if pnl < 0:
                    gs["saved_rs"] += abs(pnl)
                else:
                    gs["missed_profit_rs"] += pnl

    result = sorted(gate_stats.values(), key=lambda g: -g["saved_rs"])
    for g in result:
        g["net_value_rs"] = g["saved_rs"] - g["missed_profit_rs"]
    return result


def full_health(paper_state):
    """Combined health report."""
    return dict(
        strategies=strategy_report(paper_state),
        calibration=probability_calibration(paper_state),
        ratio_tuning=ratio_vs_outcome(paper_state),
        gate_effectiveness=gate_effectiveness(paper_state),
    )
