"""Pattern scanner (H-2026-11-27-21, user's criteria: probability of the option price TOUCHING the target; costs, stops and averages ignored by request).
Patterns kept: >= 90% touch probability in BOTH 2016-2024 and Jul-2024+ (real NSE stock-option prices). Base rate for any day is ~88%, so the edge over random is small.
Output for every firing: stock, pattern, contract, entry (ask), target price (+5%), hold window, probabilities, worst year."""
import json, gzip, os, urllib.parse, numpy as np, pandas as pd
import common
from common import tag, DATA, curl
BOOK = pd.read_csv(common.ROOT + "research/results/h21_pattern_book.csv")
BOOK = BOOK[((BOOK.target_pct == 5) & (BOOK.dev_prob >= 90) & (BOOK.recent_prob >= 90)) | ((BOOK.target_pct == 10) & (BOOK.dev_prob >= 87) & (BOOK.recent_prob >= 85)) | ((BOOK.target_pct == 20) & (BOOK.dev_prob >= 81) & (BOOK.recent_prob >= 76))].copy()
BOOK = BOOK[BOOK.on == "stock"]
_T14 = pd.read_csv(common.ROOT + "research/results/h14_option_touch_table.csv"); _T14 = _T14[_T14.definition.str.startswith("D2") & (_T14.kind == "stock") & (_T14.type == "CE")]
def _avg(pattern, hold, bucket, tgt):
    W = 0 if str(hold) == "to expiry" else int(hold); c = pattern if pattern in ("ALL", "VIX>20", "VIX>25", "Nifty above 200-DMA", "Nifty below 200-DMA", "after Nifty -1.5% day", "after Nifty +1.5% day") else "stock signal: " + pattern
    x = _T14[(_T14.cond == c) & (_T14.W == W) & (_T14.bucket == bucket) & (_T14.definition.str.contains(r"\+%d%%" % int(tgt)))]
    return float(x.exp.iloc[0]) if len(x) else None
BOOK["avg_result_pct"] = [_avg(r.pattern, r.hold_sessions, r.expiry_bucket, r.target_pct) for r in BOOK.itertuples()]
# 1:1 / 1:2 plans (H-2026-11-27-22): per pattern, the RR cell (stock CALL, expiry >= 20 days) positive in both 2016-24 and Jul-2024+ with the best worse-period average
_RRM = pd.read_csv(common.ROOT + "research/results/h22_rr_matrix.csv") if os.path.exists(common.ROOT + "research/results/h22_rr_matrix.csv") else pd.DataFrame()
RRPLAN = {}
if len(_RRM):
    _x = _RRM[(_RRM.kind == "stock") & (_RRM.type == "CE") & (_RRM.bucket == "FAR") & _RRM.RR.isin(["1:1", "1:2"]) & (_RRM.n_dev >= 200) & (_RRM.n_rec >= 50) & (_RRM.ev_dev > 2) & (_RRM.ev_rec > 2)].copy()
    _x = _x[(_x.W >= 5) & (_x.win_dev >= 30) & (_x.win_rec >= 30) & (_x[["ev_dev", "ev_rec"]].min(axis=1) > 3)]; _x["p"] = _x.cond.str.replace("sig:", "", regex=False); _x["worst"] = _x[["ev_dev", "ev_rec"]].min(axis=1)
    for p, g in _x.groupby("p"):
        r = g.sort_values("worst", ascending=False).iloc[0]
        RRPLAN[p] = dict(rr=r.RR, target_pct=int(r["T"]), stop_pct=int(r.S), hold=int(r.W), win_dev=float(r.win_dev), win_rec=float(r.win_rec), ev_dev=float(r.ev_dev), ev_rec=float(r.ev_rec), n_dev=int(r.n_dev), n_rec=int(r.n_rec))
TOP30 = ["HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "SBIN", "AXISBANK", "TCS", "KOTAKBANK", "TATASTEEL", "ADANIENT", "MARUTI", "BHARTIARTL", "LT", "ITC", "ADANIPORTS", "HINDUNILVR", "INDUSINDBK", "M&M", "HINDALCO", "HCLTECH",
         "ASIANPAINT", "TECHM", "TITAN", "BAJAJFINSV", "ULTRACEMCO", "WIPRO", "NTPC", "POWERGRID", "SUNPHARMA", "ONGC"]
