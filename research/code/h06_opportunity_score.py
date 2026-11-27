"""H-2026-11-26-06: can any opportunity score rank option trades out of sample?"""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
RES = _SLR + "research/results/"
T = pd.read_csv(RES + "p6_trades_with_regimes.csv", parse_dates=["t0"]); T = T.dropna(subset=["npct"])
iv_rank = pd.concat({u: pd.read_csv(RES + f"s3_volmetrics_{u}.csv", parse_dates=[0], index_col=0).iv_rank for u in ["NIFTY", "BANKNIFTY"]})
T["ivr"] = [iv_rank.get((u, t), np.nan) for u, t in zip(T.u, T.t0)]
FAM = {"Long straddle (ATM)": "longvol", "Long strangle (25d)": "longvol", "Short strangle (16d)": "shortvol", "Short straddle (ATM)": "shortvol",
       "Iron condor (16d short / +-gap wings)": "credit", "Iron butterfly (ATM short / +-gap wings)": "credit", "Bull put credit spread (25d / -gap)": "credit", "Bear call credit spread (25d / +gap)": "credit",
       "Bull call spread (ATM / +gap)": "debit", "Bear put spread (ATM / -gap)": "debit", "Long ATM call": "dirlong", "Long ATM put": "dirlong", "Long 25-delta call": "dirlong",
       "Long call butterfly (ATM +-gap)": "fly", "Calendar (sell near ATM call, buy next-month ATM call)": "calendar", "Diagonal (sell near 30d call, buy next-month ATM call)": "calendar"}
T["fam"] = T.s.map(FAM).fillna("other")
for f in sorted(T.fam.unique()): T[f"fam_{f}"] = (T.fam == f).astype(float)
T["vrp"] = T.iv - T.fc; T["weekly"] = (T.cycle == "weekly").astype(float); T["bank"] = (T.u == "BANKNIFTY").astype(float)
for r in ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]: T[r] = T[r].astype(str).eq("True").astype(float)
fcp = {}
X_COLS = ["vrp", "ivr", "weekly", "bank"] + ["R1", "R2", "R3", "R4", "R5", "R6", "R7"] + [c for c in T.columns if c.startswith("fam_")]
dev, ho = T[T.t0 <= "2024-06-30"].copy(), T[T.t0 >= "2024-07-01"].copy()
m = HistGradientBoostingRegressor(max_depth=2, learning_rate=0.05, max_iter=200, min_samples_leaf=100, random_state=1).fit(dev[X_COLS], dev.npct.clip(dev.npct.quantile(0.01), dev.npct.quantile(0.99)))
ho["S1"] = m.predict(ho[X_COLS]); key = ho.u + "|" + ho.cycle + "|" + ho.s
dmean = (dev.u + "|" + dev.cycle + "|" + dev.s).to_frame("k").assign(y=dev.npct.values).groupby("k").y.mean(); ho["S2"] = key.map(dmean)
def evaluate(col):
    h = ho.dropna(subset=[col]); rho = spearmanr(h[col], h.npct).correlation
    days = h.t0.values; ud = np.unique(days); rng = np.random.default_rng(0); idx = pd.Series(np.arange(len(h))).groupby(days).apply(np.array); bs = []
    for _ in range(1000):
        ii = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))]); bs.append(spearmanr(h[col].values[ii], h.npct.values[ii]).correlation)
    q = pd.qcut(h[col].rank(method="first"), 5, labels=False); top, bot = h[q == 4], h[q == 0]
    return dict(n=int(len(h)), spearman=round(float(rho), 4), p=round(float(np.mean(np.array(bs) <= 0)), 4), top_quintile_mean_bp=round(float(top.npct.mean()) * 1e4, 1), bottom_quintile_mean_bp=round(float(bot.npct.mean()) * 1e4, 1),
                top_quintile_mean_ret_cap_pct=round(float(top.ret.mean()) * 100, 1), top_quintile_win_pct=round(float((top.pnl > 0).mean()) * 100, 1), top_mix=top.fam.value_counts().head(4).to_dict())
R = {"S1_learned": evaluate("S1"), "S2_history": evaluate("S2")}
for k, v in R.items():
    v["PASSED"] = bool(v["spearman"] > 0 and v["p"] < 0.05 and v["top_quintile_mean_bp"] > 0 and v["top_quintile_mean_bp"] > v["bottom_quintile_mean_bp"] and (k != "S1_learned" or v["spearman"] > R["S2_history"]["spearman"]))
R["dev_in_sample_S1_spearman"] = round(float(spearmanr(m.predict(dev[X_COLS]), dev.npct).correlation), 4)
R["verdict"] = "S2 PASSED" if R["S2_history"]["PASSED"] and not R["S1_learned"]["PASSED"] else "S1 PASSED" if R["S1_learned"]["PASSED"] else "NO SCORE PASSED - show components only"
json.dump(R, open(RES + "results_h06_opportunity_score.json", "w"), indent=1, default=str); print(json.dumps(R, indent=1, default=str))
# calibration of S1 scale (reported, not part of pass rule): predicted vs realised by quintile on holdout
q = pd.qcut(ho.S1.rank(method="first"), 5, labels=False)
R["S1_quintile_calibration_bp"] = [dict(quintile=int(i), predicted=round(float(ho.S1[q == i].mean()) * 1e4, 1), realised=round(float(ho.npct[q == i].mean()) * 1e4, 1), n=int((q == i).sum())) for i in range(5)]
R["S1_scale_calibrated"] = bool(all(abs(c["predicted"] - c["realised"]) <= max(5, abs(c["realised"])) for c in R["S1_quintile_calibration_bp"]))
R["note_multiple_testing"] = "two scores tested; S1 p=%.3f would not survive Bonferroni over 2 (0.025)" % R["S1_learned"]["p"]
# quintile edges in score units for live mapping
R["S1_holdout_quintile_edges"] = [float(x) for x in np.quantile(ho.S1, [0.2, 0.4, 0.6, 0.8])]
import pickle; pickle.dump(dict(model=m, cols=X_COLS, fam=FAM, edges=R["S1_holdout_quintile_edges"], quintiles=R["S1_quintile_calibration_bp"]), open(_SLR + "system/cache/opportunity_score_S1.pkl", "wb"))
json.dump(R, open(RES + "results_h06_opportunity_score.json", "w"), indent=1, default=str)
print(R["S1_quintile_calibration_bp"], R["S1_scale_calibrated"])
