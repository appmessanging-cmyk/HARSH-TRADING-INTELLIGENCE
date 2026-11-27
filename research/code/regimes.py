"""Split Nifty history into crash / recovery / normal and measure direction hit rates separately.
A) Hindsight: exact peak->trough (crash) and trough->old-peak (recovery) for every fall of 20%+.
B) Real-time: state known on the day, from distance to the 1-year high and the 50-day average."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
D = _SLR + "data/"
def load(n): return pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")["c"].astype(float)
OUT = {}
def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    p = k/n; d = 1+z*z/n; c = p+z*z/(2*n); h = z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)); return ((c-h)/d*100, (c+h)/d*100)

for name in ["NIFTY", "SENSEX"]:
    px = load(name); idx = px.index
    # ---- A) hindsight episodes: falls of 20%+ from an all-time high
    peak = px.cummax(); dd = px / peak - 1
    eps = []; i = 0; n = len(px)
    while i < n:
        if dd.iloc[i] <= -0.20:
            p0 = peak.iloc[i]; pk = px.index[(px.index <= idx[i]) & (px == p0)][-1]   # the peak
            j = i
            while j < n and px.iloc[j] < p0: j += 1                                     # until old peak regained
            seg = px.loc[pk: idx[min(j, n-1)]]; tr = seg.idxmin()
            eps.append(dict(peak=str(pk.date()), trough=str(tr.date()), recovered=str(idx[j].date()) if j < n else "not yet",
                            fall=round((seg.min()/p0-1)*100, 1), crash_days=int((idx >= pk).sum() - (idx > tr).sum()),
                            recovery_days=int(((idx > tr) & (idx <= idx[min(j, n-1)])).sum())))
            i = j + 1
        else: i += 1
    lab = pd.Series("Normal", index=idx)
    for e in eps:
        lab[(idx >= e["peak"]) & (idx <= e["trough"])] = "Crash (peak→bottom)"
        end = e["recovered"] if e["recovered"] != "not yet" else str(idx[-1].date())
        lab[(idx > e["trough"]) & (idx <= end)] = "Recovery (bottom→old peak)"
    # ---- B) real-time state
    hi252 = px.rolling(252, min_periods=60).max(); d1 = px / hi252 - 1; s50 = px.rolling(50).mean()
    rt = pd.Series("Normal (within 10% of 1-yr high)", index=idx)
    rt[(d1 <= -0.10) & (d1 > -0.20)] = "Correction (10–20% below high)"
    rt[(d1 <= -0.20) & (px < s50)] = "Crash mode (20%+ below, still falling)"
    rt[(d1 <= -0.20) & (px >= s50)] = "Rebound mode (20%+ below, back above 50-DMA)"
    res = {"episodes": eps}
    for tag, L in [("hindsight", lab), ("realtime", rt)]:
        tab = {}
        for st_ in L.unique():
            row = {}
            for h in [20, 60, 126, 252]:
                f = (px.shift(-h) / px - 1)[L == st_].dropna()
                if len(f) == 0: continue
                k = int((f > 0).sum()); lo, hi = wilson(k, len(f))
                row[h] = dict(up=round(k/len(f)*100, 1), median=round(f.median()*100, 2), worst=round(f.min()*100, 1),
                              days=len(f), indep=round(len(f)/h, 1))
            tab[st_] = dict(share_of_days=round((L == st_).mean()*100, 1), h=row)
        res[tag] = tab
    # how well does the real-time state line up with the hindsight truth?
    res["realtime_vs_hindsight"] = pd.crosstab(rt, lab, normalize="index").round(3).mul(100).to_dict()
    OUT[name] = res

json.dump(OUT, open(_SLR + "research/results/results_regimes.json", "w"), indent=1, default=str)
for nm in OUT:
    print("=====", nm); [print("  ", e) for e in OUT[nm]["episodes"]]
    for tag in ["hindsight", "realtime"]:
        print("  --", tag)
        for k, v in OUT[nm][tag].items():
            print(f"    {k:48} {v['share_of_days']:5}% of days |", " | ".join(f"{h}d up {x['up']}% (med {x['median']}%, indep {x['indep']})" for h, x in v["h"].items()))
