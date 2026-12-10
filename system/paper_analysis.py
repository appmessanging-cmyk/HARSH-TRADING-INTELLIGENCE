"""Detailed paper-trading result analysis (user request 10-Dec-2026: "detailed result analysis ... how our site can work better and implement
strategy in real life better using paper trading"). Pure read of paper_state (no ledger change). Recomputed on every paper run and shown in the
app's Net P&L breakdown. Forward-only evidence: trades from the forward start (guard.FORWARD_START) count; manual / reconstructed / void trades
are shown but kept out of the readiness numbers."""
import math, os, json
import numpy as np, pandas as pd
import common

RISK_BUDGET_PCT = (common.CFG.get("risk") or {}).get("risk_per_trade_pct", 1)
CAPITAL = common.CFG.get("capital_rs", 2500000)

def wilson(k, n, z=1.96):
    if not n: return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - h) / d * 100, 1), round((c + h) / d * 100, 1))

def _paper_only(a):
    """Why a strategy stays paper-only whatever its paper record (labels from the strategy card and the H-55 Rs 1,400 rule)."""
    if not a: return None
    ev = str(a.get("evidence") or "").upper(); r = []
    if ev == "REJECTED": r.append("high crash risk")
    if ev == "NOT TRADABLE" or a.get("status") == "NOT TRADABLE": r.append("cannot be traded on NSE")
    g = (a.get("exp_profit") or {}).get("gate")
    if g and g != "EXECUTE": r.append("below the minimum probable profit" if g == "BELOW" else "probable profit not confirmed")
    return ", ".join(r) or None

def _sgn(t): return 1 if t.get("side") == "BUY" else -1

