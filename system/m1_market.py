"""Module 1 - Market Intelligence. Uses only Category A/B components; direction model is NOT computed (blocked as primary engine)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import os, pickle, warnings, numpy as np, pandas as pd, statsmodels.api as sm
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from common import SYS, tag, guard
warnings.filterwarnings("ignore")
import s2_common as S2
CACHE = SYS + "cache/"; os.makedirs(CACHE, exist_ok=True)
FEAT = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14", "body_atr", "uwick_atr", "lwick_atr",
        "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7", "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "hh_hl"]
DEV_END = "2024-06-30"          # frozen-model training cut (development period of the programme)

class SmallOLS:
    """Picklable OLS result without training data (tiny cache): params, residual variance and predict()."""
    def __init__(self, res): self.params = res.params.values.copy(); self.names = list(res.params.index); self.mse_resid = float(res.mse_resid)
    def predict(self, X): return pd.Series(np.asarray(X[self.names] if hasattr(X, "columns") and all(n in X for n in self.names) else X) @ self.params, index=getattr(X, "index", None))

# ---------------- C2 volatility model (Category A). Same specification as validate.py, horizon-specific target.
def volframe(df, h):
    lr = np.log(df.c).diff()
    X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5})
    X["y"] = lr[::-1].rolling(h).std()[::-1].shift(-1)
    return (X * np.sqrt(252)).replace(0, np.nan)
def fit_vol(h, asof):
    f = CACHE + f"vol_h{h}_{pd.Timestamp(asof):%Y%m}.pkl"
    if os.path.exists(f):
        try: return pickle.load(open(f, "rb"))
        except Exception: pass                      # incompatible library version -> rebuild
    univ = {**S2.INDICES, **S2.STOCKS}; rows = []
    for df in univ.values():
        V = volframe(df[df.index <= asof], h).dropna(); rows.append(V[V.index <= pd.Timestamp(asof) - pd.Timedelta(days=int(h * 1.6) + 2)].iloc[::3])
    V = pd.concat(rows); m = sm.OLS(np.log(V.y), sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]]))).fit()
    m = SmallOLS(m); pickle.dump(m, open(f, "wb")); return m
def vol_forecast(df, h, asof):
    m = fit_vol(h, asof); V = volframe(df[df.index <= asof], h)
    X = sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]].dropna()), has_constant="add")
    fc = np.exp(m.predict(X) + m.mse_resid / 2)
    return fc, float(np.sqrt(m.mse_resid)), V

# ---------------- forward challengers (H-2026-11-26-07): recorded in the ledger beside the champion, never used for decisions until they win forward
def challenger_forecasts(u, df, asof):
    import pickle as _p
    f = CACHE + f"challengers_{pd.Timestamp(asof):%Y%m}.pkl"
    def fr(d, k):
        lr = np.log(d.c).diff(); hl = np.log(d.h / d.l); co = np.log(d.c / d.o)
        X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5,
                          "park": np.sqrt((hl ** 2).rolling(20).mean() / (4 * np.log(2))), "gk": np.sqrt((0.5 * hl ** 2 - (2 * np.log(2) - 1) * co ** 2).clip(lower=1e-12).rolling(20).mean())}) * np.sqrt(252)
        X["vix"] = S2.VIX.reindex(X.index).ffill() / 100 if k == "NIFTY" else np.nan
        X["y"] = lr[::-1].rolling(20).std()[::-1].shift(-1) * np.sqrt(252); return X.replace(0, np.nan)
    M = None
    if os.path.exists(f):
        try: M = _p.load(open(f, "rb"))
        except Exception: M = None
    if M is None:
        cut = pd.Timestamp(asof) - pd.Timedelta(days=34); rows = []
        for k, d in {**S2.INDICES, **S2.STOCKS}.items():
            X = fr(d[d.index <= asof], k); X = X[X.index <= cut]; X["inst"] = k; rows.append(X.iloc[::3])
        T = pd.concat(rows); A = T.dropna(subset=["y", "rv5", "rv20", "rv60", "ewma", "park", "gk"]); C = ["rv5", "rv20", "rv60", "ewma", "park", "gk"]
        M = {"HAR_RANGE": (C, sm.OLS(np.log(A.y), sm.add_constant(np.log(A[C]))).fit())}
        N = A[A.inst == "NIFTY"].dropna(subset=["vix"]); C2 = ["rv5", "rv20", "rv60", "ewma", "vix"]
        M["HAR_VIX"] = (C2, sm.OLS(np.log(N.y), sm.add_constant(np.log(N[C2]))).fit())
        M = {k: (c, SmallOLS(mm)) for k, (c, mm) in M.items()}
        _p.dump(M, open(f, "wb"))
    X = fr(df[df.index <= asof], "NIFTY" if u == "NIFTY" else "x").iloc[[-1]]; out = {}
    for nm, (cols, m) in M.items():
        if nm == "HAR_VIX" and u != "NIFTY": continue
        if X[cols].isna().any(axis=None): continue
        out[nm] = round(float(np.exp(m.predict(sm.add_constant(np.log(X[cols]), has_constant="add")) + m.mse_resid / 2).iloc[0]) * 100, 2)
    return out

# ---------------- C3a big-move model (Category B), frozen on data <= DEV_END
def bigmove_model():
    f = CACHE + "bigmove_dev2024-06.pkl"
    if os.path.exists(f):
        try: return pickle.load(open(f, "rb"))
        except Exception: pass
    rows = []
    for k, df in {**S2.INDICES, **S2.STOCKS}.items():
        Z = S2.base_features(df).join(S2.pa_features(df)).join(S2.targets(df, 20)); Z["inst"] = k; rows.append(Z)
    Fr = pd.concat(rows).replace([np.inf, -np.inf], np.nan); Fr = Fr[Fr.index <= DEV_END].dropna(subset=["big_move", "tail_dd", "rv20"])
    tr = Fr.iloc[::3]
    gbm = HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.03, min_samples_leaf=300, l2_regularization=1.0, random_state=1).fit(tr[FEAT], tr.big_move)
    vol_big = LogisticRegression().fit(np.log(tr[["rv20"]].clip(lower=1e-4)), tr.big_move)
    vol_tail = LogisticRegression().fit(np.log(tr[["rv20"]].clip(lower=1e-4)), tr.tail_dd)
    M = dict(gbm=gbm, vol_big=vol_big, vol_tail=vol_tail, dev_pred={})
    for k in ["NIFTY", "BANK"]:
        Z = Fr[Fr.inst == k]; M["dev_pred"][k] = gbm.predict_proba(Z[FEAT])[:, 1]
    pickle.dump(M, open(f, "wb")); return M

# ---------------- helpers
def atr(df, n=20):
    tr = pd.concat([df.h - df.l, (df.h - df.c.shift()).abs(), (df.l - df.c.shift()).abs()], axis=1).max(axis=1); return tr.rolling(n).mean()
def f1_state(c):
    s200, s50, m = c.rolling(200).mean(), c.rolling(50).mean(), c / c.shift(252) - 1
    A = pd.Series(np.nan, index=c.index); A[(c > s200 * 1.02) & (m > 0)] = 1; A[(c < s200 * 0.98) | (m < 0)] = 0; A = A.ffill().fillna(0)
    F = pd.Series(np.nan, index=c.index); F[(A == 1) & (c > s50 * 1.01)] = 1; F[(A == 0) | (c < s50 * 0.99)] = 0; return F.ffill().fillna(0)
def cusum_alarm(c, look=60):
    lr = np.log(c).diff(); z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); S = 0; last = None
    for t, v in z.iloc[-(look + 300):].items():
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: last = t; S = 0
    return last if last is not None and (c.index[-1] - last).days <= look * 1.5 else None
def std_returns(df):
    lr = np.log(df.c).diff(); ew = (lr ** 2).ewm(alpha=0.06).mean() ** 0.5; return (lr / ew.shift(1)).dropna().clip(-8, 8)
def unit_increments(df, days=70, n=20000, block=5, seed=7):
    """Block-bootstrapped standardised daily shocks (unit variance), shape (n, days). Scale by sigma/sqrt(252) and cumsum for log paths."""
    z = std_returns(df).values[-2500:]; rng = np.random.default_rng(seed); nb = int(np.ceil(days / block))
    starts = rng.integers(0, len(z) - block, size=(n, nb)); Z = np.concatenate([z[starts + i][:, :, None] for i in range(block)], axis=2).reshape(n, -1)[:, :days]
    return Z / z.std()
def simulate_paths(df, sigma_annual, days, n=20000, block=5, seed=7):
    z = std_returns(df).values[-2500:]; rng = np.random.default_rng(seed); nb = int(np.ceil(days / block))
    starts = rng.integers(0, len(z) - block, size=(n, nb)); Z = np.concatenate([z[starts + i][:, :, None] for i in range(block)], axis=2).reshape(n, -1)[:, :days]
    Z = Z / z.std(); return np.cumsum(Z * sigma_annual / np.sqrt(252), axis=1)        # log-return paths
def touch_probs(paths, S0, levels):
    hi = S0 * np.exp(paths.max(axis=1)); lo = S0 * np.exp(paths.min(axis=1)); out = {}
    for name, L in levels.items():
        out[name] = dict(level=round(L, 1), p_touch=round(float(((hi >= L) if L >= S0 else (lo <= L)).mean()) * 100, 1))
    return out
def first_touch(paths, S0, up, dn):
    P = S0 * np.exp(paths); hu = np.argmax(P >= up, axis=1).astype(float); hd = np.argmax(P <= dn, axis=1).astype(float)
    hu[~(P >= up).any(axis=1)] = np.inf; hd[~(P <= dn).any(axis=1)] = np.inf
    return dict(up_first=round(float((hu < hd).mean()) * 100, 1), down_first=round(float((hd < hu).mean()) * 100, 1), neither=round(float(((hu == np.inf) & (hd == np.inf)).mean()) * 100, 1))
def evt_var(df, q=0.99, window=1500):
    from scipy.stats import genpareto
    z = -std_returns(df).values[-window:]; u = np.quantile(z, 0.95); ex = z[z > u] - u
    c, loc, sc = genpareto.fit(ex, floc=0); pu = (z > u).mean()
    var_z = u + sc / c * (((1 - q) / pu) ** (-c) - 1) if abs(c) > 1e-6 else u - sc * np.log((1 - q) / pu)
    es_z = (var_z + sc - c * u) / (1 - c) if c < 1 else np.nan
    return var_z, es_z, dict(xi=round(c, 3), threshold_z=round(u, 2), exceed=len(ex))
def quantile_coverage(df, fc20, asof, years=3):
    """Causal calibration check of the 20d 5%/95% bands over the last `years` (gate from EVIDENCE_CATEGORIES I6)."""
    c = df.c[df.index <= asof]; f = np.log(c.shift(-20) / c); s = fc20.reindex(c.index) * np.sqrt(20 / 252); z = (f / s).dropna()
    hits5, hits95 = [], []; idx = z.index[z.index >= pd.Timestamp(asof) - pd.DateOffset(years=years)]
    for t in idx[::5]:
        past = z[z.index <= t - pd.Timedelta(days=30)]
        if len(past) < 500: continue
        q5, q95 = np.quantile(past, [0.05, 0.95]); hits5.append(z[t] < q5); hits95.append(z[t] < q95)
    if not hits5: return None
    c5, c95 = np.mean(hits5) * 100, np.mean(hits95) * 100
    return dict(q5_coverage=round(c5, 1), q95_coverage=round(c95, 1), n=len(hits5), gate_pass=bool(3 <= c5 <= 7 and 93 <= c95 <= 97))

# ---------------- main
def analyse(u, df, asof, horizons=(5, 20), extra_levels=None):
    df = df[df.index <= asof]; c = df.c; S0 = float(c.iloc[-1]); out = {"underlying": u, "as_of": str(df.index[-1].date()), "price": round(S0, 2)}
    s50, s200 = c.rolling(50).mean().iloc[-1], c.rolling(200).mean().iloc[-1]; st = f1_state(c)
    age = int((st[::-1] == st.iloc[-1]).cumprod().sum())
    out["trend"] = tag(dict(f1_state="UP" if st.iloc[-1] == 1 else "NOT UP", state_age_days=age, dist_50dma_pct=round((S0 / s50 - 1) * 100, 2), dist_200dma_pct=round((S0 / s200 - 1) * 100, 2),
                            mom_12m_pct=round((S0 / c.iloc[-253] - 1) * 100, 2)), "B", "A04/C5: trend state inconclusive on sealed 2021-26 - context and overlay component only")
    hi20, lo20, hi252, lo252 = df.h.iloc[-20:].max(), df.l.iloc[-20:].min(), df.h.iloc[-252:].max(), df.l.iloc[-252:].min()
    out["structure"] = tag(dict(high_20d=round(hi20, 1), low_20d=round(lo20, 1), pos_in_20d_range=round((S0 - lo20) / (hi20 - lo20), 2), high_52w=round(hi252, 1), low_52w=round(lo252, 1),
                                drawdown_from_52w_high_pct=round((S0 / hi252 - 1) * 100, 2)), "context", "descriptive")
    vols = {}
    for h in sorted(set(horizons) | {20}):
        fc, se, V = vol_forecast(df, h, asof); vols[h] = (fc, se, V)
    fc20, se20, V20 = vols[20]; f20 = float(fc20.iloc[-1]); rv20 = float(V20.rv20.iloc[-1]); hist = fc20[fc20.index >= pd.Timestamp(asof) - pd.DateOffset(years=5)]
    pct = float((hist < f20).mean()); regime = "low" if pct < 0.25 else "normal" if pct < 0.75 else "high" if pct < 0.95 else "extreme"
    out["volatility"] = tag(dict(forecast_annual_pct={h: round(float(vols[h][0].iloc[-1]) * 100, 2) for h in vols}, realised_20d_pct=round(rv20 * 100, 2),
                                 forecast_80pct_interval_20d=[round(f20 * np.exp(-1.2816 * se20) * 100, 2), round(f20 * np.exp(1.2816 * se20) * 100, 2)],
                                 forecast_percentile_5y=round(pct * 100, 1), regime=regime, expansion_ratio=round(f20 / rv20, 2)), "A", "C2 sealed PASS 90.6% instruments; regime classes are descriptive")
    # expected range: forecast-scaled empirical quantiles
    rng = {}
    for h in horizons:
        fc = vols[h][0]; z = (np.log(c.shift(-h) / c) / (fc.reindex(c.index) * np.sqrt(h / 252))).dropna()
        qz = np.quantile(z, [0.05, 0.25, 0.5, 0.75, 0.95]); s = float(fc.iloc[-1]) * np.sqrt(h / 252)
        rng[f"{h}d"] = dict(return_pct={q: round(float(np.expm1(v * s)) * 100, 2) for q, v in zip(["q05", "q25", "q50", "q75", "q95"], qz)},
                            price={q: round(S0 * float(np.exp(v * s)), 1) for q, v in zip(["q05", "q25", "q50", "q75", "q95"], qz)}, one_sigma_pct=round(s * 100, 2))
    cov = quantile_coverage(df, fc20, asof)
    out["expected_range"] = tag(rng, "B", "P4-quant coverage 3.9/96.9%; live gate below", note=f"calibration gate (3y causal): {cov}")
    out["calibration_gate"] = cov
    # big move (C3a) and tail (vol-only)
    M = bigmove_model(); Z = S2.base_features(df).join(S2.pa_features(df)).replace([np.inf, -np.inf], np.nan).iloc[[-1]]
    p_big = float(M["gbm"].predict_proba(Z[FEAT])[:, 1][0]); p_big_vol = float(M["vol_big"].predict_proba(np.log(Z[["rv20"]].clip(lower=1e-4)))[:, 1][0])
    key = "NIFTY" if u == "NIFTY" else "BANK"; dev = M["dev_pred"][key]; terc = float(np.quantile(dev, 2 / 3)); pct_big = float((dev < p_big).mean())
    import json as _j; H5 = _j.load(open(_SLR + "research/results/results_h05_card_calibration.json")); key5 = "NIFTY" if u == "NIFTY" else "BANK"
    dec = H5["pooled"]["p_big_move"]["deciles"]; obs = min(dec, key=lambda d: abs(d["pred"] - p_big * 100))["obs"]
    out["large_move"] = tag(dict(p_big_move_20d_pct_raw_model=round(p_big * 100, 1), holdout_observed_rate_for_this_prediction_level_pct=obs,
                                 calibration=f"UNCALIBRATED (H-2026-11-26-05): model mean {H5[key5]['p_big_move']['mean_pred_pct']}% vs observed {H5[key5]['p_big_move']['observed_pct']}% on 2024-07+ holdout; card shows the observed rate", p_vol_only_baseline_pct=round(p_big_vol * 100, 1), percentile_vs_dev_history=round(pct_big * 100, 1),
                                 top_tercile_threshold_pct=round(terc * 100, 1), in_top_tercile=bool(p_big >= terc)),
                            "B", "C3a sealed AUC 0.573 vs 0.553 (BH only)", note="Big move = |20d return| > 1x vol. It says NOTHING about direction.")
    p_tail = float(M["vol_tail"].predict_proba(np.log(Z[["rv20"]].clip(lower=1e-4)))[:, 1][0])
    import warnings; warnings.filterwarnings("ignore")
    var_z, es_z, evtinfo = evt_var(df); ew = float(((np.log(c).diff() ** 2).ewm(alpha=0.06).mean() ** 0.5).iloc[-1]); dly = float(vols[min(horizons)][0].iloc[-1]) / np.sqrt(252)
    out["downside"] = tag(dict(p_drawdown_beyond_1_5sigma_20d_pct=round(p_tail * 100, 1), calibration=("CALIBRATED" if H5[key5]["p_tail"]["CALIBRATED"] else "UNCALIBRATED") + f" on holdout for {u} (mean {H5[key5]['p_tail']['mean_pred_pct']}% vs observed {H5[key5]['p_tail']['observed_pct']}%; pooled: {'calibrated' if H5['pooled']['p_tail']['CALIBRATED'] else 'uncalibrated'})", evt_var99_1d_pct=round(var_z * dly * 100, 2), evt_es99_1d_pct=round(es_z * dly * 100, 2), evt_fit=evtinfo),
                          "B", "P2-evt Kupiec pass (Nifty); tail classifier not used (C3b no gain over vol)")
    # touch probabilities (MC)
    h_t = 20; paths = simulate_paths(df, f20, h_t); s1 = f20 * np.sqrt(h_t / 252)
    lv = {"+1 sigma (20d)": S0 * np.exp(s1), "-1 sigma (20d)": S0 * np.exp(-s1), "20d high": hi20, "20d low": lo20, "52w high": hi252, "52w low": lo252}
    for r_ in [500, 1000]:
        lv[f"round {r_} above"] = np.ceil(S0 / r_) * r_; lv[f"round {r_} below"] = np.floor(S0 / r_) * r_
    if extra_levels: lv.update(extra_levels)
    out["touch_20d"] = tag(dict(levels=touch_probs(paths, S0, lv), first_touch_plus_minus_1sigma=first_touch(paths, S0, S0 * np.exp(s1), S0 * np.exp(-s1))),
                           "B", "P2-touch_up AUC 0.58-0.59 (not sealed); MC calibration study I4 pending")
    alarm = cusum_alarm(c)
    out["conditions"] = tag(dict(vol_expansion_alarm_last_60d=str(alarm.date()) if alarm is not None else None, vol_regime=regime,
                                 range_bound_flag=None, high_adverse_risk_flag=None, labels_status="WITHDRAWN (H-2026-11-26-05): range-bound flag showed no lower big-move rate (31.7% vs 29.7%); adverse-risk flag showed a LOWER vol-scaled tail rate (7.0% vs 17.6%)"),
                            "B", "Range-bound and adverse-risk labels withdrawn after H-2026-11-26-05; only the vol regime (descriptive) and CUSUM alarm remain.")
    out["base_rate_not_a_forecast"] = tag(dict(share_up_20d_history_pct=round(float((c.shift(-20) > c).iloc[:-20].mean()) * 100, 1)), "context",
                                          "Upward drift. A direction model is blocked as primary engine (C4 failed).")
    out["uncertainty"] = dict(vol_forecast_log_se=round(se20, 3), bigmove_auc_sealed=0.573, touch_model="uncalibrated MC (B)", calibration_gate_pass=(cov or {}).get("gate_pass"),
                              data_last_date=str(df.index[-1].date()))
    fx = __import__("pandas").read_parquet(_SLR + "data/futs.parquet", columns=["inst", "sym", "expiry"])
    fx = fx[(fx.inst == "FUTIDX") & (fx.sym == u)].expiry.drop_duplicates().sort_values(); out["_monthly_expiries"] = list(fx); out["_trading_days"] = df.index
    out["vol_challengers_20d_pct"] = tag(challenger_forecasts(u, df, asof), "D", "H-2026-11-26-07 forward challengers (won on development data only); not used for decisions")
    out["_unit"] = unit_increments(df); out["_fc20"] = fc20; out["_paths20"] = paths; out["_sigma"] = {h: float(vols[h][0].iloc[-1]) for h in vols}
    return out
