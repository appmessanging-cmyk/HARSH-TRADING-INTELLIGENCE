"""H-2026-11-26-04: regime-aware strategy validation (options monthly NIFTY/BANKNIFTY, weekly NIFTY; index futures)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, sys, numpy as np, pandas as pd, statsmodels.api as sm
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
RES = _SLR + "research/results/"; REG = json.load(open(_SLR + "research/registry/H-2026-11-26-04_regime_strategy_matrix.json"))
SPOT = {"NIFTY": S2.INDICES["NIFTY"], "BANKNIFTY": S2.INDICES["BANK"]}
VM = {u: pd.read_csv(RES + f"s3_volmetrics_{u}.csv", parse_dates=[0], index_col=0) for u in SPOT}
# ---------------- causal C2 forecast (yearly refit, as H-03)
def volframe(df):
    lr = np.log(df.c).diff(); X = pd.DataFrame({"rv5": lr.rolling(5).std(), "rv20": lr.rolling(20).std(), "rv60": lr.rolling(60).std(), "ewma": (lr ** 2).ewm(alpha=0.06).mean() ** 0.5})
    X["y"] = lr[::-1].rolling(20).std()[::-1].shift(-1); return (X * np.sqrt(252)).replace(0, np.nan)
VF = {k: volframe(v) for k, v in {**S2.INDICES, **S2.STOCKS}.items()}; MODELS = {}
def model_for(y):
    if y not in MODELS:
        cut = pd.Timestamp(f"{y}-01-01") - pd.Timedelta(days=30); V = pd.concat([v[v.index <= cut].dropna().iloc[::3] for v in VF.values()])
        MODELS[y] = sm.OLS(np.log(V.y), sm.add_constant(np.log(V[["rv5", "rv20", "rv60", "ewma"]]))).fit()
    return MODELS[y]
def regime_frame(u):
    df = SPOT[u]; c = df.c; V = VF["NIFTY" if u == "NIFTY" else "BANK"]; X = V[["rv5", "rv20", "rv60", "ewma"]]
    fc = pd.Series(np.nan, index=c.index)
    for y in range(2008, 2027):
        m = (X.index.year == y) & X.notna().all(axis=1)
        if m.any(): fc[m] = np.exp(model_for(y).predict(sm.add_constant(np.log(X[m]), has_constant="add")) + model_for(y).mse_resid / 2)
    R = pd.DataFrame(index=c.index); R["fc"] = fc; R["fc_pct"] = fc.rolling(750, min_periods=250).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
    R["iv"] = VM[u].iv30.reindex(c.index)
    s200, s50, m12 = c.rolling(200).mean(), c.rolling(50).mean(), c / c.shift(252) - 1
    lr = np.log(c).diff(); rv5, rv20 = lr.rolling(5).std() * np.sqrt(252), lr.rolling(20).std() * np.sqrt(252)
    z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); S = 0; last = None; alarm = pd.Series(False, index=c.index)
    for t, v in z.items():
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: last = t; S = 0
        alarm[t] = last is not None and (t - last).days <= 90
    er20 = S2.eff_ratio(c, 20)
    R["high_tail"] = (rv20 >= rv20.rolling(1260, min_periods=250).quantile(0.8)) | alarm
    up = (c > s200 * 1.02) & (m12 > 0) & (c > s50); dn = (c < s200 * 0.98) & (m12 < 0) & (c < s50)
    R["R1"] = (R.fc_pct >= 0.6) & (R.iv < R.fc); R["R2"] = (R.fc_pct <= 0.4) & (R.iv > R.fc + 0.02)
    R["R3"] = up & ~R.high_tail; R["R4"] = dn & ~R.high_tail; R["R5"] = (R.fc_pct <= 0.5) & (er20 <= 0.3)
    R["R6"] = ~up & ~dn & ((rv5 / rv20 >= 1.2) | alarm); R["R7"] = R.high_tail; R["up"], R["dn"], R["rv20"] = up, dn, rv20
    R.loc[R.fc.isna() | R.fc_pct.isna(), ["R1", "R2", "R5"]] = False
    return R
RF = {u: regime_frame(u) for u in SPOT}
# ---------------- trades
M = pd.read_csv(RES + "s3_trades.csv").rename(columns={"Unnamed: 0": "strat"}); Fl = pd.read_csv(RES + "s3_trades_flat.csv").rename(columns={"Unnamed: 0": "strat"})
M = M.merge(Fl[["strat", "t0", "pnl"]].rename(columns={"pnl": "pnl_flat"}), on=["strat", "t0"], how="left"); M["cycle"] = "monthly"
W = pd.read_csv(RES + "p6_weekly_trades.csv").rename(columns={"Unnamed: 0": "strat"}); W["pnl_flat"] = W.pnl - 200 / W.lot; W["cycle"] = "weekly"   # weekly flat: realistic + Rs200 (conservative)
T = pd.concat([M, W], ignore_index=True); T["u"] = T.strat.str.split("|").str[0]; T["s"] = T.strat.str.split("|").str[1]; T["t0"] = pd.to_datetime(T.t0)
T["S0"] = [SPOT[u].c.get(t, np.nan) for u, t in zip(T.u, T.t0)]; T["cap_f"] = np.maximum(T.cap, 0.01 * T.S0)
T["ret"] = T.pnl / T.cap_f; T["ret_flat"] = T.pnl_flat / T.cap_f; T["npct"] = T.pnl / T.S0
for r in ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "fc", "iv", "rv20"]:
    T[r] = [RF[u][r].get(t, np.nan) for u, t in zip(T.u, T.t0)]
T["sig_move"] = T.fc * np.sqrt(np.where(T.cycle == "weekly", 5, 21) / 252)
T.to_csv(RES + "p6_trades_with_regimes.csv", index=False)
SHORTVOL = ["Short strangle (16d)", "Short straddle (ATM)", "Iron condor (16d short / +-gap wings)", "Iron butterfly (ATM short / +-gap wings)", "Bull put credit spread (25d / -gap)", "Bear call credit spread (25d / +gap)"]
DIR = {"Long ATM call": 1, "Bull call spread (ATM / +gap)": 1, "Long ATM put": -1, "Bear put spread (ATM / -gap)": -1}
rng = np.random.default_rng(0)
def boot_p(x, n=4000):
    x = np.asarray(x, float)
    if len(x) < 3: return None
    b = x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1); return float((b <= 0).mean())
def boot_ci(x, n=4000):
    x = np.asarray(x, float)
    if len(x) < 3: return None
    b = x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1); return [round(float(np.percentile(b, 2.5)) * 100, 1), round(float(np.percentile(b, 97.5)) * 100, 1)]
def lift_p(a, b, n=4000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or len(b) < 3: return None
    d = a[rng.integers(0, len(a), (n, len(a)))].mean(axis=1) - b[rng.integers(0, len(b), (n, len(b)))].mean(axis=1); return float((d <= 0).mean())
def risk(s, strat):
    if s.empty: return {}
    cum = s.sort_values("t0").ret.cumsum(); out = dict(worst_trade_pct_cap=round(float(s.ret.min()) * 100, 1), cvar5_pct=round(float(s.ret.nsmallest(max(1, len(s) // 20)).mean()) * 100, 1),
                                                      max_dd_cum_ret_pct=round(float((cum - cum.cummax()).min()) * 100, 1))
    if strat in SHORTVOL:
        credit = (s.cap * 0 + s.pnl.where(s.pnl > 0)).median()
        tot_pos = s.pnl[s.pnl > 0].sum()
        out.update(worst_loss_x_median_win=round(float(-s.pnl.min() / credit), 1) if credit == credit and credit > 0 else None,
                   worst5pct_erase_share_of_profits=round(float(-s.pnl.nsmallest(max(1, len(s) // 20)).sum() / tot_pos) * 100, 1) if tot_pos > 0 else None,
                   mean_ret_when_iv_rose_3pts=round(float(s[s.d_iv > 0.03].ret.mean()) * 100, 1) if (s.d_iv > 0.03).any() else None, n_iv_rose=int((s.d_iv > 0.03).sum()),
                   avg_margin_capital_pts=round(float(s.cap.mean()), 0))
    else:
        if strat in DIR:
            right = np.sign(s.move) == DIR[strat]; out["directionally_right_but_lost_pct_of_right"] = round(float(((s.pnl <= 0) & right).sum() / max(right.sum(), 1)) * 100, 1)
        los = s[s.pnl <= 0]; out["losers_with_iv_contraction_pct"] = round(float((los.d_iv < 0).mean()) * 100, 1) if len(los) else None
        q = s[s.move.abs() < 0.5 * s.sig_move]; out["mean_ret_when_move_below_half_sigma_pct"] = round(float(q.ret.mean()) * 100, 1) if len(q) else None; out["n_small_move"] = int(len(q))
    return out
rows = []
for reg, strats in REG["pairs"].items():
    if reg == "R7": continue
    for strat in strats:
        for (u, cyc) in [("NIFTY", "monthly"), ("BANKNIFTY", "monthly"), ("NIFTY", "weekly")]:
            s = T[(T.u == u) & (T.cycle == cyc) & (T.s == strat)]
            if s.empty: continue
            dv, ho = s[s.t0 <= "2024-06-30"], s[s.t0 >= "2024-07-01"]
            din, dout, hin = dv[dv[reg] == True], dv[dv[reg] != True], ho[ho[reg] == True]
            rows.append(dict(regime=reg, strategy=strat, instrument=f"{u} {cyc}", dev_n_in=len(din), dev_p_in_notional=boot_p(din.npct), dev_mean_in_bp_notional=round(din.npct.mean() * 1e4, 1) if len(din) else None, hold_mean_in_bp_notional=round(hin.npct.mean() * 1e4, 1) if len(hin) else None, dev_mean_in_pct=round(din.ret.mean() * 100, 1) if len(din) else None, dev_ci95_in_pct=boot_ci(din.ret),
                             dev_p_in=boot_p(din.ret), dev_mean_out_pct=round(dout.ret.mean() * 100, 1) if len(dout) else None, dev_lift_p=lift_p(din.ret, dout.ret),
                             dev_uncond_mean_pct=round(dv.ret.mean() * 100, 1), hold_n_in=len(hin), hold_mean_in_pct=round(hin.ret.mean() * 100, 1) if len(hin) else None,
                             hold_mean_in_flat_pct=round(hin.ret_flat.mean() * 100, 1) if len(hin) else None, hold_uncond_mean_pct=round(ho.ret.mean() * 100, 1) if len(ho) else None,
                             risk_in_regime_full=risk(s[s[reg] == True], strat)))
R = pd.DataFrame(rows)
# BH across option pairs (dev p of regime mean)
R.loc[R.dev_n_in < 10, 'dev_p_in'] = np.nan
ps = np.maximum(R.dev_p_in.fillna(1).values, R.dev_p_in_notional.fillna(1).values); order = np.argsort(ps); m = len(ps); bh = np.zeros(m, bool); thr = 0
for k, i in enumerate(order, 1):
    if ps[i] <= 0.05 * k / m: thr = k
bh[order[:thr]] = True; R["dev_BH_sig"] = bh
def verdict(r):
    if not (r.dev_BH_sig and r.dev_n_in >= 10 and (r.dev_mean_in_pct or 0) > 0 and (r.dev_mean_in_bp_notional or 0) > 0 and r.dev_lift_p is not None and r.dev_lift_p < 0.10): return "FAILED (development)"
    if r.hold_n_in < 5: return "INSUFFICIENT DATA (holdout n<5)"
    return "PASSED" if (r.hold_mean_in_pct > 0 and r.hold_mean_in_flat_pct > 0 and (r.hold_mean_in_bp_notional or 0) > 0) else "FAILED (holdout)"
R["verdict"] = R.apply(verdict, axis=1)
# R7 reduce-exposure hypothesis
r7 = []
for (u, cyc) in [("NIFTY", "monthly"), ("BANKNIFTY", "monthly"), ("NIFTY", "weekly")]:
    for grp, strats in [("short-vol", SHORTVOL), ("long-vol", ["Long straddle (ATM)", "Long strangle (25d)"])]:
        s = T[(T.u == u) & (T.cycle == cyc) & T.s.isin(strats)]; dv, ho = s[s.t0 <= "2024-06-30"], s[s.t0 >= "2024-07-01"]
        a, b = dv[dv.R7 == True].npct, dv[dv.R7 != True].npct; lp = lift_p(b, a)          # p that outside <= inside
        hi, hoo = ho[ho.R7 == True].npct, ho[ho.R7 != True].npct
        r7.append(dict(instrument=f"{u} {cyc}", group=grp, dev_in_n=len(a), dev_in_mean_bp=round(a.mean() * 1e4, 1), dev_out_mean_bp=round(b.mean() * 1e4, 1), p_outside_not_better=lp,
                       hold_in_n=len(hi), hold_in_mean_bp=round(hi.mean() * 1e4, 1) if len(hi) else None, hold_out_mean_bp=round(hoo.mean() * 1e4, 1) if len(hoo) else None,
                       worst_in_R7_pct=round(float(s[s.R7 == True].ret.min()) * 100, 1) if (s.R7 == True).any() else None,
                       verdict=("PASSED" if grp == "short-vol" and lp is not None and lp < 0.10 and len(hi) and len(hoo) and hi.mean() < hoo.mean() else
                                "not worse (as hypothesised)" if grp == "long-vol" and a.mean() >= b.mean() else ("FAILED: long-vol worse inside R7" if grp == "long-vol" else "FAILED: short-vol not worse inside R7"))))
# ---------------- futures
def fut_sim(u, mode):
    df = SPOT[u]; c = df.c; Rg = RF[u]; tr = pd.concat([df.h - df.l, (df.h - c.shift()).abs(), (df.l - c.shift()).abs()], axis=1).max(axis=1); atr = tr.rolling(20).mean()
    rv = np.log(c).diff().ewm(alpha=0.06).std() * np.sqrt(252); size = (0.14 / rv).clip(upper=1.0)
    want = {"F3": Rg.R3.astype(float), "F4": -Rg.R4.astype(float), "F7": 1 - 0.5 * Rg.R7.astype(float), "LONG": pd.Series(1.0, index=c.index)}[mode].reindex(c.index).fillna(0)
    pos = np.zeros(len(c)); ext = 0.0; stopped = False
    for i in range(len(c)):
        w = want.iloc[i]
        if mode in ("F3", "F4"):
            if w == 0: stopped = False; ext = 0.0; pos[i] = 0; continue
            if pos[i - 1] == 0 and not stopped: ext = c.iloc[i]
            ext = max(ext, c.iloc[i]) if w > 0 else min(ext, c.iloc[i]) if ext else c.iloc[i]
            if (w > 0 and c.iloc[i] < ext - 3 * atr.iloc[i]) or (w < 0 and c.iloc[i] > ext + 3 * atr.iloc[i]): stopped = True
            pos[i] = 0 if stopped else w
        else: pos[i] = w
    held = (pd.Series(pos, index=c.index) * (size if mode in ("F3", "F4") else 1.0)).shift(1).fillna(0)
    r = c.pct_change().fillna(0); ret = held * (r - np.sign(held) * 0.052 / 252) + 0.06 / 252 - held.diff().abs().fillna(0) * 0.0007
    gap = (np.log(df.o / c.shift()).abs() > 2 * rv.shift() / np.sqrt(252))
    return ret, held, gap
def perf(r, held=None, gap=None):
    r = r[r.index >= "2008-01-01"] if len(r) else r
    if len(r) < 50: return {}
    eq = (1 + r).cumprod(); yrs = len(r) / 252; cagr = eq.iloc[-1] ** (1 / yrs) - 1; dd = (eq / eq.cummax() - 1).min(); ex = r - 0.06 / 252; sh = ex.mean() / ex.std() * np.sqrt(252)
    b = []; x = ex.values; n = len(x)
    for _ in range(1000):
        idx = (rng.integers(0, n, n // 20 + 1)[:, None] + np.arange(20)).ravel()[:n] % n; xx = x[idx]; b.append(xx.mean() / xx.std())
    o = dict(CAGR=round(cagr * 100, 2), excess_CAGR_over_cash=round(((1 + ex).cumprod().iloc[-1] ** (1 / yrs) - 1) * 100, 2), Sharpe=round(sh, 2), maxDD=round(dd * 100, 1), Calmar=round(cagr / abs(dd), 2) if dd < 0 else None, worst_day=round(r.min() * 100, 2), p_sharpe_le0=round(float(np.mean(np.array(b) <= 0)), 3))
    if held is not None: h = held.reindex(r.index); o.update(time_in_market_pct=round(float((h != 0).mean()) * 100, 1), max_leverage=round(float(h.abs().max()), 2))
    if gap is not None: g = gap.reindex(r.index).fillna(False); o.update(gap_days_in_position=int((g & (held.reindex(r.index) != 0)).sum()))
    return o
FUT = {}
for u in SPOT:
    base, bh_, _ = fut_sim(u, "LONG")
    for mode in ["F3", "F4", "F7"]:
        r, h, g = fut_sim(u, mode); dv, ho = r[r.index <= "2024-06-30"], r[r.index >= "2024-07-01"]
        d = dict(dev=perf(dv, h, g), holdout=perf(ho, h, g), always_long_dev=perf(base[base.index <= "2024-06-30"]), always_long_holdout=perf(base[base.index >= "2024-07-01"]))
        if mode == "F7": ok = d["dev"]["Calmar"] and d["always_long_dev"]["Calmar"] and d["dev"]["Calmar"] > d["always_long_dev"]["Calmar"] and (d["holdout"]["Calmar"] or 0) > (d["always_long_holdout"]["Calmar"] or 0)
        else: ok = d["dev"]["Sharpe"] > 0 and d["dev"]["p_sharpe_le0"] < 0.05 and d["holdout"]["Sharpe"] > 0
        d["verdict"] = "PASSED" if ok else "FAILED"; FUT[f"{u} {mode}"] = d
# today's regime
today = {u: {r: bool(RF[u][r].dropna().iloc[-1]) if RF[u][r].notna().any() else None for r in ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]} for u in SPOT}
OUT = dict(options=R.to_dict(orient="records"), R7_reduce_exposure=r7, futures=FUT, regime_share_of_days={u: {r: round(float(RF[u][r][RF[u].index >= "2016"].mean()) * 100, 1) for r in ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]} for u in SPOT},
           today_regime=today, n_tests=len(R))
json.dump(OUT, open(RES + "results_p6_regimes.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250)
print(R[["regime", "strategy", "instrument", "dev_n_in", "dev_mean_in_pct", "dev_mean_in_bp_notional", "dev_p_in", "dev_mean_out_pct", "dev_lift_p", "dev_BH_sig", "hold_n_in", "hold_mean_in_pct", "verdict"]].to_string())
print(pd.DataFrame(r7).to_string()); print(pd.DataFrame({k: dict(dev_exCAGR=v["dev"]["excess_CAGR_over_cash"], dev_Sh=v["dev"]["Sharpe"], dev_p=v["dev"]["p_sharpe_le0"], dev_DD=v["dev"]["maxDD"], dev_Calmar=v["dev"]["Calmar"], hold_exCAGR=v["holdout"]["excess_CAGR_over_cash"], hold_Sh=v["holdout"]["Sharpe"], hold_DD=v["holdout"]["maxDD"], hold_Calmar=v["holdout"]["Calmar"], AL_dev_Calmar=v["always_long_dev"]["Calmar"], AL_hold_Calmar=v["always_long_holdout"]["Calmar"], tim=v["dev"]["time_in_market_pct"], gaps=v["dev"]["gap_days_in_position"], verdict=v["verdict"]) for k, v in FUT.items()}).T.to_string()); print(today)
