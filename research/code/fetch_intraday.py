import json, subprocess, urllib.parse, pandas as pd, gzip, os
from concurrent.futures import ThreadPoolExecutor
INS = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
for x in json.load(gzip.open("data/nse.json.gz")):
    if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ" and x["trading_symbol"] in ["RELIANCE","HDFCBANK","ICICIBANK","INFY","TCS","SBIN","AXISBANK","LT","ITC","BHARTIARTL"]:
        INS[x["trading_symbol"]] = x["instrument_key"]
months = pd.date_range("2022-01-01", "2026-11-30", freq="MS")
def get(args):
    name, key, m = args
    a = m.strftime("%Y-%m-%d"); b = min(m + pd.offsets.MonthEnd(0), pd.Timestamp("2026-11-25")).strftime("%Y-%m-%d")
    u = f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/minutes/1/{b}/{a}"
    for _ in range(3):
        try:
            d = json.loads(subprocess.run(["curl", "-s", "-m", "60", u], capture_output=True, text=True).stdout)
            if d.get("status") == "success": return name, d["data"]["candles"]
        except Exception: pass
    return name, []
jobs = [(n, k, m) for n, k in INS.items() for m in months]
rows = {n: [] for n in INS}
with ThreadPoolExecutor(4) as ex:
    for i, (n, c) in enumerate(ex.map(get, jobs)):
        rows[n] += c
        if i % 100 == 0: print(i, len(jobs), flush=True)
for n, c in rows.items():
    df = pd.DataFrame(c, columns=["t", "o", "h", "l", "c", "v", "oi"]); df["t"] = pd.to_datetime(df.t.str[:19])
    df = df.drop_duplicates("t").sort_values("t").set_index("t")[["o", "h", "l", "c", "v"]]
    df.to_parquet(f"data/intraday/{n}.parquet"); print(n, len(df), df.index.min(), df.index.max(), flush=True)
