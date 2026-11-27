"""H-15 rare-event big payoffs and H-16 stop-loss predictability, on option paths from H-14."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = _os.environ.get("PATHS", _SLR + "research/results/h14_option_paths.parquet")
T = pd.read_parquet(src); T["date"] = pd.to_datetime(T.date); T["kind"] = np.where(T.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock")
nif = S2.NIFTY.c; vix = S2.VIX; IDX = {"NIFTY": S2.NIFTY, "BANKNIFTY": S2.INDICES["BANK"]}
def under(u): return IDX[u] if u in IDX else S2.STOCKS[u]
# ---------------- event calendars
v = vix.reindex(nif.index).ffill()
def first_cross(s, lvl, quiet=60):
    out = []; last = None
    for t in s.index[(s > lvl) & (s.shift() <= lvl)]:
        if last is None or (t - last).days > quiet * 1.4: out.append(t)
        last = t
    return pd.DatetimeIndex(out)
rv20 = np.log(nif).diff().rolling(20).std()
def spaced(idx, gap=30):
    out = []
    for t in idx:
        if not out or (t - out[-1]).days > gap: out.append(t)
    return pd.DatetimeIndex(out)
r1 = nif.pct_change(); r5 = nif / nif.shift(5) - 1; hi252 = nif.rolling(252).max()
EV = {"VIX first > 30": first_cross(v, 30), "VIX first > 25": first_cross(v, 25),
      "VIX 2-year low": spaced(v.index[v <= v.rolling(500, min_periods=250).quantile(0.02)], 60),
      "Nifty vol compression (2-year low)": spaced(rv20.index[rv20 <= rv20.rolling(500, min_periods=250).quantile(0.02)], 60),
      "Nifty -3% day": spaced(r1.index[r1 < -0.03]), "Nifty -5% in 5 days": spaced(r5.index[r5 < -0.05]),
      "Nifty new 52w high after 60d": spaced(nif.index[(nif >= hi252) & (nif.shift().rolling(60).max() < hi252.shift(60).fillna(np.inf))], 60),
      "Day before Budget/election result": pd.DatetimeIndex([nif.index[nif.index < d][-1] for d in pd.to_datetime(["2016-02-29", "2017-02-01", "2018-02-01", "2019-02-01", "2019-07-05", "2020-02-01", "2021-02-01", "2022-02-01", "2023-02-01", "2024-02-01", "2024-07-23", "2025-02-01", "2026-02-01", "2019-05-23", "2024-06-04"]) if (nif.index < d).any()])}
H15 = {}
for ev, dates in EV.items():
    dates = dates[(dates >= "2016-01-01")]
    sub = T[(T.kind == "index") & T.date.isin(dates)]
    if sub.empty: H15[ev] = dict(events=0); continue
    agg = {}
    for (u, typ, b, W), g in sub.groupby(["und", "type", "bucket", "W"]):
        if W not in (10, 0): continue
        agg[f"{u} {typ} {b} W={W or 'exp'}"] = dict(n=int(len(g)), p2x=round(float((g.max_up >= 1).mean()) * 100), p3x=round(float((g.max_up >= 2).mean()) * 100), p5x=round(float((g.max_up >= 4).mean()) * 100),
                                                     close_profit=round(float((g.close_ret > 0).mean()) * 100), avg_close=round(float(g.close_ret.mean()) * 100, 1), best_max_up_x=round(float(g.max_up.max()) + 1, 1))
    st = T[(T.kind == "index") & T.date.isin(dates) & (T.W == 10) & (T.bucket == "FAR >=20d")].groupby(["date", "und"]).apply(lambda g: g.max_up.mean()).rename("straddle_max_up_approx")
    H15[ev] = dict(events=int(len(dates)), per_year=round(len(dates) / 10.9, 2), dates=[str(d.date()) for d in dates], options=agg)
# stock -8% day -> call
st_ev = []
for s in T[T.kind == "stock"].und.unique():
    c = S2.STOCKS[s].c; d8 = spaced(c.index[(c.pct_change() < -0.08) & (c.index >= "2016-01-01")], 30)
    g = T[(T.und == s) & T.date.isin(d8)]
    if len(g): st_ev.append(g)
if st_ev:
    G = pd.concat(st_ev); H15["stock -8% day"] = {f"{typ} {b} W={W or 'exp'}": dict(n=int(len(g)), p2x=round(float((g.max_up >= 1).mean()) * 100), p3x=round(float((g.max_up >= 2).mean()) * 100), close_profit=round(float((g.close_ret > 0).mean()) * 100), avg_close=round(float(g.close_ret.mean()) * 100, 1))
                                                    for (typ, b, W), g in G.groupby(["type", "bucket", "W"]) if W in (10, 0)}
# baseline: any day
base = {}
for (k, typ, b, W), g in T[T.W.isin([10, 0])].groupby(["kind", "type", "bucket", "W"]):
    base[f"{k} {typ} {b} W={W or 'exp'}"] = dict(n=int(len(g)), p2x=round(float((g.max_up >= 1).mean()) * 100, 1), p3x=round(float((g.max_up >= 2).mean()) * 100, 1), p5x=round(float((g.max_up >= 4).mean()) * 100, 1), avg_close=round(float(g.close_ret.mean()) * 100, 1))
H15["__ANY DAY baseline__"] = base
# ---------------- H-16 stop-loss predictability
X = T[(T.W == 10)].copy(); X["y_stop"] = (X.tb20_s50 < 0).astype(int)
def feat(u, dates):
    df = under(u); c = df.c; lr = np.log(c).diff()
    F = pd.DataFrame({"r1": c.pct_change(), "r5": c / c.shift(5) - 1, "r20": c / c.shift(20) - 1, "dist200": c / c.rolling(200).mean() - 1, "rv20": lr.rolling(20).std() * np.sqrt(252),
                      "gap": df.o / c.shift() - 1, "range": (df.h - df.l) / c.shift()}, index=c.index)
    return F.reindex(dates)
parts = []
for u, g in X.groupby("und"):
    F = feat(u, pd.DatetimeIndex(g.date)); F.index = g.index; parts.append(g.join(F))
X = pd.concat(parts); vv = vix.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
X["vix"] = vv.reindex(X.date).values; X["vix_ch5"] = (vv / vv.shift(5) - 1).reindex(X.date).values; X["dow"] = X.date.dt.dayofweek
X["is_call"] = (X.type == "CE").astype(int); X["far"] = (X.bucket.str.startswith("FAR")).astype(int); X["is_index"] = (X.kind == "index").astype(int)
FEATS = ["is_call", "far", "dte", "vix", "vix_ch5", "r1", "r5", "r20", "dist200", "rv20", "dow", "gap", "range", "is_index"]
X = X.dropna(subset=FEATS)
tr, te, rc = X[X.date <= "2020-12-31"], X[(X.date >= "2021-01-01") & (X.date <= "2024-06-30")], X[X.date >= "2024-07-01"]
m = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, min_samples_leaf=200, random_state=1).fit(tr[FEATS], tr.y_stop)
H16 = {"train_rows": int(len(tr)), "test_rows": int(len(te))}
for nm, d in [("test_2021_2024", te), ("recent_consumed", rc)]:
    if len(d) < 200: continue
    p = m.predict_proba(d[FEATS])[:, 1]; d = d.assign(p=p); q = pd.qcut(d.p.rank(method="first"), 5, labels=False)
    H16[nm] = dict(auc=round(float(roc_auc_score(d.y_stop, p)), 3), stop_rate_all=round(float(d.y_stop.mean()) * 100, 1),
                   by_quintile=[dict(q=int(i + 1), stop_rate=round(float(d.y_stop[q == i].mean()) * 100, 1), target_first=round(float((d.tb20_s50[q == i] > 0).mean()) * 100, 1), avg=round(float(d.tb20_s50[q == i].mean()) * 100, 1), n=int((q == i).sum())) for i in range(5)])
H16["pass"] = bool(H16.get("test_2021_2024", {}).get("auc", 0) >= 0.6 and H16["test_2021_2024"]["by_quintile"][0]["avg"] > 0)
imp = pd.Series(m.predict_proba(te[FEATS])[:, 1]).corr  # placeholder to keep API simple
json.dump(dict(H15=H15, H16=H16, source=src), open(_SLR + "research/results/results_h15_h16.json", "w"), indent=1, default=str)
print(json.dumps(H16, indent=1))
for ev, x in H15.items():
    if ev.startswith("__"): continue
    print("\n###", ev, "| events", x.get("events"), "| per year", x.get("per_year"), "|", x.get("dates", "")[:12] if isinstance(x.get("dates"), list) else "")
    for k, y in (x.get("options") or x).items():
        if isinstance(y, dict) and "p2x" in y and ("W=10" in k or "W=exp" in k): print("   ", k, y)
print("\nBASELINE any day:", {k: v for k, v in base.items()})
