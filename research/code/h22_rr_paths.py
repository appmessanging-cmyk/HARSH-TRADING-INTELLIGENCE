"""H-2026-11-27-22: risk-reward matrix for option buying. For every entry (ATM, CE/PE, FAR/NEAR, hold 1/2/5/10/20 sessions) store the first session the
option high reaches each target and the first session the low reaches each stop. Same-session target+stop is AMBIGUOUS (daily data): reported as a
pessimistic bound (stop first) and an optimistic bound (target first)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
TG = [5, 10, 15, 20, 30, 40, 60, 100]; ST = [5, 10, 15, 20, 25, 30, 40, 50]; WINDOWS = [1, 2, 5, 10, 20]; NA = 99
def build(panel, spot, name):
    panel = panel.copy(); panel["px"] = np.where(panel.contracts > 0, panel.close, panel.settle); panel = panel[panel.px > 0]
    panel["hi"] = np.where(panel.contracts > 0, panel.high, panel.px); panel["lo"] = np.where(panel.contracts > 0, panel.low, panel.px)
    C = {k: g.sort_values("date")[["date", "px", "hi", "lo"]].to_numpy() for k, g in panel.groupby(["expiry", "strike", "type"])}
    byday = {d: g for d, g in panel.groupby("date")}; days = sorted(byday); dix = {d: i for i, d in enumerate(days)}; rows = []
    for d in days:
        if d not in spot.index: continue
        S = spot.loc[d]; g = byday[d]
        for typ in ("CE", "PE"):
            gt = g[g.type == typ]
            if gt.empty: continue
            for bucket in ("FAR", "NEAR"):
                ge = gt[gt.expiry >= d + pd.Timedelta(days=3)]
                ge = ge[(ge.expiry - d).dt.days >= 20] if bucket == "FAR" else ge[(ge.expiry - d).dt.days < 20]
                if ge.empty: continue
                e = ge.expiry.min(); ge = ge[ge.expiry == e]; K = ge.strike.iloc[(ge.strike - S).abs().argmin()]
                arr = C.get((e, K, typ))
                if arr is None: continue
                pos = np.searchsorted(arr[:, 0], d)
                if pos >= len(arr) or arr[pos, 0] != d: continue
                p0 = float(arr[pos, 1]); full = arr[pos + 1:]
                if not len(full) or p0 <= 0: continue
                k_ = np.array([dix.get(x, 10 ** 9) - dix[d] for x in full[:, 0]])
                hi = full[:, 2].astype(float) / p0 - 1; lo = full[:, 3].astype(float) / p0 - 1; cl = full[:, 1].astype(float) / p0 - 1
                for W in WINDOWS:
                    m = k_ <= W
                    if not m.any(): continue
                    h, l = hi[m], lo[m]
                    rec = dict(und=name, date=d, type=typ, bucket=bucket, W=W, p0=p0, close_ret=cl[m][-1])
                    for t in TG: w = np.where(h >= t / 100)[0]; rec[f"t{t}"] = w[0] if len(w) else NA
                    for s in ST: w = np.where(l <= -s / 100)[0]; rec[f"s{s}"] = w[0] if len(w) else NA
                    rows.append(rec)
    return pd.DataFrame(rows)
OUT = []; spot = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}
for u in ["NIFTY", "BANKNIFTY"]:
    P = pd.read_parquet(_SLR + f"data/opt_{u}.parquet", columns=["date", "expiry", "strike", "type", "close", "settle", "high", "low", "contracts"]); OUT.append(build(P, spot[u], u)); print(u, flush=True)
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
O = pd.read_parquet(_SLR + "data/opt_STK.parquet", columns=["sym", "date", "expiry", "strike", "type", "close", "settle", "high", "low", "contracts"]); O = O[O.sym.isin(TOP)]
for s in TOP:
    g = O[O.sym == s]
    if len(g): OUT.append(build(g.drop(columns="sym"), S2.STOCKS[s].c, s)); print(s, end=" ", flush=True)
T = pd.concat(OUT, ignore_index=True)
for c in [f"t{t}" for t in TG] + [f"s{s}" for s in ST]: T[c] = T[c].astype("int8")
T.to_parquet(_SLR + "research/results/h22_rr_paths.parquet"); print("\nrows", len(T))
