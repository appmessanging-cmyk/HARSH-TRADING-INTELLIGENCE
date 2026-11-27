"""H-2026-11-27-14: probability of 'success' when buying options, under three definitions, on real NSE prices with daily high/low."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
WINDOWS = [1, 2, 5, 10, 20, 0]          # 0 = hold to expiry
TGT = [0.05, 0.10, 0.20, 0.30, 0.50, 1.00]; STOPS = [0.30, 0.50, 0.70]
def build(panel, spot, name):
    """Return one row per (entry day, type, window) with path statistics."""
    panel = panel.copy(); panel["px"] = np.where(panel.contracts > 0, panel.close, panel.settle)
    panel = panel[(panel.px > 0)]; panel["hi"] = np.where(panel.contracts > 0, panel.high, panel.px); panel["lo"] = np.where(panel.contracts > 0, panel.low, panel.px)
    C = {k: g.sort_values("date")[["date", "px", "hi", "lo"]].to_numpy() for k, g in panel.groupby(["expiry", "strike", "type"])}
    byday = {d: g for d, g in panel.groupby("date")}; days = sorted(byday); rows = []
    dix = {d: i for i, d in enumerate(days)}
    for d in days:
        if d not in spot.index: continue
        S = spot.loc[d]; g = byday[d]
        for typ in ("CE", "PE"):
            gt = g[g.type == typ]
            if gt.empty: continue
            for W, bucket in [(w, b) for w in WINDOWS for b in ("FAR >=20d", "NEAR <20d")]:
                need = d + pd.Timedelta(days=int(W * 1.5) + 1) if W else d + pd.Timedelta(days=3)
                ge = gt[gt.expiry >= need]
                ge = ge[(ge.expiry - d).dt.days >= 20] if bucket.startswith("FAR") else ge[(ge.expiry - d).dt.days < 20]
                if ge.empty: continue
                e = ge.expiry.min(); ge = ge[ge.expiry == e]; K = ge.strike.iloc[(ge.strike - S).abs().argmin()]
                arr = C.get((e, K, typ))
                if arr is None: continue
                pos = np.searchsorted(arr[:, 0], d)
                if pos >= len(arr) or arr[pos, 0] != d: continue
                p0 = float(arr[pos, 1])
                path = arr[pos + 1:]
                if W: path = path[[dix.get(x, 10 ** 9) - dix[d] <= W for x in path[:, 0]]]
                if not len(path): continue
                hi, lo, last = path[:, 2].astype(float) / p0 - 1, path[:, 3].astype(float) / p0 - 1, float(path[-1, 1]) / p0 - 1
                rec = dict(und=name, date=d, type=typ, W=W, bucket=bucket, dte=int((e - d).days), close_ret=last, max_up=hi.max(), max_dn=lo.min())
                for s_ in STOPS:
                    for t_ in TGT:
                        hit_t = np.where(hi >= t_)[0]; hit_s = np.where(lo <= -s_)[0]
                        it, is_ = (hit_t[0] if len(hit_t) else 10 ** 9), (hit_s[0] if len(hit_s) else 10 ** 9)
                        if it < is_: res = t_
                        elif is_ <= it and is_ < 10 ** 9: res = -s_
                        else: res = last
                        rec[f"tb{int(t_ * 100)}_s{int(s_ * 100)}"] = res
                rows.append(rec)
    return pd.DataFrame(rows)
OUT = []
spot = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}
for u in ["NIFTY", "BANKNIFTY"]:
    P = pd.read_parquet(_SLR + f"data/opt_{u}.parquet", columns=["date", "expiry", "strike", "type", "close", "settle", "high", "low", "contracts"])
    OUT.append(build(P, spot[u], u)); print(u, "done", flush=True)
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
O = pd.read_parquet(_SLR + "data/opt_STK.parquet", columns=["sym", "date", "expiry", "strike", "type", "close", "settle", "high", "low", "contracts"]); O = O[O.sym.isin(TOP)]
for s in TOP:
    g = O[O.sym == s]
    if g.empty: continue
    OUT.append(build(g.drop(columns="sym"), S2.STOCKS[s].c, s)); print(s, end=" ", flush=True)
T = pd.concat(OUT, ignore_index=True); T.to_parquet(_SLR + "research/results/h14_option_paths.parquet")
print("\nrows", len(T))
