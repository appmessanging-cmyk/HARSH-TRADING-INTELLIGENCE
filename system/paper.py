"""Forward paper trading (SYS-4.3). Runs after every pipeline run (hourly in market hours + 3:20 PM + end of day).
- OPEN: every strategy whose card says FIRES and that has a contract gets ONE paper trade of 1 lot, at the live Upstox ask (buy) or bid (sell).
  A firing strategy without a tradable contract is logged as a skip (with the reason) - never silently ignored.
- UPDATE: open trades are checked minute by minute with Upstox 1-minute candles since entry: target, stop-loss (both in one minute = stop,
  the same conservative rule as the backtests), the strategy's time limit, and expiry settlement at the underlying close.
- RECORD: entries, skips, exits and the daily audit report go into the hash-chained ledger (append-only). Marks (open P&L) live in paper_state.json.
- REPORT: system/output/reports/<date>.json - signals, entries, exits, open trades, per-strategy forward scorecard vs history, expiry section,
  data and ledger checks. Uploaded to the phone app by cloud_run.sh.
Nothing here places a real order."""
import os, sys, json, re, gzip, urllib.parse, hashlib, glob
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common, ledger
from common import curl
OUT = common.SYS + "output/"; REP = OUT + "reports/"; COST = 200.0
IST = lambda: pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")

def _get(url):
    try: return json.loads(curl(url) or "{}")
    except Exception: return {}