def keys():
    p = DATA + "nse.json.gz"
    if not os.path.exists(p): return {}
    return {x["trading_symbol"]: x["instrument_key"] for x in json.load(gzip.open(p)) if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ" and x["trading_symbol"] in TOP30}
def adjust_corporate_actions(sym, key, force=False):
    """Split / bonus guard (6-Dec-2026 audit: TECHM history stayed unadjusted after its 30-Nov action, so the file showed a fake -50% day).
    Once a day: compare our closes with Upstox's (adjusted) daily candles for the last ~3 weeks. If Upstox differs by one steady ratio on
    the older dates, rescale every row up to the last differing date (prices x ratio, volume / ratio) and log it in stk/_adjustments.json."""
    f = DATA + f"stk/{sym}.csv"; lf = DATA + "stk/_adjustments.json"
    try: log = json.load(open(lf))
    except Exception: log = {}
    today = str(pd.Timestamp.today().date())
    sig_ = "%s|%s" % (today, os.path.getsize(f) if os.path.exists(f) else 0)        # re-check when the file changed (e.g. the KV restore brought an old copy)
    if not force and log.get("_checked", {}).get(sym) == sig_: return 0
    try:
        d = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/days/1/{today}/{(pd.Timestamp.today() - pd.Timedelta(days=21)):%Y-%m-%d}") or "{}").get("data", {}).get("candles") or []
    except Exception: d = []
    log.setdefault("_checked", {})
    if not d or not os.path.exists(f): json.dump(log, open(lf, "w"), indent=1); return 0
    up = pd.Series({pd.Timestamp(r[0][:10]): float(r[4]) for r in d}); old = pd.read_csv(f, parse_dates=["t"]); oc = old.set_index("t").c
    both = up.index.intersection(oc.index); r_ = (up[both] / oc[both]).sort_index()
    off = r_[(r_ - 1).abs() > 0.02]
    n = 0
    if len(off) >= 2 and off.std() < 0.002 and float((r_.loc[off.index[-1]:].iloc[1:] - 1).abs().max() if len(r_.loc[off.index[-1]:]) > 1 else 0) < 0.005:
        k = float(off.median()); cut = off.index[-1]; m = old.t <= cut
        for c in ("o", "h", "l", "c"): old.loc[m, c] = (old.loc[m, c] * k).round(2)
        if "v" in old.columns: old.loc[m, "v"] = (old.loc[m, "v"] / k).round().astype(int)
        old.to_csv(f, index=False); n = int(m.sum())
        log.setdefault(sym, []).append(dict(factor=round(k, 5), up_to=str(cut.date()), rows=n, applied=today, basis="Upstox adjusted daily candles",
                                            **({"note": "re-applied after a KV restore brought back the unadjusted file; net factor applied once to the current data"} if log.get(sym) else {})))
    log["_checked"][sym] = "%s|%s" % (today, os.path.getsize(f))
    json.dump(log, open(lf, "w"), indent=1); return n

def _quote_close_bar(key, now):
    """Today's official daily bar from the Upstox quote (8-Dec-2026 audit: the 1-minute candles stop at 15:39 with zero volume and miss the
    closing-auction print - DIVISLAB 1-minute 12,696 vs official close 12,705). Used only once the close is known and the quote's last trade
    is today at/after the auction start (the auction or post-close trade carries the official close)."""
    C_ = common.cas(now.date())
    if (now.hour, now.minute) < C_["close_known"]: return None
    try:
        q = list((json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote(key, safe="")) or "{}").get("data") or {}).values())
        q = q[0] if q else None
        td = pd.Timestamp(int(q["last_trade_time"]) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
    except Exception: return None
    if not q or not q.get("ohlc") or td.date() != now.date() or (td.hour, td.minute) < C_["auction_start"]: return None
    o = q["ohlc"]; return [pd.Timestamp(now.date()), o["open"], o["high"], o["low"], o["close"], q.get("volume") or 0, 0]

# refresh_stock: append missing sessions to data/stk/<sym>.csv. Past sessions come from Upstox's official daily candles; rows of the last
# ~3 weeks are re-checked against them every run and replaced if they differ (a stop-gap row built from 1-minute candles or the quote is
# overwritten once the official candle is published - 8-Dec-2026 audit). Today's row (after the close is known) comes from the quote close.
def refresh_stock(sym, key):
    adjust_corporate_actions(sym, key)
    f = DATA + f"stk/{sym}.csv"
    if not os.path.exists(f): return 0
    old = pd.read_csv(f, parse_dates=["t"]); last = old.t.max(); today = pd.Timestamp.today().normalize()
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); cols = list(old.columns[:7])
    since = min(last + pd.Timedelta(days=1), today - pd.Timedelta(days=21))
    try:
        d = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/days/1/{(today + pd.Timedelta(days=1)):%Y-%m-%d}/{since:%Y-%m-%d}") or "{}").get("data", {}).get("candles", [])
    except Exception: d = []
    off = pd.DataFrame([[pd.Timestamp(r[0][:10]), r[1], r[2], r[3], r[4], r[5], r[6] if len(r) > 6 else 0] for r in d], columns=cols)
    off = off[off.t < today]                                    # today's daily candle can be partial (pre-auction); today comes from the quote
    x = old.set_index("t"); n = 0
    for _, r in off.iterrows():
        if r.t in x.index:
            if abs(float(x.loc[r.t, "c"]) - float(r.c)) > 1e-6 or abs(float(x.loc[r.t, "h"]) - float(r.h)) > 1e-6 or abs(float(x.loc[r.t, "l"]) - float(r.l)) > 1e-6:
                x.loc[r.t, cols[1:]] = r[cols[1:]].values; n += 1
        else: x.loc[r.t] = r[cols[1:]].values; n += 1
    # Upstox often publishes stock DAILY candles only the next morning. Stop-gap for missing finished PAST sessions: build the row from
    # 1-minute candles (replaced above once the official candle appears).
    have = set(x.index)
    for day in pd.bdate_range(last + pd.Timedelta(days=1), today - pd.Timedelta(days=1)):
        if day in have or not common.is_trading_day(day.date()): continue
        try: m = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/minutes/1/{day:%Y-%m-%d}/{day:%Y-%m-%d}") or "{}").get("data", {}).get("candles") or []
        except Exception: m = []
        m = sorted(z for z in m if z[0][:10] == f"{day:%Y-%m-%d}")
        if len(m) >= 300: x.loc[day] = [m[0][1], max(z[2] for z in m), min(z[3] for z in m), m[-1][4], sum(z[5] for z in m), 0]; n += 1
    if common.is_trading_day(today.date()):
        b = _quote_close_bar(key, now)                          # CAS-aware: only after close_known, only with an auction/post-close trade
        if b and (today not in x.index or abs(float(x.loc[today, "c"]) - float(b[4])) > 1e-6 or abs(float(x.loc[today, "l"]) - float(b[3])) > 1e-6):
            x.loc[b[0]] = b[1:]; n += 1                         # also corrects a stop-gap row for today built from stuck 1-minute candles
    if n: x.reset_index().rename(columns={"index": "t"})[cols + list(old.columns[7:])].sort_values("t").to_csv(f, index=False, date_format="%Y-%m-%d %H:%M:%S")
    return n
