"""H-2026-11-26-05: are the card's probabilities calibrated and its state labels valid on the holdout?"""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "system"); sys.path.insert(1, _SLR + "research/code")
import m1_market as M1, s2_common as S2
M = M1.bigmove_model(); HO = "2024-07-01"
volm = M1.fit_vol(20, "2024-06-30"); import statsmodels.api as sm
rows = []
for k, df in {**S2.INDICES, **S2.STOCKS}.items():
    Z = S2.base_features(df).join(S2.pa_features(df)).join(S2.targets(df, 20)).replace([np.inf, -np.inf], np.nan)
    V = M1.volframe(df, 20); X = sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]].clip(lower=1e-6)), has_constant="add")
    fc = pd.Series(np.exp(volm.predict(X) + volm.mse_resid / 2), index=V.index)
    pct = fc.rolling(1260, min_periods=250).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
    rv20 = V.rv20; rvq = rv20.rolling(1260, min_periods=250).quantile(0.8)
    c = df.c; lr = np.log(c).diff(); z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); S = 0; last = None; al = []
    for t, v in z.items():
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: last = t; S = 0
        al.append(last is not None and (t - last).days <= 90)
    Z["alarm"] = al; Z["fc_pct"] = pct; Z["rvq"] = rvq; Z["inst"] = k
    Z = Z[Z.index >= HO].dropna(subset=["big_move", "tail_dd", "rv20"] + M1.FEAT)
    if Z.empty: continue
    Z["p_big"] = M["gbm"].predict_proba(Z[M1.FEAT])[:, 1]; Z["p_tail"] = M["vol_tail"].predict_proba(np.log(Z[["rv20"]].clip(lower=1e-4)))[:, 1]
    rows.append(Z)
D = pd.concat(rows); D["date"] = D.index
terc = {k: float(np.quantile(v, 2 / 3)) for k, v in M["dev_pred"].items()}; allterc = float(np.quantile(np.concatenate(list(M["dev_pred"].values())), 2 / 3))
D["range_flag"] = (D.fc_pct < 0.5) & (D.p_big < D.inst.map(terc).fillna(allterc))
D["adverse_flag"] = (D.rv20 >= D.rvq) | D.alarm
def calib(y, p):
    b = float(((p - y) ** 2).mean()); b0 = float(((y.mean() - y) ** 2).mean()); dec = pd.qcut(p, 10, duplicates="drop")
    tab = pd.DataFrame({"y": y, "p": p, "d": dec}).groupby("d", observed=True).agg(n=("y", "size"), pred=("p", "mean"), obs=("y", "mean"))
    tab["gap"] = (tab.obs - tab.pred) * 100; big = tab[tab.n >= 200]
    ok = b < b0 and abs(p.mean() - y.mean()) * 100 <= 3 and (big.gap.abs() <= 10).all()
    return dict(n=int(len(y)), brier=round(b, 4), brier_constant=round(b0, 4), mean_pred_pct=round(float(p.mean()) * 100, 1), observed_pct=round(float(y.mean()) * 100, 1),
                deciles=[dict(pred=round(r.pred * 100, 1), obs=round(r.obs * 100, 1), n=int(r.n)) for r in tab.itertuples()], CALIBRATED=bool(ok))
def label(on_mask, y, want_lower):
    dates = D.date.values; ud = np.unique(dates); rng = np.random.default_rng(0); idx = pd.Series(np.arange(len(D))).groupby(dates).apply(np.array)
    a, b = y[on_mask].mean(), y[~on_mask].mean(); diffs = []
    for _ in range(400):
        pick = rng.choice(ud, len(ud)); ii = np.concatenate([idx[d] for d in pick]); m = on_mask[ii]; yy = y[ii]
        if m.any() and (~m).any(): diffs.append(yy[m].mean() - yy[~m].mean())
    diffs = np.array(diffs); p = float((diffs >= 0).mean()) if want_lower else float((diffs <= 0).mean())
    return dict(on_rate_pct=round(a * 100, 1), off_rate_pct=round(b * 100, 1), share_on_pct=round(on_mask.mean() * 100, 1), p=round(p, 4), VALID=bool(p < 0.05 and ((a < b) if want_lower else (a > b))))
OUT = {"holdout_from": HO, "rows": int(len(D))}
for nm, sub in [("pooled", D), ("NIFTY", D[D.inst == "NIFTY"]), ("BANK", D[D.inst == "BANK"])]:
    OUT[nm] = dict(p_big_move=calib(sub.big_move.values, sub.p_big.values), p_tail=calib(sub.tail_dd.values, sub.p_tail.values))
OUT["labels_pooled"] = dict(range_bound_flag=label(D.range_flag.values, D.big_move.values, True), high_adverse_risk_flag=label(D.adverse_flag.values, D.tail_dd.values, False))
json.dump(OUT, open(_SLR + "research/results/results_h05_card_calibration.json", "w"), indent=1)
print(json.dumps({k: (v if k.startswith("labels") else {a: {x: y for x, y in b.items() if x != "deciles"} for a, b in v.items()} if isinstance(v, dict) else v) for k, v in OUT.items()}, indent=1))
