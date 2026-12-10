"""Shadow execution rules (H-2026-12-10-56). User, 10-Dec-2026: "haan 1 2 3 shadow me banao" (after the paper-trade analysis).
Three ways to EXECUTE the same paper trades, tracked next to them. NOTHING here touches the ledger or the paper trades.
 1. Daily risk limit: the new risk at the stop entered on one day, all rules together, may not exceed 2% of capital (Rs 50,000).
    Trades are taken in entry-time order (same time: smaller risk first, then hash); a trade that would push the day over the cap is skipped. A trade with no stop counts as the
    full 1% per-trade budget (Rs 25,000); a spread counts its maximum loss.
 2. Equal-risk sizing: every trade with a stop is sized so the loss at the stop is Rs 10,000: lots = round(10,000 / loss per lot),
    0 lots = not taken. Trades with no stop and spreads keep the paper size. Rs 200 cost per trade, as in the paper engine.
 3. Limit order near the signal: limit = signal price +0.5% (buy) / -0.5% (sell). Paper fill inside the limit -> same fill. Otherwise
    filled at the limit if the 1-minute price reached it within 15 minutes of the paper entry (same day); else not filled (no trade).
The numbers are round values taken from the existing risk rule (1% per trade), fixed before any forward trade is counted, not fitted.
Counted for H-56 from 2026-12-11 (the next session); earlier trades are shown as illustration only (they were seen when the idea came up).
Limit-order results need minute data that disappears when a contract expires, so each decided result is frozen in
system/output/shadow_exec.json (kept in the cloud state)."""
import os, json
import pandas as pd
import common

OUT = common.SYS + "output/"; FILE = OUT + "shadow_exec.json"; COST = 200.0; H56_START = "2026-12-11"
CAPITAL = common.CFG.get("capital_rs", 2500000)
PER_TRADE = CAPITAL * (common.CFG.get("risk") or {}).get("risk_per_trade_pct", 1) / 100      # Rs 25,000
DAY_CAP = 2 * PER_TRADE                                                                     # Rs 50,000 (2% of capital)
EQ_RISK = 10000.0; LIM_PCT = 0.5; LIM_MIN = 15

def _sgn(t): return 1 if t.get("side") == "BUY" else -1
def _pnl(t): return t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs", 0) or 0
def _cost(t): return t.get("cost_rs", COST)

def risk_rs(t):
    """Loss at the stop for the paper size (None = no stop)."""
    if t.get("legs"): return t.get("max_loss_rs")
    if not t.get("stop"): return None
    return abs(t["entry"] - t["stop"]) * t["qty"]

def _order(t):
    """Entry time; trades entered at the same time take the smaller risk first (fits more trades under the cap), then the trade hash -
    fixed in advance so the result never depends on the open/closed list order (auditor, 10-Dec-2026)."""
    r = risk_rs(t); return (str(t.get("entry_time")), PER_TRADE if r is None else r, t.get("hash", ""))

GROUP_CAP = PER_TRADE          # H-57 is counted from the same date as H-56 (H56_START)

def direction(t):
    """+1 = gains if the market rises (bought call, sold put, bought shares), -1 = gains if it falls."""
    sym = str(t.get("symbol", "")).split(); typ = sym[-1] if sym else ""; buy = t.get("side") == "BUY"
    if typ == "CE": return 1 if buy else -1
    if typ == "PE": return -1 if buy else 1
    return 1 if buy else -1

def group_cap(T):
    """H-57 (user 10-Dec-2026, "ek market move sab rules ko ek saath maarta hai"): all trades entered on one day that win from the SAME market
    direction are one bet. Their combined risk at the stop (no stop = Rs 25,000) is capped at Rs 25,000 (the 1% budget of one trade); if the
    group is over the cap every trade in it is scaled down by the same factor (fractional size in the shadow; real orders would round lots)."""
    G = {}
    for t in T:
        r = risk_rs(t); G.setdefault((t["entry_date"], direction(t)), []).append((t, PER_TRADE if r is None else r))
    out = {}
    for (d, s), L in G.items():
        tot = sum(r for _, r in L); f = min(1.0, GROUP_CAP / tot) if tot else 1.0
        for t, r in L: out[t["hash"]] = dict(group="%s %s" % (d, "market up" if s > 0 else "market down"), group_trades=len(L), group_risk_rs=round(tot), scale=round(f, 3), rs=round(_pnl(t) * f))
    return out

def daily_limit(T):
    out = {}; used = {}
    for t in sorted(T, key=_order):
        d = t["entry_date"]; r = risk_rs(t); r = PER_TRADE if r is None else r
        ok = used.get(d, 0) + r <= DAY_CAP
        if ok: used[d] = used.get(d, 0) + r
        out[t["hash"]] = dict(taken=ok, risk_rs=round(r), day_risk_before_rs=round(used.get(d, 0) - (r if ok else 0)), rs=round(_pnl(t)) if ok else 0)
    return out

