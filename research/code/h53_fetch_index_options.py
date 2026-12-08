"""H-53 data step: rebuild NIFTY/BANKNIFTY daily option history 2016-01..2025-06 from the public NSE F&O bhavcopies (the 2016-2025 panel used by
H-22/H-27 is not in this container). Keeps index options with 3-70 days to expiry and strikes within +-15% of the index close. One parquet per
month in data/opt_hist/ (git-ignored; rebuild with this script)."""
import os, io, sys, zipfile, subprocess, pandas as pd
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")) + "/"
OUT = ROOT + "data/opt_hist/"; os.makedirs(OUT, exist_ok=True)
SP = {"NIFTY": pd.read_csv(ROOT + "data/NIFTY.csv", parse_dates=["t"]).set_index("t").c, "BANKNIFTY": pd.read_csv(ROOT + "data/BANK.csv", parse_dates=["t"]).set_index("t").c}
days = [t for t in SP["NIFTY"].index if pd.Timestamp("2016-01-01") <= t < pd.Timestamp("2025-06-02")]
def url(t):
    if t < pd.Timestamp("2024-07-08"):
        return f"https://archives.nseindia.com/content/historical/DERIVATIVES/{t:%Y}/{t.strftime('%b').upper()}/fo{t:%d}{t.strftime('%b').upper()}{t:%Y}bhav.csv.zip"
    return f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{t:%Y%m%d}_F_0000.csv.zip"
def get(t):
    r = subprocess.run(["curl", "-s", "-m", "90", "--retry", "3", "-A", "Mozilla/5.0 (research)", url(t)], capture_output=True)
    try:
        z = zipfile.ZipFile(io.BytesIO(r.stdout)); df = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
    except Exception:
        return t, None
    df.columns = [c.strip() for c in df.columns]
    if "INSTRUMENT" in df.columns:
        d = pd.DataFrame({"inst": df.INSTRUMENT.str.strip(), "sym": df.SYMBOL.str.strip(), "expiry": pd.to_datetime(df.EXPIRY_DT.str.strip(), format="%d-%b-%Y"),
                          "strike": df.STRIKE_PR, "type": df.OPTION_TYP.str.strip(), "open": df.OPEN, "high": df.HIGH, "low": df.LOW, "close": df.CLOSE,
                          "settle": df.SETTLE_PR, "contracts": df.CONTRACTS, "oi": df.OPEN_INT})
    else:
        d = pd.DataFrame({"inst": df.FinInstrmTp.map({"IDO": "OPTIDX"}), "sym": df.TckrSymb, "expiry": pd.to_datetime(df.XpryDt), "strike": df.StrkPric,
                          "type": df.OptnTp, "open": df.OpnPric, "high": df.HghPric, "low": df.LwPric, "close": df.ClsPric, "settle": df.SttlmPric,
                          "contracts": df.TtlTradgVol / df.NewBrdLotQty.replace(0, 1), "oi": df.OpnIntrst})
    d = d[(d.inst == "OPTIDX") & d.sym.isin(["NIFTY", "BANKNIFTY"])].copy(); d["date"] = t
    dte = (d.expiry - t).dt.days; s = d.sym.map(lambda x: SP[x].get(t, float("nan")))
    d = d[(dte >= 0) & (dte <= 70) & ((d.strike / s - 1).abs() <= 0.15)]
    return t, d.drop(columns="inst")
by_month = {}
for t in days: by_month.setdefault(f"{t:%Y-%m}", []).append(t)
todo = [m for m in sorted(by_month) if not os.path.exists(OUT + m + ".parquet")]
print("months to fetch", len(todo), flush=True)
with ThreadPoolExecutor(6) as ex:
    for m in todo:
        res = list(ex.map(get, by_month[m])); ok = [d for _, d in res if d is not None and len(d)]
        miss = [str(t.date()) for t, d in res if d is None]
        if ok: pd.concat(ok).to_parquet(OUT + m + ".parquet", index=False)
        print(m, "days", len(ok), "missing", len(miss), miss[:3], flush=True)
print("DONE", flush=True)
