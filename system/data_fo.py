"""Incremental update of the NSE F&O bhavcopy store and the NIFTY/BANKNIFTY option panel, plus live Upstox option chain in the same schema."""
import io, os, zipfile, json, urllib.parse, numpy as np, pandas as pd
from common import DATA, CFG, curl, implied_vol, greeks, R
MAP_NEW = {"IDO": "OPTIDX", "IDF": "FUTIDX", "STO": "OPTSTK", "STF": "FUTSTK"}
def _url(t): return f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{t:%Y%m%d}_F_0000.csv.zip"
def _norm(df):
    return pd.DataFrame({"inst": df.FinInstrmTp.map(MAP_NEW), "sym": df.TckrSymb, "expiry": pd.to_datetime(df.XpryDt), "strike": df.StrkPric.fillna(0),
        "type": df.OptnTp.fillna("XX"), "open": df.OpnPric, "high": df.HghPric, "low": df.LwPric, "close": df.ClsPric, "settle": df.SttlmPric,
        "contracts": df.TtlTradgVol / df.NewBrdLotQty.replace(0, 1), "oi": df.OpnIntrst, "chg_oi": df.ChngInOpnIntrst, "und": df.UndrlygPric})
def fetch_day(t):
    f = DATA + f"fo/{t:%Y%m%d}.csv.gz"
    if os.path.exists(f): return True
    raw = __import__("subprocess").run(["curl", "-s", "-m", "60", "-A", "strategy-research/1.0", _url(t)], capture_output=True).stdout
    try: z = zipfile.ZipFile(io.BytesIO(raw)); df = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
    except Exception: return False
    d = _norm(df); d["date"] = t; dte = (d.expiry - t).dt.days
    keep = d.inst.isin(["FUTIDX", "FUTSTK"]) | ((d.inst == "OPTIDX") & d.sym.isin(["NIFTY", "BANKNIFTY"]) & (dte <= 70))
    d[keep].to_csv(f, index=False, compression="gzip"); return True
def panel_rows(d, u, S):
    t = d.date.iloc[0]; o = d[(d.inst == "OPTIDX") & (d.sym == u)].copy()
    if o.empty: return None
    fu = d[(d.inst == "FUTIDX") & (d.sym == u)].set_index("expiry").close; fu = fu[fu > 0].sort_index()
    carry = np.log(fu.iloc[0] / S) / (max((fu.index[0] - t).days, 1) / 365) if len(fu) else 0.05
    o["T"] = np.maximum((o.expiry - t).dt.days, 0.5) / 365; o["F"] = [fu.get(e, np.nan) for e in o.expiry]; o["F"] = o.F.fillna(S * np.exp(carry * o["T"]))
    o["S"] = S; o["px"] = np.where(o.contracts > 0, o.close, o.settle); o = o[(o.px > 0) & (o.strike > S * 0.7) & (o.strike < S * 1.3)]
    cp = np.where(o.type == "CE", 1, -1); o["iv"] = implied_vol(o.px.values, o.F.values, o.strike.values, o["T"].values, cp)
    g = greeks(o.F.values, o.strike.values, o["T"].values, o.iv.values, cp)
    for k, v in g.items(): o[k] = v
    return o[["date", "sym", "expiry", "strike", "type", "open", "high", "low", "close", "settle", "px", "contracts", "oi", "chg_oi", "S", "F", "T", "iv", "delta", "gamma", "vega", "theta"]]
def update(spot):
    """spot: {u: daily DataFrame}. Downloads missing bhavcopies after the panel's last date and appends panel/futures rows."""
    fut = pd.read_parquet(DATA + "futs.parquet"); last = fut.date.max(); added = []
    days = [t for t in spot["NIFTY"].index if t > last]
    if not days: return added
    P = {u: pd.read_parquet(DATA + f"opt_{u}.parquet") for u in ["NIFTY", "BANKNIFTY"]}; newf = []
    for t in days:
        if not fetch_day(t): continue
        d = pd.read_csv(DATA + f"fo/{t:%Y%m%d}.csv.gz", parse_dates=["expiry", "date"]); newf.append(d[d.inst.isin(["FUTIDX", "FUTSTK"])])
        for u in P:
            if t in spot[u].index:
                rows = panel_rows(d, u, spot[u].c.loc[t])
                if rows is not None: P[u] = pd.concat([P[u], rows], ignore_index=True)
        added.append(str(t.date()))
    if added:
        for u in P: P[u].to_parquet(DATA + f"opt_{u}.parquet")
        pd.concat([fut] + newf, ignore_index=True).to_parquet(DATA + "futs.parquet")
    return added
def live_chain(u, expiry):
    """Upstox live chain -> panel schema + bid/ask/spread. IV recomputed with Black-76 on the put-call-parity forward for consistency."""
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    js = json.loads(curl(f"https://api.upstox.com/v2/option/chain?instrument_key={key}&expiry_date={expiry}"))
    rows = []; t = pd.Timestamp.today().normalize(); e = pd.Timestamp(expiry)
    for r in js.get("data", []):
        for side, typ in [("call_options", "CE"), ("put_options", "PE")]:
            m = r[side]["market_data"]; bid, ask = m.get("bid_price") or np.nan, m.get("ask_price") or np.nan
            mid = (bid + ask) / 2 if bid and ask and bid > 0 and ask > 0 else m.get("ltp")
            rows.append(dict(date=t, sym=u, expiry=e, strike=r["strike_price"], type=typ, px=mid, ltp=m.get("ltp"), bid=bid, ask=ask,
                             contracts=m.get("volume", 0), oi=m.get("oi", 0), chg_oi=(m.get("oi", 0) or 0) - (m.get("prev_oi", 0) or 0), S=r["underlying_spot_price"], instrument_key=r[side].get("instrument_key")))
    ch = pd.DataFrame(rows)
    if ch.empty: return ch
    T = max((e - t).days, 0.5) / 365; ch["T"] = T
    c = ch[ch.type == "CE"].set_index("strike").px; p = ch[ch.type == "PE"].set_index("strike").px; S = ch.S.iloc[0]
    k = (c - p).dropna(); k = k[(k.index > S * 0.97) & (k.index < S * 1.03)]
    F = float(np.median(k.values * np.exp(R * T) + k.index.values)) if len(k) else S
    ch["F"] = F; ch["spread_pct"] = (ch.ask - ch.bid) / ch.px * 100
    cp = np.where(ch.type == "CE", 1, -1); ch["iv"] = implied_vol(ch.px.values, F, ch.strike.values, T, cp)
    g = greeks(F, ch.strike.values, T, ch.iv.values, cp)
    for kk, v in g.items(): ch[kk] = v
    return ch
def live_expiries(u):
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try: d = json.loads(curl(f"https://api.upstox.com/v2/option/contract?instrument_key={key}"))["data"]
    except Exception: return []
    return sorted({x["expiry"] for x in d})
