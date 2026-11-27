"""H-2026-11-28-30: a prediction with >= 95% hit rate from 2019. Prediction = 'NIFTY will NOT fall below (close x (1 - z * sigma * sqrt(N))) during the next N sessions'
(using the daily LOW, i.e. not even touched). sigma = 20-day realised daily volatility known at the close. z chosen on 2019-2022 for 96% hit; checked on 2023-2026.
Also the fixed-percent version (no volatility). Same for the upside ('will NOT rise above')."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
out = {}; rows = []
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
for u, D in [("NIFTY", S2.NIFTY), ("BANKNIFTY", S2.INDICES["BANK"])] + [(k, S2.STOCKS[k]) for k in TOP]:
    D = D[D.index >= "2018-06-01"]; c, l, h = D.c, D.l, D.h; sig = np.log(c).diff().rolling(20).std()
    for N in [1, 3, 5, 7, 10, 20]:
        fmin = pd.concat([l.shift(-k) for k in range(1, N + 1)], axis=1).min(axis=1); fmax = pd.concat([h.shift(-k) for k in range(1, N + 1)], axis=1).max(axis=1)
        dn = np.log(fmin / c) / (sig * np.sqrt(N)); up = np.log(fmax / c) / (sig * np.sqrt(N))
        X = pd.DataFrame({"dn": dn, "up": up, "dnp": fmin / c - 1, "upp": fmax / c - 1}).dropna(); X = X[X.index >= "2019-01-01"]
        dev, test = X[X.index < "2023-01-01"], X[X.index >= "2023-01-01"]
        for side in ["down", "up"]:
            col, pcol = ("dn", "dnp") if side == "down" else ("up", "upp")
            z = float(-dev[col].quantile(0.04)) if side == "down" else float(dev[col].quantile(0.96))
            hit_dev = float(((dev[col] > -z) if side == "down" else (dev[col] < z)).mean()); hit_test = float(((test[col] > -z) if side == "down" else (test[col] < z)).mean())
            pct = float(-dev[pcol].quantile(0.04)) if side == "down" else float(dev[pcol].quantile(0.96))
            ph_test = float(((test[pcol] > -pct) if side == "down" else (test[pcol] < pct)).mean())
            yr = X.groupby(X.index.year).apply(lambda g: ((g[col] > -z) if side == "down" else (g[col] < z)).mean())
            rows.append(dict(und=u, N=N, side=side, z=round(z, 2), hit_2019_22=round(hit_dev * 100, 1), hit_2023_26=round(hit_test * 100, 1), n_test=len(test), worst_year=round(float(yr.min()) * 100, 1),
                             fixed_pct=round(pct * 100, 2), fixed_hit_2023_26=round(ph_test * 100, 1)))
R = pd.DataFrame(rows); R["kind"] = np.where(R.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock"); R.to_csv(_SLR + "research/results/h30_predict95.csv", index=False)
json.dump(R.to_dict("records"), open(_SLR + "research/results/results_h30.json", "w"), indent=1)
pd.set_option("display.width", 200); print(R[R.kind == "index"].to_string(index=False))
st = R[R.kind == "stock"]; print("\nSTOCKS (30): median / min out-of-sample hit by N, side"); print(st.groupby(["N", "side"]).hit_2023_26.agg(["median", "min", lambda x: (x >= 95).mean() * 100]).round(1))
