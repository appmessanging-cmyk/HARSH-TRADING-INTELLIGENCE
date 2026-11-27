"""Section 5: independent forecasting engines per horizon + pre-registered cross-horizon transfer tests.
Follows s5_preregistration.json exactly (train 2022-01..2024-06, test 2024-07..2026-11)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
import statsmodels.api as sm
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
D = _SLR + "data/"
NAMES = ["NIFTY", "BANKNIFTY", "RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "SBIN", "AXISBANK", "LT", "ITC", "BHARTIARTL"]
COST = {n: (1.1 if n == "NIFTY" else 1.2 if n == "BANKNIFTY" else 3.0) for n in NAMES}   # bp per round trip (Rs 200 per lot)
SPLIT = pd.Timestamp("2024-07-01"); rng = np.random.default_rng(7); OUT = {}
def load(n):
    df = pd.read_parquet(D + f"intraday/{n}.parquet")
    df = df[(df.index.time >= pd.Timestamp("09:15").time()) & (df.index.time <= pd.Timestamp("15:29").time())]
    df["date"] = df.index.normalize(); df["mod"] = (df.index.hour * 60 + df.index.minute) - 555
    return df
RAW = {n: load(n) for n in NAMES}
def bars(df, m):
    g = df.assign(b=df["mod"] // m)
    b = g.groupby(["date", "b"]).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), v=("v", "sum")).reset_index()
    return b
def boot_auc(y, p, days, reps=100):
    a = roc_auc_score(y, p); ud = np.unique(days); idx = pd.Series(np.arange(len(y))).groupby(days).apply(list)
    out = []
    for _ in range(reps):
        s = rng.choice(ud, len(ud)); ii = np.concatenate([idx[d] for d in s])
        yy = y[ii]
        if yy.min() != yy.max(): out.append(roc_auc_score(yy, p[ii]))
    return round(a, 4), (round(np.percentile(out, 2.5), 4), round(np.percentile(out, 97.5), 4))

# ---------------- bar-horizon feature builder (1, 5, 30, 60 minutes)
def build(m):
    rows = []
    for n in NAMES:
        b = bars(RAW[n], m); gd = b.groupby("date")
        b["r1"] = gd.c.pct_change()
        for k in [3, 5, 15]: b[f"r{k}"] = gd.c.pct_change(k)
        b["rng"] = (b.h - b.l) / b.c; b["rng_rel"] = b.rng / gd.rng.transform(lambda x: x.rolling(30, min_periods=5).mean())
        b["clv"] = ((b.c - b.l) - (b.h - b.c)) / (b.h - b.l).replace(0, np.nan)
        b["bar"] = b.b
        if b.v.sum() > 0:
            pv = (b.c * b.v); b["dist_vwap"] = b.c / (gd.apply(lambda x: (x.c * x.v).cumsum() / x.v.cumsum().replace(0, np.nan)).reset_index(level=0, drop=True)) - 1
            b["vol_rel"] = b.v / gd.v.transform(lambda x: x.rolling(30, min_periods=5).mean())
        else:
            b["dist_vwap"] = b.c / gd.c.transform(lambda x: x.expanding().mean()) - 1; b["vol_rel"] = 1.0
        dopen = gd.o.transform("first"); b["ret_today"] = b.c / dopen - 1
        dc = b.groupby("date").c.last(); prev = dc.shift(1); dop = b.groupby("date").o.first()
        b["gap"] = b.date.map(dop / prev - 1); b["prev_day"] = b.date.map(dc.pct_change().shift(1))
        or_h = b[b.b * m < 15].groupby("date").h.max(); or_l = b[b.b * m < 15].groupby("date").l.min()
        b["or_pos"] = ((b.c - b.date.map(or_l)) / (b.date.map(or_h) - b.date.map(or_l)).replace(0, np.nan)).where(b.b * m >= 15)
        f30 = b[b.b * m < 30].groupby("date").c.last() / dop - 1
        b["first30"] = b.date.map(f30).where(b.b * m >= 30)
        b["next"] = gd.c.shift(-1) / b.c - 1                                     # next bar, same session only
        b["rest"] = b.date.map(dc) / b.c - 1                                     # rest of the day
        b["inst"] = n; b["is_idx"] = float(n in ("NIFTY", "BANKNIFTY"))
        # daily context known before the session (for transfer tests)
        dly = dc.to_frame("c"); dly["trend"] = (dly.c > dly.c.rolling(50, min_periods=20).mean()).astype(float).shift(1)
        dly["dvol"] = np.log(dly.c).diff().rolling(20, min_periods=10).std().shift(1)
        b["d_trend"] = b.date.map(dly.trend); b["d_vol"] = b.date.map(dly.dvol)
        rows.append(b)
    B = pd.concat(rows, ignore_index=True).replace([np.inf, -np.inf], np.nan)
    return B
FEATS = {1: ["r1", "r3", "r5", "r15", "rng_rel", "clv", "bar", "dist_vwap", "vol_rel", "is_idx"],
         5: ["r1", "r3", "r5", "r15", "rng_rel", "clv", "bar", "dist_vwap", "vol_rel", "or_pos", "is_idx"],
         30: ["r1", "ret_today", "first30", "gap", "prev_day", "bar", "clv", "rng_rel", "dist_vwap", "is_idx"],
         60: ["r1", "ret_today", "first30", "gap", "prev_day", "bar", "clv", "rng_rel", "dist_vwap", "is_idx"]}
def engine(m, extra=None):
    B = build(m); F = FEATS[m] + (extra or [])
    B = B.dropna(subset=["next"]); B = B[B.next != 0]
    B[F] = B[F].fillna(0)
    tr, te = B[B.date < SPLIT], B[B.date >= SPLIT]
    if len(tr) > 1_500_000: tr = tr.sample(1_500_000, random_state=1)
    y_tr = (tr.next > 0).astype(int); y_te = (te.next > 0).astype(int).values
    lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500)).fit(tr[F], y_tr)
    gb = HistGradientBoostingClassifier(max_depth=4, max_iter=150, learning_rate=0.05, min_samples_leaf=500, random_state=1).fit(tr[F], y_tr)
    res = {"bars_train": len(tr), "bars_test": len(te)}
    days = te.date.values
    for nm, mdl in [("logistic", lr), ("boosting", gb)]:
        p = mdl.predict_proba(te[F])[:, 1]; auc, ci = boot_auc(y_te, p, days)
        conf = np.abs(p - .5); top = conf >= np.quantile(conf, .9)
        gross = np.where(p[top] > .5, te.next.values[top], -te.next.values[top]) * 1e4
        cost = te.inst.map(COST).values[top]
        res[nm] = dict(auc=auc, ci95=ci, top10_gross_bp=round(gross.mean(), 2), top10_net_bp=round((gross - cost).mean(), 2), top10_hit=round((gross > 0).mean()*100, 1))
        if nm == "boosting": te = te.assign(p=p)
    # magnitude: will the next bar be bigger than usual?
    med = tr.next.abs().median(); ym_tr = (tr.next.abs() > med).astype(int); ym_te = (te.next.abs() > med).astype(int).values
    gm = HistGradientBoostingClassifier(max_depth=4, max_iter=150, learning_rate=0.05, min_samples_leaf=500, random_state=1).fit(tr[F], ym_tr)
    res["magnitude_auc"], res["magnitude_ci95"] = boot_auc(ym_te, gm.predict_proba(te[F])[:, 1], days)
    # T2: predictability by daily volatility tercile (thresholds from training)
    q1, q2 = tr.d_vol.quantile([1/3, 2/3])
    t2 = {}
    for lab, mk in [("low daily vol", te.d_vol <= q1), ("mid", (te.d_vol > q1) & (te.d_vol <= q2)), ("high daily vol", te.d_vol > q2)]:
        s = te[mk]
        if len(s) > 1000: t2[lab] = boot_auc((s.next > 0).astype(int).values, s.p.values, s.date.values, reps=60)
    res["by_daily_vol"] = t2
    # rest-of-day target for 30/60-minute engines
    if m >= 30:
        Br = B.dropna(subset=["rest"]); Br = Br[Br.rest != 0]; trr, ter = Br[Br.date < SPLIT], Br[Br.date >= SPLIT]
        g2 = HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05, min_samples_leaf=300, random_state=1).fit(trr[F], (trr.rest > 0).astype(int))
        res["rest_of_day_auc"] = boot_auc((ter.rest > 0).astype(int).values, g2.predict_proba(ter[F])[:, 1], ter.date.values)
    return res, B
for m in [1, 5, 30, 60]:
    r, B = engine(m); OUT[f"engine_{m}min"] = r; print(m, json.dumps(r, default=str), flush=True)
    if m in (5, 30):   # T1: add daily trend
        r1, _ = engine(m, extra=["d_trend"]); OUT[f"T1_{m}min_with_daily_trend"] = r1["boosting"]; print("T1", m, r1["boosting"], flush=True)
    if m == 30: B30 = B

# ---------------- daily-level series from minute data (for T3, T4, T6, T7, T5, T8)
dly = []
for n in NAMES:
    b = bars(RAW[n], 5); g = b.groupby("date")
    d = pd.DataFrame({"o": g.o.first(), "c": g.c.last(), "h": g.h.max(), "l": g.l.min()})
    d["first30"] = b[b.b < 6].groupby("date").c.last() / d.o - 1
    d["last30"] = d.c / b[b.b < 69].groupby("date").c.last() - 1                 # 15:00 -> 15:30
    d["last60"] = d.c / b[b.b < 63].groupby("date").c.last() - 1
    d["mid"] = b[b.b < 69].groupby("date").c.last() / b[b.b < 6].groupby("date").c.last() - 1   # 09:45 -> 15:00
    d["rv5"] = b.assign(r=g.c.pct_change()).groupby("date").r.apply(lambda x: np.sqrt((x ** 2).sum()))
    d["gap"] = d.o / d.c.shift() - 1; d["cc"] = d.c.pct_change(); d["clv"] = ((d.c - d.l) - (d.h - d.c)) / (d.h - d.l)
    d["next_cc"] = d.cc.shift(-1); d["next_oc"] = (d.c / d.o - 1).shift(-1); d["rest_after30"] = d.c / (d.o * (1 + d.first30)) - 1
    d["fwd30"] = d.c.shift(-30) / d.c - 1
    lr_ = np.log(d.c).diff()
    d["rv_cc20"] = lr_.rolling(20).std() * np.sqrt(252); d["rv_id20"] = np.sqrt((d.rv5 ** 2).rolling(20).mean()) * np.sqrt(252)
    d["rv_next20"] = lr_[::-1].rolling(20).std()[::-1].shift(-1) * np.sqrt(252)
    lo20 = d.l[::-1].rolling(20).min()[::-1].shift(-1); d["tail20"] = (lo20 / d.c - 1 < -1.5 * lr_.rolling(60).std() * np.sqrt(20)).astype(float).where(lo20.notna())
    d["inst"] = n; dly.append(d)
DL = pd.concat(dly).reset_index().rename(columns={"index": "date"}).replace([np.inf, -np.inf], np.nan)
def reg(y, xs, data, name):
    out = {}
    for part, dd in [("train", data[data.date < SPLIT]), ("test", data[data.date >= SPLIT])]:
        dd = dd.dropna(subset=[y] + xs)
        m = sm.OLS(dd[y], sm.add_constant(dd[xs])).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(dd.date)[0]})
        out[part] = {x: dict(coef=round(m.params[x], 4), t=round(m.tvalues[x], 2), p=round(m.pvalues[x], 5)) for x in xs}
        out[part]["n"] = len(dd)
    return out
OUT["T3_last30_to_next_day"] = {"close_to_close": reg("next_cc", ["last30"], DL, "T3"), "open_to_close": reg("next_oc", ["last30"], DL, "T3")}
OUT["T4_gap"] = {"first30": reg("first30", ["gap"], DL, "T4"), "rest_of_day": reg("rest_after30", ["gap"], DL, "T4")}
OUT["T6_close_location_to_30_sessions"] = reg("fwd30", ["clv", "last60"], DL, "T6")
OUT["T7_first30_to_last30"] = reg("last30", ["first30"], DL, "T7")
# T5 volatility transfer: out-of-sample error with vs without intraday RV
dd = DL.dropna(subset=["rv_next20", "rv_cc20", "rv_id20"]); tr, te = dd[dd.date < SPLIT], dd[dd.date >= SPLIT]
def fitpred(cols):
    m = sm.OLS(np.log(tr.rv_next20), sm.add_constant(np.log(tr[cols]))).fit(); return np.exp(m.predict(sm.add_constant(np.log(te[cols]), has_constant="add")))
e0 = (fitpred(["rv_cc20"]) - te.rv_next20).abs(); e1 = (fitpred(["rv_cc20", "rv_id20"]) - te.rv_next20).abs()
diff = (e0 - e1); dm = sm.OLS(diff.values, np.ones(len(diff))).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(te.date)[0]})
OUT["T5_intraday_rv_to_vol20"] = dict(mae_daily_only=round(e0.mean()*100, 3), mae_with_intraday=round(e1.mean()*100, 3), improvement_t=round(dm.tvalues[0], 2), p=round(dm.pvalues[0] / 2, 5))
# T8 tail transfer: AUC with vs without intraday RV
from sklearn.linear_model import LogisticRegression as LR
d8 = DL.dropna(subset=["tail20", "rv_cc20", "rv_id20"]); tr8, te8 = d8[d8.date < SPLIT], d8[d8.date >= SPLIT]
a0 = LR().fit(np.log(tr8[["rv_cc20"]]), tr8.tail20).predict_proba(np.log(te8[["rv_cc20"]]))[:, 1]
a1 = LR().fit(np.log(tr8[["rv_cc20", "rv_id20"]]), tr8.tail20).predict_proba(np.log(te8[["rv_cc20", "rv_id20"]]))[:, 1]
y8 = te8.tail20.values; days8 = te8.date.values
dd_ = []
idx8 = pd.Series(np.arange(len(y8))).groupby(days8).apply(list); ud = np.unique(days8)
for _ in range(200):
    s = rng.choice(ud, len(ud)); ii = np.concatenate([idx8[d] for d in s])
    if y8[ii].min() != y8[ii].max(): dd_.append(roc_auc_score(y8[ii], a1[ii]) - roc_auc_score(y8[ii], a0[ii]))
OUT["T8_intraday_rv_to_tail20"] = dict(auc_daily_only=round(roc_auc_score(y8, a0), 4), auc_with_intraday=round(roc_auc_score(y8, a1), 4),
                                       p_improvement=round(float(np.mean(np.array(dd_) <= 0)), 4))
# ---------------- daily / 30 / 60-session engines on the same test window (12 instruments, trained on all data before 2024-07)
import sys; sys.path.insert(0, _SLR + "research/code")
from s2_common import INDICES, STOCKS, base_features, pa_features, targets
DMAP = {"NIFTY": INDICES["NIFTY"], "BANKNIFTY": INDICES["BANK"], **{k: STOCKS[k] for k in NAMES[2:] if k in STOCKS}}
ALLD = {**{f"I_{k}": v for k, v in INDICES.items()}, **{f"S_{k}": v for k, v in STOCKS.items()}}
FD = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14",
      "body_atr", "uwick_atr", "lwick_atr", "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7",
      "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "hh_hl"]
for h in [1, 30, 60]:
    rows = []
    for k, df in ALLD.items():
        Z = base_features(df).join(pa_features(df)).join(targets(df, h)); Z["inst"] = k; Z["known"] = pd.Series(df.index, index=df.index).shift(-h); rows.append(Z)
    Z = pd.concat(rows).reset_index().rename(columns={"t": "date", "index": "date"}).replace([np.inf, -np.inf], np.nan)
    tr = Z[Z.known < SPLIT].dropna(subset=["dir"]).iloc[::max(1, h // 5)]
    te = Z[(Z.date >= SPLIT) & Z.inst.isin([f"I_NIFTY", "I_BANK"] + [f"S_{k}" for k in NAMES[2:]])].dropna(subset=["dir"])
    res = {"test_days": int(te.date.nunique())}
    for tg in ["dir", "big_move", "tail_dd"]:
        trn = tr.dropna(subset=[tg]); ten = te.dropna(subset=[tg])
        if ten[tg].nunique() < 2: continue
        g = HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.05, min_samples_leaf=300, random_state=1).fit(trn[FD], trn[tg])
        res[tg] = boot_auc(ten[tg].values.astype(int), g.predict_proba(ten[FD])[:, 1], ten.date.values, reps=100)
    OUT[f"engine_{'daily' if h == 1 else str(h) + '_sessions'}"] = res; print(h, res, flush=True)
# ---------------- verdicts on the pre-registered rules
alpha = 0.05 / 8
def verdict_reg(r, x):
    tr, te = r["train"][x], r["test"][x]
    return dict(train_coef=tr["coef"], test_coef=te["coef"], test_p=te["p"], retained=bool(te["p"] < alpha and np.sign(tr["coef"]) == np.sign(te["coef"])))
V = {"T3 last-30-min -> next day (close-to-close)": verdict_reg(OUT["T3_last30_to_next_day"]["close_to_close"], "last30"),
     "T3 last-30-min -> next day (open-to-close)": verdict_reg(OUT["T3_last30_to_next_day"]["open_to_close"], "last30"),
     "T4 gap -> first 30 min": verdict_reg(OUT["T4_gap"]["first30"], "gap"), "T4 gap -> rest of day": verdict_reg(OUT["T4_gap"]["rest_of_day"], "gap"),
     "T6 close location -> next 30 sessions": verdict_reg(OUT["T6_close_location_to_30_sessions"], "clv"),
     "T6 last hour -> next 30 sessions": verdict_reg(OUT["T6_close_location_to_30_sessions"], "last60"),
     "T7 first 30 min -> last 30 min": verdict_reg(OUT["T7_first30_to_last30"], "first30"),
     "T5 intraday RV -> 20-session vol": dict(p=OUT["T5_intraday_rv_to_vol20"]["p"], retained=bool(OUT["T5_intraday_rv_to_vol20"]["p"] < alpha and OUT["T5_intraday_rv_to_vol20"]["improvement_t"] > 0)),
     "T8 intraday RV -> 20-session tail": dict(p=OUT["T8_intraday_rv_to_tail20"]["p_improvement"], retained=bool(OUT["T8_intraday_rv_to_tail20"]["p_improvement"] < alpha))}
for m in [5, 30]:
    base_ci = OUT[f"engine_{m}min"]["boosting"]["auc"]; w = OUT[f"T1_{m}min_with_daily_trend"]
    V[f"T1 daily trend -> {m}-min direction"] = dict(auc_without=base_ci, auc_with=w["auc"], retained=bool(w["ci95"][0] > base_ci))
for m in [1, 5]:
    t2 = OUT[f"engine_{m}min"]["by_daily_vol"]
    V[f"T2 {m}-min predictability higher on high-vol days"] = dict(low=t2.get("low daily vol"), high=t2.get("high daily vol"),
        retained=bool(t2.get("high daily vol") and t2.get("low daily vol") and t2["high daily vol"][1][0] > t2["low daily vol"][1][1]))
OUT["transfer_verdicts"] = V
json.dump(OUT, open(_SLR + "research/results/results_s5.json", "w"), indent=1, default=str)
print(json.dumps(V, indent=1, default=str))
