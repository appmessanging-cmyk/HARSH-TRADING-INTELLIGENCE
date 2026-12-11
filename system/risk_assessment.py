"""System-wide risk assessment layer (H-58, extended H-59). Every paper trade gets a risk score.
User, 11-Dec-2026: "make a great risk assessment layer which is really work"
User, 11-Dec-2026: "sab fix kro automatically Baaki 8 lapses"

13 gates, applied to every trade regardless of strategy:

ORIGINAL 5 (H-58):
1. RISK AT STOP — rupee risk if stop hits (or worst-case for no-stop trades)
2. REWARD-TO-RISK RATIO — probable_profit / risk >= MIN_RATIO (0.35)
3. MAX RISK PER TRADE — no trade may risk more than Rs 15,000
4. RISK AS % OF CAPITAL — single-trade risk < 1% of capital
5. PORTFOLIO HEAT — total open risk < 5% of capital

NEW 8 (H-59):
6.  POSITION SIZING — recommended qty based on risk budget (advisory)
7.  CONCENTRATION — max 3 same-direction trades per underlying per day
8.  DRAWDOWN CIRCUIT BREAKER — halt new trades after cumulative closed loss > 3% of capital
9.  STRATEGY KILL SWITCH — halt a strategy after 3 consecutive losses
10. MAX OPEN TRADES — cap at 8 concurrent positions
11. THETA DECAY — warn on bought options held > 5 days without stop (premium rot)
12. SLIPPAGE ESTIMATE — add 0.5% slippage to expected cost
13. PROBABILITY REALITY CHECK — flag strategies whose actual win rate deviates > 20pp from claimed

READ-ONLY: labels trades, does not block paper engine (forward test integrity).
Nothing is approved for real money."""
import common

COST = 200.0
CAPITAL = lambda: common.CFG.get("capital_rs", 2500000)
_risk = lambda: (common.CFG.get("risk") or {})

PER_TRADE_RS = lambda: CAPITAL() * _risk().get("risk_per_trade_pct", 1) / 100
MIN_RATIO = 0.35
MAX_RISK_RS = lambda: min(PER_TRADE_RS(), 15000)
MAX_RISK_PCT = lambda: _risk().get("risk_per_trade_pct", 1.0) / 100
MAX_HEAT_PCT = lambda: _risk().get("max_capital_at_risk_pct", 5.0) / 100

MAX_CONCENTRATION = 3
DD_HALT_PCT = 3.0
CONSEC_LOSS_KILL = 3
MAX_OPEN = 8
THETA_WARN_DAYS = 5
SLIPPAGE_PCT = 0.5


def risk_at_stop(t):
    """Rupee risk if the stop is hit, or the worst-case loss for trades without a stop."""
    if t.get("legs"):
        ml = t.get("max_loss_rs")
        if ml is not None:
            return float(ml), "spread max loss"
        debit = t.get("debit_rs")
        if debit is not None:
            return float(debit) + COST, "spread debit + cost"
        return float(PER_TRADE_RS()), "spread: max loss unknown, assumed 1% of capital"

    entry = t.get("entry")
    stop = t.get("stop")
    qty = t.get("qty", 0)
    side = t.get("side", "BUY")

    if not entry or not qty:
        return float(PER_TRADE_RS()), "no entry or qty: assumed 1% of capital"

    if stop:
        if side == "BUY":
            r = (entry - stop) * qty + COST
        else:
            r = (stop - entry) * qty + COST
        return round(r, 2), "loss at stop + Rs 200 cost"

    is_equity = "EQ" in str(t.get("instrument_key", ""))

    if side == "BUY" and is_equity:
        r = entry * qty * 0.10 + COST
        return round(r, 2), "equity without stop: assumed 10%% drawdown (Rs %s)" % format(int(r), ",")

    if side == "BUY":
        r = entry * qty + COST
        return round(r, 2), "full premium (no stop, bought option)"

    return float(PER_TRADE_RS()), "sold option, no stop: assumed 1%% of capital (Rs %s)" % format(int(PER_TRADE_RS()), ",")


def reward_at_target(t):
    """Rupee reward if the target is hit."""
    entry = t.get("entry")
    target = t.get("target")
    qty = t.get("qty", 0)
    side = t.get("side", "BUY")

    if not entry or not target or not qty:
        return None, "no target defined"

    if side == "BUY":
        r = (target - entry) * qty - COST
    else:
        r = (entry - target) * qty - COST
    return round(r, 2), "profit at target - Rs 200 cost"