def quote(key):
    d = _get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote(key))
    q = list((d.get("data") or {}).values())
    if not q: return {}
    q = q[0]; dp = q.get("depth") or {}
    bid = ((dp.get("buy") or [{}])[0] or {}).get("price") or None; ask = ((dp.get("sell") or [{}])[0] or {}).get("price") or None
    try: t = str(pd.Timestamp(int(q["last_trade_time"]) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata"))
    except Exception: t = None
    return dict(ltp=q.get("last_price"), bid=bid if bid else None, ask=ask if ask else None, ltt=t, chg=q.get("net_change"))

def candles(key, since):
    """1-minute candles from `since` (IST timestamp) to now, oldest first: DataFrame t,o,h,l,c."""
    k = urllib.parse.quote(key); today = IST().normalize()
    rows = []
    a = (since.normalize()).strftime("%Y-%m-%d"); b = (today + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    rows += (_get(f"https://api.upstox.com/v3/historical-candle/{k}/minutes/1/{b}/{a}").get("data") or {}).get("candles") or []
    rows += (_get(f"https://api.upstox.com/v3/historical-candle/intraday/{k}/minutes/1").get("data") or {}).get("candles") or []
    if not rows: return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    D = pd.DataFrame([r[:5] for r in rows], columns=["t", "o", "h", "l", "c"]); D["t"] = pd.to_datetime(D.t)
    if D.t.dt.tz is None: D["t"] = D.t.dt.tz_localize("Asia/Kolkata")
    D = D.drop_duplicates("t").sort_values("t"); return D[D.t > since]

def underlying_close(sym, day):
    u = sym.split()[0]
    try:
        if u in ("NIFTY", "BANKNIFTY"): s = common.load_daily(u, allow_provisional=False).c
        else:
            f = common.DATA + f"stk/{u}.csv"; x = pd.read_csv(f); s = pd.Series(x.c.values, index=pd.to_datetime(x.t))
        d = pd.Timestamp(day)
        if d in s.index: return float(s.loc[d])
        if len(s) and d < s.index[-1]: return float(s.asof(d))      # exchange holiday on the expiry date: last close before it
        return None                                                    # expiry close not in the data yet - settle on a later run
    except Exception: return None

def _eq_key(u):
    try: return next(x["instrument_key"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("trading_symbol") == u and x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ")
    except Exception: return None

def settlement_price(sym, day):
    """Final settlement price of the underlying for an expiring contract. From 7-Dec-2026 (revised CAS) expiring F&O contracts settle
    on the underlying's 3:00-3:30 PM VWAP instead of the official close (Kotak Neo summary of the NSE change, 8-Dec-2026). Stocks: volume-
    weighted typical price of the 1-minute candles 15:00-15:29. Indices have no traded volume, so the 15:00-15:29 average of the 1-minute
    index values is used (an approximation of the exchange figure, which is built from the constituents' VWAPs). Returns (price, basis)."""
    d = pd.Timestamp(str(day)[:10])
    if common.cas(d.date()).get("settlement") != "vwap_1500_1530":
        S = underlying_close(sym, d); return S, "underlying close %s" % ("%.2f" % S if S is not None else "?")
    u = sym.split()[0]; key = _UK.get(u) or _eq_key(u)
    if not key: return None, ""
    try:
        k = urllib.parse.quote(key, safe=""); rows = (_get(f"https://api.upstox.com/v3/historical-candle/{k}/minutes/1/{d:%Y-%m-%d}/{d:%Y-%m-%d}").get("data") or {}).get("candles") or []
        if d.date() == IST().date(): rows += (_get(f"https://api.upstox.com/v3/historical-candle/intraday/{k}/minutes/1").get("data") or {}).get("candles") or []
    except Exception: rows = []
    w = {r[0][:16]: r for r in rows if r[0][:10] == f"{d:%Y-%m-%d}" and "15:00" <= r[0][11:16] <= "15:29"}
    if len(w) < 25: return None, ""                                    # window not complete in the data yet - settle on a later run
    w = list(w.values())
    if u in _UK:
        S = sum(r[4] for r in w) / len(w); return round(S, 2), "index 3:00-3:30 PM average %.2f (approx. of the exchange VWAP settlement)" % S
    v = sum(r[5] for r in w)
    if not v: return None, ""
    S = sum((r[2] + r[3] + r[4]) / 3 * r[5] for r in w) / v; return round(S, 2), "3:00-3:30 PM VWAP %.2f (approx., 1-minute typical price x volume)" % S

def parse(sym):
    p = str(sym).split()
    try: return p[0], pd.Timestamp(p[1]), float(p[2]), ("CE" if p[3] in ("CE", "CALL") else "PE")
    except Exception: return None

def _und(sym): return str(sym).split()[0] if sym else ""

_UK = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank", "SENSEX": "BSE_INDEX|SENSEX", "FINNIFTY": "NSE_INDEX|Nifty Fin Service"}
def fut_key(sym):
    """Future of the same underlying and expiry month as an index option (None for stocks or if not listed)."""
    pz = parse(sym)
    if not pz or pz[0] not in _UK: return None
    if not hasattr(fut_key, "m"):
        try:
            import gzip; fut_key.m = [x for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("instrument_type") == "FUT"]
        except Exception: fut_key.m = []
    c = [x for x in fut_key.m if str(x.get("trading_symbol", "")).startswith(pz[0] + " FUT")
         and pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").strftime("%Y-%m") == pz[1].strftime("%Y-%m")]
    return c[0]["instrument_key"] if c else None

def und_key(sym):
    """Upstox key of the option's underlying (index, or the NSE stock)."""
    u = _und(sym)
    if u in _UK: return _UK[u]
    if not hasattr(und_key, "m"):
        try:
            import gzip; und_key.m = {x["trading_symbol"]: x["instrument_key"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ"}
        except Exception: und_key.m = {}
    return und_key.m.get(u)

def _bs(S, K, T, v, cp, r=0.065):
    from scipy.stats import norm
    if T <= 0 or v <= 0: return max(0.0, (S - K) if cp == "CE" else (K - S))
    d1 = (np.log(S / K) + (r + v * v / 2) * T) / (v * np.sqrt(T)); d2 = d1 - v * np.sqrt(T)
    return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2) if cp == "CE" else K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)
def _iv(px, S, K, T, cp):
    from scipy.optimize import brentq
    try: return brentq(lambda v: _bs(S, K, T, v, cp) - px, 0.005, 5.0)
    except Exception: return None
def why_moved(t, S0, S1, now):
    """Split an open option trade's P&L into: underlying move, time decay, volatility (IV) change - Black-Scholes, approximate.
    Returns rupees for the position (sign already applied for BUY/SELL)."""
    pz = parse(t.get("symbol")); px1 = t.get("ltp")
    if not pz or not S0 or not S1 or px1 is None: return None
    _, exp, K, cp = pz; T_ = lambda ts: max((pd.Timestamp(str(exp.date()) + " 15:30", tz="Asia/Kolkata") - pd.Timestamp(ts)).total_seconds() / 31536000, 1e-6)
    T0, T1 = T_(t["entry_time"]), T_(now); v0, v1 = _iv(t["entry"], S0, K, T0, cp), _iv(px1, S1, K, T1, cp)
    if not v0 or not v1: return None
    sg = (1 if t["side"] == "BUY" else -1) * t["qty"]
    d = (_bs(S1, K, T0, v0, cp) - _bs(S0, K, T0, v0, cp)) * sg; tm = (_bs(S1, K, T1, v0, cp) - _bs(S1, K, T0, v0, cp)) * sg; iv = (_bs(S1, K, T1, v1, cp) - _bs(S1, K, T1, v0, cp)) * sg
    return dict(underlying_entry=round(S0, 2), underlying_now=round(S1, 2), underlying_move_pct=round((S1 / S0 - 1) * 100, 2),
                move_rs=int(round(d)), time_rs=int(round(tm)), iv_rs=int(round(iv)), iv_entry=round(v0 * 100, 1), iv_now=round(v1 * 100, 1),
                note="Black-Scholes split, approximate; P&L before the Rs 200 cost")

def margin(key, qty, side, symbol=None, entry=None):
    """Money blocked for one open trade. BUY = premium paid (entry x qty). SELL = Upstox margin calculator
    (POST /v2/charges/margin: SPAN + exposure, the same number the broker blocks). If the API fails: SPAN-style estimate
    = 9% of strike x qty (close to SPAN + exposure seen on NIFTY options, Dec-2026) + premium; labelled 'estimate'."""
    if side == "BUY": return (round(float(entry or 0) * qty), "premium paid (entry x qty)")
    try:
        d = json.loads(curl("https://api.upstox.com/v2/charges/margin", data=json.dumps(dict(instruments=[dict(instrument_key=key, quantity=int(qty), transaction_type="SELL", product="D")]))) or "{}")
        m = (d.get("data") or {}).get("margins") or []
        if m and m[0].get("total_margin"): return (round(float(m[0]["total_margin"])), "Upstox margin calculator: SPAN %d + exposure %d" % (m[0].get("span_margin", 0), m[0].get("exposure_margin", 0)))
    except Exception: pass
    pz = parse(symbol)
    if pz: return (round((0.09 * pz[2] + float(entry or 0)) * qty), "estimate (API down): 9% of strike x qty + premium")
    return (None, "margin unavailable")

def void_duplicates(now):
    """Correction for the 30-Nov-2026 bug (a new strike for the same strategy opened a second trade): keep the first open trade per
    strategy + underlying + entry day; close every later duplicate as VOID at its entry price (P&L 0, excluded from all totals).
    The ledger is append-only, so the duplicate stays visible together with this correction."""
    trades, exits = state(); seen = set(); n = 0
    for t in sorted(trades, key=lambda x: x["entry_time"]):
        if t["hash"] in exits: continue
        k = (t["id"], _und(t["symbol"]), t["entry_date"])
        if k in seen:
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=t["entry"], reason="VOID - duplicate entry (system bug: same strategy, new strike); excluded from all totals",
                                              exit_time=str(now), pnl_rs=0, worst_open_rs=0, win=False, void=True)); n += 1
        else: seen.add(k)
    return n

def reconstruct_missed():
    """Entries the system SHOULD have made but did not because of a bug (listed in system/paper_reconstruct.json with the reason).
    Each is booked once from the contract's real 1-minute candles at the given time (SELL at that minute's LOW, BUY at its HIGH -
    the worse side, since no live bid/ask was recorded). Marked reconstructed and kept out of the forward win %, like manual entries."""
    try: REQ = json.load(open(common.SYS + "paper_reconstruct.json"))
    except Exception: return 0
    trades = ledger.read("paper_trades"); have = {(t["id"], t.get("entry_date"), t.get("instrument_key")) for t in trades}; n = 0
    for r in REQ:
        if (r["id"], r["date"], r["instrument_key"]) in have: continue
        at = pd.Timestamp(r["date"] + " " + r["time"], tz="Asia/Kolkata")
        if r.get("price") is not None: px = float(r["price"])            # 8-Dec-2026: an official closing-auction price (cash stocks: the 1-minute candles miss the auction print)
        else:
            C = candles(r["instrument_key"], at - pd.Timedelta(minutes=1)); C = C[C.t == at]
            if not len(C): continue
            px = float(C.l.iloc[0]) if r["side"] == "SELL" else float(C.h.iloc[0])
        ps = parse(r["symbol"])
        tg = r.get("target"); st_ = r.get("stop")
        if r.get("target_pct") is not None: tg = round(px * (1 + r["target_pct"] / 100), 2)
        if r.get("stop_pct") is not None: st_ = round(px * (1 + r["stop_pct"] / 100), 2)
        ledger.append("paper_trades", dict(id=r["id"], name=r.get("name", r["id"]), family=r.get("family", ""), side=r["side"], symbol=r["symbol"], instrument_key=r["instrument_key"], lot=r["lot"], qty=r["lot"],
                                           entry=px, entry_basis=r.get("price_basis") or "reconstructed: %s minute %s (worse side of the candle)" % (r["time"], "low" if r["side"] == "SELL" else "high"), quote={}, signal_price=None,
                                           entry_time=str(at), entry_date=r["date"], target=tg, stop=st_, hold_till=r.get("hold_till"), expiry=str(ps[1].date()) if ps else None,
                                           model_version=ledger.model_version(common.CFG), manual=True, reconstructed=True, note=r["why"]))
        n += 1
    return n

def correct_entries():
    """Entries corrected after the 6-Dec-2026 SA audit (system/paper_entry_corrections.json, user-approved). Append-only:
    - action "void": the original trade gets a VOID exit (the rule never fired on the official close) - excluded from all totals;
    - action "rebook": the original gets a VOID exit and a corrected trade is appended at the rule time (that minute's worse side), with
      target/stop re-scaled from the new fill using the rule's own percentages; update() then simulates its exit from the 1-minute candles.
    The corrected trade is a rule trade (counts in the forward win %), flagged entry_corrected with a link to the original."""
    try: REQ = json.load(open(common.SYS + "paper_entry_corrections.json"))
    except Exception: return 0
    trades = {t["hash"]: t for t in ledger.read("paper_trades")}; ex = ledger.read("paper_exits"); last = {e["trade_hash"]: e for e in ex}
    done_void = {e["trade_hash"] for e in ex if e.get("entry_correction")}; done_new = {t.get("corrects_trade") for t in trades.values() if t.get("corrects_trade")}; n = 0
    for r in REQ:
        o = trades.get(r["original_hash"])
        if not o: continue
        if r["action"] == "rebook" and r["original_hash"] not in done_new:
            at = pd.Timestamp(o["entry_date"] + " " + r["time"], tz="Asia/Kolkata")
            if r.get("price") is not None: px = float(r["price"])          # 8-Dec-2026: explicit official price (closing auction)
            else:
                C = candles(o["instrument_key"], at - pd.Timedelta(minutes=1)); C = C[C.t == at]
                if not len(C): continue          # no candle yet - retry next run, and do not void the original without its replacement
                px = float(C.h.iloc[0]) if o["side"] == "BUY" else float(C.l.iloc[0])
            base = o.get("signal_price") or o["entry"]
            tg = round(px * o["target"] / base, 2) if o.get("target") else None; st_ = round(px * o["stop"] / base, 2) if o.get("stop") else None
            keep = {k: o[k] for k in ("id", "name", "family", "side", "symbol", "instrument_key", "lot", "qty", "entry_date", "hold_till", "expiry", "stars", "evidence", "history_win",
                                      "legs", "cost_rs", "width", "max_loss_rs", "max_profit_rs", "parent", "hold_sessions", "exit_rule") if k in o}     # a re-booked spread stays a spread
            ledger.append("paper_trades", dict(keep, entry=px, entry_basis=r.get("price_basis") or "entry correction: %s minute %s (worse side of the candle)" % (r["time"], "low" if o["side"] == "SELL" else "high"), quote={},
                                               signal_price=o.get("signal_price"), entry_time=str(at), target=tg, stop=st_, model_version=ledger.model_version(common.CFG),
                                               manual=bool(o.get("manual", False)), reconstructed=bool(o.get("reconstructed", False)), entry_corrected=True, corrects_trade=o["hash"], note=r["why"])); n += 1
        if r["original_hash"] not in done_void:
            e0 = last.get(o["hash"]) or {}
            ledger.append("paper_exits", dict(trade_hash=o["hash"], id=o["id"], symbol=o["symbol"], side=o["side"], entry=o["entry"], exit=o["entry"], exit_time=e0.get("exit_time") or o["entry_time"],
                                              corrects=e0.get("hash"), entry_correction=r["action"], reason="VOID - ENTRY CORRECTION (%s): %s" % (r["action"], r["why"]),
                                              pnl_rs=0, worst_open_rs=0, win=False, void=True)); n += 1
    return n

def correct_gap_fills():
    """Stop-loss exits booked at the stop price although the minute OPENED beyond the stop (2-Dec-2026: I7 gapped down to 385.0 at
    9:15 but was booked at its stop 400.68). An appended correction exit with the open price replaces it (ledger stays append-only)."""
    trades = {t["hash"]: t for t in ledger.read("paper_trades")}; ex = ledger.read("paper_exits")
    done = {e.get("corrects") for e in ex if e.get("corrects")}; n = 0
    for e in ex:
        if e.get("corrects") or e["hash"] in done or e.get("reason") != "stop-loss": continue
        t = trades.get(e["trade_hash"]); 
        if not t or t.get("stop") is None: continue
        et = pd.Timestamp(e["exit_time"]); C = candles(t["instrument_key"], et - pd.Timedelta(minutes=1)); C = C[C.t == et]
        if not len(C): continue
        o = float(C.o.iloc[0]); sgn = 1 if t["side"] == "BUY" else -1
        if (o <= t["stop"]) if sgn > 0 else (o >= t["stop"]):
            pnl = (o - t["entry"]) * sgn * t["qty"] - COST
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=o, exit_time=e["exit_time"], corrects=e["hash"],
                                              reason="stop-loss (gapped through the stop: filled at the open) - CORRECTION of the exit above, which used the stop price %s" % t["stop"],
                                              pnl_rs=round(pnl), worst_open_rs=e.get("worst_open_rs"), win=bool(pnl > 0))); n += 1
    return n

def correct_skips():
    """Skip lines written in error (30-Nov-2026 bug: the strategy WAS entered that day, or it is a next-session stock buy) get an appended
    correction line; build_state and the report then ignore the original."""
    trades = ledger.read("paper_trades"); done = {(t["id"], t["entry_date"]) for t in trades}
    sk = ledger.read("paper_skips"); fixed = {x.get("corrects") for x in sk if x.get("corrects")}; n = 0
    sg = ledger.read("strategy_signals"); fired = {(g["id"], g["date"]) for g in sg if g.get("status") == "FIRES"}
    for x in sk:
        if x.get("corrects") or x["hash"] in fixed: continue
        wrong = (x["id"], x["date"]) in done and ("after 3:30" in x.get("reason", "") or "options stopped trading" in x.get("reason", ""))     # 5-Dec-2026: also the CAS-era text
        if wrong:
            ledger.append("paper_skips", dict(id=x["id"], date=x["date"], corrects=x["hash"], reason="CORRECTION: the skip above is superseded - a paper trade of this strategy exists for that day (entered, or reconstructed after a system bug)")); n += 1
        elif (x["id"], x["date"]) not in fired and "options stopped trading" in x.get("reason", ""):
            ledger.append("paper_skips", dict(id=x["id"], date=x["date"], corrects=x["hash"], reason="CORRECTION: the skip above is void - the strategy did NOT fire on that day's official close (every recorded run shows it waiting); the skip was written from a stale signals file (8-Dec-2026 audit)")); n += 1
    return n

def reinstate_skips():
    """1-Dec-2026: the 30-Nov correction wrongly voided after-close skips of STOCK 1:2 signals (they enter at the signal day's close, so a
    signal confirmed after 3:30 PM is a real skip). Append a reinstatement for every such correction; nothing is deleted."""
    sk = ledger.read("paper_skips"); done = {(t["id"], t["entry_date"]) for t in ledger.read("paper_trades")}
    orig = {x["hash"]: x for x in sk}; reinst = {x.get("reinstates") for x in sk if x.get("reinstates")}; n = 0
    for c in sk:
        if not c.get("corrects") or c["hash"] in reinst or "did NOT fire" in c.get("reason", ""): continue     # a no-fire void is not a next-day-buy correction (8-Dec-2026)
        o = orig.get(c["corrects"])
        if o and (o["id"], o["date"]) not in done:
            ledger.append("paper_skips", dict(id=o["id"], date=o["date"], reinstates=c["hash"], reason="REINSTATED: the correction above was itself wrong - this rule enters at the signal day's close, so a signal confirmed after 3:30 PM is a real skip")); n += 1
    return n

def _live_skips():
    sk = ledger.read("paper_skips"); nofire = {x["hash"] for x in sk if x.get("corrects") and "did NOT fire" in x.get("reason", "")}
    reinst = {x.get("reinstates") for x in sk if x.get("reinstates") and x.get("reinstates") not in nofire}     # 8-Dec-2026: a reinstatement of a no-fire void is itself void
    bad = {x.get("corrects") for x in sk if x.get("corrects") and x["hash"] not in reinst}
    return [x for x in sk if not x.get("corrects") and not x.get("reinstates") and x["hash"] not in bad]

def state():
    trades = ledger.read("paper_trades"); exits = {e["trade_hash"]: e for e in ledger.read("paper_exits")}
    return trades, exits

def open_new(sig, now):
    trades, exits = state(); n = 0
    if sig.get("generated_at") and str(sig["generated_at"])[:10] != str(now.date()):     # 8-Dec-2026 audit: a stale signals.json wrote false skips; act only on today's signals
        print("paper: signals.json is from %s, not today - no entries or skips" % str(sig.get("generated_at", "?"))[:16]); return 0
    openkey = {(t["id"], _und(t["symbol"]), t.get("expiry")) for t in trades if t["hash"] not in exits}     # + expiry (5-Dec-2026): next week's trade of the same rule is a new trade
    daykey = {(t["id"], _und(t["symbol"]), t["entry_date"]) for t in trades}
    firing = [a for a in sig.get("all_strategies", []) if a["status"] == "FIRES"]
    ords = [o for o in sig.get("signals", []) if o["status"] == "FIRES" and o.get("instrument_key")]
    have = {o["id"] for o in ords}
    hm = (now.hour, now.minute); C_ = common.cas(now.date()); market = now.weekday() < 5 and (9, 15) <= hm <= C_["deriv_close"]
    close_window = now.weekday() < 5 and C_["close_known"] <= hm <= C_["deriv_close"]
    def allowed(o):
        # rules are decided on the official CLOSING price. Since the closing auction (CAS, Aug-2026) that price is known only after the
        # auction, so paper entries are made after it, while options still trade (fixed 1-Dec-2026; before: 3:15-3:30 on frozen prices)
        _q = parse(o["symbol"])
        if _q and _und(o["symbol"]) in _UK and str(_q[1].date()) == str(now.date()) and hm > C_["expiring_index_close"]: return False   # expiring index contracts stop at 3:30 on expiry day (7-Dec-2026)
        return close_window
    try: REQ = json.load(open(common.SYS + "paper_requests.json"))      # one-off entries the user asked for (outside the rule's own entry time)
    except Exception: REQ = []
    req = {(r_["id"], r_["date"]) for r_ in REQ}
    seen0 = {(s_["id"], s_["date"]) for s_ in ledger.read("paper_skips")}
    for o in ords:
        manual = (o["id"], str(now.date())) in req and market
        if not allowed(o) and not manual:
            if (now.weekday() < 5 and hm > C_["deriv_close"] and (o["id"], str(now.date())) not in seen0
                    and (o["id"], _und(o["symbol"]), str(now.date())) not in daykey and (o["id"], _und(o["symbol"]), (lambda _q: str(_q[1].date()) if _q else None)(parse(o["symbol"]))) not in openkey):
                ledger.append("paper_skips", dict(id=o["id"], date=str(now.date()), reason="signal still firing after options stopped trading (%d:%02d PM) - no paper entry was possible" % (C_["deriv_close"][0] - 12, C_["deriv_close"][1] + 1), today=o.get("today")))
                seen0.add((o["id"], str(now.date())))
            continue
        _p = parse(o["symbol"]); k = (o["id"], _und(o["symbol"]), str(_p[1].date()) if _p else None)
        if k in openkey or (o["id"], _und(o["symbol"]), str(now.date())) in daykey: continue
        if not manual and _und(o["symbol"]) in _UK and not common.close_confirmed(now.date()): continue   # index rule: decided on today's official close only (auditor 5-Dec-2026); the next closing run retries
        q = quote(o["instrument_key"]); px, basis = (q.get("ask"), "ask") if o["side"] == "BUY" else (q.get("bid"), "bid")
        if q.get("ltt") and not manual and (now - pd.Timestamp(q["ltt"])).total_seconds() > 180: continue   # option not trading right now: no fill
        uq = quote(und_key(o["symbol"])) if und_key(o["symbol"]) else {}
        if not px: px, basis = q.get("ltp") or o.get("price"), ("last traded price (no live depth)" if q.get("ltp") else "signal price (no live quote)")
        if not px: continue
        ps = parse(o["symbol"]); r = next((a for a in sig["all_strategies"] if a["id"] == o["id"]), {})
        sp = o.get("price"); scale = (float(px) / float(sp)) if sp else 1.0          # target/stop keep the rule's % distance from the FILL (auditor 5-Dec-2026)
        _tg = o.get("target") if o.get("target") not in (0, 0.0) else None; _sl = o.get("stop")
        _tg = round(_tg * scale, 2) if _tg is not None else None; _sl = round(_sl * scale, 2) if _sl is not None else None
        # --- ENTRY-TIME RISK ASSESSMENT (user rule 24-Dec-2026: R:R must be >= 1:2, uses performance materiality) ---
        import risk_meter
        _vix = None
        try:
            _pg = json.load(open(os.path.join(common.SYS, "output", "psych_guard.json")))
            _vix = (_pg.get("details") or {}).get("vix")
        except Exception: pass
        _entry_risk = risk_meter.assess_entry(
            dict(id=o["id"], entry=float(px), target=_tg, stop=_sl, side=o["side"],
                 family=o["family"], expiry=str(ps[1].date()) if ps else None,
                 qty=o["lot"], max_loss_rs=o.get("max_loss_rs"), max_profit_rs=o.get("max_profit_rs")),
            vix=_vix)
        if _entry_risk["verdict"] == "BLOCK":
            _block_reasons = "; ".join(f["msg"] for f in _entry_risk["flags"] if f["severity"] == "BLOCK")
            print(f"paper: BLOCKED {o['id']} — entry risk {_entry_risk['risk_score']}/100: {_block_reasons}")
            ledger.append("paper_skips", dict(id=o["id"], date=str(now.date()),
                reason=f"ENTRY RISK BLOCKED (score {_entry_risk['risk_score']}/100): {_block_reasons}",
                entry_risk=_entry_risk))
            continue
        ledger.append("paper_trades", dict(id=o["id"], name=o["name"], family=o["family"], side=o["side"], symbol=o["symbol"], instrument_key=o["instrument_key"], lot=o["lot"], qty=o["lot"],
                                           entry=float(px), entry_basis=basis, quote=q, signal_price=o.get("price"), entry_time=str(now), entry_date=str(now.date()),
                                           target=_tg, stop=_sl, hold_till=o.get("hold_till"),
                                           expiry=str(ps[1].date()) if ps else None, stars=(r.get("rating") or {}).get("stars"), history_win=(r.get("rating") or {}).get("win"),
                                           evidence=o.get("evidence"), model_version=ledger.model_version(common.CFG), cas=C_["rule"],
                                           underlying_at_entry=uq.get("ltp"), underlying_time=uq.get("ltt"),
                                           entry_risk=_entry_risk,
                                           exp_profit_at_entry=__import__("min_profit").expected(o["id"], o["side"], px, o["lot"], o["lot"], o.get("name"), o.get("symbol"), uq.get("ltp")),
                                           manual=bool(manual and not allowed(o)), note=("user-requested morning entry; the rule itself enters at the close - kept out of the forward win %" if manual and not allowed(o) else None)))
        n += 1
        if o["id"] in SPREAD_OF:      # 8-Dec-2026 (user): the I7 spread version (H-53 C1 PASSED) is also paper-traded, as its own strategy I7S
            try: n += open_spread(o, px, basis, q, uq, ps, now, bool(manual and not allowed(o)), trades, exits)
            except Exception as e_:
                print("paper: spread entry failed:", str(e_)[:120]); ledger.append("paper_skips", dict(id=SPREAD_OF[o["id"]]["id"], date=str(now.date()), reason="spread entry failed: %s" % str(e_)[:120]))
    seen = {(s["id"], s["date"]) for s in ledger.read("paper_skips")}
    for a in firing:
        if close_window and a["id"] not in have and (a["id"], str(now.date())) not in seen:
            ledger.append("paper_skips", dict(id=a["id"], date=str(now.date()), reason="strategy fired but no tradable contract was found (no live quote for the required strike/expiry)", today=a.get("today")))
    return n

SPREAD_OF = {"I7": dict(id="I7S", typ="CE", off=0.03, W=10, tg=1.4, sl=0.8, hist_win=52.7,
                         name="+0.80 Strategy as a bull call spread (I7 + sell a call ~3% higher)",
                         evidence="H-53 C1 PASSED (2016-2026 option bhavcopies, 165 trades, 52.7% won, profit/drawdown 5.6 vs naked 1.21, 2016-2026 on closes; by period 2.33 / 3.43 vs 0.68 / 0.57); forward test H-54a")}

def open_spread(o, px, basis, q, uq, ps, now, manual, trades, exits):
    """Paper entry of the spread version next to its parent rule's entry (same minute, same expiry). BUY the parent's call at its fill,
    SELL the listed call nearest to spot x 1.03 at its live BID. Net debit = the trade's entry; target/stop/time are H-53's closes-only rules.
    I7S is its own forward record: if the parent I7 entry is later voided or re-booked, I7S is NOT changed automatically - a correction
    for it must be listed in paper_entry_corrections.json (correct_entries keeps the legs)."""
    R = SPREAD_OF[o["id"]]; S0 = uq.get("ltp")
    common.guard.check("i7_bull_call_spread")       # CLAUDE.md rule 2 (not a blocked method; raises if it ever is)
    if not ps or not S0:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but the index price at entry was not available" % o["id"])); return 0
    if any(t["id"] == R["id"] and t.get("expiry") == str(ps[1].date()) and t["hash"] not in exits for t in trades):
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="an %s spread of the same expiry is already open" % R["id"])); return 0
    import shadow_spreads as SS
    hs, hk = SS._key(_und(o["symbol"]), str(ps[1].date()), float(S0) * (1 + R["off"]), R["typ"], sys.modules[__name__])
    if not hk or hs <= ps[2]:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but no listed hedge call above the bought strike was found" % o["id"])); return 0
    hq = quote(hk); hpx, hb = hq.get("bid"), "bid"
    if not hpx: hpx, hb = hq.get("ltp"), "last traded price (no live depth)"
    if not hpx or (hq.get("ltt") and not manual and (now - pd.Timestamp(hq["ltt"])).total_seconds() > 180):
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but the hedge call %s had no live price" % (o["id"], hs))); return 0
    net = round(float(px) - float(hpx), 2)
    if net <= 0:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="spread not priceable: sold call bid %s >= bought call %s" % (hpx, px))); return 0
    hsym = "%s %s %d %s" % (_und(o["symbol"]), ps[1].date(), hs, R["typ"])
    ledger.append("paper_trades", dict(id=R["id"], name=R["name"], family=o["family"], side="BUY", symbol=o["symbol"], instrument_key=o["instrument_key"], lot=o["lot"], qty=o["lot"],
                                       entry=net, entry_basis="net debit: bought call %s (%s) minus sold call %s (%s)" % (px, basis, hpx, hb), quote=q, signal_price=None,
                                       entry_time=str(now), entry_date=str(now.date()), target=round(net * R["tg"], 2), stop=round(net * R["sl"], 2), hold_till=None, hold_sessions=R["W"],
                                       exit_rule="spread value checked at each session close (3:30 PM 1-minute close), entry day excluded; target first if both",
                                       legs=[dict(side="BUY", symbol=o["symbol"], instrument_key=o["instrument_key"], price=float(px), basis=basis),
                                             dict(side="SELL", symbol=hsym, instrument_key=hk, price=float(hpx), basis=hb, strike=hs)],
                                       width=round(hs - ps[2], 2), max_loss_rs=round(net * o["lot"] + 2 * COST), max_profit_rs=round((hs - ps[2] - net) * o["lot"] - 2 * COST),
                                       cost_rs=2 * COST, parent=o["id"], expiry=str(ps[1].date()), stars=None, history_win=R["hist_win"], evidence=R["evidence"],
                                       model_version=ledger.model_version(common.CFG), cas=common.cas(now.date())["rule"], underlying_at_entry=uq.get("ltp"), underlying_time=uq.get("ltt"),
                                       manual=manual, note="spread version of %s; paper only" % o["id"]))
    return 1