def _signals_fn():
    import s2_common as S2
    src = open(common.ROOT + "research/code/h11_stock_techniques.py").read(); ns = {"S2": S2, "np": np, "pd": pd}
    exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")], ns); return ns["signals"], S2
def option_for(key, sym, bucket, live):
    if not live: return None
    try:
        ex = sorted({x["expiry"] for x in json.loads(curl(f"https://api.upstox.com/v2/option/contract?instrument_key={urllib.parse.quote(key, safe='')}"))["data"]})
        t = pd.Timestamp.today().normalize(); ex = [e for e in ex if ((pd.Timestamp(e) - t).days >= 20) == bucket.startswith("FAR") and (pd.Timestamp(e) - t).days >= 3]
        if not ex: return None
        e = ex[0]; js = json.loads(curl(f"https://api.upstox.com/v2/option/chain?instrument_key={urllib.parse.quote(key, safe='')}&expiry_date={e}"))["data"]
        S = js[0]["underlying_spot_price"]; row = min(js, key=lambda r: abs(r["strike_price"] - S)); m = row["call_options"]["market_data"]
        return dict(contract=f"{sym} {e} {row['strike_price']:.0f} CE", expiry=e, strike=row["strike_price"], spot=S, bid=m.get("bid_price"), ask=m.get("ask_price"), ltp=m.get("ltp"), oi=m.get("oi"), volume=m.get("volume"), instrument_key=row["call_options"].get("instrument_key"),
                    lot=int(json.loads(curl(f"https://api.upstox.com/v2/option/contract?instrument_key={urllib.parse.quote(key, safe='')}"))["data"][0]["lot_size"]))
    except Exception as e_: return dict(error=str(e_)[:120])
