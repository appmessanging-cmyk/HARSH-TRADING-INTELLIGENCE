"""Section 4: multi-dimensional Market Intelligence System (walk-forward 2012-2026, horizon 20 trading days).
For every instrument and day it produces:
 1 regime  2 P(up)  3 return distribution (5/25/50/75/95%)  4 expected range (max up / max down)  5 volatility forecast
 6 P(touch +1 sigma level)  7 P(significant adverse move)  8 forecast reliability  9 opportunity quality  10 risk/reward
 11 instrument / strategy suggestion  12 abstain (NO TRADE)
and a plain-language verdict. Every verdict type is then checked against what actually happened next."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
import statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score
from s2_common import *
H = 20; SQ = np.sqrt(H / 252)
VIXs = VIX.reindex(NIFTY.index).ffill()
IVM = {}
for u, k in [("NIFTY", "NIFTY"), ("BANK", "BANKNIFTY")]:
    try: IVM[u] = pd.read_csv(_SLR + f"research/results/s3_volmetrics_{k}.csv", parse_dates=["date"], index_col="date")
    except Exception: pass

def frame(name, df, group):
    b = base_features(df); p = pa_features(df); T = targets(df, H)
    r = np.log(df.c).diff()
    X = b.join(p)
    X["rv5"] = r.rolling(5).std() * np.sqrt(252)
    X["ewma"] = (r ** 2).ewm(alpha=0.06).mean() ** 0.5 * np.sqrt(252)
    rv_next = r[::-1].rolling(H).std()[::-1].shift(-1) * np.sqrt(252)
    hi = df.c.rolling(252, min_periods=120).max(); dd = df.c / hi - 1
    X["regime"] = np.select([dd <= -0.20, dd <= -0.10], [2, 1], 0)               # 0 normal, 1 correction, 2 crash
    X["trend_up"] = (df.c > df.c.rolling(200).mean()).astype(float)
    Z = X.join(T); Z["rv_next"] = rv_next
    Z["fmax"] = df.h[::-1].rolling(H).max()[::-1].shift(-1) / df.c - 1
    Z["asset"] = name; Z["group"] = group; Z["known"] = pd.Series(df.index, index=df.index).shift(-H)
    return Z.reset_index().rename(columns={"t": "date", "index": "date"})
ALL = pd.concat([frame(k, v, "index") for k, v in INDICES.items()] + [frame(k, v, "stock") for k, v in STOCKS.items()], ignore_index=True)
ALL = ALL.replace([np.inf, -np.inf], np.nan)
FEAT = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14",
        "body_atr", "uwick_atr", "lwick_atr", "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7",
        "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "hh_hl"]
QF = ["rv20", "rv5", "rv60", "dd252", "dist200", "ret21", "er60", "compression"]

def gbm(): return HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.05, min_samples_leaf=300, l2_regularization=1.0, random_state=1)
preds = []
for Y in range(2012, 2027):
    tr_all = ALL[ALL.known < pd.Timestamp(f"{Y}-01-01")]
    te = ALL[ALL.date.dt.year == Y].dropna(subset=FEAT + ["ewma"]).copy()
    if te.empty: continue
    # 5) volatility forecast: HAR-style log regression
    trv = tr_all.dropna(subset=["rv_next", "rv5", "rv20", "rv60", "ewma"]).iloc[::3]
    Xv = sm.add_constant(np.log(trv[["rv5", "rv20", "rv60", "ewma"]].clip(lower=0.01)))
    mv = sm.OLS(np.log(trv.rv_next.clip(lower=0.01)), Xv).fit()
    te["vol_fc"] = np.exp(mv.predict(sm.add_constant(np.log(te[["rv5", "rv20", "rv60", "ewma"]].clip(lower=0.01)), has_constant="add")) + mv.mse_resid / 2)
    # 3) return distribution: quantile regression on vol-scaled returns
    trq = tr_all.dropna(subset=QF + ["fwd", "rv_next"]).iloc[::5].copy()
    vf_tr = np.exp(mv.predict(sm.add_constant(np.log(trq[["rv5", "rv20", "rv60", "ewma"]].clip(lower=0.01)), has_constant="add")))
    zt = trq.fwd / (vf_tr * SQ); zmax = trq.fmax / (vf_tr * SQ); zmin = trq.fmin / (vf_tr * SQ)
    Xq = sm.add_constant(trq[QF]); Xte = sm.add_constant(te[QF], has_constant="add")
    for q in [0.05, 0.25, 0.5, 0.75, 0.95]:
        te[f"q{int(q*100)}"] = sm.QuantReg(zt, Xq).fit(q=q).predict(Xte) * te.vol_fc * SQ
    te["range_up50"] = sm.QuantReg(zmax, Xq).fit(q=.5).predict(Xte) * te.vol_fc * SQ
    te["range_dn50"] = sm.QuantReg(zmin, Xq).fit(q=.5).predict(Xte) * te.vol_fc * SQ
    # 2,6,7 + breakout: calibrated classifiers (isotonic on the last 3 training years)
    for tg, col in [("dir", "p_up"), ("tail_dd", "p_tail"), ("touch_up", "p_touch"), ("big_move", "p_big")]:
        tr = tr_all.dropna(subset=[tg]); cut = pd.Timestamp(f"{Y-3}-01-01")
        fit_part = tr[tr.known < cut].iloc[::3]; cal_part = tr[(tr.date >= cut)].iloc[::2]
        m = gbm().fit(fit_part[FEAT], fit_part[tg])
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0.01, y_max=0.99).fit(m.predict_proba(cal_part[FEAT])[:, 1], cal_part[tg])
        te[col] = iso.predict(m.predict_proba(te[FEAT])[:, 1])
    te["base_up"] = tr_all.dir.mean()
    # 8) reliability: out-of-sample skill of the direction model in the same vol x efficiency bucket during the previous 3 years
    preds.append(te)
    print(Y, len(te), flush=True)
P = pd.concat(preds, ignore_index=True)
P["vbucket"] = P.groupby("asset").rv_ratio.transform(lambda x: pd.qcut(x.rank(method="first"), 3, labels=False))
P["ebucket"] = P.groupby("asset").er60.transform(lambda x: pd.qcut(x.rank(method="first"), 3, labels=False))
rel = []
for Y in range(2015, 2027):
    past = P[(P.date.dt.year >= Y - 3) & (P.date.dt.year < Y) & P.dir.notna()]
    sk = {}
    for (vb, eb), g in past.groupby(["vbucket", "ebucket"]):
        b = ((g.base_up - g.dir) ** 2).mean(); m_ = ((g.p_up - g.dir) ** 2).mean(); sk[(vb, eb)] = 1 - m_ / b
    cur = P.date.dt.year == Y
    rel.append(pd.Series([sk.get((a, b), 0) for a, b in zip(P.loc[cur, "vbucket"], P.loc[cur, "ebucket"])], index=P.index[cur]))
P["reliability"] = pd.concat(rel).reindex(P.index)
P = P[P.date.dt.year >= 2015].copy()
P.to_pickle(_SLR + "research/results/s4_P.pkl")

# 9,10: opportunity quality & risk/reward from the forecast distribution
P["exp_ret"] = P.q50; P["downside"] = -P.q5.clip(upper=-1e-4); P["upside"] = P.q95.clip(lower=1e-4)
P["rr"] = P.upside / P.downside
P["quality"] = P.exp_ret / P.downside
# premium richness (index options only): implied vol vs the volatility forecast
P["iv30"] = np.nan
for u, M in IVM.items():
    m = P.asset == u; P.loc[m, "iv30"] = M.iv30.reindex(P.loc[m, "date"]).values
P["iv_minus_fc"] = P.iv30 - P.vol_fc

# ---- verdict engine (thresholds fixed in advance, relative to each asset's own history up to that day)
def pct(s): return s.groupby(P.asset).transform(lambda x: x.expanding(250).apply(lambda w: (w[:-1] < w[-1]).mean() if len(w) > 1 else np.nan, raw=True))
P["p_big_pct"] = pct(P.p_big); P["p_tail_pct"] = pct(P.p_tail)
P["p_big_chg5"] = P.groupby("asset").p_big.diff(5)
edge = P.p_up - P.base_up
rely = P.reliability > 0
V = pd.Series("No trade: no edge", index=P.index)
V[(P.iv_minus_fc >= 0.03) & (P.p_big_pct < 0.5)] = "Premiums expensive vs expected volatility (sell defined-risk premium)"
V[(P.p_big_pct < 0.25) & (P.p_tail_pct < 0.33)] = "Direction uncertain, range-bound likely"
V[(P.p_big_chg5 > 0.05) & (P.compression < 0.75)] = "Breakout probability increasing"
V[(P.p_big_pct > 0.80) | (P.vol_fc / P.rv20 > 1.25)] = "Direction uncertain, volatility likely to expand"
V[(edge >= 0.06) & rely & (P.p_tail_pct < 0.8)] = "Bullish with high confidence"
V[(edge <= -0.06) & rely] = "Bearish with high confidence"
V[(V == "Bullish with high confidence") & (P.rr < 1.0)] = "Bullish but poor risk/reward: no trade"
V[(~rely) & V.isin(["Bullish with high confidence", "Bearish with high confidence"])] = "No trade: forecast unreliable here"
V[(P.p_tail_pct > 0.9) & ~V.isin(["Bearish with high confidence"])] = "No trade: high risk of a large adverse move"
P["verdict"] = V

# ---- validation: what actually happened after each verdict (out of sample 2015-2026)
P["abs_fwd"] = P.fwd.abs(); P["rv_ratio_next"] = P.rv_next / P.rv20
P["range_realised"] = P.fmax - P.fmin
base = P.dropna(subset=["fwd"])
val = {}
for v, g in base.groupby("verdict"):
    val[v] = dict(share_of_days=round(len(g)/len(base)*100, 1), n=len(g), up=round((g.fwd > 0).mean()*100, 1), avg_fwd=round(g.fwd.mean()*100, 2),
                  avg_abs_move=round(g.abs_fwd.mean()*100, 2), next_vol_vs_now=round(g.rv_ratio_next.median(), 2), big_move_rate=round(g.big_move.mean()*100, 1),
                  tail_rate=round(g.tail_dd.mean()*100, 1), avg_range=round(g.range_realised.mean()*100, 2),
                  sharpe_fwd=round(g.fwd.mean() / g.fwd.std(), 3))
allrow = dict(up=round((base.fwd > 0).mean()*100, 1), avg_fwd=round(base.fwd.mean()*100, 2), avg_abs_move=round(base.abs_fwd.mean()*100, 2),
              big_move_rate=round(base.big_move.mean()*100, 1), tail_rate=round(base.tail_dd.mean()*100, 1), avg_range=round(base.range_realised.mean()*100, 2),
              next_vol_vs_now=round(base.rv_ratio_next.median(), 2), sharpe_fwd=round(base.fwd.mean() / base.fwd.std(), 3))
# component calibration
comp = {}
for col, tg in [("p_up", "dir"), ("p_tail", "tail_dd"), ("p_touch", "touch_up"), ("p_big", "big_move")]:
    b = base.dropna(subset=[tg]); comp[col] = dict(auc=round(roc_auc_score(b[tg], b[col]), 3), avg_pred=round(b[col].mean()*100, 1), actual=round(b[tg].mean()*100, 1),
        brier_skill_vs_base=round(1 - ((b[col] - b[tg]) ** 2).mean() / ((b[tg].mean() - b[tg]) ** 2).mean(), 3))
cov = {f"q{q}": round((base.fwd < base[f"q{q}"]).mean()*100, 1) for q in [5, 25, 50, 75, 95]}
vol_r = base.dropna(subset=["rv_next"]); vol_skill = dict(corr_forecast_vs_realised=round(vol_r.vol_fc.corr(vol_r.rv_next), 3), corr_naive=round(vol_r.rv20.corr(vol_r.rv_next), 3),
    mean_abs_err_forecast=round((vol_r.vol_fc - vol_r.rv_next).abs().mean()*100, 2), mean_abs_err_naive=round((vol_r.rv20 - vol_r.rv_next).abs().mean()*100, 2))
rng = dict(range_up_median_hit=round((base.fmax < base.range_up50).mean()*100, 1), range_dn_median_hit=round((base.fmin > base.range_dn50).mean()*100, 1))

# ---- economic test on Nifty: exposure driven by the verdicts vs always long
n = P[P.asset == "NIFTY"].set_index("date").sort_index()
expo = n.verdict.map(lambda v: 1.0 if v.startswith("Bullish with") else 0.0 if (v.startswith("Bearish") or "adverse" in v) else 0.5 if "expand" in v else 1.0)
r = NIFTY.c.pct_change().reindex(n.index).fillna(0); held = expo.shift(1).fillna(1); turn = held.diff().abs().fillna(0); cr = 1.06 ** (1/252) - 1
def pf(ret):
    e = (1 + ret).cumprod(); y = len(ret) / 252
    return dict(CAGR=round((e.iloc[-1] ** (1/y) - 1)*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1), Sharpe=round(ret.mean()/ret.std()*np.sqrt(252), 2))
econ = {"Always long Nifty 2015-26": pf(r), "Exposure from verdicts (cut to 0 on bearish/adverse, 0.5 on vol expansion)": pf(held * r + (1 - held) * cr - turn * 0.0007)}

# ---- today's intelligence card
last = P.sort_values("date").groupby("asset").tail(1).set_index("asset")
def card(a):
    x = last.loc[a]
    reg = ["Normal", "Correction (10-20% off high)", "Crash (20%+ off high)"][int(x.regime)] + (", uptrend" if x.trend_up else ", downtrend")
    strat = {"Bullish with high confidence": "Long futures or bull call spread (bull put spread if premiums expensive)",
             "Bearish with high confidence": "Cut longs; bear put spread",
             "Direction uncertain, volatility likely to expand": "Smaller size; long straddle/strangle only if premiums are cheap",
             "Direction uncertain, range-bound likely": "Defined-risk iron condor / credit spreads, only if premiums are not cheap",
             "Breakout probability increasing": "Wait for direction; long strangle if premiums cheap",
             "Premiums expensive vs expected volatility (sell defined-risk premium)": "Defined-risk credit spread / iron condor with stop",
             }.get(x.verdict, "Stay flat / hold existing hedged positions")
    return {"date": str(x.date.date()), "regime": reg, "P(up 20d)": round(x.p_up*100, 1), "base rate": round(x.base_up*100, 1),
            "return 5/25/50/75/95% (20d)": [round(x[f"q{q}"]*100, 1) for q in [5, 25, 50, 75, 95]],
            "typical range (median max up / max down)": [round(x.range_up50*100, 1), round(x.range_dn50*100, 1)],
            "vol forecast (annual %)": round(x.vol_fc*100, 1), "current vol": round(x.rv20*100, 1),
            "P(touch +1 sigma)": round(x.p_touch*100, 1), "P(big adverse move)": round(x.p_tail*100, 1), "P(big move either way)": round(x.p_big*100, 1),
            "reliability (Brier skill in this condition)": round(x.reliability, 3), "risk/reward (95%/5%)": round(x.rr, 2), "quality (median/5% loss)": round(x.quality, 2),
            "IV30 vs vol forecast (pts)": None if x.iv30 != x.iv30 else round((x.iv30 - x.vol_fc)*100, 1),
            "VERDICT": x.verdict, "suggested instrument/strategy": strat}
cards = {a: card(a) for a in last.index}
OUT = dict(verdict_outcomes_2015_26=val, all_days=allrow, component_skill=comp, quantile_coverage=cov, vol_forecast=vol_skill, range_check=rng, economics_nifty=econ, today=cards)
json.dump(OUT, open(_SLR + "research/results/results_s4_intel.json", "w"), indent=1, default=str)
P[["date", "asset", "verdict", "p_up", "base_up", "p_tail", "p_touch", "p_big", "vol_fc", "q5", "q50", "q95", "reliability", "fwd"]].to_csv(_SLR + "research/results/s4_daily_intel.csv", index=False)
print(json.dumps({k: v for k, v in OUT.items() if k != "today"}, indent=1, default=str))
for a in ["NIFTY", "SENSEX", "BANK", "IT", "MID100", "RELIANCE", "HDFCBANK", "TCS"]:
    if a in cards: print(a, json.dumps(cards[a]))
