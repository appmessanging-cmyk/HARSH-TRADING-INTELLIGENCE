"""H-2026-11-26-07: champion C2 vs volatility challengers, development-period walk-forward only."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, warnings, numpy as np, pandas as pd, statsmodels.api as sm
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
from arch import arch_model
U = {**S2.INDICES, **S2.STOCKS}; VIX = S2.VIX
def frame(df, k):
    lr = np.log(df.c).diff(); hl = np.log(df.h / df.l); co = np.log(df.c / df.o)
    X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5,
                      "park": np.sqrt((hl ** 2).rolling(20).mean() / (4 * np.log(2))), "gk": np.sqrt((0.5 * hl ** 2 - (2 * np.log(2) - 1) * co ** 2).clip(lower=1e-12).rolling(20).mean())})
    X = X * np.sqrt(252); X["vix"] = VIX.reindex(X.index).ffill() / 100 if k == "NIFTY" else np.nan
    X["y"] = lr[::-1].rolling(20).std()[::-1].shift(-1) * np.sqrt(252); X["lr"] = lr; X["inst"] = k
    return X.replace(0, np.nan)
F = pd.concat([frame(df, k) for k, df in U.items()]); F = F[F.index <= "2024-06-30"]
SPEC = {"CHAMPION": ["rv5", "rv20", "rv60", "ewma"], "HAR_RANGE": ["rv5", "rv20", "rv60", "ewma", "park", "gk"]}
preds = []
for y in range(2012, 2025):
    cut = pd.Timestamp(f"{y}-01-01") - pd.Timedelta(days=30); tr = F[(F.index <= cut)].dropna(subset=["y", "rv5", "rv20", "rv60", "ewma", "park", "gk"]).iloc[::3]
    te = F[(F.index.year == y)].dropna(subset=["y", "rv5", "rv20", "rv60", "ewma", "park", "gk"]).copy()
    if te.empty: continue
    for nm, cols in SPEC.items():
        m = sm.OLS(np.log(tr.y), sm.add_constant(np.log(tr[cols]))).fit(); te[nm] = np.exp(m.predict(sm.add_constant(np.log(te[cols]), has_constant="add")) + m.mse_resid / 2)
    trn = tr[tr.inst == "NIFTY"].dropna(subset=["vix"]); ten = te.inst == "NIFTY"
    if len(trn) > 200:
        m = sm.OLS(np.log(trn.y), sm.add_constant(np.log(trn[SPEC["CHAMPION"] + ["vix"]]))).fit()
        te.loc[ten, "HAR_VIX"] = np.exp(m.predict(sm.add_constant(np.log(te.loc[ten, SPEC["CHAMPION"] + ["vix"]]), has_constant="add")) + m.mse_resid / 2)
    te["EWMA"] = te.ewma; te["NAIVE"] = te.rv20
    # GARCH per instrument (indices only + 10 largest stocks to bound runtime), fitted on data before the year
    te["GARCH_T"] = np.nan
    for k in list(S2.INDICES) + list(S2.STOCKS)[:10]:
        s = F[F.inst == k].lr.dropna() * 100; s_tr = s[s.index <= cut]
        if len(s_tr) < 750: continue
        try:
            res = arch_model(s, vol="GARCH", p=1, q=1, dist="t", mean="Constant").fit(last_obs=s_tr.index[-1], disp="off")
            fc = res.forecast(horizon=20, start=s.index[s.index.year == y][0], reindex=False).variance
            v = np.sqrt(fc.mean(axis=1) * 252) / 100; idx = (te.inst == k) & te.index.isin(v.index); te.loc[idx, "GARCH_T"] = v.reindex(te.index[idx]).values
        except Exception as e: pass
    preds.append(te)
P = pd.concat(preds)
def qlike(f, y): return (y ** 2 / f ** 2) - np.log(y ** 2 / f ** 2) - 1
R = {}; rng = np.random.default_rng(0)
for nm in ["CHAMPION", "NAIVE", "EWMA", "HAR_RANGE", "GARCH_T", "HAR_VIX"]:
    d = P.dropna(subset=[nm, "CHAMPION", "y"]); lq = qlike(d[nm], d.y); lc = qlike(d.CHAMPION, d.y)
    diff = (lc - lq).groupby(d.index).mean()           # >0 means challenger better; day-clustered
    b = diff.values[rng.integers(0, len(diff), (2000, len(diff)))].mean(axis=1) if nm != "CHAMPION" else np.zeros(1)
    R[nm] = dict(n=int(len(d)), qlike=round(float(lq.mean()), 4), qlike_champion_same_rows=round(float(lc.mean()), 4), mae_volpts=round(float((d[nm] - d.y).abs().mean() * 100), 3),
                 mae_champion_same_rows=round(float((d.CHAMPION - d.y).abs().mean() * 100), 3), p_not_better=round(float((b <= 0).mean()), 4) if nm != "CHAMPION" else None,
                 instruments=int(d.inst.nunique()))
    if nm not in ("CHAMPION",): R[nm]["forward_challenger"] = bool(R[nm]["qlike"] < R[nm]["qlike_champion_same_rows"] and R[nm]["p_not_better"] < 0.05 / 4)
json.dump(R, open(_SLR + "research/results/results_i1_vol_challengers.json", "w"), indent=1); print(json.dumps(R, indent=1))
