"""Download 30-minute candles 2022-01..today for the 30 scanner stocks (Upstox v3)."""
import os, sys, json, urllib.parse, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../system")); import m9_pattern_scanner as m, common
K = m.keys(); Q = pd.date_range("2022-01-01", pd.Timestamp.today() + pd.offsets.QuarterEnd(), freq="QS")
for s, k in K.items():
    f = common.ROOT + f"data/stk30/{s}.csv"
    if os.path.exists(f): continue
    rows = []
    for a, b in zip(Q[:-1], Q[1:]):
        try: rows += json.loads(common.curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(k, safe='')}/minutes/30/{(b - pd.Timedelta(days=1)):%Y-%m-%d}/{a:%Y-%m-%d}")).get("data", {}).get("candles", [])
        except Exception as e: print(s, a, e)
    d = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v", "oi"]); d["t"] = pd.to_datetime(d.t.str[:19]); d.sort_values("t").drop_duplicates("t").to_csv(f, index=False); print(s, len(d), flush=True)