def equal_risk(t):
    r = risk_rs(t)
    if t.get("legs") or r is None: return dict(lots=None, qty=t["qty"], rs=round(_pnl(t)), note="no stop or spread: paper size kept")
    lot = t.get("lot") or 1; per_lot = r / t["qty"] * lot
    lots = int(round(EQ_RISK / per_lot)) if per_lot else 0
    if lots < 1: return dict(lots=0, qty=0, rs=0, risk_per_lot_rs=round(per_lot), note="one lot risks more than 2 x Rs 10,000: not taken")
    gross_unit = (_pnl(t) + _cost(t)) / t["qty"]; q = lots * lot
    return dict(lots=lots, qty=q, risk_per_lot_rs=round(per_lot), rs=round(gross_unit * q - _cost(t)))

def limit_order(t, P, cache):
    """Decided once per trade and frozen (candles of expired contracts disappear)."""
    h = t["hash"]
    if h in cache: d = dict(cache[h])
    elif t.get("legs") or not t.get("signal_price"): d = dict(status="no signal price: paper fill kept", filled=True, fill=t["entry"])
    else:
        s = _sgn(t); lim = round(t["signal_price"] * (1 + s * LIM_PCT / 100), 2)
        if (t["entry"] - lim) * s <= 0: d = dict(status="paper fill inside the limit", filled=True, fill=t["entry"], limit=lim)
        else:
            t0 = pd.Timestamp(t["entry_time"]); t0 = t0.tz_convert("Asia/Kolkata") if t0.tzinfo else t0.tz_localize("Asia/Kolkata")
            if P is None: return None
            C = P.candles(t["instrument_key"], t0 - pd.Timedelta(minutes=1))
            if C is None: C = pd.DataFrame(columns=["t", "o", "h", "l", "c"])
            if not len(C) and (pd.Timestamp.now(tz="Asia/Kolkata") - t0) < pd.Timedelta(days=2): return None   # no data yet (or a failed call): decide later
            C = C[(C.t >= t0.floor("min")) & (C.t <= t0 + pd.Timedelta(minutes=LIM_MIN))]
            if not len(C) and (pd.Timestamp.now(tz="Asia/Kolkata") - t0) < pd.Timedelta(minutes=LIM_MIN + 5): return None
            if not len(C): d = dict(status="no 1-minute data after the paper entry (market closed): cannot be decided, paper result shown", filled=None, fill=t["entry"], limit=lim)
            else:
                hit = bool(((C.l <= lim) if s > 0 else (C.h >= lim)).any())
                d = dict(status=("filled at the limit within %d min" % LIM_MIN) if hit else ("not filled within %d min: no trade" % LIM_MIN), filled=hit, fill=lim if hit else None, limit=lim)
        cache[h] = dict(d)
    if d["filled"] is False: d["rs"] = 0
    else: d["rs"] = round(_pnl(t) + (t["entry"] - d["fill"]) * _sgn(t) * t["qty"])
    return d

def compute(T, P=None):
    """T = paper trades (open + closed). Rule trades only; manual and void trades are left out."""
    common.guard.check("shadow_execution_rules"); common.guard.assert_forward_only(H56_START, "H-56 shadow execution rules")
    T = [t for t in T if not t.get("manual") and not (t.get("exit") or {}).get("void") and t.get("hash")]
    try: cache = json.load(open(FILE))
    except Exception: cache = {}
    n0 = len(cache); D = daily_limit(T); GC = group_cap(T); rows = []
    for t in sorted(T, key=_order):
        try: L = limit_order(t, P, cache)
        except Exception as e_: L = dict(status="error: " + str(e_)[:80], filled=None, rs=None)
        rows.append(dict(id=t["id"], hash=t["hash"], date=t["entry_date"], open=not t.get("exit"), counted=t["entry_date"] >= H56_START,
                         paper_rs=round(_pnl(t)), daily=D[t["hash"]], group=GC[t["hash"]], equal_risk=equal_risk(t), limit=L))
    if len(cache) != n0 and P is not None:
        try: json.dump(cache, open(FILE, "w"), indent=1)
        except Exception: pass
    return rows

def summary(rows):
    def one(R):
        s = dict(trades=len(R), paper_rs=sum(r["paper_rs"] for r in R))
        s["daily_limit"] = dict(rs=sum(r["daily"]["rs"] for r in R), skipped=sum(1 for r in R if not r["daily"]["taken"]))
        s["equal_risk"] = dict(rs=sum(r["equal_risk"]["rs"] for r in R), not_taken=sum(1 for r in R if r["equal_risk"]["lots"] == 0))
        L = [r for r in R if r["limit"] and r["limit"].get("rs") is not None]
        s["group_cap"] = dict(rs=sum(r["group"]["rs"] for r in R if r.get("group")), scaled=sum(1 for r in R if r.get("group") and r["group"]["scale"] < 1))
        s["limit"] = dict(rs=sum(r["limit"]["rs"] for r in L), paper_rs=sum(r["paper_rs"] for r in L), decided=len(L),
                          not_filled=sum(1 for r in L if r["limit"]["filled"] is False), undecidable=sum(1 for r in L if r["limit"]["filled"] is None),
                          pending=len(R) - len(L))
        return s
    return dict(all=one(rows), counted=one([r for r in rows if r["counted"]]), counted_from=H56_START,
                rules=dict(daily_cap_rs=round(DAY_CAP), group_cap_rs=round(GROUP_CAP), no_stop_counts_rs=round(PER_TRADE), equal_risk_rs=round(EQ_RISK), limit_pct=LIM_PCT, limit_minutes=LIM_MIN))