def update_spread(t, now):
    """Two-leg trade: closes-only exit (H-53). Returns (exit dict or None, mark dict)."""
    import shadow_spreads as SS
    since = pd.Timestamp(t["entry_time"]) - pd.Timedelta(minutes=1); L = t["legs"]
    CA, CB = candles(L[0]["instrument_key"], since), candles(L[1]["instrument_key"], since)
    V = (SS._session_closes(CA) - SS._session_closes(CB)).dropna()
    ed = pd.Timestamp(t["entry_date"]).date(); done_today = (now.hour, now.minute) >= common.cas(now.date())["close_known"]      # the 3:30 close is final once the auction close is known
    V = V[[ed < d and (d < now.date() or (d == now.date() and done_today)) for d in V.index]]
    ex = None; worst = 0.0
    for i, (d, v) in enumerate(V.items()):
        worst = min(worst, (v - t["entry"]) * t["qty"]); at = str(pd.Timestamp(str(d) + " 15:30", tz="Asia/Kolkata"))
        if v >= t["target"]: ex = dict(reason="target (spread at the close)", price=round(float(v), 2), time=at); break
        if v <= t["stop"]: ex = dict(reason="stop (spread at the close)", price=round(float(v), 2), time=at); break
        if i + 1 >= t.get("hold_sessions", 10): ex = dict(reason="time limit (%d sessions)" % t.get("hold_sessions", 10), price=round(float(v), 2), time=at); break
    if ex is None and t.get("expiry"):
        e = pd.Timestamp(t["expiry"]).date()
        if now.date() > e or (now.date() == e and (now.hour, now.minute) >= common.cas(e)["close_known"]):
            ps = parse(t["symbol"]); S, sb = settlement_price(t["symbol"], e)
            if ps and S is not None:
                pay = max(S - ps[2], 0) - max(S - L[1]["strike"], 0)
                ex = dict(reason="expiry settlement (%s)" % sb, price=round(pay, 2), time=str(pd.Timestamp(e).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=15, minutes=30)))
    last = (float(CA.c.iloc[-1]) - float(CB.c.iloc[-1])) if len(CA) and len(CB) else t["entry"]
    return ex, dict(ltp=round(last, 2), open_pnl_rs=round((last - t["entry"]) * t["qty"] - t.get("cost_rs", 2 * COST)), worst_open_rs=round(worst), candles=min(len(CA), len(CB)),
                    legs_now=[float(CA.c.iloc[-1]) if len(CA) else None, float(CB.c.iloc[-1]) if len(CB) else None])

