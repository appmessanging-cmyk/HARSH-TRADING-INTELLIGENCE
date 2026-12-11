"""System-wide risk assessment layer (H-2026-12-11-58). Every paper trade gets a risk score BEFORE it is taken.
User, 11-Dec-2026: "make a great risk assessment layer which is really work" — the min-profit gate (H-55) checks
absolute expected profit but not the RISK taken for that profit. A trade can pass the ₹1,400 gate while risking ₹20,000.

Five checks, applied to every trade regardless of strategy:

1. RISK AT STOP (what you actually lose if the stop hits):
   - BUY with stop:  (entry − stop) × qty + cost
   - SELL with stop:  (stop − entry) × qty + cost
   - BUY without stop (bought option): full premium = entry × qty + cost  (maximum loss)
   - SELL without stop (sold option): assumed = PER_TRADE cap from config (₹25,000)
   - Spread: max_loss_rs field, or the debit paid

2. REWARD-TO-RISK RATIO: probable_profit / risk_at_stop must be ≥ MIN_RATIO (0.35)
   A ratio of 0.20 means you risk ₹5 for every ₹1 of expected return — not worth it.

3. MAX RISK PER TRADE: no single trade may risk more than MAX_RISK_RS (₹15,000)
   Prevents outsized losses from any one position.

4. RISK AS % OF CAPITAL: single-trade risk must stay under MAX_RISK_PCT of capital (1%)

5. PORTFOLIO HEAT: total risk of all open trades must stay under MAX_HEAT_PCT of capital (5%)

Output: a risk_assessment dict on every trade: risk_rs, reward_rs, ratio, gates (each pass/fail),
        overall verdict (ACCEPT / REJECT with reasons).

This is a READ-ONLY assessment: it labels trades but does not block the paper engine (the forward test
needs all trades). The app shows the label; shadow_exec and future real execution respect it.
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


def assess(t, open_trades=None):
    """Full risk assessment for one trade. Returns a dict with risk, reward, ratio, gates, verdict."""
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

    gates = [g_known, g_ratio, g_max, g_pct, g_heat]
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
        gates=gates,
        verdict=verdict, reasons=reasons
    )


def assess_all(trades, open_trades=None):
    """Assess every trade and return a dict keyed by hash."""
    out = {}
    for t in trades:
        h = t.get("hash")
        if not h:
            continue
        out[h] = assess(t, open_trades)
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
        fail_counts=fail_counts,
        thresholds=dict(min_ratio=MIN_RATIO, max_risk_rs=int(MAX_RISK_RS()),
                        max_risk_pct=round(MAX_RISK_PCT() * 100, 2),
                        max_heat_pct=round(MAX_HEAT_PCT() * 100, 2))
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
