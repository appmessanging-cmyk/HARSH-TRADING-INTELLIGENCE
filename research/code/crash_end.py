"""Part 1: live signals that a crash has ended, tested on every 20%+ crash in Nifty, Sensex, 13 sector indices and 48 large caps.
Part 2: ignore big crashes and their recoveries; find which simple conditions give the best direction odds on normal days,
then check whether the same conditions hold on 'live-normal' days (within 10% of the 1-year high)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, os, json, numpy as np, pandas as pd
D = _SLR + "data/"
def load(p): s = pd.read_csv(p, parse_dates=["t"], index_col="t")["c"].astype(float); return s[~s.index.duplicated()].sort_index()
def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    p = k/n; d = 1+z*z/n; c = p+z*z/(2*n); h = z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)); return ((c-h)/d*100, (c+h)/d*100)

nifty = load(D + "NIFTY.csv")
assets = {"NIFTY": nifty, "SENSEX": load(D + "SENSEX.csv")}
for s in ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]:
    assets["IDX_" + s] = load(D + s + ".csv")
for p in sorted(glob.glob(D + "stk/*.csv")):
    k = os.path.basename(p)[:-4]
    if k == "BAJFINANCE": continue
    s = load(p); r = s.pct_change(); nr = nifty.pct_change().reindex(s.index)
    for t in r[(r.abs() > 0.30) & ((r - nr).abs() > 0.25)].index:
        i = s.index.get_loc(t); s.iloc[:i] *= s.iloc[i] / s.iloc[i-1]
    if len(s) > 800: assets["STK_" + k] = s
vix = load(D + "VIX.csv")

def crash_episodes(px, depth=0.20):
    """hindsight crashes: all-time-high -> bottom of every fall >= depth, and bottom -> old high regained."""
    peak = px.cummax(); dd = px / peak - 1; out = []; i = 0; n = len(px); idx = px.index
    while i < n:
        if dd.iloc[i] <= -depth:
            p0 = peak.iloc[i]; pk = idx[(idx <= idx[i]) & (px.values == p0)][-1]; j = i
            while j < n and px.iloc[j] < p0: j += 1
            seg = px.loc[pk: idx[min(j, n-1)]]; tr = seg.idxmin()
            out.append(dict(peak=pk, trough=tr, end=idx[j] if j < n else None, fall=seg.min()/p0-1)); i = j + 1
        else: i += 1
    return out

def signals(px, name):
    """Every signal is computed only from data up to that day."""
    idx = px.index; hi = px.rolling(252, min_periods=60).max(); dd = px / hi - 1
    in_crash = (dd <= -0.20).rolling(60, min_periods=1).max().astype(bool)     # was 20%+ below the 1-yr high within the last 60 days
    s50 = px.rolling(50).mean(); s200 = px.rolling(200).mean(); r = px.pct_change()
    rv = r.rolling(20).std() * np.sqrt(252); rv_med = rv.rolling(252, min_periods=60).median()
    lo20 = px.rolling(20).min()
    S = {}
    # S1 volatility spike has passed its peak: 20d vol hit 2x its 1-yr median in the last 30 days, and is now 30% below that peak
    vpk = rv.rolling(30).max()
    S["S1 Fear peaked (volatility 30% off its spike)"] = in_crash & (vpk > 2 * rv_med) & (rv < 0.7 * vpk)
    # S2 price back above a rising 50-DMA
    S["S2 Back above a rising 50-DMA"] = in_crash & (px > s50) & (s50 > s50.shift(10))
    # S3 rally thrust: +12% off the 20-day low
    S["S3 Thrust: +12% off the 20-day low"] = in_crash & (px / lo20 - 1 >= 0.12)
    # S4 higher low: last 20-day low is above the previous 60-day low and price > 50-DMA
    S["S4 Higher low + above 50-DMA"] = in_crash & (lo20 > px.shift(20).rolling(60).min() * 1.03) & (px > s50)
    # S5 retake the 200-DMA (slow, safe)
    S["S5 Back above the 200-DMA"] = in_crash & (px > s200 * 1.02)
    # S6 two of S1, S2, S3 together
    k = S["S1 Fear peaked (volatility 30% off its spike)"].astype(int) + S["S2 Back above a rising 50-DMA"].astype(int) + S["S3 Thrust: +12% off the 20-day low"].astype(int)
    S["S6 Any two of S1, S2, S3"] = in_crash & (k >= 2)
    # S7 blind value: buy the first day 30% below the 1-yr high (no confirmation)
    S["S7 Blind buy at 30% below the high"] = (dd <= -0.30)
    if name == "NIFTY":
        v = vix.reindex(idx).ffill()
        S["S8 India VIX >30 then back below 25"] = in_crash & (v.rolling(30).max() > 30) & (v < 25)
        secs = {k: v for k, v in assets.items() if k.startswith("IDX_")}
        B = pd.concat(secs, axis=1).reindex(idx).ffill(); br = (B > B.rolling(50).mean()).sum(axis=1) / B.notna().sum(axis=1)
        S["S9 Breadth thrust: sectors above 50-DMA from <20% to >70% in 30 days"] = in_crash & (br > 0.70) & (br.rolling(30).min() < 0.20)
    return S

def first_fires(sig, gap=120):
    """one event per crash: first day the signal is true, then ignore it for `gap` trading days"""
    ev = []; last = -10**9
    for i, (t, v) in enumerate(sig.items()):
        if v and i - last > gap: ev.append(t); last = i
    return ev

rows = []
for name, px in assets.items():
    eps = crash_episodes(px)
    for sn, sig in signals(px, name).items():
        for t in first_fires(sig.fillna(False)):
            i = px.index.get_loc(t)
            row = dict(asset=name, group=name.split("_")[0] if "_" in name else "INDEX", signal=sn, date=str(t.date()))
            for h in [20, 60, 126, 252]:
                row[f"r{h}"] = px.iloc[i+h] / px.iloc[i] - 1 if i + h < len(px) else np.nan
            # timing vs the true (hindsight) bottom of the crash it belongs to
            ep = [e for e in eps if e["peak"] <= t and (e["end"] is None or t <= e["end"])]
            if ep:
                e = ep[0]; row["days_after_bottom"] = int(((px.index > e["trough"]) & (px.index <= t)).sum()) if t > e["trough"] else -int(((px.index > t) & (px.index <= e["trough"])).sum())
                row["gain_missed_from_bottom"] = px.iloc[i] / px.loc[e["trough"]] - 1
                row["fell_further"] = px.loc[t:].iloc[:253].min() / px.iloc[i] - 1
            rows.append(row)
E = pd.DataFrame(rows)
summary = {}
for (grp, sn), g in E.groupby(["group", "signal"]):
    d = {"events": len(g)}
    for h in [60, 126, 252]:
        x = g[f"r{h}"].dropna(); k = int((x > 0).sum()); lo, hi = wilson(k, len(x))
        d[f"up{h}"] = round(k/len(x)*100, 1) if len(x) else None; d[f"ci{h}"] = f"{lo:.0f}-{hi:.0f}%" if len(x) else ""
        d[f"med{h}"] = round(x.median()*100, 1) if len(x) else None
    if "days_after_bottom" in g:
        y = g.dropna(subset=["days_after_bottom"])
        d["before_bottom_pct"] = round((y.days_after_bottom < 0).mean()*100, 1) if len(y) else None
        d["median_days_after_bottom"] = int(y.days_after_bottom.median()) if len(y) else None
        d["median_gain_missed"] = round(y.gain_missed_from_bottom.median()*100, 1) if len(y) else None
        d["median_further_fall"] = round(y.fell_further.median()*100, 1) if len(y) else None
    summary[f"{grp} | {sn}"] = d
# baseline: any random day for the same groups (to compare against)
base = {}
for grp in ["INDEX", "IDX", "STK"]:
    xs = {h: [] for h in [60, 126, 252]}
    for name, px in assets.items():
        g = name.split("_")[0] if "_" in name else "INDEX"
        if g != grp: continue
        for h in xs: xs[h] += list((px.shift(-h) / px - 1).dropna().values[::h])
    base[grp] = {f"up{h}": round(np.mean(np.array(v) > 0)*100, 1) for h, v in xs.items()}
OUT = {"part1_signals": summary, "baseline_any_day": base, "n_crashes": {k: len(crash_episodes(v)) for k, v in assets.items()},
       "nifty_events": E[E.asset == "NIFTY"].round(4).to_dict("records")}

# ---------------- Part 2: normal market only
def part2(px, label):
    eps = crash_episodes(px); idx = px.index
    normal = pd.Series(True, index=idx)
    for e in eps:
        end = e["end"] if e["end"] is not None else idx[-1]
        normal[(idx >= e["peak"]) & (idx <= end)] = False
    hi = px.rolling(252, min_periods=60).max(); dd = px / hi - 1
    live_normal = dd > -0.10
    s200, s50 = px.rolling(200).mean(), px.rolling(50).mean(); m12 = px / px.shift(252) - 1; m3 = px / px.shift(63) - 1
    dip5 = (px / px.rolling(20).max() - 1 <= -0.05)
    conds = {
        "Any day": pd.Series(True, index=idx),
        "Above 200-DMA and 12-m return > 0": (px > s200) & (m12 > 0),
        "Below 200-DMA": px < s200,
        "Dip: 5%+ below 20-day high, while above 200-DMA": dip5 & (px > s200),
        "Dip: 5%+ below 20-day high, below 200-DMA": dip5 & (px < s200),
        "Strong 3-month run (> +10%)": m3 > 0.10,
        "Flat/negative 3 months, above 200-DMA": (m3 <= 0) & (px > s200),
        "Nov-Dec": pd.Series(idx.month.isin([11, 12]), index=idx),
        "Jan": pd.Series(idx.month == 1, index=idx),
    }
    res = {}
    for scope, mask in [("Hindsight-normal (big crashes & recoveries removed)", normal), ("Live-normal (within 10% of 1-yr high)", live_normal)]:
        tab = {"share_of_days": round(mask.mean()*100, 1)}
        for cn, c in conds.items():
            m = mask & c.fillna(False); row = {}
            for h in [20, 60, 126]:
                f = (px.shift(-h) / px - 1)[m].dropna()
                if len(f) < 30: continue
                k = int((f > 0).sum()); lo, hi = wilson(k, len(f) / h * 1.0 if len(f) / h >= 1 else 1)  # CI on independent periods
                row[h] = dict(up=round(k/len(f)*100, 1), med=round(f.median()*100, 2), indep=round(len(f)/h, 1))
            tab[cn] = row
        res[scope] = tab
    return res
OUT["part2"] = {"NIFTY": part2(nifty, "NIFTY"), "SENSEX": part2(assets["SENSEX"], "SENSEX")}
json.dump(OUT, open(_SLR + "research/results/results_crash_end.json", "w"), indent=1, default=str)

print("crashes per asset group:", {g: sum(v for k, v in OUT["n_crashes"].items() if (k.split('_')[0] if '_' in k else 'INDEX') == g) for g in ["INDEX", "IDX", "STK"]})
print("baseline any day:", base)
for k, v in summary.items(): print(f"{k:80}", v)
print("\nNIFTY events:"); [print("  ", {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in r.items() if kk in ('signal', 'date', 'r60', 'r126', 'r252', 'days_after_bottom', 'fell_further')}) for r in OUT["nifty_events"]]
for scope, tab in OUT["part2"]["NIFTY"].items():
    print("\n==", scope, tab["share_of_days"], "% of days")
    for cn, row in tab.items():
        if cn == "share_of_days": continue
        print(f"   {cn:52}", " | ".join(f"{h}d up {x['up']}% (med {x['med']}%, n {x['indep']})" for h, x in row.items()))