def update(now):
    trades, exits = state(); marks = {}; n = 0
    for t in trades:
        if t["hash"] in exits: continue
        if t.get("legs"):
            ex, mk = update_spread(t, now)
            if ex:
                pnl = (ex["price"] - t["entry"]) * t["qty"] - t.get("cost_rs", 2 * COST)
                ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=ex["price"], reason=ex["reason"], exit_time=ex["time"],
                                                  pnl_rs=round(pnl), worst_open_rs=mk["worst_open_rs"], win=bool(pnl > 0))); n += 1
            else: marks[t["hash"]] = mk
            continue
        since = pd.Timestamp(t["entry_time"]); C = candles(t["instrument_key"], since); sgn = 1 if t["side"] == "BUY" else -1
        ex = None; worst = 0.0
        for r in C.itertuples():
            adverse = (r.l - t["entry"]) if sgn > 0 else (t["entry"] - r.h); worst = min(worst, adverse * t["qty"])
            hit_t = t.get("target") is not None and ((r.h >= t["target"]) if sgn > 0 else (r.l <= t["target"]))
            hit_s = t.get("stop") is not None and ((r.l <= t["stop"]) if sgn > 0 else (r.h >= t["stop"]))
            if hit_s:      # a gap through the stop fills at the minute's OPEN (worse than the stop), not at the stop (fixed 2-Dec-2026)
                gap = (r.o <= t["stop"]) if sgn > 0 else (r.o >= t["stop"])
                ex = dict(reason="stop-loss" + (" (gapped through the stop: filled at the open)" if gap else ""), price=float(r.o) if gap else t["stop"], time=str(r.t)); break
            if hit_t: ex = dict(reason="target", price=t["target"], time=str(r.t)); break
            ht = t.get("hold_till")
            if ht and ht != "expiry" and r.t.date() >= pd.Timestamp(ht).date() and r.t.time() >= pd.Timestamp("15:29").time():
                ex = dict(reason="time limit (hold till %s)" % ht, price=float(r.c), time=str(r.t)); break
        if ex is None and t.get("expiry"):
            e = pd.Timestamp(t["expiry"]).date()
            if now.date() > e or (now.date() == e and (now.hour, now.minute) >= common.cas(e)["close_known"]):
                ps = parse(t["symbol"]); S, sb = settlement_price(t["symbol"], e)     # 3:00-3:30 PM VWAP from 7-Dec-2026, official close before
                if ps and S is not None:
                    pay = max(S - ps[2], 0) if ps[3] == "CE" else max(ps[2] - S, 0)
                    ex = dict(reason="expiry settlement (%s)" % sb, price=round(pay, 2), time=str(pd.Timestamp(e).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=15, minutes=30)))
        if ex:
            pnl = (ex["price"] - t["entry"]) * sgn * t["qty"] - COST
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=ex["price"], reason=ex["reason"], exit_time=ex["time"],
                                              pnl_rs=round(pnl), worst_open_rs=round(worst), win=bool(pnl > 0))); n += 1
        else:
            last = float(C.c.iloc[-1]) if len(C) else (quote(t["instrument_key"]).get("ltp") or t["entry"])
            marks[t["hash"]] = dict(ltp=last, open_pnl_rs=round((last - t["entry"]) * sgn * t["qty"] - COST), worst_open_rs=round(worst), candles=len(C))
    return n, marks