def recommended_qty(t, risk_budget=None):
    """Gate 6: position size from risk budget. Returns (qty, basis)."""
    if risk_budget is None:
        risk_budget = MAX_RISK_RS()
    entry = t.get("entry")
    stop = t.get("stop")
    qty = t.get("qty", 0)
    lot = t.get("lot", qty) or qty
    side = t.get("side", "BUY")
    if not entry or not lot:
        return qty, "cannot size: missing entry or lot"
    if stop:
        risk_per_unit = abs(entry - stop) if side == "BUY" else abs(stop - entry)
        if risk_per_unit <= 0:
            return qty, "stop == entry"
        raw = (risk_budget - COST) / risk_per_unit
        sized = max(lot, int(raw / lot) * lot)
        return sized, "risk-sized %d units (Rs %s budget / Rs %.1f per unit)" % (sized, format(int(risk_budget), ","), risk_per_unit)
    return qty, "no stop: cannot risk-size, using strategy qty"


def _underlying(t):
    sym = t.get("symbol", "")
    return sym.split()[0] if sym else t.get("instrument_key", "").split("|")[0]


def _direction(t):
    s = t.get("side", "BUY")
    sym = t.get("symbol", "")
    if s == "BUY" and ("PE" in sym or "PUT" in sym):
        return -1
    if s == "SELL" and ("CE" in sym or "CALL" in sym):
        return -1
    return 1


