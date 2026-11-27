"""Daily paper-trading signals for the tested bundle. Self-contained: pulls data from Upstox (session proxy adds the
credential) and Yahoo Finance, prints one JSON row per sleeve. Rules are exactly the ones backtested."""
import json, subprocess, urllib.parse, datetime as dt, pandas as pd, numpy as np
UA = "Mozilla/5.0 (compatible; strategy-research/1.0)"
def curl(url): return subprocess.run(["curl", "-s", "-m", "40", "-A", UA, url], capture_output=True, text=True).stdout
def upstox(key, years=2):
    rows, today = [], dt.date.today()
    for y in range(today.year - years, today.year + 1):
        t = f"{y}-12-31" if y < today.year else str(today)
        d = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/days/1/{t}/{y}-01-01"))
        rows += d.get("data", {}).get("candles", [])
    s = pd.Series({pd.Timestamp(r[0][:10]): float(r[4]) for r in rows}).sort_index(); return s
def yahoo(sym):
    r = json.loads(curl(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range=2y&interval=1d"))["chart"]["result"][0]
    s = pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s").normalize()).dropna()
    return s[~s.index.duplicated()].where(lambda x: x > 0).ffill()
def trend(px, mom=252, fast=True):
    s200, s50, m = px.rolling(200).mean(), px.rolling(50).mean(), px / px.shift(mom) - 1
    A = pd.Series(np.nan, index=px.index); A[(px > s200*1.02) & (m > 0)] = 1; A[(px < s200*0.98) | (m < 0)] = 0; A = A.ffill().fillna(0)
    if not fast: return A
    F = pd.Series(np.nan, index=px.index); F[(A == 1) & (px > s50*1.01)] = 1; F[(A == 0) | (px < s50*0.99)] = 0; return F.ffill().fillna(0)
rows = []; asof = None
n = upstox("NSE_INDEX|Nifty 50"); asof = str(n.index[-1].date()); f1 = int(trend(n).iloc[-1])
rows.append(["Nifty F1 (40%)", "LONG Nifty" if f1 else "CASH", round(n.iloc[-1], 1)])
secs = {"BANK": "Nifty Bank", "IT": "Nifty IT", "PHARMA": "Nifty Pharma", "FMCG": "Nifty FMCG", "AUTO": "Nifty Auto", "METAL": "Nifty Metal", "ENERGY": "Nifty Energy",
        "REALTY": "Nifty Realty", "MEDIA": "Nifty Media", "PSUBANK": "Nifty PSU Bank", "INFRA": "Nifty Infra", "MID100": "NIFTY MIDCAP 100", "NEXT50": "Nifty Next 50"}
sc = {k: (lambda s: s.iloc[-22] / s.iloc[-127] - 1)(upstox(f"NSE_INDEX|{v}", 1)) for k, v in secs.items()}
top3 = sorted(sc, key=sc.get, reverse=True)[:3]
rows.append(["Sector rotation (25%)", ("LONG " + ", ".join(top3)) if f1 else "CASH (Nifty filter off)", ", ".join(f"{k} {sc[k]*100:.1f}%" for k in top3)])
fx = yahoo("INR=X"); comm = {}
for k, s in {"CRUDE": "CL=F", "NATGAS": "NG=F", "COPPER": "HG=F", "GOLD": "GC=F", "SILVER": "SI=F"}.items():
    p = (yahoo(s) * fx).dropna(); comm[k] = int(trend(p, 126, fast=False).iloc[-1])
on = [k for k, v in comm.items() if v]
rows.append(["Commodity trend (35%)", ("LONG " + ", ".join(on)) if on else "CASH", json.dumps(comm)])
b = yahoo("BTC-USD").resample("W-SUN").last(); btc_on = int(b.iloc[-1] > b.rolling(40).mean().iloc[-1])
rows.append(["BTC 40-week trend (optional 5%)", "LONG BTC" if btc_on else "CASH", round(b.iloc[-1])])
print(json.dumps({"as_of": asof, "rows": rows}))