def pending_entries(sig, now):
    """Firing signals that are NOT yet a paper trade, with the reason (shown in the app so nothing looks missing)."""
    trades, exits = state(); hm = (now.hour, now.minute)
    openkey = {(t["id"], _und(t["symbol"]), t.get("expiry")) for t in trades if t["hash"] not in exits}     # + expiry (5-Dec-2026): next week's trade of the same rule is a new trade
    today = {(t["id"], t["entry_date"]) for t in trades}
    out = []
    for o in sig.get("signals", []):
        if o["status"] != "FIRES" or not o.get("instrument_key"): continue
        _p = parse(o["symbol"])
        if (o["id"], _und(o["symbol"]), str(_p[1].date()) if _p else None) in openkey or (o["id"], str(now.date())) in today: continue
        if now.weekday() >= 5: why = "market closed"
        elif hm < common.cas(now.date())["close_known"]: why = "closing-price rule: paper entry right after the official close (closing auction), in the 3:33 PM run, if the signal is still true on the close"
        elif hm <= common.cas(now.date())["deriv_close"]: why = "entering now: official close known, options still trading"
        else: why = "signal still firing after options stopped trading - not traded"
        out.append(dict(id=o["id"], name=o["name"], family=o["family"], side=o["side"], symbol=o["symbol"], price=o.get("price"), reason=why))
    return out

