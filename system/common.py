"""Shared layer: paths, config, data loaders, option maths, costs, evidence tags, guard."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, os, subprocess, sys, urllib.parse, numpy as np, pandas as pd
from scipy.stats import norm
ROOT = _SLR + ""; DATA = ROOT + "data/"; SYS = ROOT + "system/"
CFG = json.load(open(SYS + "config.json"))
sys.path.insert(0, ROOT + "research/code")
import guard  # noqa: E402  (blocked-method enforcement)
R = 0.065
UA = "Mozilla/5.0 (compatible; strategy-research/1.0)"

def tag(value, category, evidence, note=None):
    """Every output carries its evidence category so the decision layer knows what it may rely on."""
    d = {"value": value, "evidence_category": category, "evidence": evidence}
    if note: d["note"] = note
    return d

def upstox_token():
    """On a home PC there is no session proxy: read the Upstox access token from the environment or secrets/upstox_token.txt (never committed)."""
    t = os.environ.get("UPSTOX_ACCESS_TOKEN")
    p = ROOT + "secrets/upstox_token.txt"
    if not t and os.path.exists(p): t = open(p).read().strip()
    return t
def curl(url, timeout=40, data=None):
    cmd = ["curl", "-s", "-m", str(timeout), "-A", UA, "-H", "Accept: application/json"]
    if data is not None: cmd += ["-X", "POST", "-H", "Content-Type: application/json", "--data-binary", data]
    if "api.upstox.com" in url and upstox_token(): cmd += ["-H", "Authorization: Bearer " + upstox_token()]
    return subprocess.run(cmd + [url], capture_output=True, text=True).stdout

# ---------------- NSE closing auction session (CAS)
def cas(day):
    """Closing timetable for a trading day. From 3-Aug-2026 F&O stocks stop normal trading at 3:15 PM and their close comes from the
    closing auction; NIFTY/BANKNIFTY then stay frozen at the 3:15 value until the official close is printed (seen on 30-Nov-2026:
    NIFTY 25,971.55 frozen 3:15-3:29, official close 26,150.55; ADANIENT 2,722 frozen, auction close 2,639.1). Index/stock options
    keep trading until 3:40 PM (Upstox 1-minute candles to 3:39). Reported SEBI revision from 7-Dec-2026: auction 3:30-3:40 PM,
    derivatives to 3:45 PM (one press source; not confirmed from the circular - the paper engine also checks that the option is
    still trading). close_known = first minute the official close can be used; deriv_close = last minute options trade.
    8-Dec-2026 (Kotak Neo breakdown, confirmed on Upstox 1-minute volume: the expiring NIFTY weekly had zero volume from 3:30): from 7-Dec
    the CAS is 3:30-3:31 reference price, 3:31-3:36 market+limit, 3:36 limit only, random close 3:38-3:40; stock derivatives and
    NON-expiring index derivatives trade to 3:45; EXPIRING index derivatives stop at 3:30 on expiry day (expiring_index_close = last
    minute, 3:29); expiring F&O contracts settle on the underlying's 3:00-3:30 PM VWAP, not the official close."""
    d = pd.Timestamp(str(day)[:10])
    if d >= pd.Timestamp("2026-12-07"): return dict(close_known=(15, 40), deriv_close=(15, 44), auction_start=(15, 30), expiring_index_close=(15, 29), settlement="vwap_1500_1530", rule="CAS revised (reported): auction 3:30-3:40, options to 3:45")
    if d >= pd.Timestamp("2026-08-03"): return dict(close_known=(15, 30), deriv_close=(15, 39), auction_start=(15, 15), expiring_index_close=(15, 39), settlement="close", rule="CAS: F&O stocks auction 3:15-3:30, options to 3:40")
    return dict(close_known=(15, 15), deriv_close=(15, 30), auction_start=(15, 15), expiring_index_close=(15, 30), settlement="close", rule="pre-CAS: normal trading to 3:30")

