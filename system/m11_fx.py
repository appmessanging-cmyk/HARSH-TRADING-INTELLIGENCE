"""Forex rule scanner (H-2026-11-27-23). 11 pairs, Yahoo daily. Rules found on 2004-2016 and confirmed on 2017-2026:
FX1 (1:1): RSI(2) < 5 and close above 200-DMA -> BUY; target +1 ATR(14), stop -1 ATR, max hold 60 days: 55.9% target-first, avg +0.12 ATR/trade, 9/11 pairs positive.
FX2 (1:2): same trigger; target +1 ATR, stop -0.5 ATR, max hold 20 days: 40.0% target-first (random = 33%), avg +0.10 ATR/trade, 18/23 years positive.
FX3 (1:1, weaker): RSI(2) > 95 and close below 200-DMA -> SELL; target/stop 1.5 ATR, max hold 60 days: 53.3%, +0.10 ATR, 6/11 pairs."""
import os, json, time, subprocess, numpy as np, pandas as pd
import common
from common import tag
PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "EURJPY", "GBPJPY", "EURGBP", "USDINR"]
D = common.ROOT + "data/fx/"
def refresh(p):
    f = D + f"{p}.csv"; old = pd.read_csv(f, parse_dates=["t"]) if os.path.exists(f) else None
    start = int((old.t.max() - pd.Timedelta(days=10)).timestamp()) if old is not None else 1009843200
    try:
        r = subprocess.run(["curl", "-s", "--max-time", "20", "-A", "Mozilla/5.0", f"https://query1.finance.yahoo.com/v8/finance/chart/{p}=X?period1={start}&period2={int(time.time())}&interval=1d"], capture_output=True, text=True).stdout
        j = json.loads(r)["chart"]["result"][0]; q = j["indicators"]["quote"][0]
        n = pd.DataFrame({"t": pd.to_datetime(j["timestamp"], unit="s").normalize(), "o": q["open"], "h": q["high"], "l": q["low"], "c": q["close"]}).dropna()
        d = pd.concat([old, n]) if old is not None else n; d = d.drop_duplicates("t", keep="last").sort_values("t"); os.makedirs(D, exist_ok=True); d.to_csv(f, index=False); return True
    except Exception: return False
def _rsi(c, n=2):
    g = c.diff(); u = g.clip(lower=0).ewm(alpha=1 / n).mean(); dn = (-g.clip(upper=0)).ewm(alpha=1 / n).mean(); return 100 - 100 / (1 + u / dn)
def scan(refresh_data=True):
    rows = []; fresh = 0
    for p in PAIRS:
        if refresh_data: fresh += refresh(p)
        f = D + f"{p}.csv"
        if not os.path.exists(f): continue
        d = pd.read_csv(f, parse_dates=["t"]).set_index("t"); d = d[(d.h >= d[["o", "c"]].max(axis=1) * 0.9999) & (d.l <= d[["o", "c"]].min(axis=1) * 1.0001) & (d.h > d.l)]
        c = d.c; atr = pd.concat([d.h - d.l, (d.h - c.shift()).abs(), (d.l - c.shift()).abs()], axis=1).max(axis=1).rolling(14).mean()
        r2 = _rsi(c).iloc[-1]; m200 = c.rolling(200).mean().iloc[-1]; px = float(c.iloc[-1]); a = float(atr.iloc[-1]); dp = 3 if "JPY" in p or "INR" in p else 5
        base = dict(pair=p, date=str(c.index[-1].date()), close=round(px, dp), atr=round(a, dp), rsi2=round(float(r2), 1), above_200dma=bool(px > m200))
        if r2 < 5 and px > m200:
            rows.append(dict(base, rule="FX1", side="BUY", rr="1:1", entry=round(px, dp), target=round(px + a, dp), stop=round(px - a, dp), hold_days=60, prob=55.9, avg_atr=0.12, hold_till=str((c.index[-1] + pd.offsets.BDay(60)).date())))
            rows.append(dict(base, rule="FX2", side="BUY", rr="1:2", entry=round(px, dp), target=round(px + a, dp), stop=round(px - 0.5 * a, dp), hold_days=20, prob=40.0, avg_atr=0.10, hold_till=str((c.index[-1] + pd.offsets.BDay(20)).date())))
        if r2 > 95 and px < m200:
            rows.append(dict(base, rule="FX3", side="SELL", rr="1:1", entry=round(px, dp), target=round(px - 1.5 * a, dp), stop=round(px + 1.5 * a, dp), hold_days=60, prob=53.3, avg_atr=0.10, hold_till=str((c.index[-1] + pd.offsets.BDay(60)).date())))
    near = []
    for p in PAIRS:
        f = D + f"{p}.csv"
        if not os.path.exists(f): continue
        c = pd.read_csv(f, parse_dates=["t"]).set_index("t").c; near.append(dict(pair=p, rsi2=round(float(_rsi(c).iloc[-1]), 1), above_200dma=bool(c.iloc[-1] > c.rolling(200).mean().iloc[-1])))
    return tag(dict(firing=rows, watch=near, refreshed=fresh, rules={"FX1": "RSI(2)<5 & above 200-DMA: BUY, target +1 ATR, stop -1 ATR, max 60 days - 55.9% (2004-16: 55.8%, 2017-26: 56.0%)",
               "FX2": "same trigger: BUY, target +1 ATR, stop -0.5 ATR, max 20 days - 40.0% (random 33%)", "FX3": "RSI(2)>95 & below 200-DMA: SELL, target/stop 1.5 ATR, max 60 days - 53.3%"},
               note="Daily close entry; same-day target+stop counted as stop. Spot FX, no swap/carry. Spread ~0.02-0.03 ATR leaves ~+0.09 ATR/trade. 99% with RR >= 1:1 was NOT found: best probability was ~95% only with RR 1:60 and negative average."),
               "EXPERIMENTAL", "H-2026-11-27-23 (dev 2004-2016, check 2017-2026)")
if __name__ == "__main__":
    import pprint; pprint.pprint(scan()["value"]["firing"]); print([w for w in scan(False)["value"]["watch"]])