def assess(t, open_trades=None, closed_trades=None, all_trades=None):
    """Full risk assessment for one trade. Returns a dict with risk, reward, ratio, gates, verdict.
    closed_trades: list of closed trades for drawdown/kill-switch checks.
    all_trades: all trades (open+closed) for concentration check."""
    common.guard.check("risk_assessment")

    risk_rs, risk_basis = risk_at_stop(t)
    reward_rs, reward_basis = reward_at_target(t)
    ep = t.get("exp_profit") or {}
    prob_rs = ep.get("rs")

    ratio = round(prob_rs / risk_rs, 3) if (prob_rs and risk_rs and risk_rs > 0) else None
    ratio_basis = "probable profit / risk at stop" if ratio else "cannot compute (missing probable profit or risk)"

    capital = CAPITAL()
    risk_pct = round(risk_rs / capital * 100, 3) if capital else None

    # Gate 1: risk known
    g_known = dict(gate="risk_known", status="PASS" if risk_rs > 0 else "FAIL",
                   detail="risk Rs %s (%s)" % (format(int(risk_rs), ","), risk_basis))

    # Gate 2: ratio check
    if ratio is not None:
        g_ratio = dict(gate="profit_to_risk_ratio", status="PASS" if ratio >= MIN_RATIO else "FAIL",
                       value=ratio, min=MIN_RATIO,
                       detail="ratio %.2f %s minimum %.2f (Rs %s probable / Rs %s risk)" % (
                           ratio, ">=" if ratio >= MIN_RATIO else "<", MIN_RATIO,
                           format(prob_rs, ",") if prob_rs else "?",
                           format(int(risk_rs), ",")))
    else:
        g_ratio = dict(gate="profit_to_risk_ratio", status="SKIP", value=None, min=MIN_RATIO,
                       detail="cannot check: probable profit not available")

    # Gate 3: max risk per trade
    max_r = MAX_RISK_RS()
    g_max = dict(gate="max_risk_per_trade", status="PASS" if risk_rs <= max_r else "FAIL",
                 value=int(risk_rs), max=int(max_r),
                 detail="risk Rs %s %s Rs %s cap" % (format(int(risk_rs), ","), "<=" if risk_rs <= max_r else ">", format(int(max_r), ",")))

    # Gate 4: risk as % of capital
    max_pct = MAX_RISK_PCT()
    if risk_pct is not None:
        g_pct = dict(gate="risk_pct_of_capital", status="PASS" if risk_pct / 100 <= max_pct else "FAIL",
                     value=risk_pct, max=round(max_pct * 100, 2),
                     detail="%.2f%% of Rs %s capital %s %.1f%% limit" % (
                         risk_pct, format(capital, ","), "<=" if risk_pct / 100 <= max_pct else ">", max_pct * 100))
    else:
        g_pct = dict(gate="risk_pct_of_capital", status="SKIP", detail="capital unknown")

    # Gate 5: portfolio heat
    if open_trades is not None:
        total_risk = sum(risk_at_stop(o)[0] for o in open_trades)
        heat_pct = round(total_risk / capital * 100, 2) if capital else None
        max_heat = MAX_HEAT_PCT()
        if heat_pct is not None:
            g_heat = dict(gate="portfolio_heat", status="PASS" if heat_pct / 100 <= max_heat else "WARN",
                          value=heat_pct, max=round(max_heat * 100, 2), total_risk_rs=int(total_risk),
                          detail="total open risk Rs %s (%.1f%% of capital) %s %.0f%% limit" % (
                              format(int(total_risk), ","), heat_pct, "<=" if heat_pct / 100 <= max_heat else ">", max_heat * 100))
        else:
            g_heat = dict(gate="portfolio_heat", status="SKIP", detail="capital unknown")
    else:
        g_heat = dict(gate="portfolio_heat", status="SKIP", detail="open trades not provided")

    # Gate 6: position sizing (advisory — WARN only, never FAIL)
    rec_qty, rec_basis = recommended_qty(t)
    actual_qty = t.get("qty", 0)
    if rec_qty and actual_qty and rec_qty < actual_qty * 0.5:
        g_sizing = dict(gate="position_sizing", status="WARN", recommended_qty=rec_qty, actual_qty=actual_qty,
                        detail="oversized: %d qty vs %d recommended (%s)" % (actual_qty, rec_qty, rec_basis))
    else:
        g_sizing = dict(gate="position_sizing", status="PASS", recommended_qty=rec_qty, actual_qty=actual_qty,
                        detail="qty %d, recommended %d (%s)" % (actual_qty, rec_qty, rec_basis))

    # Gate 7: concentration — max same-direction trades per underlying
    u = _underlying(t)
    d = _direction(t)
    if all_trades is not None and u:
        same = [x for x in all_trades if _underlying(x) == u and _direction(x) == d
                and x.get("entry_date") == t.get("entry_date") and x.get("hash") != t.get("hash")]
        count = len(same) + 1
        g_conc = dict(gate="concentration", status="FAIL" if count > MAX_CONCENTRATION else "PASS",
                      value=count, max=MAX_CONCENTRATION,
                      detail="%d same-direction %s trades on %s %s %d limit" % (
                          count, u, t.get("entry_date", "?"), "<=" if count <= MAX_CONCENTRATION else ">", MAX_CONCENTRATION))
    else:
        g_conc = dict(gate="concentration", status="SKIP", detail="trade list not provided")

    # Gate 8: drawdown circuit breaker
    if closed_trades is not None:
        cum_pnl = sum(c.get("exit", {}).get("pnl_rs", 0) for c in closed_trades if not c.get("exit", {}).get("void") and not c.get("manual"))
        dd_pct = abs(min(cum_pnl, 0)) / capital * 100 if capital else 0
        g_dd = dict(gate="drawdown_breaker", status="FAIL" if dd_pct >= DD_HALT_PCT else "PASS",
                    cum_pnl_rs=int(cum_pnl), dd_pct=round(dd_pct, 2), halt_pct=DD_HALT_PCT,
                    detail="cumulative P&L Rs %s (%.1f%% DD) %s %.0f%% halt" % (
                        format(int(cum_pnl), ","), dd_pct, "<" if dd_pct < DD_HALT_PCT else ">=", DD_HALT_PCT))
    else:
        g_dd = dict(gate="drawdown_breaker", status="SKIP", detail="closed trades not provided")

    # Gate 9: strategy kill switch — 3 consecutive losses
    strat_id = t.get("id", "")
    if closed_trades is not None and strat_id:
        strat_closed = sorted(
            [c for c in closed_trades if c.get("id") == strat_id and not c.get("exit", {}).get("void") and not c.get("manual")],
            key=lambda c: c.get("exit", {}).get("exit_time", ""))
        consec = 0
        for c in reversed(strat_closed):
            if c.get("exit", {}).get("pnl_rs", 0) <= 0:
                consec += 1
            else:
                break
        g_kill = dict(gate="strategy_kill_switch", status="FAIL" if consec >= CONSEC_LOSS_KILL else "PASS",
                      consecutive_losses=consec, kill_after=CONSEC_LOSS_KILL,
                      detail="%s has %d consecutive loss(es) %s %d kill threshold" % (
                          strat_id, consec, ">=" if consec >= CONSEC_LOSS_KILL else "<", CONSEC_LOSS_KILL))
    else:
        g_kill = dict(gate="strategy_kill_switch", status="SKIP", detail="no closed trades or strategy id")

    # Gate 10: max open trades
    if open_trades is not None:
        n_open = len(open_trades)
        g_maxopen = dict(gate="max_open_trades", status="FAIL" if n_open > MAX_OPEN else "PASS",
                         value=n_open, max=MAX_OPEN,
                         detail="%d open trades %s %d limit" % (n_open, "<=" if n_open <= MAX_OPEN else ">", MAX_OPEN))
    else:
        g_maxopen = dict(gate="max_open_trades", status="SKIP", detail="open trades not provided")

    # Gate 11: theta decay warning (bought options held too long)
    g_theta = dict(gate="theta_decay", status="SKIP", detail="not a bought option or no entry date")
    if t.get("side") == "BUY" and "FO" in str(t.get("instrument_key", "")):
        entry_date = t.get("entry_date", "")
        if entry_date and not t.get("stop"):
            try:
                import pandas as pd
                days = (pd.Timestamp.now(tz="Asia/Kolkata").normalize() - pd.Timestamp(entry_date[:10])).days
                if days > THETA_WARN_DAYS:
                    g_theta = dict(gate="theta_decay", status="WARN", days_held=days, warn_after=THETA_WARN_DAYS,
                                   detail="bought option held %d days without stop (theta rot), warn after %d" % (days, THETA_WARN_DAYS))
                else:
                    g_theta = dict(gate="theta_decay", status="PASS", days_held=days, warn_after=THETA_WARN_DAYS,
                                   detail="bought option held %d days, OK (< %d)" % (days, THETA_WARN_DAYS))
            except Exception:
                pass

    # Gate 12: slippage estimate
    entry = t.get("entry", 0)
    qty = t.get("qty", 0)
    slip_rs = round(entry * qty * SLIPPAGE_PCT / 100, 2) if entry and qty else 0
    effective_ratio = round(prob_rs / (risk_rs + slip_rs), 3) if (prob_rs and risk_rs and (risk_rs + slip_rs) > 0) else ratio
    g_slip = dict(gate="slippage_estimate", status="WARN" if (effective_ratio is not None and ratio is not None and effective_ratio < MIN_RATIO and ratio >= MIN_RATIO) else "PASS",
                  slippage_rs=int(slip_rs), slippage_pct=SLIPPAGE_PCT, effective_ratio=effective_ratio,
                  detail="estimated slippage Rs %s (%.1f%%), effective ratio %.2f" % (format(int(slip_rs), ","), SLIPPAGE_PCT, effective_ratio or 0))

    # Gate 13: probability reality check
    g_prob = dict(gate="probability_check", status="SKIP", detail="no closed trades or probability data")
    prob_pct = t.get("prob_pct", 0)
    if closed_trades is not None and strat_id and prob_pct:
        strat_cl = [c for c in closed_trades if c.get("id") == strat_id and not c.get("exit", {}).get("void") and not c.get("manual")]
        if len(strat_cl) >= 3:
            actual_win = sum(1 for c in strat_cl if c.get("exit", {}).get("pnl_rs", 0) > 0) / len(strat_cl) * 100
            drift = actual_win - prob_pct
            if abs(drift) > 20:
                g_prob = dict(gate="probability_check", status="FAIL", claimed_pct=prob_pct, actual_pct=round(actual_win, 1),
                              drift_pp=round(drift, 1), trades_counted=len(strat_cl),
                              detail="claimed %.0f%% win but actual %.0f%% (%+.0fpp drift, %d trades)" % (prob_pct, actual_win, drift, len(strat_cl)))
            else:
                g_prob = dict(gate="probability_check", status="PASS", claimed_pct=prob_pct, actual_pct=round(actual_win, 1),
                              drift_pp=round(drift, 1), trades_counted=len(strat_cl),
                              detail="claimed %.0f%% win, actual %.0f%% (%+.0fpp, %d trades)" % (prob_pct, actual_win, drift, len(strat_cl)))

    gates = [g_known, g_ratio, g_max, g_pct, g_heat, g_sizing, g_conc, g_dd, g_kill, g_maxopen, g_theta, g_slip, g_prob]
    fails = [g for g in gates if g["status"] == "FAIL"]
    warns = [g for g in gates if g["status"] == "WARN"]

    if fails:
        verdict = "REJECT"
        reasons = [g["gate"] + ": " + g["detail"] for g in fails]
    elif warns:
        verdict = "CAUTION"
        reasons = [g["gate"] + ": " + g["detail"] for g in warns]
    else:
        verdict = "ACCEPT"
        reasons = []

    return dict(
        risk_rs=int(risk_rs), risk_basis=risk_basis,
        reward_rs=int(reward_rs) if reward_rs else None, reward_basis=reward_basis,
        probable_profit_rs=prob_rs,
        ratio=ratio, ratio_basis=ratio_basis,
        risk_pct=risk_pct,
        recommended_qty=rec_qty,
        slippage_rs=int(slip_rs),
        gates=gates,
        verdict=verdict, reasons=reasons
    )


