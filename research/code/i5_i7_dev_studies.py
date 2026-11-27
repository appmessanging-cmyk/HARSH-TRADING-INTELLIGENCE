"""H-09 tail estimators and H-10 risk frontier, development data only."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, warnings, numpy as np, pandas as pd
from scipy.stats import norm, genpareto, chi2, skew, kurtosis
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
OUT = {}
# ---------------- I5 tail estimators (indices)
def kupiec(x, p=0.01):
    n, k = len(x), int(x.sum()); ph = k / n if n else 0
    if k in (0, n): return 1.0 if k == 0 and n * p < 3 else 0.0
    lr = -2 * ((n - k) * np.log(1 - p) + k * np.log(p) - (n - k) * np.log(1 - ph) - k * np.log(ph)); return float(1 - chi2.cdf(lr, 1))
def christ(x):
    x = x.astype(int); a = x[:-1]; b = x[1:]; n00, n01, n10, n11 = [int(((a == i) & (b == j)).sum()) for i, j in [(0, 0), (0, 1), (1, 0), (1, 1)]]
    p01 = n01 / max(n00 + n01, 1); p11 = n11 / max(n10 + n11, 1); p = (n01 + n11) / max(n00 + n01 + n10 + n11, 1)
    if p in (0, 1) or p01 in (0,) or (n10 + n11) == 0: return 1.0
    l0 = (n00 + n10) * np.log(1 - p) + (n01 + n11) * np.log(p); l1 = n00 * np.log(1 - p01) + n01 * np.log(p01) + (n10 * np.log(1 - p11) if p11 < 1 else 0) + (n11 * np.log(p11) if p11 > 0 else 0)
    return float(1 - chi2.cdf(-2 * (l0 - l1), 1))
rows = {}
for k, df in S2.INDICES.items():
    lr = np.log(df.c).diff().dropna(); lr = lr[lr.index <= "2024-06-30"]; ew = (lr ** 2).ewm(alpha=0.06).mean() ** 0.5; z = (lr / ew.shift(1)).dropna()
    dates = z.index[(z.index >= "2010-01-01")]; months = sorted(set(d.strftime("%Y-%m") for d in dates)); res = {m: [] for m in ["EVT", "FHS", "NORMAL", "CF"]}; realized = []
    for mo in months:
        hist = z[z.index < mo + "-01"].iloc[-1500:]
        if len(hist) < 750: continue
        L = -hist.values; u = np.quantile(L, 0.95); ex = L[L > u] - u; c, _, sc = genpareto.fit(ex, floc=0); pu = (L > u).mean()
        q_evt = u + sc / c * (((0.01) / pu) ** (-c) - 1) if abs(c) > 1e-6 else u - sc * np.log(0.01 / pu)
        q_fhs = np.quantile(L, 0.99); s_, k_ = skew(hist), kurtosis(hist); zq = norm.ppf(0.01)
        zcf = zq + (zq ** 2 - 1) * s_ / 6 + (zq ** 3 - 3 * zq) * k_ / 24 - (2 * zq ** 3 - 5 * zq) * s_ ** 2 / 36
        for d in dates[[x.strftime("%Y-%m") == mo for x in dates]]:
            sig = ew.shift(1).loc[d]; r = lr.loc[d]; realized.append(-r)
            res["EVT"].append(q_evt * sig); res["FHS"].append(q_fhs * sig); res["NORMAL"].append(-zq * sig); res["CF"].append(-zcf * sig)
    R = np.array(realized)
    rows[k] = {m: dict(breach_pct=round(float((R > np.array(v)).mean()) * 100, 2), kupiec_p=round(kupiec(R > np.array(v)), 3), christoffersen_p=round(christ(R > np.array(v)), 3), avg_var_pct=round(float(np.mean(v)) * 100, 2)) for m, v in res.items()}
summ = {m: dict(indices_passing_both=int(sum(1 for k in rows if rows[k][m]["kupiec_p"] > 0.05 and rows[k][m]["christoffersen_p"] > 0.05)), median_breach_pct=float(np.median([rows[k][m]["breach_pct"] for k in rows])),
               median_avg_var_pct=float(np.median([rows[k][m]["avg_var_pct"] for k in rows]))) for m in ["EVT", "FHS", "NORMAL", "CF"]}
best = max(summ, key=lambda m: (summ[m]["indices_passing_both"], -summ[m]["median_avg_var_pct"]))
OUT["I5_tail_estimators"] = dict(per_index=rows, summary=summ, decision=("keep EVT" if best == "EVT" or summ[best]["indices_passing_both"] <= summ["EVT"]["indices_passing_both"] else f"{best} becomes a forward challenger"))
print(json.dumps(summ, indent=1), OUT["I5_tail_estimators"]["decision"], flush=True)
# ---------------- I7 risk frontier
def atr(df, n=20):
    tr = pd.concat([df.h - df.l, (df.h - df.c.shift()).abs(), (df.l - df.c.shift()).abs()], axis=1).max(axis=1); return tr.rolling(n).mean()
def run(df, k_atr, vt):
    c = df.c; a = atr(df); pos = np.ones(len(c)); inpos = True; peak = c.iloc[0]
    if k_atr:
        cv, av = c.values, a.values
        for i in range(len(cv)):
            if inpos:
                peak = max(peak, cv[i])
                if av[i] == av[i] and cv[i] < peak - k_atr * av[i]: inpos = False
            elif cv[i] >= cv[max(0, i - 20):i].max(): inpos, peak = True, cv[i]
            pos[i] = 1.0 if inpos else 0.0
    ewv = np.log(c).diff().ewm(alpha=0.06).std() * np.sqrt(252); size = (vt / ewv).clip(upper=1.0) if vt else 1.0
    held = (pd.Series(pos, index=c.index) * size).shift(1).fillna(0); r = c.pct_change().fillna(0)
    return held * r + (1 - held) * 0.06 / 252 - held.diff().abs().fillna(0) * 0.0007, held
def stats(r):
    r = r[(r.index >= "2005-01-01") & (r.index <= "2024-06-30")]; eq = (1 + r).cumprod(); yrs = len(r) / 252; cagr = eq.iloc[-1] ** (1 / yrs) - 1; dd = (eq / eq.cummax() - 1).min()
    mo = (1 + r).resample("ME").prod() - 1; return cagr, dd, cagr / abs(dd) if dd < 0 else np.nan, mo.min(), r.nsmallest(max(1, len(r) // 20)).mean()
grid = [(k, v) for k in [None, 2, 2.5, 3, 3.5, 4] for v in [None, 0.10, 0.14, 0.18, 0.22]]
U = {**S2.INDICES, **S2.STOCKS}; res = {}
base = {n: stats(df.c.pct_change().fillna(0)) for n, df in U.items()}
for k, v in grid:
    rr = []
    for n, df in U.items():
        if len(df[df.index <= "2024-06-30"]) < 1500: continue
        r, h = run(df[df.index <= "2024-06-30"], k, v); s = stats(r); b = base[n]
        rr.append(dict(ret_kept=s[0] / b[0] * 100 if b[0] > 0 else np.nan, dd_cut=(1 - s[1] / b[1]) * 100, calmar=s[2], worst_month=s[3] * 100, cvar5=s[4] * 100, exposure=float(h[h.index >= "2005"].mean()) * 100))
    D = pd.DataFrame(rr); res[f"ATR{k or '-'}_VT{int(v * 100) if v else '-'}"] = {c: round(float(D[c].median()), 2) for c in D.columns}
F = pd.DataFrame(res).T; ok = F[F.ret_kept >= 70]; choice = ok.sort_values(["calmar", "exposure"], ascending=[False, True]).index[0] if len(ok) else None
OUT["I7_risk_frontier"] = dict(frontier=res, chosen_by_pre_declared_rule=choice, chosen_metrics=res.get(choice), note="development data only; the chosen setting becomes a FORWARD candidate (ledger), not a validated setting")
print(F.sort_values("calmar", ascending=False).head(12).to_string(), "\nCHOSEN:", choice)
json.dump(OUT, open(_SLR + "research/results/results_i5_i7_dev.json", "w"), indent=1, default=float)