def analyse(st):
    F = common.guard.FORWARD_START
    common.guard.assert_forward_only(F, "paper readiness")          # CLAUDE.md rule 9: forward ledger only
    C = [c for c in st.get("closed", []) if not c["exit"].get("void") and str(c.get("entry_date", "")) >= F]
    O = [o for o in st.get("open", []) if str(o.get("entry_date", "")) >= F]
    try: SIG = {a["id"]: a for a in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "signals.json"))).get("all_strategies", [])}
    except Exception: SIG = {}
    rule = [c for c in C if not c.get("manual") and not c.get("reconstructed")]
    budget = CAPITAL * RISK_BUDGET_PCT / 100
    # 1. exit reasons
    er = {}
    for c in C:
        r = c["exit"]["reason"]; k = "target" if r.startswith("target") else "stop-loss" if r.startswith("stop") else "expiry" if r.startswith("expiry") else "time limit" if r.startswith("time") else "other"
        g = er.setdefault(k, dict(n=0, pnl_rs=0)); g["n"] += 1; g["pnl_rs"] += c["exit"]["pnl_rs"]
    # 2. same-day (correlated) entries
    days = {}
    for t in C + O:
        d = days.setdefault(t["entry_date"], dict(n=0, pnl_rs=0, ids=[])); d["n"] += 1; d["pnl_rs"] += (t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs", 0)); d["ids"].append(t["id"])
    worst_day = min(days.items(), key=lambda kv: kv[1]["pnl_rs"]) if days else None
    # 3. entry slippage vs the signal price (Rs, + = paid worse than the signal)
    sl = []
    for t in C + O:
        if t.get("signal_price") and t.get("entry") and not t.get("legs"):
            sl.append(dict(id=t["id"], rs=round((t["entry"] - t["signal_price"]) * _sgn(t) * t["qty"]), pct=round((t["entry"] / t["signal_price"] - 1) * 100 * _sgn(t), 2)))
    # 4. risk per trade at the stop (sizing)
    risk = []
    for t in C + O:
        if t.get("stop") and not t.get("legs"): risk.append(dict(id=t["id"], rs=round(abs(t["entry"] - t["stop"]) * t["qty"])))
        elif t.get("side") == "SELL" and not t.get("stop"): risk.append(dict(id=t["id"], rs=None, note="no stop (sold option)"))
    rr = [r["rs"] for r in risk if r.get("rs")]
    # 5. how deep winners went before winning (MAE) - stop placement check
    mae = [dict(id=c["id"], pnl_rs=c["exit"]["pnl_rs"], worst_rs=c["exit"].get("worst_open_rs")) for c in C if c["exit"]["pnl_rs"] > 0 and c["exit"].get("worst_open_rs") is not None]
    # 6. why open options moved (sum of the Black-Scholes split)
    why = dict(move_rs=0, time_rs=0, iv_rs=0)
    for o in O:
        w = o.get("why") or {}
        for k in why: why[k] += w.get(k) or 0
    # 7. capital use by segment
    seg = {}
    for o in O:
        k = "Swing shares" if str(o.get("symbol", "")).endswith(" EQ") else (o.get("segment") or "?") + (" sold options" if o["side"] == "SELL" else " bought options")
        g = seg.setdefault(k, dict(n=0, capital_rs=0, open_pnl_rs=0)); g["n"] += 1; g["capital_rs"] += o.get("capital_rs") or 0; g["open_pnl_rs"] += o.get("open_pnl_rs", 0)
    capt = sum(g["capital_rs"] for g in seg.values()) or 1
    # 8. missed signals
    sk = st.get("skips") or []; miss = {}
    for s in sk:
        r = s.get("reason", ""); k = ("signal confirmed after options stopped trading" if "after" in r and ("3:30" in r or "stopped trading" in r) else "no live quote / contract" if "quote" in r or "contract" in r or "price" in r else "spread leg not placed" if "spread" in r or "parent" in r else "other")
        miss[k] = miss.get(k, 0) + 1
    # 9. readiness per strategy (forward rule trades only)
    ready = []
    for sid, v in (st.get("scorecard") or {}).items():
        mine = [c for c in rule if c["id"] == sid]
        if not mine and not v.get("open"): continue
        n = len(mine); w = sum(1 for c in mine if c["exit"]["pnl_rs"] > 0); lo, hi = wilson(w, n); hw = v.get("history_win")
        worst = min([c["exit"]["pnl_rs"] for c in mine] or [0]); pnl = sum(c["exit"]["pnl_rs"] for c in mine)
        checks = dict(trades=n >= 30, history_in_range=(hw is not None and lo is not None and lo <= hw <= hi), profit=pnl > 0, worst_within_budget=worst >= -budget)
        po = _paper_only(SIG.get(sid))
        status = ("collecting data (%d of 30 trades)" % n) if n < 30 else (("meets the paper checks" if po else "on track") if all(checks.values()) else "off track: " + ", ".join(k for k, ok in checks.items() if not ok))
        if po: status += "; paper only: " + po
        ready.append(dict(id=sid, paper_only=po, trades=n, open=v.get("open", 0), wins=w, win_pct=round(w / n * 100, 1) if n else None, win_ci95=[lo, hi], history_win=hw, pnl_rs=int(pnl), worst_rs=int(worst), checks=checks, status=status))
    sm = [c for c in rule if str(c["id"]).startswith("S-")]; so = [o for o in O if str(o["id"]).startswith("S-")]
    if sm or so:        # stock 1:2 plans are one method across many stocks: judged together
        n = len(sm); w = sum(1 for c in sm if c["exit"]["pnl_rs"] > 0); lo, hi = wilson(w, n); hp = [c.get("prob_pct") for c in sm + so if c.get("prob_pct") is not None]
        hw = round(float(np.mean(hp)), 1) if hp else None; worst = min([c["exit"]["pnl_rs"] for c in sm] or [0]); pnl = sum(c["exit"]["pnl_rs"] for c in sm)
        checks = dict(trades=n >= 30, history_in_range=(hw is not None and lo is not None and lo <= hw <= hi), profit=pnl > 0, worst_within_budget=worst >= -budget)
        ready.append(dict(id="Stock 1:2 plans", trades=n, open=len(so), wins=w, win_pct=round(w / n * 100, 1) if n else None, win_ci95=[lo, hi], history_win=hw, pnl_rs=int(pnl), worst_rs=int(worst), checks=checks,
                          status=("collecting data (%d of 30 trades)" % n) if n < 30 else ("on track" if all(checks.values()) else "off track: " + ", ".join(k for k, ok in checks.items() if not ok))))
    ready.sort(key=lambda r: (-r["trades"], r["id"]))
    # 10. plain-language lessons (each one is computed from the numbers above, never typed by hand)
    L = []
    if er.get("stop-loss") and er.get("target"):
        L.append("Stops: %d trades hit the stop-loss for %s; %d hit the target for %s." % (er["stop-loss"]["n"], f'{er["stop-loss"]["pnl_rs"]:+,}', er["target"]["n"], f'{er["target"]["pnl_rs"]:+,}'))
    if worst_day and worst_day[1]["n"] >= 2 and worst_day[1]["pnl_rs"] < 0:
        L.append("Correlation: %d trades entered on %s (%s) lost %s together. One market move hits every rule that fires on the same day; a daily risk limit across rules would cap this." % (worst_day[1]["n"], worst_day[0], ", ".join(sorted(set(worst_day[1]["ids"]))), f'{worst_day[1]["pnl_rs"]:+,}'))
    if sl:
        tot = sum(s["rs"] for s in sl); L.append("Entry price vs signal price: %s in total over %d trades (%s per trade). %s" % (f'{tot:+,}', len(sl), f'{round(tot / len(sl)):+,}', "Fills were worse than the signal: use limit orders near the signal price." if tot > 0 else "Fills were on average not worse than the signal."))
    if len(rr) >= 2 and max(rr) > 2 * min(rr):
        a = max(risk, key=lambda r: r.get("rs") or 0); b = min((r for r in risk if r.get("rs")), key=lambda r: r["rs"])
        L.append("Sizing: risk at the stop ranges from %s (%s) to %s (%s) per trade because the size is fixed (1 lot, or a fixed number of shares). Equal-risk sizing (same rupees at the stop) would stop one trade from dominating." % (f'{b["rs"]:,}', b["id"], f'{a["rs"]:,}', a["id"]))
    over = [r for r in risk if r.get("rs") and r["rs"] > budget]
    if over: L.append("Risk budget (%s%% of %s = %s per trade) is exceeded by: %s." % (RISK_BUDGET_PCT, f"{CAPITAL:,}", f"{round(budget):,}", ", ".join("%s %s" % (r["id"], f'{r["rs"]:,}') for r in over)))
    if mae:
        m = min(mae, key=lambda x: x["worst_rs"]); L.append("Winners also went against us first: %s was at %s at its worst before closing at %s. A stop tighter than that would have turned this winner into a loss, so check these numbers before tightening any stop." % (m["id"], f'{m["worst_rs"]:,}', f'{m["pnl_rs"]:+,}'))
    if O and (why["iv_rs"] + why["time_rs"]) < 0 and abs(why["iv_rs"] + why["time_rs"]) > abs(why["move_rs"]):
        L.append("Open options: time decay (%s) and volatility (%s) moved them more than the market did (%s). Bought options need a quick move." % (f'{round(why["time_rs"]):+,}', f'{round(why["iv_rs"]):+,}', f'{round(why["move_rs"]):+,}'))
    big = max(seg.items(), key=lambda kv: kv[1]["capital_rs"]) if seg else None
    if big and big[1]["capital_rs"] / capt > 0.5:
        L.append("Capital: %s use %d%% of the money in use (%s), so the return %% of the whole book mostly measures them." % (big[0], round(big[1]["capital_rs"] / capt * 100), f'{int(big[1]["capital_rs"]):,}'))
    ss = (st.get("shadow_spreads") or {}).get("summary") or {}
    if ss.get("trades"): L.append("Spreads: the +0.80 trades as spreads would have made %s vs %s as single options (%d trades, shadow)." % (f'{ss.get("spread_rs", 0):+,}', f'{ss.get("naked_rs", 0):+,}', ss["trades"]))
    if miss: L.append("Missed: %d signals were not paper-traded (%s)." % (sum(miss.values()), ", ".join("%s %d" % kv for kv in miss.items())))
    n30 = sum(1 for r in ready if r["trades"] >= 30)
    L.append("Readiness: %d of %d strategies have 30 forward trades; no strategy can be judged yet. Paper only, nothing is approved for real money." % (n30, len(ready)) if not n30 else "Readiness: %d strategies have 30+ forward trades. Paper only, nothing is approved for real money." % n30)
    return dict(exit_reasons=er, days=dict(sorted(days.items())), worst_day=dict(date=worst_day[0], **worst_day[1]) if worst_day else None, slippage=sl, risk=risk, risk_budget_rs=round(budget),
                mae=mae, why_open=why, capital=seg, missed=miss, readiness=ready, lessons=L,
                note="Computed from the paper ledger on every run. Small samples: these are observations to check, not proven rules.")