def assess_all(trades, open_trades=None, closed_trades=None):
    """Assess every trade and return a dict keyed by hash."""
    cl = closed_trades
    if cl is None:
        cl = [t for t in trades if t.get("exit") and not t.get("exit", {}).get("void")]
    out = {}
    for t in trades:
        h = t.get("hash")
        if not h:
            continue
        out[h] = assess(t, open_trades, closed_trades=cl, all_trades=trades)
    return out


def summary(assessments):
    """Portfolio-level risk summary from assess_all output."""
    if not assessments:
        return {}
    vals = list(assessments.values())
    n = len(vals)
    accepts = sum(1 for v in vals if v["verdict"] == "ACCEPT")
    rejects = sum(1 for v in vals if v["verdict"] == "REJECT")
    cautions = sum(1 for v in vals if v["verdict"] == "CAUTION")
    total_risk = sum(v["risk_rs"] for v in vals)
    ratios = [v["ratio"] for v in vals if v["ratio"] is not None]
    fail_counts = {}
    for v in vals:
        for g in v["gates"]:
            if g["status"] == "FAIL":
                fail_counts[g["gate"]] = fail_counts.get(g["gate"], 0) + 1

    return dict(
        trades=n, accept=accepts, reject=rejects, caution=cautions,
        total_risk_rs=int(total_risk),
        total_risk_pct=round(total_risk / CAPITAL() * 100, 2) if CAPITAL() else None,
        avg_ratio=round(sum(ratios) / len(ratios), 3) if ratios else None,
        min_ratio=round(min(ratios), 3) if ratios else None,
        max_risk_rs=max(v["risk_rs"] for v in vals) if vals else 0,
        total_slippage_rs=sum(v.get("slippage_rs", 0) for v in vals),
        fail_counts=fail_counts,
        thresholds=dict(min_ratio=MIN_RATIO, max_risk_rs=int(MAX_RISK_RS()),
                        max_risk_pct=round(MAX_RISK_PCT() * 100, 2),
                        max_heat_pct=round(MAX_HEAT_PCT() * 100, 2),
                        max_concentration=MAX_CONCENTRATION,
                        dd_halt_pct=DD_HALT_PCT,
                        consec_loss_kill=CONSEC_LOSS_KILL,
                        max_open=MAX_OPEN,
                        theta_warn_days=THETA_WARN_DAYS,
                        slippage_pct=SLIPPAGE_PCT)
    )


def label(ra):
    """Short human-readable label for the app."""
    if not ra:
        return "risk not assessed"
    v = ra["verdict"]
    if v == "ACCEPT":
        return "risk OK (Rs %s, ratio %.2f)" % (format(ra["risk_rs"], ","), ra["ratio"] or 0)
    tag = "HIGH RISK" if v == "REJECT" else "CAUTION"
    parts = [tag]
    for r in ra.get("reasons", [])[:2]:
        parts.append(r.split(":")[0])
    return " — ".join(parts) + " (Rs %s risk)" % format(ra["risk_rs"], ",")