def _disclosures():
    """Audit findings the user must see next to the P&L (SA 450 uncorrected misstatements, from the latest SA audit)."""
    import glob as _g
    f = sorted(_g.glob(common.ROOT + "research/results/audit_sa_full_*.json"))
    try: d = json.load(open(f[-1])) if f else {}
    except Exception: d = {}
    m = (d.get("SA450") or {})
    items = [dict(item=x["item"], rs=x["rs"], range_rs=x.get("range_rs")) for x in m.get("misstatements", []) if x.get("rs")]
    out = []
    ex = ledger.read("paper_exits"); tr = {t["hash"]: t for t in ledger.read("paper_trades")}
    cor = [dict(id=e["id"], action=e["entry_correction"], old_pnl_rs=next((x["pnl_rs"] for x in ex if x["hash"] == e.get("corrects")), None),     # the booked exit the VOID replaced (I7: the gap-corrected -7,909)
                new=next((dict(entry=t["entry"], time=t["entry_time"][11:16]) for t in tr.values() if t.get("corrects_trade") == e["trade_hash"]), None)) for e in ex if e.get("entry_correction")]
    if cor:
        old_tot = sum(c["old_pnl_rs"] or 0 for c in cor) + sum(x["pnl_rs"] for t_, x in {x["trade_hash"]: x for x in ex}.items() if not x.get("void") and t_ not in {e["trade_hash"] for e in ex if e.get("entry_correction")} and not tr.get(t_, {}).get("corrects_trade"))
        new_tot = sum(x["pnl_rs"] for x in {x["trade_hash"]: x for x in ex}.values() if not x.get("void"))
        out.append(dict(kind="corrections", items=cor, old_total_rs=old_tot, new_total_rs=new_tot, date="2026-12-06", why="SA audit: entries taken before the official close (30-Nov). Re-booked at the rule time and exits re-simulated; S-ADANIENT voided because its signal did not fire on the official close. Original lines stay in the ledger as VOID."))
    if not items: return out
    return out + [dict(items=items, gross_rs=m.get("gross_rs"), net_rs=m.get("net_rs"), overall_rs=m.get("overall"), restated_realised_rs=m.get("restated_realised_rs"),
                 opinion=(d.get("SA700") or {}).get("opinion", "").split(" - ")[0], limitation=d.get("SA450_limitation", ""), audit=os.path.basename(f[-1]))]

def _method_meta(t, sig):
    """8-Dec-2026 (user): show every paper trade with its segment (index / stock), the method used and the historical probability."""
    u = _und(t.get("symbol")); kind = "Index" if u in _UK else "Stock"
    a = next((x for x in (sig or {}).get("all_strategies", []) if x.get("id") == t.get("id")), None)
    if a:
        r = a.get("rating") or {}
        return dict(segment=kind, method=a.get("name") or t.get("name"), prob_pct=r.get("win"), prob_basis="historical win rate, %s trades (%s)" % (r.get("trades", "?"), r.get("basis", "")))
    if str(t.get("id", "")).startswith("S-"):
        pat = str(t.get("name", "")).split(" · ")[-1]
        try:
            import m9_pattern_scanner as m9; pl = m9.RRPLAN.get(pat)
        except Exception: pl = None
        if pl:
            return dict(segment=kind, method="Stock call option, 1:2 target/stop, after a '%s' candle" % pat, prob_pct=round(min(pl["win_dev"], pl["win_rec"]), 1),
                        prob_basis="historical TARGET-HIT rate of the 1:2 plan, weaker of 2016-24 (%d trades) and Jul-2024+ (%d trades). Trades that hit neither target nor stop exit at the %d-session limit, so the 1:2 breakeven of 33%% does not apply: history average per trade %+.1f%% / %+.1f%%" % (pl["n_dev"], pl["n_rec"], pl.get("hold", 20), pl["ev_dev"], pl["ev_rec"]))
        return dict(segment=kind, method="Stock call option after a '%s' candle" % pat, prob_pct=None, prob_basis="")
    return dict(segment=kind, method=t.get("name"), prob_pct=t.get("history_win"), prob_basis="")