_AG = pd.read_csv(common.ROOT + "research/results/h24_intraday_agreement.csv") if os.path.exists(common.ROOT + "research/results/h24_intraday_agreement.csv") else pd.DataFrame()
def _agree(pattern):
    """H-24: share of intraday (running-candle) signals at the latest tested cut time that still fired at the real close."""
    if _AG.empty: return None
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").strftime("%H:%M"); cuts = sorted(c for c in _AG.cut.unique() if c <= now)
    if not cuts: return None
    x = _AG[(_AG.cut == cuts[-1]) & (_AG.pattern == pattern)]
    return float(x.still_at_close_pct.iloc[0]) if len(x) and x.still_at_close_pct.iloc[0] == x.still_at_close_pct.iloc[0] else None
def live_quotes(K):
    """During market hours (09:15-15:30 IST, weekdays): today's running candle for each stock from Upstox quotes."""
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    if now.weekday() < 5 and (now.hour, now.minute) < (9, 15): return {}
    out = {}
    try:
        js = json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote(",".join(K.values()), safe=",")))["data"]
        inv = {v: k for k, v in K.items()}
        for _, q in js.items():
            s = inv.get(q.get("instrument_token")) or q.get("symbol")
            if s in K and q.get("ohlc"):
                try: td = pd.Timestamp(int(q["last_trade_time"]) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
                except Exception: td = now
                closed = td.date() < now.date() or (now.hour, now.minute) >= common.cas(now.date())["close_known"]
                out[s] = dict(t=pd.Timestamp(td.date()), o=q["ohlc"]["open"], h=q["ohlc"]["high"], l=q["ohlc"]["low"], c=q["last_price"], v=q.get("volume", 0), closed=closed)
        n = json.loads(curl("https://api.upstox.com/v2/market-quote/ltp?instrument_key=" + urllib.parse.quote("NSE_INDEX|Nifty 50", safe="")))["data"]
        out["_NIFTY"] = float(list(n.values())[0]["last_price"])
    except Exception: return {k: v for k, v in out.items()}
    return out
def scan(live=False, refresh=True):
    K = keys(); sigf, S2 = _signals_fn(); nif = S2.NIFTY.c; vix = S2.VIX
    if refresh:
        for s, k in K.items(): refresh_stock(s, k)
    hits = []; asof = None; LQ = live_quotes(K) if live else {}
    for s in TOP30:
        f = DATA + f"stk/{s}.csv"
        if not os.path.exists(f): continue
        df = S2.ohlc(f); df = df[df.index >= "2025-01-01"]
        if len(df) < 260: continue
        prov = False
        if s in LQ and isinstance(LQ[s], dict) and df.index[-1] < LQ[s]["t"]:
            q = LQ[s]; row = pd.DataFrame([[q["o"], q["h"], q["l"], q["c"], q.get("v", 0)]], index=[q["t"]], columns=["o", "h", "l", "c", "v"])
            df = pd.concat([df, row[[c for c in row.columns if c in df.columns]]]); prov = not q.get("closed")
        sg = sigf(df); t = df.index[-1]; asof = t if asof is None or t > asof else asof
        nr = nif.pct_change().get(t, 0) if t in nif.index else ((LQ["_NIFTY"] / nif.iloc[-1] - 1) if "_NIFTY" in LQ else 0)
        ctx = {"after Nifty +1.5% day": bool(nr > 0.015), "after Nifty -1.5% day": bool(nr < -0.015), "VIX>20": bool(vix.reindex([t]).ffill().iloc[0] > 20) if t in vix.index else False}
        for r in BOOK.itertuples():
            fired = ctx.get(r.pattern) if r.pattern in ctx else (bool(sg[r.pattern].iloc[-1]) if r.pattern in sg else False)
            if not fired: continue
            hits.append(dict(stock=s, date=str(t.date()), pattern=r.pattern, option="CALL", expiry_bucket=r.expiry_bucket, hold=r.hold_sessions, target_pct=int(r.target_pct), prob_2016_24=r.dev_prob, n_2016_24=int(r.dev_n),
                             prob_2024_26=r.recent_prob, n_2024_26=int(r.recent_n), worst_year=int(r.worst_year_prob), avg_result_pct=r.avg_result_pct, key=K.get(s), provisional=prov))
    # one row per stock+bucket+hold, keep the best pattern; attach live contract
    H = pd.DataFrame(hits)
    if len(H):
        H = H.sort_values(["prob_2024_26", "prob_2016_24"], ascending=False).drop_duplicates(["stock", "pattern", "expiry_bucket", "hold", "target_pct"])
        rows = []
        for r in H.to_dict(orient="records"):
            oc = option_for(r["key"], r["stock"], r["expiry_bucket"], live) if r["key"] else None
            if oc and not oc.get("error") and oc.get("ask"):
                hold_till = oc["expiry"] if str(r["hold"]) == "to expiry" else str(min(pd.Timestamp(oc["expiry"]), pd.Timestamp(r["date"]) + pd.offsets.BDay(int(r["hold"]))).date())
                r.update(contract=oc["contract"], expiry=oc["expiry"], strike=oc["strike"], hold_till=hold_till, entry_ask=oc["ask"], target_price=round(oc["ask"] * (1 + r["target_pct"] / 100), 2), max_loss_rs_per_lot=round(oc["ask"] * oc["lot"]),
                         target_profit_rs_per_lot=round(oc["ask"] * r["target_pct"] / 100 * oc["lot"]), lot=oc["lot"], oi=oc["oi"], instrument_key=oc.get("instrument_key"))
                pl = RRPLAN.get(r["pattern"])
                if pl and r["expiry_bucket"].startswith("FAR"):
                    a = oc["ask"]; r["rr_plan"] = dict(pl, buy=a, sell_at=round(a * (1 + pl["target_pct"] / 100), 2), stop_at=round(a * (1 - pl["stop_pct"] / 100), 2),
                                                       profit_rs_per_lot=round(a * pl["target_pct"] / 100 * oc["lot"]), loss_rs_per_lot=round(a * pl["stop_pct"] / 100 * oc["lot"]),
                                                       hold_till=str(min(pd.Timestamp(oc["expiry"]), pd.Timestamp(r["date"]) + pd.offsets.BDay(pl["hold"])).date()))
            else: r["contract"] = None if not oc else oc.get("error")
            if r.get("provisional"):
                _ag = _agree(r["pattern"])
                r["live_agreement_pct"] = _ag
                r["timing"] = f"LIVE (candle not closed; {_ag if _ag is not None else '?'}% of such live signals were still valid at the close in 2022-26): signal on today's running candle - can disappear by 3:30 PM; history tested at the close, so buy near 3:15-3:25 PM if still firing"; r.pop("key", None); rows.append(r); continue
            lag = int(np.busday_count(pd.Timestamp(r["date"]).date(), pd.Timestamp.today().date()))
            if not r.get("provisional"): r["timing"] = "fresh: signal on the latest close - buy at today's close / next open" if lag <= 1 else f"STALE: signal from {r['date']} ({lag} sessions ago) - tested entry was that day's close; do not chase"
            r.pop("key", None); rows.append(r)
        H = rows
    else: H = []
    return tag(dict(as_of=str(asof.date()) if asof is not None else None, patterns_tracked=BOOK.pattern.nunique(), base_rate_any_day="~88% (FAR stock call touching +5% at some point before expiry)",
                    note="Signals like 'after Nifty +1.5% day' fire on many stocks at once - these are ONE market bet, not independent trades.", rule="BUY the ATM CALL of the stock (expiry bucket as shown) at the ask; SELL when the option price touches the target (+5%); otherwise exit at the end of the hold window. No stop (user rule) - maximum loss is the premium.",
                    firing=H, book=BOOK.to_dict(orient="records")), "D", "H-2026-11-27-21: probability-only criteria at user request; small edge over the 88% base rate; forward ledger watch")
