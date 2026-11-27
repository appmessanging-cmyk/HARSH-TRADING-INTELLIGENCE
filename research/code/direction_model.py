"""Can a model call Nifty's direction 80-90% of the time? Walk-forward test, 2008-2026.
Each test year is predicted by a model trained only on data whose labels were known before that year began."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, math, warnings, numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
warnings.filterwarnings("ignore")
D = _SLR + "data/"
def nse(n): return pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")["c"].astype(float)
def yf(n): s = pd.read_csv(D + f"yf_{n}.csv", parse_dates=["t"], index_col="t")["c"]; return s.where(s > 0)

nifty = nse("NIFTY"); idx = nifty.index
vix = nse("VIX").reindex(idx).ffill()
secs = ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]
S = pd.concat({s: nse(s) for s in secs}, axis=1).reindex(idx).ffill()
def us(n):   # foreign series: align to NSE days using only values known before the Indian close (previous day)
    s = yf(n); s = s[~s.index.duplicated()].sort_index()
    return s.reindex(idx.union(s.index)).ffill().shift(1).reindex(idx)
fx, cl, gc, spx = us("INR=X"), us("CL=F"), us("GC=F"), us("GSPC")

X = pd.DataFrame(index=idx)
lr = np.log(nifty).diff()
for n in [50, 200]: X[f"dist{n}"] = nifty / nifty.rolling(n).mean() - 1
for m in [21, 63, 126, 252]: X[f"mom{m}"] = nifty / nifty.shift(m) - 1
X["rv20"] = lr.rolling(20).std() * math.sqrt(252); X["rv60"] = lr.rolling(60).std() * math.sqrt(252)
X["dd252"] = nifty / nifty.rolling(252).max() - 1
vproxy = vix.where(vix.notna(), X["rv20"] * 100 * 1.15)       # pre-2009: realised-vol stand-in for India VIX
X["vix"] = vproxy; X["vix_chg5"] = vproxy / vproxy.shift(5) - 1; X["vix_rel"] = vproxy / vproxy.rolling(252).median() - 1
X["breadth200"] = (S > S.rolling(200).mean()).sum(axis=1) / S.notna().sum(axis=1)
X["breadth_mom"] = (S / S.shift(63) - 1 > 0).sum(axis=1) / S.notna().sum(axis=1)
X["gold_inr_m63"] = (gc * fx) / (gc * fx).shift(63) - 1
X["crude_inr_m63"] = (cl * fx) / (cl * fx).shift(63) - 1
X["usdinr_m63"] = fx / fx.shift(63) - 1
X["spx_m63"] = spx / spx.shift(63) - 1; X["spx_dist200"] = spx / spx.rolling(200).mean() - 1
X["mon_sin"] = np.sin(2 * np.pi * idx.month / 12); X["mon_cos"] = np.cos(2 * np.pi * idx.month / 12)
X = X.replace([np.inf, -np.inf], np.nan)

models = {"Logistic regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000)),
          "Gradient boosting": lambda: HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, min_samples_leaf=200, l2_regularization=1.0)}
OUT = {"features": list(X.columns), "test_years": "2008-2026", "results": {}}
preds = {}
for h in [20, 60, 90, 126]:
    y = (nifty.shift(-h) > nifty).astype(float).where(nifty.shift(-h).notna())
    data = X.join(y.rename("y")).dropna(subset=list(X.columns))
    for mn, mk in models.items():
        P = pd.Series(np.nan, index=data.index)
        for Y in range(2008, 2027):
            test = data[(data.index.year == Y) & data.y.notna()]
            if test.empty: continue
            cut = data.index[data.index < f"{Y}-01-01"]
            if len(cut) <= h: continue
            train = data.loc[cut[:-h]].dropna(subset=["y"])          # embargo: labels known before the test year
            m = mk(); m.fit(train[X.columns], train.y)
            P.loc[test.index] = m.predict_proba(test[X.columns])[:, 1]
        ok = P.notna() & data.y.notna(); p, yy = P[ok], data.y[ok]
        acc = ((p > 0.5) == (yy == 1)).mean(); base = max(yy.mean(), 1 - yy.mean())
        brier = ((p - yy) ** 2).mean(); brier0 = ((yy.mean() - yy) ** 2).mean()
        buckets = {}
        for lo, hi, side in [(0.8, 1.01, "up"), (0.7, 0.8, "up"), (0.6, 0.7, "up"), (0.5, 0.6, "up"), (0.4, 0.5, "down"), (0.3, 0.4, "down"), (0.0, 0.3, "down")]:
            sel = (p >= lo) & (p < hi)
            if sel.sum():
                hit = (yy[sel] == 1).mean() if side == "up" else (yy[sel] == 0).mean()
                buckets[f"{lo:.1f}-{min(hi,1):.1f} → call {side}"] = dict(days=int(sel.sum()), share=round(sel.mean()*100, 1), right=round(hit*100, 1),
                                                                          indep_obs=round(sel.sum()/h, 1))
        conf = (p - 0.5).abs(); top = conf >= conf.quantile(0.9)
        top_acc = ((p[top] > 0.5) == (yy[top] == 1)).mean()
        down_calls = p < 0.5
        OUT["results"][f"{h}d | {mn}"] = dict(n_days=int(ok.sum()), independent_obs=round(ok.sum()/h), accuracy=round(acc*100, 1),
            always_up=round(yy.mean()*100, 1), edge_vs_always_up=round((acc - yy.mean())*100, 1),
            brier=round(brier, 4), brier_climatology=round(brier0, 4), skill=round((1 - brier/brier0)*100, 1),
            top10pct_confident_accuracy=round(top_acc*100, 1), down_call_share=round(down_calls.mean()*100, 1),
            down_call_right=round((yy[down_calls] == 0).mean()*100, 1) if down_calls.any() else None, buckets=buckets)
        preds[f"{h}|{mn}"] = P

# use as a trading signal: long Nifty when the 60-day logistic probability > 0.55, else cash (6%); costs as before
EQ, FIXED, CAP = 0.0015, 35, 1_000_000
r = nifty.pct_change().fillna(0); cr = 1.06 ** (1/252) - 1
sig = {}
for nm, key, th in [("Model 60d logistic, long if p>0.55", "60|Logistic regression", 0.55), ("Model 60d boosting, long if p>0.55", "60|Gradient boosting", 0.55),
                    ("Model 126d logistic, long if p>0.55", "126|Logistic regression", 0.55)]:
    p = preds[key].reindex(idx)
    pos = (p > th).astype(float).where(p.notna())
    pos = pos.loc["2008":].ffill().fillna(0); held = pos.shift(1).fillna(0)
    turn = held.diff().abs().fillna(0)
    ret = held * r.loc[held.index] + (1 - held) * cr - turn * EQ - (turn > 0) * FIXED / CAP
    e = (1 + ret).cumprod(); yrs = len(ret) / 252
    sig[nm] = dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1) * 100, 2), MaxDD=round((e / e.cummax() - 1).min() * 100, 1),
                   Sharpe=round(ret.mean() / ret.std() * math.sqrt(252), 2), switches=int((turn > 0).sum()), time_in=round(held.mean()*100))
bh = r.loc["2008":]; e = (1 + bh).cumprod()
sig["Nifty buy & hold 2008-26"] = dict(CAGR=round((e.iloc[-1] ** (252/len(bh)) - 1) * 100, 2), MaxDD=round((e / e.cummax() - 1).min() * 100, 1), Sharpe=round(bh.mean()/bh.std()*math.sqrt(252), 2))
OUT["as_strategy_2008_26"] = sig
# latest probabilities (as of last close; models trained on all labels known today)
latest = {}
for h in [20, 60, 90, 126]:
    y = (nifty.shift(-h) > nifty).astype(float).where(nifty.shift(-h).notna())
    data = X.join(y.rename("y")).dropna(subset=list(X.columns)); train = data.dropna(subset=["y"])
    m = models["Logistic regression"](); m.fit(train[X.columns], train.y)
    latest[f"{h}d"] = round(float(m.predict_proba(X.iloc[[-1]])[:, 1][0]) * 100, 1)
    if h == 60:
        coef = m[-1].coef_[0]; OUT["logit60_top_features"] = dict(sorted(zip(X.columns, np.round(coef, 3)), key=lambda kv: -abs(kv[1]))[:8])
OUT["latest_prob_up"] = latest; OUT["as_of"] = str(idx[-1].date())
split = {}
for key, P in preds.items():
    h = int(key.split("|")[0]); y = (nifty.shift(-h) > nifty).astype(float).where(nifty.shift(-h).notna())
    for a, b in [("2008", "2014"), ("2015", "2026")]:
        p = P.loc[a:b].dropna(); yy = y.reindex(p.index); ok = yy.notna(); p, yy = p[ok], yy[ok]
        conf = (p - 0.5).abs() >= 0.3
        split[f"{key} {a}-{b}"] = dict(acc=round(((p > .5) == (yy == 1)).mean()*100, 1), always_up=round(yy.mean()*100, 1),
                                       conf_share=round(conf.mean()*100, 1), conf_acc=round(((p[conf] > .5) == (yy[conf] == 1)).mean()*100, 1) if conf.any() else None)
OUT["by_period"] = split
pd.DataFrame(preds).to_csv(_SLR + "research/results/model_predictions.csv")
json.dump(OUT, open(_SLR + "research/results/results_model.json", "w"), indent=1, default=float)
for k, v in split.items(): print(k, v)

print(json.dumps(sig, indent=0)); print(latest, OUT["logit60_top_features"])