def build_state(sig, marks, now):
    trades, exits = state(); ex = exits
    op = [dict(t, **marks.get(t["hash"], {})) for t in trades if t["hash"] not in ex]
    cl_all = [dict(t, exit=ex[t["hash"]]) for t in trades if t["hash"] in ex]
    cl = [c for c in cl_all if not c["exit"].get("void")]
    # retroactive entry risk: tag trades that WOULD have been blocked (kept for comparison, excluded from totals)
    import risk_meter as _rm
    for x in cl_all + op:
        if not x.get("entry_risk"):
            try:
                _er = _rm.assess_entry(dict(id=x["id"], entry=float(x["entry"]), target=x.get("target"), stop=x.get("stop"),
                    side=x.get("side"), family=x.get("family"), expiry=x.get("expiry"), qty=x.get("lot")))
                x["entry_risk"] = _er
                if _er["verdict"] == "BLOCK": x["retroactive_block"] = True
            except Exception: pass
    cl_active = [c for c in cl if not c.get("retroactive_block")]
    cl_blocked = [c for c in cl if c.get("retroactive_block")]
    op_active = [o for o in op if not o.get("retroactive_block")]
    for x in op + cl_all: x.update(_method_meta(x, sig))
    import min_profit       # 10-Dec-2026 user rule (H-55): execute only if the probable profit is >= the config minimum; 24-Dec-2026: star-based + current trade profit
    _sig_stars = {a["id"]: (a.get("rating") or {}).get("stars") for a in sig.get("all_strategies", [])}
    for x in op + cl_all:
        x["exp_profit"] = x.get("exp_profit_at_entry") or min_profit.expected(x["id"], x.get("side"), x.get("entry"), x.get("qty"), x.get("lot"), x.get("name"), x.get("symbol"), x.get("underlying_at_entry"), target=x.get("target"), stop=x.get("stop"), stars=_sig_stars.get(x["id"]))
    cf = OUT + "paper_capital.json"   # capital at entry: measured the first time a trade is seen, then kept (return % uses it)
    try: cap = json.load(open(cf))
    except Exception: cap = {}
    for o in op:
        o["capital_rs"], o["capital_basis"] = margin(o["instrument_key"], o["qty"], o["side"], o.get("symbol"), o.get("entry"))
        if o["capital_rs"] and o["hash"] not in cap: cap[o["hash"]] = dict(rs=o["capital_rs"], basis=o["capital_basis"], measured=str(now)[:16])
        if o["hash"] in cap: o["capital_at_entry_rs"] = cap[o["hash"]]["rs"]
    for c in cl_all:
        if c["exit"].get("void"): continue
        if c["hash"] not in cap:
            r, b = margin(c["instrument_key"], c["qty"], c["side"], c.get("symbol"), c.get("entry"))
            cap[c["hash"]] = dict(rs=r, basis=b + " (measured after the trade closed)", measured=str(now)[:16])
        c["capital_rs"] = cap[c["hash"]]["rs"]; c["capital_basis"] = cap[c["hash"]]["basis"]
        c["return_pct"] = round(c["exit"]["pnl_rs"] / c["capital_rs"] * 100, 2) if c["capital_rs"] else None
    json.dump(cap, open(cf, "w"), indent=1)
    for o in op:          # why did it move? (underlying / time decay / IV) + today's underlying move
        uk = und_key(o.get("symbol")); uq = quote(uk) if uk else {}
        if o.get("legs"):       # two-leg spread: the one-option Black-Scholes split does not apply
            if uq.get("ltp") and uq.get("chg") is not None and uq["ltp"] != uq["chg"]: o["underlying_today_pct"] = round(uq["chg"] / (uq["ltp"] - uq["chg"]) * 100, 2)
            o["why"] = None; continue
        if uq.get("ltp") and uq.get("chg") is not None:
            o["underlying_today_pct"] = round(uq["chg"] / (uq["ltp"] - uq["chg"]) * 100, 2) if uq["ltp"] != uq["chg"] else None
        fk = fut_key(o.get("symbol"))       # index options: use the same-expiry FUTURE (trades continuously; the index freezes in the auction)
        if fk:
            fq = quote(fk); pz = parse(o["symbol"])
            if fq.get("ltp") and fq.get("chg") is not None: o["future_today_pct"] = round(fq["chg"] / (fq["ltp"] - fq["chg"]) * 100, 2)
            try:
                c0 = candles(fk, pd.Timestamp(o["entry_time"])); F0 = float(c0.c.iloc[0]) if len(c0) else None
                T_ = lambda ts: max((pd.Timestamp(str(pz[1].date()) + " 15:30", tz="Asia/Kolkata") - pd.Timestamp(ts)).total_seconds() / 31536000, 0)
                S0 = F0 * np.exp(-0.065 * T_(o["entry_time"])) if F0 else None; S1 = fq["ltp"] * np.exp(-0.065 * T_(now)) if fq.get("ltp") else None
                o["why"] = why_moved(o, S0, S1, now)
                if o["why"]: o["why"]["basis"] = "futures (continuous market, carry removed)"; o["why"]["future_entry"] = F0; o["why"]["future_now"] = fq.get("ltp")
                continue
            except Exception: pass
        S0 = o.get("underlying_at_entry")
        if not S0 and uk:
            try: c0 = candles(uk, pd.Timestamp(o["entry_time"])); S0 = float(c0.c.iloc[0]) if len(c0) else None
            except Exception: S0 = None
        try: o["why"] = why_moved(o, S0, uq.get("ltp"), now)
        except Exception: o["why"] = None
    prem = sum(o["capital_rs"] or 0 for o in op if o["side"] == "BUY"); mrg = sum(o["capital_rs"] or 0 for o in op if o["side"] == "SELL")
    rat = {a["id"]: a for a in sig.get("all_strategies", [])}
    sc = {}
    _sp = [dict(id=R["id"], name=R["name"], family="INDEX-OPT", rating=dict(win=R["hist_win"], stars=None)) for R in SPREAD_OF.values()]
    for a in sig.get("all_strategies", []) + [x for x in _sp if x["id"] not in rat]:
        mine = [c for c in cl_active if c["id"] == a["id"] and not c.get("manual")]; o_ = [o for o in op_active if o["id"] == a["id"]]
        pn = [c["exit"]["pnl_rs"] for c in mine]; w = [p for p in pn if p > 0]; l = [p for p in pn if p <= 0]
        sl = [c["entry"] - c["signal_price"] for c in mine + o_ if c.get("signal_price")]
        sc[a["id"]] = dict(name=a["name"], family=a["family"], stars=(a.get("rating") or {}).get("stars"), history_win=(a.get("rating") or {}).get("win"),
                           signals=sum(1 for s in ledger.read("strategy_signals") if s.get("id") == a["id"] and s.get("status") == "FIRES"),
                           closed=len(mine), open=len(o_), wins=len(w), win_pct=round(len(w) / len(mine) * 100, 1) if mine else None,
                           total_pnl_rs=int(sum(pn)), capital_used_rs=int(sum(c.get("capital_rs") or 0 for c in mine)),
                           return_on_capital_pct=round(sum(pn) / sum(c.get("capital_rs") or 0 for c in mine) * 100, 2) if sum(c.get("capital_rs") or 0 for c in mine) else None, avg_win_rs=round(np.mean(w)) if w else None, avg_loss_rs=round(np.mean(l)) if l else None,
                           avg_entry_vs_signal=round(float(np.mean(sl)), 2) if sl else None,
                           verdict=("no forward trades yet" if not mine else "too few trades to judge (%d of 30)" % len(mine) if len(mine) < 30 else
                                    ("in line with history" if abs(len(w) / len(mine) * 100 - ((a.get("rating") or {}).get("win") or 0)) <= 10 else "differs from history by more than 10 points")))
    allp = [c["exit"]["pnl_rs"] for c in cl_active]
    _g = lambda x: (x.get("exp_profit") or {}).get("gate") == "EXECUTE"
    gate = dict(min_rs=min_profit.MIN_RS(), closed=sum(1 for c in cl_active if _g(c)), wins=sum(1 for c in cl_active if _g(c) and c["exit"]["pnl_rs"] > 0), realised_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl_active if _g(c))),
                open=sum(1 for o in op_active if _g(o)), open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op_active if _g(o))),
                below_closed=sum(1 for c in cl_active if not _g(c)), below_realised_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl_active if not _g(c))),
                below_open=sum(1 for o in op_active if not _g(o)), below_open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op_active if not _g(o))),
                note="Every rule trade is still paper-traded and kept in the ledger (the forward test needs all of them). This view counts only the trades whose probable profit at entry (history average x size) was at least the minimum. Trades before 10-Dec-2026 are labelled the same way, from their entry price.")
    reps = sorted(os.path.basename(f)[:-5] for f in glob.glob(REP + "*.json"))
    st = dict(updated=str(now)[:16], open=op, closed=sorted(cl_all, key=lambda c: c["exit"]["exit_time"], reverse=True)[:200], scorecard=sc,
              totals=dict(open=len(op_active), closed=len(cl_active), wins=sum(1 for p in allp if p > 0),
                          win_pct=(lambda R_: round(sum(1 for p in R_ if p > 0) / len(R_) * 100, 1) if R_ else None)([c["exit"]["pnl_rs"] for c in cl_active if not c.get("manual")]),
                          win_pct_all=round(sum(1 for p in allp if p > 0) / len(allp) * 100, 1) if allp else None, rule_closed=sum(1 for c in cl_active if not c.get("manual")),
                          realised_pnl_rs=int(sum(allp)), open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op_active)),
                          invested_premium_rs=int(prem), margin_blocked_rs=int(mrg), capital_in_use_rs=int(prem + mrg),
                          premium_received_rs=int(sum(o["entry"] * o["qty"] for o in op if o["side"] == "SELL")),
                          closed_capital_rs=int(sum(c.get("capital_rs") or 0 for c in cl_active)),
                          return_on_capital_pct=round(sum(allp) / sum(c.get("capital_rs") or 0 for c in cl_active) * 100, 2) if sum(c.get("capital_rs") or 0 for c in cl_active) else None, min_profit_book=gate,
                          blocked_trades=len(cl_blocked), blocked_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl_blocked)),
                          original_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl)),
                          pnl_saved_rs=int(sum(allp)) - int(sum(c["exit"]["pnl_rs"] for c in cl))),
              skips=_live_skips()[-50:], reports=reps[-120:], pending=pending_entries(sig, now), disclosures=_disclosures(),
              blocked_by_risk=[dict(id=c["id"], family=c.get("family"), side=c.get("side"), symbol=c.get("symbol"), entry=c.get("entry"),
                  pnl_rs=c["exit"]["pnl_rs"], exit_reason=c["exit"].get("reason"), entry_risk=c.get("entry_risk")) for c in cl_blocked],
              note="Paper trading only - 1 lot per signal at the live bid/ask. No real order is placed. Trades retroactively blocked by entry risk are excluded from totals but kept for comparison.")
    if not os.environ.get("SL_TEST_MODE"):     # H-54 shadow spreads next to the +0.80 paper trades (no ledger change; see shadow_spreads.py)
        try:
            import shadow_spreads as SS
            rows = SS.compute(op + cl_all, sys.modules[__name__], now); st["shadow_spreads"] = dict(rows=rows, summary=SS.summary(rows, op + cl_all),
                note="Shadow only: the spread version of each +0.80 trade (H-53/H-54), never a real or paper order. Counted for H-54 from 9-Dec-2026.")
        except Exception as e_: st["shadow_spreads"] = dict(rows=[], error=str(e_)[:200])
    try:          # H-56 shadow execution rules (user 10-Dec-2026 "1 2 3 shadow me banao"): daily risk limit, equal-risk sizing, limit order; no ledger change
        import shadow_exec as SE
        rows = SE.compute(op + cl_all, None if os.environ.get("SL_TEST_MODE") else sys.modules[__name__]); st["shadow_exec"] = dict(rows=rows, summary=SE.summary(rows),
            note="Shadow only: the same paper trades executed four other ways (H-56, H-57). Never a real or paper order. Counted from 11-Dec-2026.")
    except Exception as e_: st["shadow_exec"] = dict(rows=[], error=str(e_)[:200])
    try:          # H-58 (user 11-Dec-2026): system-wide risk assessment on every trade
        import risk_assessment as RA
        ra = RA.assess_all(op + cl_all, open_trades=op, closed_trades=cl_all); st["risk_assessment"] = dict(trades=ra, summary=RA.summary(ra),
            note="13-gate risk assessment (H-58/H-59): risk, ratio, sizing, concentration, drawdown breaker, kill switch, max open, theta, slippage, probability check. Read-only label; does not block paper trades.")
    except Exception as e_: st["risk_assessment"] = dict(trades={}, error=str(e_)[:200])
    try:          # 10-Dec-2026 (user): detailed result analysis for the app (read-only view of the same numbers)
        import paper_analysis; st["analysis"] = paper_analysis.analyse(st)
    except Exception as e_: st["analysis"] = dict(error=str(e_)[:200])
    try:          # H-60 (user 11-Dec-2026): strategy health monitor — probability calibration, demotion flags, gate effectiveness
        import strategy_health as SH; st["strategy_health"] = SH.full_health(st)
    except Exception as e_: st["strategy_health"] = dict(error=str(e_)[:200])
    try:          # H-61 (user 11-Dec-2026): smart alerts on the home page
        import alerts as AL; st["alerts"] = AL.generate(st)
    except Exception as e_: st["alerts"] = []
    json.dump(st, open(OUT + "paper_state.json", "w"), indent=1, default=str); return st

