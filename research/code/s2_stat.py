"""Section 2 statistical experiments (all causal / walk-forward). Each experiment compares against a simple baseline."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
from scipy import stats
warnings.filterwarnings("ignore")
from s2_common import *
OUT = {}
nf = NIFTY; c = nf.c; r = np.log(c).diff().dropna(); idx = c.index
def perf(ret):
    e = (1 + ret).cumprod(); yrs = len(ret) / 252
    return dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1), Sharpe=round(ret.mean()/ret.std()*np.sqrt(252), 2))
cr = 1.06 ** (1/252) - 1; dr = c.pct_change().fillna(0)
def trade(pos, start="2010-01-01"):
    held = pos.reindex(idx).ffill().fillna(0).shift(1).fillna(0); turn = held.diff().abs().fillna(0)
    ret = held * dr + (1 - held) * cr - turn * 0.0007
    return perf(ret[idx >= start])

# ---------------- E1 Hidden Markov regimes (3 states on daily return + 20d vol), yearly refit, FILTERED (real-time) probabilities
from hmmlearn.hmm import GaussianHMM
feat = pd.DataFrame({"r": r * 100, "v": r.rolling(20).std() * np.sqrt(252) * 100}).dropna()
def forward_filter(m, X):
    from scipy.stats import multivariate_normal
    K = m.n_components; ll = np.column_stack([multivariate_normal(m.means_[k], m.covars_[k]).logpdf(X) for k in range(K)])
    a = np.log(m.startprob_ + 1e-300) + ll[0]; out = []
    A = np.log(m.transmat_ + 1e-300)
    for t in range(len(X)):
        if t > 0: a = np.logaddexp.reduce(a[:, None] + A, axis=0) + ll[t]
        a = a - np.logaddexp.reduce(a); out.append(np.exp(a))
    return np.array(out)
p_hi = pd.Series(np.nan, index=feat.index)
for Y in range(2010, 2027):
    tr = feat[feat.index < f"{Y}-01-01"]; te_idx = feat.index[(feat.index.year == Y)]
    if len(te_idx) == 0: continue
    m = GaussianHMM(3, covariance_type="full", n_iter=200, random_state=1).fit(tr.values)
    hi_state = int(np.argmax(m.means_[:, 1]))
    seq = feat[feat.index <= te_idx[-1]].values
    fp = forward_filter(m, seq)[-len(te_idx):, hi_state]
    p_hi.loc[te_idx] = fp
fv20 = r[::-1].rolling(20).std()[::-1].shift(-1) * np.sqrt(252) * 100
tdd = targets(nf, 20)
from sklearn.metrics import roc_auc_score
ok = p_hi.notna() & tdd.tail_dd.reindex(p_hi.index).notna()
OUT["E1_HMM"] = dict(
    auc_tail_drawdown_20d_HMM=round(roc_auc_score(tdd.tail_dd[ok.index[ok]], p_hi[ok]), 3),
    auc_tail_drawdown_20d_rv20_baseline=round(roc_auc_score(tdd.tail_dd[ok.index[ok]], feat.v[ok.index[ok]]), 3),
    auc_direction_20d_HMM=round(roc_auc_score(tdd.dir[ok.index[ok]], -p_hi[ok]), 3),
    strategy_exposure_1_minus_Phigh=trade(1 - p_hi), strategy_always_long=trade(pd.Series(1.0, index=idx)))

# ---------------- E2 Volatility forecasting: EWMA / GARCH(1,1) vs naive 20d realised; then vol-targeting
from arch import arch_model
rv_next = fv20.reindex(feat.index)
ew = (r ** 2).ewm(alpha=0.06).mean() ** 0.5 * np.sqrt(252) * 100
g = pd.Series(np.nan, index=feat.index)
for Y in range(2010, 2027):
    tr = r[r.index < f"{Y}-01-01"] * 100
    am = arch_model(tr, vol="GARCH", p=1, q=1, dist="t").fit(disp="off")
    w, a_, b_ = am.params["omega"], am.params["alpha[1]"], am.params["beta[1]"]
    rr = r[r.index < f"{Y+1}-01-01"] * 100; s2 = np.empty(len(rr)); s2[0] = rr.var()
    for i in range(1, len(rr)): s2[i] = w + a_ * rr.iloc[i-1] ** 2 + b_ * s2[i-1]
    s2 = pd.Series(s2, index=rr.index)
    lr = w / (1 - a_ - b_); ph = a_ + b_; k = np.arange(1, 21)
    avg = lr + (s2 - lr).values[:, None] * (ph ** k)[None, :]          # 20-day ahead average variance
    gv = pd.Series(np.sqrt(avg.mean(axis=1) * 252), index=rr.index)
    g.loc[gv.index[gv.index.year == Y]] = gv[gv.index.year == Y]
def r2(pred):
    d = pd.concat([pred, rv_next], axis=1).dropna(); d = d[d.index >= "2010"]
    return round(1 - ((d.iloc[:, 0] - d.iloc[:, 1]) ** 2).mean() / ((d.iloc[:, 1] - d.iloc[:, 1].mean()) ** 2).mean(), 3)
naive = feat.v
vt = (12 / ew).clip(upper=1.0)
OUT["E2_vol_forecast"] = dict(R2_naive_rv20=r2(naive), R2_EWMA=r2(ew), R2_GARCH=r2(g),
                              corr_vol_vs_next_vol=round(naive.corr(rv_next), 3),
                              vol_target_12pct_EWMA=trade(vt), always_long=trade(pd.Series(1.0, index=idx)))

# ---------------- E3 VaR / tail risk: 99% 1-day VaR, historical vs EWMA-normal vs EVT (GPD on 1000-day window), Kupiec test
from scipy.stats import genpareto
loss = -r
res = {"hist": [], "ewma_normal": [], "evt": []}
dates = r.index[r.index >= "2010-01-01"]
for i, t in enumerate(dates):
    past = loss[loss.index < t]
    if i % 21 == 0:
        w1000 = past.iloc[-1000:]; u = w1000.quantile(0.90); exc = w1000[w1000 > u] - u
        xi, _, beta = genpareto.fit(exc, floc=0); nu = len(exc) / len(w1000)
        evt = u + beta / xi * ((0.01 / nu) ** (-xi) - 1) if abs(xi) > 1e-6 else u - beta * np.log(0.01 / nu)
        hist = past.iloc[-250:].quantile(0.99)
    sig = np.sqrt((past.iloc[-250:] ** 2).ewm(alpha=0.06).mean().iloc[-1])
    lt = loss.loc[t]
    res["hist"].append(lt > hist); res["ewma_normal"].append(lt > 2.326 * sig); res["evt"].append(lt > evt)
def kupiec(x, p=0.01):
    x = np.array(x); n = len(x); k = x.sum(); ph = k / n
    lr = -2 * (np.log((1-p) ** (n-k) * p ** k) - np.log((1-ph) ** (n-k) * ph ** k)) if 0 < k < n else np.nan
    return dict(breach_rate=round(ph*100, 2), expected=1.0, kupiec_p=round(1 - stats.chi2.cdf(lr, 1), 3))
OUT["E3_VaR99"] = {k: kupiec(v) for k, v in res.items()}

# ---------------- E4 Quantile regression: 5th/95th percentile of next-20d return from vol, drawdown, trend
import statsmodels.api as sm
Xq = pd.concat([feat.v, base_features(nf)[["dd252", "dist200"]]], axis=1).dropna(); Xq.columns = ["rv20", "dd252", "dist200"]
fwd20 = tdd.fwd.reindex(Xq.index)
cov = {}
for q in [0.05, 0.95]:
    hits = []; base_hits = []
    for Y in range(2010, 2027):
        tr = Xq[(Xq.index < f"{Y}-01-01")]; trn = tr.index[:-20]
        m = sm.QuantReg(fwd20.loc[trn], sm.add_constant(Xq.loc[trn])).fit(q=q)
        te = Xq.index[(Xq.index.year == Y) & fwd20.reindex(Xq.index).notna()]
        pr = m.predict(sm.add_constant(Xq.loc[te], has_constant="add"))
        hits += list(fwd20.loc[te] < pr)
        uq = fwd20.loc[trn].quantile(q); base_hits += list(fwd20.loc[te] < uq)
    cov[f"q{int(q*100)}"] = dict(model_coverage=round(np.mean(hits)*100, 1), unconditional_coverage=round(np.mean(base_hits)*100, 1), target=q*100)
OUT["E4_quantile_regression"] = cov

# ---------------- E5 Trend survival: does the chance a trend ends rise with its age (exhaustion) or fall (persistence)?
def spells(px):
    s200 = px.rolling(200).mean(); up = (px > s200 * 1.02).astype(int) - (px < s200 * 0.98).astype(int)
    st = up.replace(0, np.nan).ffill().dropna(); out = []; start = st.index[0]; cur = st.iloc[0]; n = 0
    for t, v in st.items():
        if v != cur: out.append((cur, n)); cur = v; n = 0
        n += 1
    return out
surv = {}
allsp = [sp for df in list(INDICES.values()) + list(STOCKS.values()) for sp in spells(df.c)]
for side, lab in [(1, "uptrend"), (-1, "downtrend")]:
    L = np.array([n for s, n in allsp if s == side])
    hz = {}
    for a0, a1 in [(0, 20), (20, 60), (60, 120), (120, 250), (250, 500), (500, 5000)]:
        alive = (L > a0).sum(); end = ((L > a0) & (L <= a1)).sum()
        hz[f"age {a0}-{a1}d"] = dict(alive=int(alive), end_prob_per_20d=round(end / alive / ((a1 - a0) / 20) * 100, 1) if alive else None)
    surv[lab] = dict(spells=int(len(L)), median_len=int(np.median(L)), hazard=hz)
OUT["E5_trend_survival"] = surv

# ---------------- E6 Breadth vs index divergence (48 stocks)
B = pd.concat({k: (df.c > df.c.rolling(50).mean()).astype(float).where(df.c.rolling(50).mean().notna()) for k, df in STOCKS.items()}, axis=1).reindex(idx)
breadth = B.mean(axis=1); nstk = B.notna().sum(axis=1)
near_high = c >= c.rolling(252).max() * 0.98
div = near_high & (breadth < 0.5) & (nstk >= 20)
nodiv = near_high & (breadth >= 0.65) & (nstk >= 20)
bd = {}
for lab, m in [("Index near 1-yr high, breadth < 50% (divergence)", div), ("Index near 1-yr high, breadth >= 65% (confirmed)", nodiv), ("All days", nstk >= 20)]:
    row = {}
    for h in [20, 60]:
        T = targets(nf, h); f = T.fwd[m].dropna(); fm = T.fmin[m].dropna()
        row[f"{h}d"] = dict(up=round((f > 0).mean()*100, 1), med=round(f.median()*100, 2), avg_worst_dip=round(fm.mean()*100, 1), indep=round(len(f)/h, 1))
    bd[lab] = row
OUT["E6_breadth_divergence"] = bd

# ---------------- E7 Gaps: after a gap > 1 ATR, does price fill it (same day / 5 days) or continue?
gp = {}
for grp, dfs in [("indices", INDICES), ("stocks", STOCKS)]:
    rows = []
    for k, df in dfs.items():
        a = atr(df); gap = (df.o - df.c.shift()) / a; pc = df.c.shift()
        for side, m in [("up", gap > 1), ("down", gap < -1)]:
            sel = df[m & a.notna()]
            if sel.empty: continue
            fill_day = ((sel.l <= pc[m]) if side == "up" else (sel.h >= pc[m]))
            lo5 = df.l[::-1].rolling(5).min()[::-1].reindex(sel.index); hi5 = df.h[::-1].rolling(5).max()[::-1].reindex(sel.index)
            fill5 = (lo5 <= pc[m]) if side == "up" else (hi5 >= pc[m])
            f5 = (df.c.shift(-5) / df.c - 1).reindex(sel.index)
            rows.append(pd.DataFrame({"side": side, "fill_day": fill_day.values, "fill5": fill5.values, "cont5": (np.sign(f5) == (1 if side == "up" else -1)).values}))
    R_ = pd.concat(rows)
    gp[grp] = {s: dict(n=int((R_.side == s).sum()), filled_same_day=round(R_[R_.side == s].fill_day.mean()*100, 1),
                       filled_within_5d=round(R_[R_.side == s].fill5.mean()*100, 1), continued_5d=round(R_[R_.side == s].cont5.mean()*100, 1)) for s in ["up", "down"]}
OUT["E7_gaps"] = gp

# ---------------- E8 Multi-timeframe states (pooled indices+stocks): weekly-up/daily-down pullback vs weekly-down/daily-up rally
mt = {}
rows = []
for dfs in [INDICES, STOCKS]:
    for k, df in dfs.items():
        X = pa_features(df); T = targets(df, 60)
        rows.append(pd.DataFrame({"pull": X.mtf_pullback, "rally": X.mtf_bearrally, "f": T.fwd, "fm": T.fmin}).dropna())
M = pd.concat(rows)
for lab, m in [("Weekly up, daily below 50-DMA (pullback in uptrend)", M.pull == 1), ("Weekly down, daily above 50-DMA (rally in downtrend)", M.rally == 1), ("All", M.f.notna())]:
    mt[lab] = dict(up60=round((M.f[m] > 0).mean()*100, 1), med60=round(M.f[m].median()*100, 2), avg_worst_dip60=round(M.fm[m].mean()*100, 1), obs=int(m.sum()))
OUT["E8_multi_timeframe"] = mt

# ---------------- E9 When NOT to trade: F1 trend entries split by efficiency ratio at entry; threshold picked on 2005-14, tested 2015-26
def f1(px):
    s200, s50, m12 = px.rolling(200).mean(), px.rolling(50).mean(), px / px.shift(252) - 1
    A = pd.Series(np.nan, index=px.index); A[(px > s200*1.02) & (m12 > 0)] = 1; A[(px < s200*0.98) | (m12 < 0)] = 0; A = A.ffill().fillna(0)
    F = pd.Series(np.nan, index=px.index); F[(A == 1) & (px > s50*1.01)] = 1; F[(A == 0) | (px < s50*0.99)] = 0; return F.ffill().fillna(0)
tr_rows = []
for dfs in [INDICES, STOCKS]:
    for k, df in dfs.items():
        F = f1(df.c); er = eff_ratio(df.c, 60); comp = atr(df, 5) / atr(df, 50)
        ent = F.index[(F == 1) & (F.shift() == 0)]
        for t in ent:
            ex = F.loc[t:][F.loc[t:] == 0]
            t1 = ex.index[0] if len(ex) else F.index[-1]
            tr_rows.append(dict(asset=k, t=t, er=er.loc[t], comp=comp.loc[t], ret=df.c.loc[t1] / df.c.loc[t] - 1 - 0.0014))
TR = pd.DataFrame(tr_rows).dropna()
IS, OS = TR[TR.t < "2015-01-01"], TR[TR.t >= "2015-01-01"]
qs = IS.er.quantile([.2, .4, .6, .8]).values
buck = {}
for lo, hi, lab in [(0, qs[0], "lowest ER (choppy)"), (qs[0], qs[1], "2"), (qs[1], qs[2], "3"), (qs[2], qs[3], "4"), (qs[3], 9, "highest ER (clean trend)")]:
    s = TR[(TR.er >= lo) & (TR.er < hi)]
    buck[lab] = dict(trades=len(s), win=round((s.ret > 0).mean()*100, 1), avg=round(s.ret.mean()*100, 2))
best_th, best = None, -9
for th in IS.er.quantile([.1, .2, .3, .4]).values:
    v = IS[IS.er >= th].ret.mean()
    if v > best: best, best_th = v, th
OUT["E9_when_not_to_trade"] = dict(entries=len(TR), by_efficiency_ratio_quintile=buck, chosen_threshold_on_2005_14=round(best_th, 3),
    OOS_all_entries=dict(n=len(OS), win=round((OS.ret > 0).mean()*100, 1), avg=round(OS.ret.mean()*100, 2)),
    OOS_skip_low_ER=dict(n=int((OS.er >= best_th).sum()), win=round((OS[OS.er >= best_th].ret > 0).mean()*100, 1), avg=round(OS[OS.er >= best_th].ret.mean()*100, 2)),
    OOS_skipped=dict(n=int((OS.er < best_th).sum()), avg=round(OS[OS.er < best_th].ret.mean()*100, 2)))

# ---------------- E10 Change-point (causal CUSUM on squared returns): does an alarm precede higher volatility / drawdowns?
z = (r ** 2 - (r ** 2).rolling(250).mean()) / (r ** 2).rolling(250).std()
S = 0; alarms = []
for t, v in z.dropna().items():
    S = max(0, S + v - 0.5)
    if S > 8: alarms.append(t); S = 0
al = pd.Index(alarms); al = al[al >= "2005"]
fvv = fv20.reindex(al); base_v = fv20[fv20.index >= "2005"]
fm20 = tdd.fmin
OUT["E10_change_point"] = dict(alarms=len(al), next20d_vol_after_alarm=round(fvv.mean(), 1), next20d_vol_all_days=round(base_v.mean(), 1),
                              worst_dip_20d_after_alarm=round(fm20.reindex(al).mean()*100, 1), worst_dip_20d_all=round(fm20[fm20.index >= "2005"].mean()*100, 1),
                              up20_after_alarm=round((tdd.fwd.reindex(al) > 0).mean()*100, 1))
json.dump(OUT, open(_SLR + "research/results/results_s2_stat.json", "w"), indent=1, default=str)
print(json.dumps(OUT, indent=1, default=str))
