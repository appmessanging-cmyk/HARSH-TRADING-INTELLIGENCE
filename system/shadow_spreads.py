"""Shadow spreads (H-2026-12-08-54): next to every +0.80 paper trade (I7, I8, I9) track the SPREAD version found by H-53.
  I7 buy ATM call  -> bull call spread: also SELL a call ~3% above the index at entry, same expiry.
  I8 sell ATM put  -> bull put spread:  also BUY a put ~3% below (NIFTY).
  I9 sell ATM put  -> bull put spread:  also BUY a put ~4% below (BANKNIFTY).
Rules exactly as tested in H-53 (closes only): the spread value is checked at each session close; target +40% of the debit (I7) or
spread down 20% of the credit (I8/I9); stop -20% of the debit (I7) or spread up 60% of the credit (I8/I9); time limit 10 (I7) / 5 sessions.
The main leg uses the paper trade's own fill; the hedge leg uses the 1-minute price at the paper entry minute. Rs 200 per leg.
NOTHING here touches the ledger or the paper trades. Results are recomputed from market data each run; finished spreads are frozen in
system/output/shadow_spreads.json (kept in the cloud state) because expired contracts have no candles any more.
Counted for H-54 only from 2026-12-09 (the forward window); earlier ones are shown as illustration."""
import os, sys, json, gzip, urllib.parse
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
OUT = common.SYS + "output/"; FILE = OUT + "shadow_spreads.json"; COST = 200.0; H54_START = "2026-12-09"
RULES = {"I7": dict(typ="CE", off=0.03, W=10, seller=False, tg=1.4, sl=0.8), "I8": dict(typ="PE", off=-0.03, W=5, seller=True, tg=0.8, sl=1.6),
         "I9": dict(typ="PE", off=-0.04, W=5, seller=True, tg=0.8, sl=1.6)}

