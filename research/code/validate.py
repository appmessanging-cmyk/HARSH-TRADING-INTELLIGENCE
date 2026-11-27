"""Validation per validation_protocol.json. Discovery 2005-14, validation 2015-20 (original universe);
final A = original universe 2021-26 (partly seen earlier); final B = SEALED out-of-universe instruments, evaluated once
(time-out-of-sample 2021-26 for fitted models; full history also shown for rule-based candidates)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, os, json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from s2_common import INDICES, STOCKS, NIFTY, VIX, ohlc, adjust_splits, base_features, pa_features, targets, atr
D = _SLR + "data/"
rng = np.random.default_rng(11); OUT = {"protocol": "validation_protocol.json"}
ORIG = {**{"I_" + k: v for k, v in INDICES.items()}, **{"S_" + k: v for k, v in STOCKS.items()}}
SEALED = {}
for p in sorted(glob.glob(D + "sealed/*.csv")):
    df = ohlc(p)
    if len(df) > 1500: SEALED[os.path.basename(p)[:-4]] = adjust_splits(df, NIFTY.c) if os.path.basename(p).startswith("STK") else df
OUT["sealed_instruments"] = len(SEALED)

def stat_boot_idx(n, mean_block=20):
    idx = np.empty(n, dtype=int); i = 0
    while i < n:
        s = rng.integers(0, n); L = rng.geometric(1 / mean_block)
        for j in range(L):
            if i >= n: break
            idx[i] = (s + j) % n; i += 1
    return idx
def boot_ci(fn, n, reps=1000):
    vals = np.array([fn(stat_boot_idx(n)) for _ in range(reps)]); return np.percentile(vals, [2.5, 97.5]), vals
def perf(r):
    r = r.dropna(); e = (1 + r).cumprod(); y = len(r) / 252; dd = (e / e.cummax() - 1).min(); c = e.iloc[-1] ** (1 / y) - 1
    return dict(CAGR=c, maxDD=dd, Sharpe=r.mean() / r.std() * np.sqrt(252), Calmar=c / abs(dd) if dd < 0 else np.nan)

# ======================= C1 risk overlay (ATR stop x vol target)
def overlay(df, k_atr, vt):
    c = df.c; r = c.pct_change().fillna(0); a = atr(df, 20)
    pos = np.ones(len(c)); inpos = True; peak = c.iloc[0]
    for i in range(len(c)):
        if inpos:
            peak = max(peak, c.iloc[i])
            if a.iloc[i] == a.iloc[i] and c.iloc[i] < peak - k_atr * a.iloc[i]: inpos = False
        elif c.iloc[i] >= c.iloc[max(0, i - 20):i].max(): inpos, peak = True, c.iloc[i]
        pos[i] = 1.0 if inpos else 0.0
    ewv = np.log(c).diff().ewm(alpha=0.06).std() * np.sqrt(252)
    held = (pd.Series(pos, index=c.index) * (vt / ewv).clip(upper=1.0)).shift(1).fillna(0)
    return held * (r - 0.052 / 252) + 0.06 / 252 - held.diff().abs().fillna(0) * 0.0007
def base_ret(df): r = df.c.pct_change().fillna(0); return r - 0.052 / 252 + 0.06 / 252
GRID = [(k, v) for k in [2, 2.5, 3, 3.5, 4] for v in [0.10, 0.14, 0.18]]
def seg(r, a, b): return r[(r.index >= a) & (r.index <= b)]
val_scores = {}; grid_sharpes = []
for g in GRID:
    cal = []
    for k, df in ORIG.items():
        rr = seg(overlay(df, *g), "2015-01-01", "2020-12-31")
        if len(rr) > 500: p = perf(rr); cal.append(p["Calmar"]); grid_sharpes.append(p["Sharpe"])
    val_scores[g] = np.nanmedian(cal)
best = max(val_scores, key=val_scores.get)
OUT["C1_grid_validation_median_calmar"] = {f"ATR{k}_VT{int(v*100)}": round(s, 3) for (k, v), s in val_scores.items()}; OUT["C1_chosen"] = f"ATR {best[0]} x vol target {int(best[1]*100)}%"
def c1_eval(universe, a, b, g=best):
    rows = []; diffs = []
    for k, df in universe.items():
        o, bs = seg(overlay(df, *g), a, b), seg(base_ret(df), a, b)
        if len(o) < 500: continue
        po, pb = perf(o), perf(bs)
        rows.append(dict(inst=k, dd_cut=1 - po["maxDD"] / pb["maxDD"], retained=po["CAGR"] / pb["CAGR"] if pb["CAGR"] > 0 else np.nan, calmar_diff=po["Calmar"] - pb["Calmar"]))
    R = pd.DataFrame(rows); n = len(R)
    ci, vals = boot_ci(lambda ix: R.calmar_diff.values[ix % n].mean(), n)
    p = float(np.mean(vals <= 0))
    return dict(instruments=n, median_dd_cut=round(R.dd_cut.median()*100, 1), median_return_retained=round(R.retained.median()*100, 1),
                mean_calmar_diff=round(R.calmar_diff.mean(), 3), calmar_ci95=[round(x, 3) for x in ci], p=p,
                gate_pass=bool(R.dd_cut.median() >= 0.40 and R.retained.median() >= 0.70 and ci[0] > 0)), R
OUT["C1_final_A_orig_2021_26"], _ = c1_eval(ORIG, "2021-01-01", "2026-12-31")
OUT["C1_final_B_SEALED_full"], R1 = c1_eval(SEALED, "2005-01-01", "2026-12-31")
OUT["C1_final_B_SEALED_2021_26"], _ = c1_eval(SEALED, "2021-01-01", "2026-12-31")
# robustness: whole grid on the sealed set (no choice made here)
OUT["C1_robustness_sealed_grid"] = {f"ATR{k}_VT{int(v*100)}": dict(dd_cut=c1_eval(SEALED, "2005-01-01", "2026-12-31", (k, v))[0]["median_dd_cut"],
                                    retained=c1_eval(SEALED, "2005-01-01", "2026-12-31", (k, v))[0]["median_return_retained"]) for k, v in [(2, .14), (3, .10), (3, .14), (3, .18), (4, .14)]}
# deflated Sharpe ratio for the chosen overlay on an equal-weight sealed portfolio (N = 15 trials)
def dsr(r, n_trials, trial_sr_var):
    r = r.dropna(); sr = r.mean() / r.std(); T = len(r); sk = ((r - r.mean()) ** 3).mean() / r.std() ** 3; ku = ((r - r.mean()) ** 4).mean() / r.std() ** 4
    emax = np.sqrt(trial_sr_var) * ((1 - 0.5772) * norm.ppf(1 - 1 / n_trials) + 0.5772 * norm.ppf(1 - 1 / (n_trials * np.e)))
    z = (sr - emax) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2); return float(norm.cdf(z))
ew_overlay = pd.concat({k: overlay(df, *best) for k, df in SEALED.items()}, axis=1).mean(axis=1); ew_overlay = ew_overlay[ew_overlay.index >= "2005"]
OUT["C1_deflated_sharpe_sealed_EW"] = round(dsr(ew_overlay, 15, np.var(np.array(grid_sharpes) / np.sqrt(252))), 3)

# ======================= C2 volatility forecast (fit on original 2005-2020, test sealed 2021-26)
import statsmodels.api as sm
def volframe(df):
    lr = np.log(df.c).diff(); X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5})
    X["y"] = lr[::-1].rolling(20).std()[::-1].shift(-1); return (X * np.sqrt(252)).replace(0, np.nan).dropna()
Vtr = pd.concat([seg(volframe(df), "2005-01-01", "2020-11-30") for df in ORIG.values()]).iloc[::3]
mv = sm.OLS(np.log(Vtr.y), sm.add_constant(np.log(Vtr[["rv5", "rv20", "rv60", "ewma"]]))).fit()
def c2_eval(universe, a, b):
    rows = []; dd = []
    for k, df in universe.items():
        V = seg(volframe(df), a, b)
        if len(V) < 250: continue
        f = np.exp(mv.predict(sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]]), has_constant="add")) + mv.mse_resid / 2)
        e_m, e_n = (f - V.y).abs(), (V.rv20 - V.y).abs(); rows.append(dict(inst=k, better=e_m.mean() < e_n.mean())); dd.append((e_n - e_m).rename(k))
    Dd = pd.concat(dd, axis=1).mean(axis=1).dropna(); n = len(Dd)
    ci, vals = boot_ci(lambda ix: Dd.values[ix].mean(), n); share = pd.DataFrame(rows).better.mean()
    return dict(instruments=len(rows), share_instruments_better=round(share*100, 1), mean_err_reduction_volpts=round(Dd.mean()*100, 3), ci95=[round(x*100, 3) for x in ci],
                p=float(np.mean(vals <= 0)), gate_pass=bool(share >= 0.7 and ci[0] > 0))
OUT["C2_final_A_orig_2021_26"] = c2_eval(ORIG, "2021-01-01", "2026-12-31"); OUT["C2_final_B_SEALED_2021_26"] = c2_eval(SEALED, "2021-01-01", "2026-12-31")

# ======================= C3/C4 classifiers: nested purged CV on original 2005-2020, final on sealed 2021-26
FEAT = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14", "body_atr", "uwick_atr", "lwick_atr",
        "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7", "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "hh_hl"]
def frame(univ):
    rows = []
    for k, df in univ.items():
        Z = base_features(df).join(pa_features(df)).join(targets(df, 20)); Z["inst"] = k; rows.append(Z)
    return pd.concat(rows).reset_index().rename(columns={"t": "date", "index": "date"}).replace([np.inf, -np.inf], np.nan)
FO, FS = frame(ORIG), frame(SEALED)
HP = [(d, lr) for d in [3, 4] for lr in [0.03, 0.06]]
def gbm(d, lr): return HistGradientBoostingClassifier(max_depth=d, max_iter=200, learning_rate=lr, min_samples_leaf=300, l2_regularization=1.0, random_state=1)
def purged_folds(dates, k, h=20, emb=0.01):
    ud = np.sort(dates.unique()); chunks = np.array_split(ud, k); out = []
    pad = max(h, int(len(ud) * emb))
    for ch in chunks:
        lo, hi = ch[0], ch[-1]; i_lo, i_hi = np.searchsorted(ud, lo), np.searchsorted(ud, hi)
        banned_lo = ud[max(0, i_lo - h)]; banned_hi = ud[min(len(ud) - 1, i_hi + pad)]
        out.append(((dates < banned_lo) | (dates > banned_hi), (dates >= lo) & (dates <= hi)))
    return out
def nested(tg):
    Dv = FO[(FO.date < "2021-01-01")].dropna(subset=[tg, "rv20"]).iloc[::5]; outer = []; chosen = []
    for tr_m, te_m in purged_folds(Dv.date, 5):
        tr, te = Dv[tr_m.values], Dv[te_m.values]; best, bs = None, -1
        for hp in HP:
            sc = []
            for itr, ite in purged_folds(tr.date, 3):
                a, b = tr[itr.values], tr[ite.values]
                if b[tg].nunique() < 2: continue
                sc.append(roc_auc_score(b[tg], gbm(*hp).fit(a[FEAT], a[tg]).predict_proba(b[FEAT])[:, 1]))
            if np.mean(sc) > bs: bs, best = np.mean(sc), hp
        chosen.append(best); outer.append(roc_auc_score(te[tg], gbm(*best).fit(tr[FEAT], tr[tg]).predict_proba(te[FEAT])[:, 1]))
    hp = max(set(chosen), key=chosen.count)
    final = gbm(*hp).fit(Dv[FEAT], Dv[tg])
    Dvb = Dv.dropna(subset=["rv20"]); base = LogisticRegression().fit(np.log(Dvb[["rv20"]].clip(lower=1e-4)), Dvb[tg])
    res = {"nested_cv_auc_mean": round(float(np.mean(outer)), 4), "nested_cv_auc_folds": [round(x, 4) for x in outer], "chosen_hyperparameters": str(hp)}
    for nm, F_ in [("final_A_orig_2021_26", FO), ("final_B_SEALED_2021_26", FS)]:
        T = F_[(F_.date >= "2021-01-01")].dropna(subset=[tg] + ["rv20"])
        pm = final.predict_proba(T[FEAT])[:, 1]; pb = base.predict_proba(np.log(T[["rv20"]].clip(lower=1e-4)))[:, 1]; y = T[tg].values
        ud = np.sort(T.date.unique()); gidx = pd.Series(np.arange(len(T))).groupby(T.date.values).apply(np.array)
        def fn(ix):
            ii = np.concatenate([gidx[ud[j]] for j in ix]); yy = y[ii]
            return (roc_auc_score(yy, pm[ii]), roc_auc_score(yy, pm[ii]) - roc_auc_score(yy, pb[ii])) if yy.min() != yy.max() else (np.nan, np.nan)
        vals = np.array([fn(stat_boot_idx(len(ud))) for _ in range(300)])
        res[nm] = dict(rows=len(T), auc=round(roc_auc_score(y, pm), 4), auc_ci95=[round(x, 4) for x in np.nanpercentile(vals[:, 0], [2.5, 97.5])],
                       baseline_vol_only_auc=round(roc_auc_score(y, pb), 4), improvement=round(roc_auc_score(y, pm) - roc_auc_score(y, pb), 4),
                       improvement_ci95=[round(x, 4) for x in np.nanpercentile(vals[:, 1], [2.5, 97.5])], p_improvement=float(np.nanmean(vals[:, 1] <= 0)),
                       p_auc_above=float(np.nanmean(vals[:, 0] <= (0.52 if tg == "beat_drift" else 0.55))))
        # regime breakdown (Nifty trend / VIX) on this final set
        up = (NIFTY.c > NIFTY.c.rolling(200).mean()).reindex(T.date).values; vx = VIX.c.reindex(T.date).ffill().values if hasattr(VIX, "c") else VIX.reindex(T.date).ffill().values
        reg = {}
        for lab, m in [("Nifty uptrend", up == 1), ("Nifty downtrend", up == 0), ("VIX<15", vx < 15), ("VIX>=15", vx >= 15)]:
            if m.sum() > 500 and len(np.unique(y[m])) == 2: reg[lab] = round(roc_auc_score(y[m], pm[m]), 4)
        res[nm]["by_regime"] = reg
    return res
OUT["C3_tail_drawdown"] = nested("tail_dd"); print("C3 tail", OUT["C3_tail_drawdown"], flush=True)
OUT["C3_big_move"] = nested("big_move"); print("C3 big", OUT["C3_big_move"], flush=True)
OUT["C4_direction_beat_drift"] = nested("beat_drift"); print("C4", OUT["C4_direction_beat_drift"], flush=True)
for k in ["C3_tail_drawdown", "C3_big_move"]:
    for nm in ["final_A_orig_2021_26", "final_B_SEALED_2021_26"]:
        r = OUT[k][nm]; r["gate_pass"] = bool(r["auc"] > 0.55 and r["improvement_ci95"][0] > 0)
for nm in ["final_A_orig_2021_26", "final_B_SEALED_2021_26"]:
    r = OUT["C4_direction_beat_drift"][nm]; r["gate_pass"] = bool(r["auc_ci95"][0] > 0.52)

# ======================= C5 trend filter vs buy & hold
def f1(df):
    c = df.c; s200, s50, m12 = c.rolling(200).mean(), c.rolling(50).mean(), c / c.shift(252) - 1
    A = pd.Series(np.nan, index=c.index); A[(c > s200*1.02) & (m12 > 0)] = 1; A[(c < s200*0.98) | (m12 < 0)] = 0; A = A.ffill().fillna(0)
    F = pd.Series(np.nan, index=c.index); F[(A == 1) & (c > s50*1.01)] = 1; F[(A == 0) | (c < s50*0.99)] = 0; F = F.ffill().fillna(0)
    held = F.shift(1).fillna(0); r = c.pct_change().fillna(0)
    return held * (r - 0.052 / 252) + 0.06 / 252 - held.diff().abs().fillna(0) * 0.0007
def c5_eval(univ, a, b):
    sh = []; dfs = []
    for k, df in univ.items():
        t_, bh = seg(f1(df), a, b), seg(base_ret(df), a, b)
        if len(t_) < 500: continue
        sh.append(perf(t_)["Sharpe"] - perf(bh)["Sharpe"]); dfs.append(pd.DataFrame({"t": t_, "b": bh}))
    ewt = pd.concat([d.t for d in dfs], axis=1).mean(axis=1); ewb = pd.concat([d.b for d in dfs], axis=1).mean(axis=1)
    n = len(ewt); ci, vals = boot_ci(lambda ix: ewt.values[ix].mean() / ewt.values[ix].std() * np.sqrt(252) - ewb.values[ix].mean() / ewb.values[ix].std() * np.sqrt(252), n, 500)
    d_ = dsr(ewt, 6, 0.0004)
    return dict(instruments=len(sh), median_sharpe_diff=round(float(np.median(sh)), 3), EW_sharpe_diff_ci95=[round(x, 3) for x in ci], p=float(np.mean(vals <= 0)),
                deflated_sharpe=round(d_, 3), gate_pass=bool(np.median(sh) > 0 and ci[0] > 0 and d_ > 0.95))
OUT["C5_final_A_orig_2021_26"] = c5_eval(ORIG, "2021-01-01", "2026-12-31"); OUT["C5_final_B_SEALED_full"] = c5_eval(SEALED, "2005-01-01", "2026-12-31")
OUT["C5_final_B_SEALED_2021_26"] = c5_eval(SEALED, "2021-01-01", "2026-12-31")

# ======================= C6 momentum within the sealed stock universe
St = {k: v for k, v in SEALED.items() if k.startswith("STK")}
Pm = pd.concat({k: v.c for k, v in St.items()}, axis=1).ffill(); mr = Pm.resample("ME").last(); mret = mr.pct_change().shift(-1); scm = mr.shift(1) / mr.shift(12) - 1
ex = []
for d in mr.index:
    s = scm.loc[d].dropna(); nx = mret.loc[d]
    if len(s) < 20 or nx.isna().all(): continue
    top = s.nlargest(max(3, len(s) // 10)).index; ex.append((d, nx[top].mean() - 0.0024 - nx[s.index].mean()))
EX = pd.Series(dict(ex)); EX = EX[EX.index >= "2006"]
ci, vals = boot_ci(lambda ix: EX.values[ix].mean(), len(EX), 1000)
OUT["C6_momentum_SEALED"] = dict(months=len(EX), avg_monthly_excess=round(EX.mean()*100, 3), ci95=[round(x*100, 3) for x in ci], p=float(np.mean(vals <= 0)),
                                 since_2021=round(EX[EX.index >= "2021"].mean()*100, 3), gate_pass=bool(ci[0] > 0))
OUT["C7_options"] = "INCONCLUSIVE by protocol: no out-of-universe option history; forward paper period required"

# ======================= multiple testing across all final tests
tests = {}
for k, v in OUT.items():
    if isinstance(v, dict):
        if "p" in v: tests[k] = v["p"]
        for sub in ["final_A_orig_2021_26", "final_B_SEALED_2021_26"]:
            if sub in v and isinstance(v[sub], dict):
                tests[f"{k} | {sub}"] = v[sub]["p_auc_above" if k.startswith("C4") else "p_improvement"]
ps = pd.Series(tests).sort_values(); m = len(ps); bh = (ps.values <= (np.arange(1, m + 1) / m) * 0.05)
cut = ps.values[bh].max() if bh.any() else -1
OUT["multiple_testing"] = {k: dict(p=round(p, 4), BH_significant=bool(p <= cut), Bonferroni_significant=bool(p <= 0.05 / m)) for k, p in ps.items()}
json.dump(OUT, open(_SLR + "research/results/results_validation.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in OUT.items() if not k.startswith("C3") and not k.startswith("C4")}, indent=1, default=str))