# ---------------- daily data
PROVISIONAL = {}
def load_daily(u, allow_provisional=True):
    f = DATA + CFG["underlyings"][u]["spot_csv"] + ".csv"
    df = pd.read_csv(f, parse_dates=["t"], index_col="t")[["o", "h", "l", "c"]].astype(float)
    df = df[~df.index.duplicated()].sort_index(); df = df[(df.c > 0)]
    p = DATA + f"provisional_{u}.csv"
    if allow_provisional and os.path.exists(p):
        pr = pd.read_csv(p, parse_dates=["t"], index_col="t")
        pr = pr[pr.index > df.index[-1]]
        if len(pr): df = pd.concat([df, pr[["o", "h", "l", "c"]]]); PROVISIONAL[u] = str(pr.index[-1].date())
    return df
def make_provisional(u):
    """After 15:35 IST, if today's official daily candle is missing, build it from today's 1-minute bars (marked provisional; replaced when the official candle arrives)."""
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    # from the first minute the official close is known (closing auction timetable) - was 15:35, which left the 3:31 PM entry run
    # on YESTERDAY's close (bug found 5-Dec-2026: I9, SELL-80 #4, I10 missed on 4-Dec)
    if now.weekday() >= 5 or (now.hour, now.minute) < cas(now.date())["close_known"]: return None
    df = load_daily(u, allow_provisional=False); today = pd.Timestamp(now.date())
    p = DATA + f"provisional_{u}.csv"
    if df.index[-1] >= today:
        if os.path.exists(p): os.remove(p)
        return None
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try:      # the index quote carries the official close (after the auction) and today's open/high/low
        q = list((json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + key)).get("data") or {}).values())
        q = q[0] if q else {}; o = q.get("ohlc") or {}; lt = pd.Timestamp(int(q.get("last_trade_time", 0)) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
        ck = cas(now.date())["close_known"]; lo = (ck[0], ck[1] - 1) if ck == (15, 30) else ck     # CAS phase 1: the official close is printed in the 15:29 candle (4-Dec)
        ok_time = lt.date() == now.date() and (lt.hour, lt.minute) >= lo
        # auditor 5-Dec-2026: accept only a print from the close-known minute on, and never the value frozen at 3:15 PM (a 15:29 print can
        # still be the frozen value - seen on 3-Dec: 25,613.65 vs official 25,648.5). The 1-minute fallback was removed.
        frozen = None
        try:
            m = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/intraday/{key}/minutes/1")).get("data", {}).get("candles", [])
            f14 = [x for x in m if x[0][11:16] == "15:14"]; frozen = float(f14[0][4]) if f14 else None
        except Exception: pass
        if frozen is not None and q.get("last_price") is not None and abs(float(q["last_price"]) - frozen) < 0.005 and ck == (15, 30): ok_time = False
        if q.get("last_price") and o.get("open") and ok_time:
            pd.DataFrame([[today, o["open"], o["high"], o["low"], q["last_price"]]], columns=["t", "o", "h", "l", "c"]).to_csv(p, index=False)
            return str(today.date())
    except Exception: pass
    return None

NSE_HOLIDAYS = {"2026-12-25"}      # trading holidays the checks must skip (extend each year from the NSE circular)
def is_trading_day(d): d = pd.Timestamp(str(d)[:10]); return d.weekday() < 5 and str(d.date()) not in NSE_HOLIDAYS

_EXP = {}
def option_expiries(u="NIFTY"):
    """All known option expiries for an index: history from the option file + the contracts listed now (nse.json.gz)."""
    if u in _EXP: return _EXP[u]
    ex = set()
    try: ex |= set(pd.to_datetime(pd.read_parquet(DATA + f"opt_{u}.parquet", columns=["expiry"]).expiry.unique()))
    except Exception: pass
    try:
        import gzip
        for x in json.load(gzip.open(DATA + "nse.json.gz")):
            if x.get("instrument_type") in ("CE", "PE") and str(x.get("trading_symbol", "")).startswith(u + " "):
                ex.add(pd.Timestamp(pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").date()))
    except Exception: pass
    _EXP[u] = sorted(ex); return _EXP[u]

def expected_session(now=None):
    """The session whose close the signals SHOULD be built on right now: today after the close is known, else the previous weekday."""
    now = now or pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); d = pd.Timestamp(now.date())
    if is_trading_day(d) and (now.hour, now.minute) >= cas(now.date())["close_known"]: return d
    d = d - pd.Timedelta(days=1)
    while not is_trading_day(d): d -= pd.Timedelta(days=1)          # skip weekends AND NSE holidays (6-Dec-2026 audit)
    return d

def data_freshness():
    """(data_date, expected_date, fresh) for NIFTY/BANKNIFTY - shown on the phone app so stale data is visible (incident 3-4 Dec-2026)."""
    try: dd = min(load_daily(u).index[-1] for u in CFG["underlyings"])
    except Exception: return dict(data_date=None, expected_date=None, fresh=False)
    ex = expected_session(); return dict(data_date=str(dd.date()), expected_date=str(ex.date()), fresh=bool(dd >= ex))

def close_confirmed(day=None):
    """True when today's official close is in the data for NIFTY and BANKNIFTY (official daily candle or a confirmed provisional one).
    Closing-price paper entries wait for this (a run without it retries at the next closing run)."""
    d = pd.Timestamp(str(day or pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").date()))
    try: return all(load_daily(u).index[-1] >= d for u in CFG["underlyings"])
    except Exception: return False

def live_vix():
    """India VIX for today when the VIX daily file has no candle yet (the quote after 3:30 PM is the day's close). None if unavailable."""
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    if now.weekday() >= 5 or (now.hour, now.minute) < (9, 15): return None
    try:
        q = list((json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote("NSE_INDEX|India VIX", safe=""))).get("data") or {}).values())[0]
        lt = pd.Timestamp(int(q.get("last_trade_time", 0)) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
        return float(q["last_price"]) if lt.date() == now.date() and q.get("last_price") else None
    except Exception: return None

def refresh_vix():
    """Append missing India VIX daily candles from Upstox (it was never refreshed before SYS-3.8)."""
    f = DATA + "VIX.csv"; old = pd.read_csv(f, parse_dates=["t"]); last = old.t.max(); today = pd.Timestamp.today().normalize()
    key = urllib.parse.quote("NSE_INDEX|India VIX", safe="")
    try:
        rows = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{key}/days/1/{(today + pd.Timedelta(days=1)):%Y-%m-%d}/{last + pd.Timedelta(days=1):%Y-%m-%d}")).get("data", {}).get("candles", [])
    except Exception: return 0
    new = pd.DataFrame([[pd.Timestamp(r[0][:10]), r[1], r[2], r[3], r[4], r[5], r[6] if len(r) > 6 else 0] for r in rows], columns=old.columns[:7]); new = new[new.t > last]
    if len(new): pd.concat([old, new]).sort_values("t").to_csv(f, index=False)
    return len(new)

def refresh_daily(u):
    """Append missing daily candles from Upstox v3 (credential injected by the session proxy)."""
    f = DATA + CFG["underlyings"][u]["spot_csv"] + ".csv"; old = pd.read_csv(f, parse_dates=["t"])
    last = old.t.max(); today = pd.Timestamp.today().normalize()
    if last >= today: return 0
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try:
        d = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{key}/days/1/{(today + pd.Timedelta(days=1)):%Y-%m-%d}/{last + pd.Timedelta(days=1):%Y-%m-%d}"))
        rows = d.get("data", {}).get("candles", [])
    except Exception: return 0
    new = pd.DataFrame([[pd.Timestamp(r[0][:10]), r[1], r[2], r[3], r[4], r[5], r[6] if len(r) > 6 else 0] for r in rows], columns=old.columns[:7])
    new = new[new.t > last]
    if len(new): pd.concat([old, new]).sort_values("t").to_csv(f, index=False)
    return len(new)

# ---------------- option maths (Black-76 on the same-expiry forward)
def b76(F, K, T, s, cp):
    F, K, T, s, cp = map(np.asarray, (F, K, T, s, cp))
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T); df = np.exp(-R * T)
    return np.where(cp == 1, df * (F * norm.cdf(d1) - K * norm.cdf(d2)), df * (K * norm.cdf(-d2) - F * norm.cdf(-d1)))

def implied_vol(P, F, K, T, cp):
    P, F, K, T, cp = map(lambda x: np.asarray(x, float), (P, F, K, T, cp))
    lo = np.full(P.shape, 0.01); hi = np.full(P.shape, 3.0)
    for _ in range(60):
        mid = (lo + hi) / 2; up = b76(F, K, T, mid, cp) > P; hi = np.where(up, mid, hi); lo = np.where(up, lo, mid)
    iv = (lo + hi) / 2; intrinsic = np.exp(-R * T) * np.maximum(cp * (F - K), 0)
    return np.where((P <= intrinsic + 1e-6) | (iv > 2.95) | (iv < 0.011), np.nan, iv)

def greeks(F, K, T, s, cp):
    F, K, T, s, cp = map(lambda x: np.asarray(x, float), (F, K, T, s, cp))
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); df = np.exp(-R * T)
    return dict(delta=np.where(cp == 1, df * norm.cdf(d1), df * (norm.cdf(d1) - 1)), gamma=df * norm.pdf(d1) / (F * s * np.sqrt(T)),
                vega=df * F * norm.pdf(d1) * np.sqrt(T) / 100, theta=-df * F * norm.pdf(d1) * s / (2 * np.sqrt(T)) / 365)

# ---------------- costs (identical to research s3_options.py / backtest7.py)
LIVE_LOT = {}
def live_lot(u):
    """Current lot size from Upstox option-contract metadata (falls back to the research schedule)."""
    if u in LIVE_LOT: return LIVE_LOT[u]
    try:
        key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
        d = json.loads(curl(f"https://api.upstox.com/v2/option/contract?instrument_key={key}"))["data"]
        LIVE_LOT[u] = int(d[0]["lot_size"])
    except Exception: LIVE_LOT[u] = None
    return LIVE_LOT[u]
def lot(u, t):
    t = pd.Timestamp(t)
    if t >= pd.Timestamp.today().normalize() - pd.Timedelta(days=10) and live_lot(u): return live_lot(u)
    if u == "NIFTY": return 75 if t < pd.Timestamp("2021-07-01") else 50 if t < pd.Timestamp("2024-11-20") else 75
    return 40 if t < pd.Timestamp("2020-05-01") else 25 if t < pd.Timestamp("2023-07-01") else 15 if t < pd.Timestamp("2024-11-20") else 30
def stt_opt(t):
    t = pd.Timestamp(t); return 0.0005 if t < pd.Timestamp("2023-04-01") else 0.000625 if t < pd.Timestamp("2024-10-01") else 0.001 if t < pd.Timestamp("2026-04-01") else 0.0015
def slip_opt(u, prem, dlt, spread_pct=None):
    if spread_pct is not None and spread_pct == spread_pct: return max(0.05, prem * spread_pct / 100 / 2)   # observed half-spread
    a = abs(dlt) if dlt == dlt else 0.5
    pct = 0.02 if a < .05 else 0.006 if a < .15 else 0.0025 if a < .6 else 0.012
    if u == "BANKNIFTY": pct *= 2
    return max(0.05, prem * pct * 1.5)
def option_leg_cost(u, t, prem, dlt, sell, spread_pct=None, settle=False):
    """Realistic per-unit cost in index points for one side of one leg."""
    L = lot(u, t)
    if settle: return 0.00125 * prem + 35 / L if prem > 0 else 0.0
    brk = CFG["costs"]["brokerage_per_order"] / L; txn = 0.0005 * prem; gst = 0.18 * (brk + txn)
    return brk + txn + gst + (stt_opt(t) * prem if sell else 0.00003 * prem) + slip_opt(u, prem, dlt, spread_pct)
def flat_cost_pts(u, t, legs=1):
    return CFG["costs"]["flat_per_trade"] * legs / lot(u, t)
def futures_roundtrip_cost_pct():
    return 0.0007        # same as research backtests (brokerage+STT+exchange+GST+stamp+slippage)