def _key(sym, expiry, strike_target, typ, P):
    """Instrument key of the listed strike nearest to strike_target (option chain first, instrument file as fallback)."""
    d = P._get("https://api.upstox.com/v2/option/chain?instrument_key=%s&expiry_date=%s" % (urllib.parse.quote(P._UK[sym]), expiry))
    rows = [(r["strike_price"], (r.get("call_options" if typ == "CE" else "put_options") or {}).get("instrument_key")) for r in (d.get("data") or [])]
    rows = [r for r in rows if r[1]]
    if not rows:
        try:
            ms = pd.Timestamp(expiry).date()
            rows = [(x["strike_price"], x["instrument_key"]) for x in json.load(gzip.open(common.DATA + "nse.json.gz"))
                    if x.get("segment") == "NSE_FO" and x.get("underlying_symbol") == sym and x.get("instrument_type") == typ
                    and pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").date() == ms]
        except Exception: rows = []
    if not rows: return None, None
    k = min(rows, key=lambda r: abs(r[0] - strike_target)); return float(k[0]), k[1]

def _session_closes(C):
    """Last 1-minute close of each session up to and including the 3:30 PM candle (the official close is set by the auction; options trade on, this is the
    closest 1-minute equivalent of the bhavcopy close H-53 used)."""
    if C is None or not len(C): return pd.Series(dtype=float)
    C = C[C.t.dt.time <= pd.Timestamp("15:30").time()]
    return C.groupby(C.t.dt.date).c.last()

def compute(trades, P, now):
    try: done = json.load(open(FILE))
    except Exception: done = {}
    out = []
    for t in trades:
        try:
            r = RULES.get(t.get("id")); ps = P.parse(t.get("symbol"))
            if not r or not ps or (t.get("exit") or {}).get("void") or t.get("hash") is None: continue
            if t["hash"] in done and done[t["hash"]].get("status") == "closed": out.append(done[t["hash"]]); continue
            out.append(_one(t, r, ps, P, now))
        except Exception as e:      # one bad trade must not blank the whole section
            if t.get("hash") is not None and t.get("id") in RULES:
                out.append(dict(hash=t["hash"], id=t["id"], paper_symbol=t.get("symbol"), entry_date=t.get("entry_date"), counted_h54=False,
                                manual=bool(t.get("manual") or t.get("reconstructed")), status="error: %s" % str(e)[:80]))
    for x in out:
        if x.get("status") == "closed": done[x["hash"]] = x
    json.dump(done, open(FILE, "w"), indent=1, default=str)
    return out

def _one(t, r, ps, P, now):
    """One paper trade -> its spread row (status explains when no spread could be built)."""
    sym, e, K, _ = ps; S0 = t.get("underlying_at_entry") or P.underlying_close(t["symbol"], t["entry_date"])
    row = dict(hash=t["hash"], id=t["id"], paper_symbol=t["symbol"], entry_date=t["entry_date"], entry_time=t["entry_time"],
               counted_h54=str(t["entry_date"]) >= H54_START and not (t.get("manual") or t.get("reconstructed")), manual=bool(t.get("manual") or t.get("reconstructed")), qty=t["qty"], main_entry=t["entry"], status="no data")
    if not S0: return row
    hk_strike, hk = _key(sym, str(e.date()), float(S0) * (1 + r["off"]), r["typ"], P)
    if not hk or (r["typ"] == "PE" and hk_strike >= K) or (r["typ"] == "CE" and hk_strike <= K):
        row["status"] = "no hedge strike found"; return row
    since = pd.Timestamp(t["entry_time"]) - pd.Timedelta(minutes=1)
    CH = P.candles(hk, since); CM = P.candles(t["instrument_key"], since)
    if not len(CH): row["status"] = "no hedge price"; return row
    if CH.t.iloc[0] > pd.Timestamp(t["entry_time"]) + pd.Timedelta(minutes=5): row["status"] = "no hedge price within 5 min of entry"; return row
    h0 = float(CH.c.iloc[0]); v0 = (t["entry"] - h0) if r["seller"] else (t["entry"] - h0)
    width = abs(K - hk_strike)
    row.update(hedge=f"{sym} {e.date()} {hk_strike:.0f} {r['typ']}", hedge_side="BUY" if r["seller"] else "SELL", hedge_entry=round(h0, 2),
               net=round(v0, 2), net_kind="credit" if r["seller"] else "debit",
               max_loss_rs=round(((width - v0) if r["seller"] else v0) * t["qty"] + 2 * COST),
               max_profit_rs=round((v0 if r["seller"] else (width - v0)) * t["qty"] - 2 * COST))
    if v0 <= 0: row["status"] = "spread not priceable (net <= 0)"; return row
    A, B = _session_closes(CM), _session_closes(CH); V = (A - B).dropna()
    V = V[[d > pd.Timestamp(t["entry_date"]).date() for d in V.index]]
    ex = None
    for i, (d, v) in enumerate(V.items()):
        if r["seller"] and v >= v0 * r["sl"] or (not r["seller"]) and v <= v0 * r["sl"]: ex = (d, v, "stop (spread at the close)"); break
        if r["seller"] and v <= v0 * r["tg"] or (not r["seller"]) and v >= v0 * r["tg"]: ex = (d, v, "target (spread at the close)"); break
        if i + 1 >= r["W"]: ex = (d, v, "time limit (%d sessions)" % r["W"]); break
    if ex is None and now.date() > e.date() and len(V): ex = (V.index[-1], V.iloc[-1], "expiry")
    last = (float(CM.c.iloc[-1]) - float(CH.c.iloc[-1])) if len(CM) and len(CH) else None
    sgn = -1 if r["seller"] else 1
    if ex:
        pnl = (ex[1] - v0) * sgn * t["qty"] - 2 * COST
        row.update(status="closed", exit_date=str(ex[0]), exit_value=round(float(ex[1]), 2), reason=ex[2], pnl_rs=round(pnl))
    elif last is not None:
        row.update(status="open", now_value=round(last, 2), open_pnl_rs=round((last - v0) * sgn * t["qty"] - 2 * COST))
    return row

def summary(rows, trades):
    """Spread vs naked, same trades. Naked = the paper result (booked or open)."""
    nk = {}
    for t in trades:
        if (t.get("exit") or {}).get("void"): continue
        nk[t["hash"]] = (t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs"))
    S = dict(trades=0, spread_rs=0, naked_rs=0, counted_h54=0)
    for x in rows:
        v = x.get("pnl_rs", x.get("open_pnl_rs"))
        if v is None or nk.get(x["hash"]) is None: continue
        x["naked_rs"] = nk[x["hash"]]; S["trades"] += 1; S["spread_rs"] += v; S["naked_rs"] += nk[x["hash"]]; S["counted_h54"] += int(x["counted_h54"])
    return S
