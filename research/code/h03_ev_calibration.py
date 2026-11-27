"""H-2026-11-26-03: is the system's EV estimate for long straddles calibrated against realised P&L?"""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, sys, numpy as np, pandas as pd, statsmodels.api as sm
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
D = _SLR + "data/"
T = pd.read_csv(_SLR + "research/results/s3_trades.csv").rename(columns={"Unnamed: 0": "strat"})
T = T[T.strat.str.endswith("|Long straddle (ATM)")].copy(); T["u"] = T.strat.str.split("|").str[0]; T["t0"] = pd.to_datetime(T.t0); T["e"] = pd.to_datetime(T.e)
spot = {"NIFTY": S2.INDICES["NIFTY"], "BANKNIFTY": S2.INDICES["BANK"]}
def volframe(df):
    lr = np.log(df.c).diff(); X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5})
    X["y"] = lr[::-1].rolling(20).std()[::-1].shift(-1); return (X * np.sqrt(252)).replace(0, np.nan)
univ = {**S2.INDICES, **S2.STOCKS}; VF = {k: volframe(v) for k, v in univ.items()}; models = {}
def model_for(year):
    if year in models: return models[year]
    cut = pd.Timestamp(f"{year}-01-01") - pd.Timedelta(days=30)
    V = pd.concat([v[v.index <= cut].dropna().iloc[::3] for v in VF.values()])
    models[year] = sm.OLS(np.log(V.y), sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]]))).fit(); return models[year]
rows = []
for _, r in T.iterrows():
    df = spot[r.u]; t0 = r.t0
    if t0 not in df.index: continue
    m = model_for(t0.year); V = VF["NIFTY" if r.u == "NIFTY" else "BANK"]; x = V.loc[[t0], ["rv5", "rv20", "rv60", "ewma"]]
    if x.isna().any(axis=None): continue
    sig = float(np.exp(m.predict(sm.add_constant(np.log(x), has_constant="add")) + m.mse_resid / 2).iloc[0])
    d = int(np.busday_count(t0.date(), r.e.date())); c = df.c[df.index <= t0]
    lr = np.log(c).diff(); ew = (lr ** 2).ewm(alpha=0.06).mean() ** 0.5; z = (lr / ew.shift(1)).dropna().clip(-8, 8).values[-2500:]
    # empirical E|sum of d standardised shocks| via bootstrap (causal)
    rng = np.random.default_rng(0); sims = z[rng.integers(0, len(z), size=(4000, d))].sum(axis=1) / z.std()
    S0 = float(c.iloc[-1]); moves = S0 * np.abs(np.expm1(sims * sig / np.sqrt(252)))
    prem = r.cap; cost_est = prem * 0.012 + 2 * 35 / r.lot + 0.00125 * moves.mean()
    pred_ev = moves.mean() - prem - cost_est; pop = float((moves - prem - cost_est > 0).mean())
    rows.append(dict(u=r.u, t0=t0, pnl=r.pnl, prem=prem, pred_ev=pred_ev, pred_pop=pop, win=float(r.pnl > 0), sig=sig))
X = pd.DataFrame(rows)
def boot_mean(x, n=5000, b=4, seed=0):
    x = np.asarray(x); m = len(x); rng = np.random.default_rng(seed); out = []
    if m < 3: return [None, None], None
    for _ in range(n):
        idx = []
        while len(idx) < m:
            s = rng.integers(m); L = rng.geometric(1 / b); idx += [(s + k) % m for k in range(L)]
        out.append(x[idx[:m]].mean())
    out = np.array(out); return [round(float(np.percentile(out, 2.5)), 1), round(float(np.percentile(out, 97.5)), 1)], round(float((out <= 0).mean()), 4)
R = {}
X["ret"] = X.pnl / X.prem * 100         # pooled on premium-normalised returns (comparable across underlyings)
for lab, m in [("full", X.t0 >= "2000"), ("development", X.t0 <= "2024-06-30"), ("holdout", X.t0 >= "2024-07-01")]:
    s = X[m]; pos, neg = s[s.pred_ev > 0], s[s.pred_ev <= 0]
    ci, p = boot_mean(pos.ret.values)
    brier = float(((s.pred_pop - s.win) ** 2).mean()); brier0 = float(((s.win.mean() - s.win) ** 2).mean())
    R[lab] = dict(trades=len(s), ev_pos_n=len(pos), ev_pos_mean_ret_pct=round(pos.ret.mean(), 1) if len(pos) else None, ev_pos_ci95_pct=ci, ev_pos_p=p,
                  ev_neg_n=len(neg), ev_neg_mean_ret_pct=round(neg.ret.mean(), 1) if len(neg) else None,
                  rank_corr_pred_ev_vs_ret=round(float(s[["pred_ev", "ret"]].corr("spearman").iloc[0, 1]), 3),
                  pred_pop_mean=round(s.pred_pop.mean() * 100, 1), actual_win_rate=round(s.win.mean() * 100, 1), brier=round(brier, 4), brier_constant=round(brier0, 4),
                  by_underlying={u: dict(n=int(len(g)), ev_pos_n=int((g.pred_ev > 0).sum()), ev_pos_mean_ret_pct=round(g[g.pred_ev > 0].ret.mean(), 1) if (g.pred_ev > 0).any() else None,
                                         ev_neg_mean_ret_pct=round(g[g.pred_ev <= 0].ret.mean(), 1) if (g.pred_ev <= 0).any() else None) for u, g in s.groupby("u")})
f, h = R["full"], R["holdout"]
passed = (f["ev_pos_p"] is not None and f["ev_pos_p"] < 0.05 and f["ev_pos_mean_ret_pct"] > 0 and f["ev_pos_mean_ret_pct"] > (f["ev_neg_mean_ret_pct"] or -1e9)
          and h["ev_pos_mean_ret_pct"] is not None and h["ev_pos_mean_ret_pct"] > 0)
R["verdict"] = "PASSED" if passed else "FAILED"
R["pop_calibrated"] = bool(f["brier"] < f["brier_constant"])
json.dump(R, open(_SLR + "research/results/results_h03_ev_calibration.json", "w"), indent=1); X.to_csv(_SLR + "research/results/h03_trades.csv", index=False)
print(json.dumps(R, indent=1))
