import pandas as pd, subprocess, os, io, zipfile, sys
from concurrent.futures import ThreadPoolExecutor
os.makedirs("data/fo", exist_ok=True)
idx = pd.read_csv("data/NIFTY.csv", parse_dates=["t"])["t"]; idx = [t for t in idx if t >= pd.Timestamp("2016-01-01")]
def url(t):
    if t < pd.Timestamp("2024-07-08"):
        return f"https://archives.nseindia.com/content/historical/DERIVATIVES/{t:%Y}/{t:%b}".upper().replace("HTTPS://ARCHIVES.NSEINDIA.COM/CONTENT/HISTORICAL/DERIVATIVES", "https://archives.nseindia.com/content/historical/DERIVATIVES") + f"/fo{t:%d}{t:%b}".upper().replace("FO", "fo") + f"{t:%Y}bhav.csv.zip"
    return f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{t:%Y%m%d}_F_0000.csv.zip"
MAP_NEW = {"IDO": "OPTIDX", "IDF": "FUTIDX", "STO": "OPTSTK", "STF": "FUTSTK"}
def norm(df):
    if "INSTRUMENT" in df.columns:
        df.columns = [c.strip() for c in df.columns]
        out = pd.DataFrame({"inst": df.INSTRUMENT.str.strip(), "sym": df.SYMBOL.str.strip(), "expiry": pd.to_datetime(df.EXPIRY_DT, format="%d-%b-%Y"),
            "strike": df.STRIKE_PR, "type": df.OPTION_TYP.str.strip(), "open": df.OPEN, "high": df.HIGH, "low": df.LOW, "close": df.CLOSE,
            "settle": df.SETTLE_PR, "contracts": df.CONTRACTS, "oi": df.OPEN_INT, "chg_oi": df.CHG_IN_OI, "und": float("nan")})
    else:
        out = pd.DataFrame({"inst": df.FinInstrmTp.map(MAP_NEW), "sym": df.TckrSymb, "expiry": pd.to_datetime(df.XpryDt), "strike": df.StrkPric.fillna(0),
            "type": df.OptnTp.fillna("XX"), "open": df.OpnPric, "high": df.HghPric, "low": df.LwPric, "close": df.ClsPric, "settle": df.SttlmPric,
            "contracts": df.TtlTradgVol / df.NewBrdLotQty.replace(0, 1), "oi": df.OpnIntrst, "chg_oi": df.ChngInOpnIntrst, "und": df.UndrlygPric})
    return out
def get(t):
    f = f"data/fo/{t:%Y%m%d}.csv.gz"
    if os.path.exists(f): return 1
    r = subprocess.run(["curl", "-s", "-m", "60", "-A", "strategy-research/1.0", url(t)], capture_output=True)
    try:
        z = zipfile.ZipFile(io.BytesIO(r.stdout)); df = pd.read_csv(z.open(z.namelist()[0]), low_memory=False)
    except Exception: return 0
    d = norm(df); d["date"] = t; dte = (d.expiry - t).dt.days
    keep = (d.inst.isin(["FUTIDX", "FUTSTK"])) | \
           ((d.inst == "OPTIDX") & d.sym.isin(["NIFTY", "BANKNIFTY"]) & (dte <= 70)) | \
           ((d.inst == "OPTSTK") & (dte <= 40) & (d.contracts > 0))
    d[keep].to_csv(f, index=False, compression="gzip"); return 1
ok = 0
with ThreadPoolExecutor(4) as ex:
    for i, r in enumerate(ex.map(get, idx)):
        ok += r
        if i % 200 == 0: print(idx[i].date(), "ok", ok, "of", i + 1, flush=True)
print("DONE", ok, "of", len(idx), flush=True)
