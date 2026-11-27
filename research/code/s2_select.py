import runpy, io, contextlib, json, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
src = open("s2_ml.py").read().split("OUT = {}; PRED = {}")[0]
g = {}; exec(src, g)
DATA, BASE, PA, gbm = g["DATA"], g["BASE"], g["PA"], g["gbm"]
Dd = DATA["stocks"]; cols = BASE + PA; tg = "beat_drift"; preds = []
for Y in range(2012, 2027):
    tr = Dd[Dd.known < pd.Timestamp(f"{Y}-01-01")].dropna(subset=[tg]).iloc[::3]; te = Dd[Dd.date.dt.year == Y].dropna(subset=[tg])
    m = gbm().fit(tr[cols], tr[tg]); preds.append(pd.DataFrame({"date": te.date.values, "asset": te.asset.values, "p": m.predict_proba(te[cols])[:, 1], "y": te[tg].values, "fwd": te.fwd.values}))
P = pd.concat(preds); conf = (P.p - .5).abs(); sel = {}
for q in [0, .5, .8, .9, .95]:
    s = P[conf >= conf.quantile(q)]; sel[f"top {round((1-q)*100)}%"] = round(((s.p > .5) == (s.y == 1)).mean()*100, 1)
M = P[P.date == P.groupby(P.date.dt.to_period("M")).date.transform("min")]
rows = [dict(top=g_.nlargest(10, "p").fwd.mean() - .003, all=g_.fwd.mean(), bot=g_.nsmallest(10, "p").fwd.mean()) for _, g_ in M.groupby("date")]
R = pd.DataFrame(rows)
out = dict(selective_accuracy=sel, months=len(R), avg_top10=round(R.top.mean()*100, 2), avg_all=round(R["all"].mean()*100, 2), avg_bottom10=round(R.bot.mean()*100, 2),
           top10_beats_all_pct=round((R.top > R["all"]).mean()*100, 1), top_minus_bottom=round((R.top - R.bot).mean()*100, 2), tstat=round((R.top - R.bot).mean() / (R.top - R.bot).std() * np.sqrt(len(R)), 2))
json.dump(out, open("results_s2_select.json", "w"), indent=1); print(out)