def daily_report(sig, st, now, final):
    d = str(now.date()); os.makedirs(REP, exist_ok=True)
    runs = [m for m in ledger.read("strategy_runs") if m["date"] == sig.get("generated_at", "")[:10] or str(m.get("data_snapshot", {}).get("generated_at", ""))[:10] == d]
    v = ledger.verify(); vc = ledger.verify_completeness()
    ist_day = lambda u: str(pd.Timestamp(u).tz_convert("Asia/Kolkata").date()) if u else ""
    _ck = common.cas(d)["close_known"]
    _at = lambda u: pd.Timestamp(u).tz_convert("Asia/Kolkata") if u else None
    _close_runs = [m for m in ledger.read("strategy_runs") if ist_day(m.get("recorded_at_utc")) == d and (lambda t: (t.hour, t.minute) >= _ck)(_at(m.get("recorded_at_utc")))
                   and str((m.get("data_snapshot") or {}).get("data_date", d)) == d]          # only runs on TODAY's close (auditor 5-Dec-2026)
    fires = sorted({x.split("=")[0] for m in _close_runs for x in (m.get("statuses") or []) if x.endswith("=FIRES")})   # FIRES on the official close (runs after close-known; auditor 5-Dec-2026)
    intraday = sorted({s["id"] for s in ledger.read("strategy_signals") if s.get("status") == "FIRES" and ist_day(s.get("recorded_at_utc")) == d} - set(fires))
    entries = [t for t in ledger.read("paper_trades") if t["entry_date"] == d]
    fires = sorted(set(fires) | {t["id"] for t in entries if not t.get("reconstructed")})     # stock 1:2 entries count as fired (5-Dec-2026)
    exits = [e for e in ledger.read("paper_exits") if str(e["exit_time"])[:10] == d]
    expiring = [c for c in st["closed"] if c.get("expiry") == d] + [o for o in st["open"] if o.get("expiry") == d]
    issues = []
    if not all(x["chain_intact"] for x in v.values()): issues.append("ledger hash chain broken")
    if not vc["complete"]: issues.append("strategy record incomplete: %d missing lines" % len(vc["missing"]))
    if now.weekday() < 5 and final and len(runs) < 3: issues.append("only %d system runs recorded today (expected about 7)" % len(runs))
    if final:      # closing auction check: was each closing-rule entry made on the official close?
        for t in entries:
            if t.get("underlying_at_entry") and not t.get("manual"):
                c_ = underlying_close(t["symbol"], d)
                if c_ and abs(t["underlying_at_entry"] / c_ - 1) > 0.0015:
                    issues.append(f"{t['id']} entered with {_und(t['symbol'])} at {t['underlying_at_entry']} but the official close was {c_} - entry was not on the closing price")
    for o in st["open"]:
        if o.get("candles", 1) == 0 and pd.Timestamp(o["entry_time"]).date() < now.date(): issues.append(f"no minute data for open trade {o['symbol']}")
    rep = dict(date=d, final=final, generated=str(now)[:16], version=sig.get("version"), nifty=sig.get("nifty"), vix=sig.get("vix"), runs_today=len(runs),
               fired_today=fires, fired_intraday_only=intraday, entries=entries, exits=exits, open=st["open"], expiry=expiring, totals=st["totals"],
               scorecard={k: v_ for k, v_ in st["scorecard"].items() if v_["closed"] or v_["open"] or k in fires},
               ledger=dict(chains={k: x["chain_intact"] for k, x in v.items()}, complete=vc["complete"]), issues=issues or ["none"],
               note="Paper trading, 1 lot per signal at the live bid/ask. History win % comes from the backtests; forward win % needs about 30 closed trades per strategy before it means much.")
    json.dump(rep, open(REP + d + ".json", "w"), indent=1, default=str)
    if final and not any(r.get("date") == d for r in ledger.read("audit_reports")):
        ledger.append("audit_reports", dict(date=d, sha256=hashlib.sha256(json.dumps(rep, sort_keys=True, default=str).encode()).hexdigest(), entries=len(entries), exits=len(exits), issues=rep["issues"]))
    return rep

def main():
    if os.environ.get("SL_TEST_MODE"): return
    now = IST(); sig = json.load(open(OUT + "signals.json"))
    v = void_duplicates(now); reconstruct_missed(); correct_entries(); correct_gap_fills(); correct_skips(); reinstate_skips(); a = open_new(sig, now); b, marks = update(now); st = build_state(sig, marks, now)
    final = (now.hour, now.minute) >= common.cas(now.date())["close_known"] or now.weekday() >= 5
    if common.is_trading_day(now.date()): rep = daily_report(sig, st, now, final)     # no report on weekends / NSE holidays (6-Dec-2026)
    else: rep = dict(date=str(now.date()), issues=["non-trading day - no report"])
    st = build_state(sig, marks, now)
    ledger.anchor(OUT + "LEDGER_ANCHOR.json")
    print(f"paper: {a} new, {b} closed, {st['totals']['open']} open, {st['totals']['closed']} closed in total; report {rep['date']} ({'final' if final else 'so far'}); issues: {rep['issues']}")

if __name__ == "__main__": main()
