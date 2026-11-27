"""Section 2 ML experiments: does price-action / volume / sequence / market context add predictive value over standard indicators?
Walk-forward by year 2012-2026 (train on outcomes known before the year), pooled across assets. Metric: out-of-sample AUC.
Targets (20 trading days): dir, beat_drift (direction net of each asset's own drift), tail_dd, touch_up, big_move.
Also: selective prediction (accuracy of the most confident 10%) and 'forecastability' (AUC by market condition)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score
from s2_common import *
H = 20
vix = VIX.reindex(NIFTY.index).ffill()
B = pd.concat({k: (df.c > df.c.rolling(50).mean()).astype(float).where(df.c.rolling(50).mean().notna()) for k, df in STOCKS.items()}, axis=1)
breadth = B.mean(axis=1)
mkt = pd.DataFrame({"breadth50": breadth, "breadth_chg20": breadth - breadth.shift(20), "vix": vix, "vix_chg5": vix / vix.shift(5) - 1,
                    "nifty_dist200": NIFTY.c / NIFTY.c.rolling(200).mean() - 1, "nifty_ret21": NIFTY.c / NIFTY.c.shift(21) - 1})
def build(dfs, group):
    rows = []
    for k, df in dfs.items():
        b = base_features(df); p = pa_features(df); v = vol_features(df)
        lag = b[["ret21", "dist200", "rv20", "dd252"]].shift(20).add_suffix("_lag20").join(b[["ret21", "dist200", "rv20", "dd252"]].shift(60).add_suffix("_lag60"))
        X = b.join(p).join(v).join(lag).join(mkt.reindex(df.index).ffill())
        T = targets(df, H)
        Z = X.join(T); Z["asset"] = k; Z["group"] = group; Z["known"] = pd.Series(df.index, index=df.index).shift(-H)
        rows.append(Z)
    return pd.concat(rows).reset_index().rename(columns={"t": "date", "index": "date"})
DATA = {"stocks": build(STOCKS, "stocks"), "indices": build(INDICES, "indices")}
BASE = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14"]
PA = ["body_atr", "uwick_atr", "lwick_atr", "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7",
      "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "mtf_pullback", "mtf_bearrally", "hh_hl"]
VOL = ["vol_rel", "upvol20", "obv_vs_price", "climax"]
SEQ = [c for c in DATA["stocks"].columns if c.endswith("_lag20") or c.endswith("_lag60")]
MKT = ["breadth50", "breadth_chg20", "vix", "vix_chg5", "nifty_dist200", "nifty_ret21"]
SETS = {"A base indicators": BASE, "B +price-action": BASE + PA, "C +price-action +volume": BASE + PA + VOL,
        "D +sequence (lags)": BASE + PA + VOL + SEQ, "E +market context (breadth, VIX)": BASE + PA + VOL + SEQ + MKT}
TARGETS = ["dir", "beat_drift", "tail_dd", "touch_up", "big_move"]
def gbm(): return HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.05, min_samples_leaf=300, l2_regularization=1.0, random_state=1)
OUT = {}; PRED = {}
for grp, Dd in DATA.items():
    sets = {k: v for k, v in SETS.items() if not (grp == "indices" and k in ("C +price-action +volume",))}
    if grp == "indices":
        sets = {k: [f for f in v if f not in VOL] for k, v in sets.items()}
    for tg in TARGETS:
        for sname, cols in sets.items():
            preds = []
            for Y in range(2012, 2027):
                tr = Dd[(Dd.known < pd.Timestamp(f"{Y}-01-01"))].dropna(subset=[tg]); tr = tr.iloc[::3]          # thin overlap
                te = Dd[(Dd.date.dt.year == Y)].dropna(subset=[tg])
                if len(tr) < 3000 or te.empty: continue
                m = gbm().fit(tr[cols], tr[tg]); preds.append(pd.DataFrame({"date": te.date.values, "asset": te.asset.values, "p": m.predict_proba(te[cols])[:, 1], "y": te[tg].values}))
            P = pd.concat(preds); auc = roc_auc_score(P.y, P.p)
            yr = [roc_auc_score(g.y, g.p) for _, g in P.groupby(P.date.dt.year) if g.y.nunique() == 2]
            OUT[f"{grp} | {tg} | {sname}"] = dict(auc=round(auc, 3), auc_years_above_0_5=f"{sum(a > .5 for a in yr)}/{len(yr)}", n=len(P))
            PRED[(grp, tg, sname)] = P
            print(f"{grp:8} {tg:10} {sname:36}", OUT[f"{grp} | {tg} | {sname}"], flush=True)
# selective prediction on beat_drift (direction net of drift), stocks, full feature set
P = PRED[("stocks", "beat_drift", "E +market context (breadth, VIX)")]
conf = (P.p - 0.5).abs(); sel = {}
for q in [0.0, 0.5, 0.8, 0.9, 0.95]:
    s = P[conf >= conf.quantile(q)]; sel[f"top {round((1-q)*100)}% most confident"] = dict(accuracy=round(((s.p > .5) == (s.y == 1)).mean()*100, 1), n=len(s))
OUT["selective_beat_drift_stocks"] = sel
# forecastability: AUC of the direction model inside different market conditions (stocks, set E)
St = DATA["stocks"]
for tg in ["beat_drift", "tail_dd"]:
    P = PRED[("stocks", tg, "E +market context (breadth, VIX)")].merge(St[["date", "asset", "er60", "rv_ratio", "vix"]], on=["date", "asset"])
    fc = {}
    for col, lab in [("er60", "efficiency ratio"), ("rv_ratio", "vol vs its norm"), ("vix", "India VIX")]:
        qs = P[col].quantile([1/3, 2/3]).values
        for lo, hi, nm in [(-9e9, qs[0], "low"), (qs[0], qs[1], "mid"), (qs[1], 9e9, "high")]:
            s = P[(P[col] >= lo) & (P[col] < hi)]
            if s.y.nunique() == 2: fc[f"{lab} {nm}"] = round(roc_auc_score(s.y, s.p), 3)
    OUT[f"forecastability_{tg}_stocks"] = fc
# economic value: long-only stock selection by beat_drift model vs equal-weight all (monthly, top 10 of 48)
P = PRED[("stocks", "beat_drift", "E +market context (breadth, VIX)")].merge(St[["date", "asset", "fwd"]], on=["date", "asset"])
P = P[P.date.dt.day <= 7]; P = P.sort_values("date")
first = P.groupby([P.date.dt.to_period("M")]).date.transform("min"); P = P[P.date == first]
mon = []
for d, g in P.groupby("date"):
    top = g.nlargest(10, "p"); mon.append(dict(date=d, top10=top.fwd.mean() - 0.003, all=g.fwd.mean(), bottom10=g.nsmallest(10, "p").fwd.mean()))
Mn = pd.DataFrame(mon).set_index("date")
OUT["stock_selection_20d"] = dict(months=len(Mn), avg_top10=round(Mn.top10.mean()*100, 2), avg_all=round(Mn["all"].mean()*100, 2), avg_bottom10=round(Mn.bottom10.mean()*100, 2),
                                  top10_beats_all_pct_months=round((Mn.top10 > Mn["all"]).mean()*100, 1))
json.dump(OUT, open(_SLR + "research/results/results_s2_ml.json", "w"), indent=1, default=str)
for k in ["selective_beat_drift_stocks", "forecastability_beat_drift_stocks", "forecastability_tail_dd_stocks", "stock_selection_20d"]: print(k, OUT[k])
