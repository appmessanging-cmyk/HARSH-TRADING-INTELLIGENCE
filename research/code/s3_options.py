"""Section 3A/3B: options intelligence and strategy research on REAL NSE option prices (2016-2026).
Monthly cycles on NIFTY and BANKNIFTY; weekly cycles on NIFTY. Every number uses actual end-of-day option prices."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
from scipy.stats import norm
warnings.filterwarnings("ignore")
D = _SLR + "data/"
def ld(n): return pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")
SPOT = {"NIFTY": ld("NIFTY"), "BANKNIFTY": ld("BANK")}
VIX = ld("VIX").c
OUT = {}

# ---------------- costs (per leg per side, in index points)
def lot(u, t):
    if u == "NIFTY": return 75 if t < pd.Timestamp("2021-07-01") else 50 if t < pd.Timestamp("2024-11-20") else 75
    return 40 if t < pd.Timestamp("2020-05-01") else 25 if t < pd.Timestamp("2023-07-01") else 15 if t < pd.Timestamp("2024-11-20") else 30
def stt_rate(t):
    return 0.0005 if t < pd.Timestamp("2023-04-01") else 0.000625 if t < pd.Timestamp("2024-10-01") else 0.001 if t < pd.Timestamp("2026-04-01") else 0.0015
def slip(u, prem, dlt):
    a = abs(dlt) if dlt == dlt else 0.5
    pct = 0.02 if a < .05 else 0.006 if a < .15 else 0.0025 if a < .6 else 0.012
    if u == "BANKNIFTY": pct *= 2
    return max(0.05, prem * pct * 1.5)
import os
FLAT = float(os.environ.get("FLAT", "0"))
def leg_cost(u, t, prem, dlt, sell, settle=False):
    if FLAT: return 0.0
    if settle: return 0.00125 * prem + 35 / lot(u, t) if prem > 0 else 0.0       # ITM settlement: STT on intrinsic + brokerage
    brk = 35 / lot(u, t); txn = 0.0005 * prem; gst = 0.18 * (brk + txn)
    return brk + txn + gst + (stt_rate(t) * prem if sell else 0.00003 * prem) + slip(u, prem, dlt)

# ---------------- panel helpers
P = {u: pd.read_parquet(D + f"opt_{u}.parquet") for u in ["NIFTY", "BANKNIFTY"]}
FU = pd.read_parquet(D + "futs.parquet")
def monthly_expiries(u):
    f = FU[(FU.inst == "FUTIDX") & (FU.sym == u)]
    return sorted(f.expiry.unique())
PE_ = {u: {pd.Timestamp(k): g for k, g in P[u].groupby("expiry")} for u in P}
EMPTY = P["NIFTY"].iloc[:0]
def chain(u, t, e):
    if e is None: return EMPTY
    g = PE_[u].get(pd.Timestamp(e))
    return EMPTY if g is None else g[g.date == t]
def price_path(u, e, strike, typ):
    p = P[u]; s = p[(p.expiry == e) & (p.strike == strike) & (p.type == typ)].set_index("date").px; return s
def pick(ch, typ, target_delta):
    c = ch[(ch.type == typ) & ch.delta.notna()]
    if c.empty: return None
    return c.iloc[(c.delta.abs() - target_delta).abs().argsort().iloc[0]]
def atm(ch, typ):
    c = ch[ch.type == typ]
    if c.empty: return None
    return c.iloc[(c.strike - c.F).abs().argsort().iloc[0]]

# ---------------- A. intelligence: daily ATM IV (30-day constant maturity), skew, term structure, IV rank, VRP
def daily_metrics(u):
    p = P[u]; p = p[p.iv.notna() & (p["T"] * 365 >= 3)]
    rows = []
    for t, g in p.groupby("date"):
        exps = sorted(g.expiry.unique())[:3]; ivs = []
        for e in exps:
            ge = g[g.expiry == e]; F = ge.F.iloc[0]; T = ge["T"].iloc[0]
            k = ge.iloc[(ge.strike - F).abs().argsort()[:2]]
            iv_atm = k.iv.mean()
            p25 = ge[(ge.type == "PE")]; c25 = ge[(ge.type == "CE")]
            sk = np.nan
            if len(p25) and len(c25):
                sk = p25.iloc[(p25.delta + .25).abs().argsort().iloc[0]].iv - c25.iloc[(c25.delta - .25).abs().argsort().iloc[0]].iv
            ivs.append((T, iv_atm, sk, e))
        ivs = [x for x in ivs if x[1] == x[1]]
        if not ivs: continue
        # 30-day constant maturity via total-variance interpolation
        tgt = 30 / 365; iv30 = np.nan
        for (T1, v1, _, _), (T2, v2, _, _) in zip(ivs, ivs[1:]):
            if T1 <= tgt <= T2:
                w = (tgt - T1) / (T2 - T1); iv30 = np.sqrt(((1 - w) * v1 * v1 * T1 + w * v2 * v2 * T2) / tgt); break
        if iv30 != iv30: iv30 = ivs[0][1] if ivs[0][0] >= tgt else ivs[-1][1]
        mon = [x for x in ivs if x[0] * 365 >= 15]
        rows.append(dict(date=t, iv30=iv30, iv_near=ivs[0][1], skew25=(mon[0][2] if mon else ivs[0][2]),
                         term=(ivs[1][1] - ivs[0][1]) if len(ivs) > 1 else np.nan))
    M = pd.DataFrame(rows).set_index("date")
    S = SPOT[u].c.reindex(M.index)
    r = np.log(SPOT[u].c).diff()
    rv_next = r[::-1].rolling(21).std()[::-1].shift(-1) * np.sqrt(252)
    M["rv_past21"] = (r.rolling(21).std() * np.sqrt(252)).reindex(M.index); M["rv_next21"] = rv_next.reindex(M.index)
    M["iv_rank"] = (M.iv30 - M.iv30.rolling(252, min_periods=120).min()) / (M.iv30.rolling(252, min_periods=120).max() - M.iv30.rolling(252, min_periods=120).min())
    M["iv_pct"] = M.iv30.rolling(252, min_periods=120).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
    M["vrp"] = M.iv30 - M.rv_next21
    return M
MET = {u: daily_metrics(u) for u in P}
for u, M in MET.items():
    v = VIX.reindex(M.index) / 100
    OUT[f"A_vol_{u}"] = dict(days=len(M), corr_iv30_vs_indiavix=round(M.iv30.corr(v), 3) if u == "NIFTY" else None,
        avg_iv30=round(M.iv30.mean()*100, 2), avg_rv_next21=round(M.rv_next21.mean()*100, 2), avg_vrp_pts=round(M.vrp.mean()*100, 2),
        share_days_iv_above_rv=round((M.vrp > 0).mean()*100, 1), avg_skew25_pts=round(M.skew25.mean()*100, 2),
        share_days_contango=round((M.term > 0).mean()*100, 1),
        corr_ivrank_vs_next_vrp=round(M.iv_rank.corr(M.vrp), 3),
        vrp_by_iv_rank={lab: round(M.vrp[(M.iv_rank >= lo) & (M.iv_rank < hi)].mean()*100, 2) for lab, lo, hi in [("low <0.33", 0, .33), ("mid", .33, .66), ("high >0.66", .66, 1.01)]},
        iv_predicts_rv_corr=round(M.iv30.corr(M.rv_next21), 3), past_rv_predicts_rv_corr=round(M.rv_past21.corr(M.rv_next21), 3))

# ---------------- A. expected move, probability calibration (expire ITM / touch), pinning, PCR, expiry effects
def expiry_study(u):
    S = SPOT[u]; res = {}; cal = []; mv = []; pin = []; pcr = []
    exps = [e for e in monthly_expiries(u) if e <= S.index[-1]]
    for e in exps:
        e = pd.Timestamp(e)
        if e not in S.index: continue
        t0c = S.index[(S.index < e - pd.Timedelta(days=26))]
        if not len(t0c): continue
        t0 = t0c[-1]; ch = chain(u, t0, e)
        if ch.empty or ch.iv.notna().sum() < 10: continue
        F = ch.F.iloc[0]; ST = S.c.loc[e]; path = S.loc[t0:e]
        ce, pe = atm(ch, "CE"), atm(ch, "PE")
        if ce is not None and pe is not None:
            mv.append(dict(e=e, straddle_pct=(ce.px + pe.px) / F, move_pct=abs(ST / S.c.loc[t0] - 1)))
        for _, o in ch[ch.iv.notna() & (ch.delta.abs().between(.03, .97))].iterrows():
            T = o["T"]; s = o.iv; d2 = (np.log(o.F / o.strike) - .5 * s * s * T) / (s * np.sqrt(T))
            p_itm = norm.cdf(d2) if o.type == "CE" else norm.cdf(-d2)
            itm = (ST > o.strike) if o.type == "CE" else (ST < o.strike)
            otm_now = (o.strike > F) if o.type == "CE" else (o.strike < F)
            touched = (path.h.max() >= o.strike) if o.type == "CE" else (path.l.min() <= o.strike)
            cal.append(dict(p_itm=p_itm, itm=itm, otm=otm_now, touched=touched, p_touch=min(1, 2 * p_itm) if otm_now else np.nan))
        # pinning & OI levels 5 trading days before expiry
        t5 = S.index[S.index < e][-5] if (S.index < e).sum() >= 5 else None
        if t5 is not None:
            c5 = chain(u, t5, e)
            if len(c5):
                kc = c5[c5.type == "CE"].sort_values("oi").strike.iloc[-1]; kp = c5[c5.type == "PE"].sort_values("oi").strike.iloc[-1]
                lo, hi = min(kc, kp), max(kc, kp); S5 = S.c.loc[t5]
                ce5 = c5[(c5.type == "CE") & c5.iv.notna()]; pe5 = c5[(c5.type == "PE") & c5.iv.notna()]
                # implied probability of settling between the two OI walls
                def pitm(k, typ, cc):
                    x = cc.iloc[(cc.strike - k).abs().argsort().iloc[0]]; T = x["T"]; s = x.iv
                    d2 = (np.log(x.F / k) - .5 * s * s * T) / (s * np.sqrt(T)); return norm.cdf(d2)
                if len(ce5) and len(pe5):
                    p_in = pitm(lo, "CE", ce5) - pitm(hi, "CE", ce5)
                    pin.append(dict(e=e, inside=lo <= ST <= hi, implied=p_in, width_pct=(hi - lo) / S5))
        # PCR (OI) at entry and forward 20-day return
        ch_all = P[u][P[u].date == t0]; near = ch_all[ch_all.expiry == ch_all.expiry.min()]
        if len(near):
            pcr.append(dict(t=t0, pcr=near[near.type == "PE"].oi.sum() / max(1, near[near.type == "CE"].oi.sum()),
                            f20=S.c.shift(-20).loc[t0] / S.c.loc[t0] - 1))
    C = pd.DataFrame(cal); M_ = pd.DataFrame(mv); PN = pd.DataFrame(pin); PC = pd.DataFrame(pcr).dropna()
    C["b"] = pd.cut(C.p_itm, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1])
    res["calibration_expire_itm"] = {str(k): dict(n=len(g), predicted=round(g.p_itm.mean()*100, 1), actual=round(g.itm.mean()*100, 1)) for k, g in C.groupby("b", observed=True)}
    O = C[C.otm & C.p_touch.notna()].copy(); O["b"] = pd.cut(O.p_touch, [0, .2, .4, .6, .8, 1])
    res["calibration_touch_otm"] = {str(k): dict(n=len(g), predicted=round(g.p_touch.mean()*100, 1), actual=round(g.touched.mean()*100, 1)) for k, g in O.groupby("b", observed=True)}
    res["expected_move"] = dict(expiries=len(M_), avg_straddle_pct=round(M_.straddle_pct.mean()*100, 2), avg_actual_move_pct=round(M_.move_pct.mean()*100, 2),
                                share_move_below_straddle=round((M_.move_pct < M_.straddle_pct).mean()*100, 1))
    res["oi_walls_5d_before_expiry"] = dict(expiries=len(PN), settled_inside=round(PN.inside.mean()*100, 1), options_implied=round(PN.implied.mean()*100, 1), avg_width_pct=round(PN.width_pct.mean()*100, 2))
    PC["q"] = pd.qcut(PC.pcr, 5, labels=["lowest PCR", "2", "3", "4", "highest PCR"])
    res["pcr_vs_next_20d"] = {str(k): dict(n=len(g), avg_pcr=round(g.pcr.mean(), 2), up=round((g.f20 > 0).mean()*100, 1), avg=round(g.f20.mean()*100, 2)) for k, g in PC.groupby("q", observed=True)}
    return res
if not FLAT:
    for u in P: OUT[f"A_expiry_{u}"] = expiry_study(u)

# ---------------- A. what moves an option's price: attribution of daily ATM-option P&L to delta, gamma, vega, theta
def attribution(u):
    p = P[u].sort_values("date"); rows = []
    for e in monthly_expiries(u)[::3]:
        q = PE_[u].get(pd.Timestamp(e), EMPTY)
        if q.empty: continue
        first = q.date.min(); ch = q[q.date == first]; c = atm(ch, "CE")
        if c is None: continue
        s = q[(q.strike == c.strike) & (q.type == "CE")].set_index("date").sort_index()
        s = s[s["T"] * 365 > 2]
        d = pd.DataFrame({"dP": s.px.diff(), "delta": s.delta.shift() * s.F.diff(), "gamma": 0.5 * s.gamma.shift() * s.F.diff() ** 2,
                          "vega": s.vega.shift() * (s.iv.diff() * 100), "theta": s.theta.shift() * s.index.to_series().diff().dt.days}).dropna()
        rows.append(d)
    A = pd.concat(rows); tot = A.dP.var()
    out = {k: round(A[k].var() / tot * 100, 1) for k in ["delta", "gamma", "vega", "theta"]}
    pred = A[["delta", "gamma", "vega", "theta"]].sum(axis=1)
    out["R2_greeks_explain"] = round(1 - ((A.dP - pred) ** 2).mean() / tot, 3); out["days"] = len(A)
    return out
if not FLAT: OUT["A_premium_attribution_NIFTY"] = attribution("NIFTY")

# ---------------- B. strategy engine on real prices
def run_strategy(u, legs_fn, name, cycle="monthly", manage=None):
    S = SPOT[u]; trades = []
    if cycle == "monthly":
        exps = [pd.Timestamp(e) for e in monthly_expiries(u)]
        pairs = []
        for i in range(1, len(exps)):
            t0c = S.index[(S.index > exps[i-1]) & (S.index < exps[i])]
            if len(t0c): pairs.append((t0c[0], exps[i], exps[i+1] if i + 1 < len(exps) else None))
    else:
        ex = sorted(P[u][(P[u].date >= "2019-03-01")].expiry.unique()); ex = [pd.Timestamp(e) for e in ex]
        pairs = []
        for e in ex:
            t0c = S.index[(S.index < e) & (S.index >= e - pd.Timedelta(days=8))]
            if len(t0c) >= 3: pairs.append((t0c[0], e, None))
    p = P[u]
    for t0, e, e2 in pairs:
        if e > S.index[-1] or t0 not in S.index: continue
        ch = chain(u, t0, e); ch2 = chain(u, t0, e2) if e2 is not None else None
        if ch.empty or ch.iv.notna().sum() < 6: continue
        legs = legs_fn(ch, ch2)                 # list of (qty, row, expiry)
        if not legs or any(l[1] is None for l in legs): continue
        entry = sum(q * r.px for q, r, _ in legs)   # >0 = debit paid
        cost = sum(leg_cost(u, t0, r.px, r.delta, q < 0) for q, r, _ in legs)
        days = S.index[(S.index > t0) & (S.index <= e)]
        paths = {}
        for i, (q, r, ex_) in enumerate(legs):
            g = PE_[u].get(pd.Timestamp(ex_)); paths[i] = g[(g.strike == r.strike) & (g.type == r.type)].set_index("date").px
        exit_t, exit_val, managed = e, None, False
        if manage:
            for d in days[:-1]:
                val = sum(q * paths[i].get(d, np.nan) for i, (q, r, ex_) in enumerate(legs))
                if val != val: continue
                pnl_now = val - entry
                if manage(entry, pnl_now): exit_t, exit_val, managed = d, val, True; break
        ST = S.c.loc[e] if e in S.index else S.c[S.index <= e].iloc[-1]
        if exit_val is None:
            exit_val = 0;
            for i, (q, r, ex_) in enumerate(legs):
                if ex_ == e: iv_ = max(0, ST - r.strike) if r.type == "CE" else max(0, r.strike - ST); exit_val += q * iv_; cost += leg_cost(u, e, iv_, 1, False, settle=True) if iv_ > 0 and q > 0 else 0
                else:
                    pv = paths[i].get(exit_t, np.nan)
                    if pv != pv: pv = paths[i][paths[i].index <= exit_t].iloc[-1] if (paths[i].index <= exit_t).any() else r.px
                    exit_val += q * pv; cost += leg_cost(u, e, pv, r.delta, q > 0)
        else:
            cost += sum(leg_cost(u, exit_t, paths[i].get(exit_t, r.px), r.delta, q > 0) for i, (q, r, ex_) in enumerate(legs))
        pnl = exit_val - entry - cost - (FLAT / lot(u, t0) if FLAT else 0)
        F = ch.F.iloc[0]
        widths = capital_of(legs, entry, F)
        iv_entry = MET[u].iv30.get(t0, np.nan); ivr = MET[u].iv_rank.get(t0, np.nan); ive = MET[u].iv30.get(exit_t, np.nan)
        trades.append(dict(t0=t0, e=e, pnl=pnl, cap=widths, ret=pnl / widths, ivr=ivr, d_iv=ive - iv_entry, vix=VIX.get(t0, np.nan),
                           trend=float(S.c.loc[t0] > S.c.rolling(200).mean().loc[t0]), move=ST / S.c.loc[t0] - 1, managed=managed, lot=lot(u, t0)))
    return pd.DataFrame(trades)
def capital_of(legs, entry, F):
    qs = [q for q, r, _ in legs]; shorts = [l for l in legs if l[0] < 0]; longs = [l for l in legs if l[0] > 0]
    if not shorts: return max(entry, 1)                               # pure long premium
    calls_s = [r.strike for q, r, _ in shorts if r.type == "CE"]; puts_s = [r.strike for q, r, _ in shorts if r.type == "PE"]
    calls_l = [r.strike for q, r, _ in longs if r.type == "CE"]; puts_l = [r.strike for q, r, _ in longs if r.type == "PE"]
    if len(set(ex for _, _, ex in legs)) > 1: return max(entry, 1) if entry > 0 else 0.12 * F   # calendar/diagonal
    risk = 0
    if calls_s: risk = max(risk, (max(calls_l) - min(calls_s)) if calls_l and max(calls_l) > min(calls_s) else 0.12 * F)
    if puts_s: risk = max(risk, (max(puts_s) - min(puts_l)) if puts_l and min(puts_l) < max(puts_s) else 0.12 * F)
    return max(risk - max(-entry, 0), 1)
def summarize(T):
    if T.empty: return {}
    w = T[T.pnl > 0]; l = T[T.pnl <= 0]; cum = T.pnl.cumsum(); dd = (cum - cum.cummax()).min()
    reg = {}
    for lab, m in [("IV rank low <0.33", T.ivr < .33), ("IV rank mid", T.ivr.between(.33, .66)), ("IV rank high >0.66", T.ivr > .66),
                   ("uptrend (above 200-DMA)", T.trend == 1), ("downtrend", T.trend == 0)]:
        s = T[m]
        if len(s) >= 8: reg[lab] = dict(n=len(s), pop=round((s.pnl > 0).mean()*100, 0), avg_ret_on_capital=round(s.ret.mean()*100, 2))
    yrs = T.groupby(T.t0.dt.year).pnl.sum()
    return dict(trades=len(T), pop=round((T.pnl > 0).mean()*100, 1), avg_pnl_pts=round(T.pnl.mean(), 1), median_pnl_pts=round(T.pnl.median(), 1),
                avg_win=round(w.pnl.mean(), 1) if len(w) else 0, avg_loss=round(l.pnl.mean(), 1) if len(l) else 0, max_win=round(T.pnl.max(), 1), max_loss=round(T.pnl.min(), 1),
                avg_capital_pts=round(T.cap.mean(), 0), avg_ret_on_capital=round(T.ret.mean()*100, 2), worst_ret=round(T.ret.min()*100, 1),
                sharpe_per_trade=round(T.ret.mean() / T.ret.std(), 2) if T.ret.std() > 0 else None, max_dd_pts=round(dd, 0), total_pts=round(T.pnl.sum(), 0),
                top5_share_of_total=round(T.pnl.nlargest(5).sum() / T.pnl.sum() * 100, 0) if T.pnl.sum() > 0 else None,
                pnl_vs_iv_change_corr=round(T.pnl.corr(T.d_iv), 2), years_positive=f"{(yrs > 0).sum()}/{len(yrs)}",
                OOS_2021_26_avg_ret=round(T[T.t0 >= "2021"].ret.mean()*100, 2), regimes=reg)
def by_delta(ch, typ, d): return pick(ch, typ, d)
def strike_off(ch, typ, ref, pts):
    c = ch[ch.type == typ]
    if c.empty or ref is None: return None
    return c.iloc[(c.strike - (ref.strike + pts)).abs().argsort().iloc[0]]
def gap(u): return 300 if u == "NIFTY" else 700
STRATS = {
 "Long ATM call": lambda u: (lambda ch, c2: [(1, atm(ch, "CE"), ch.expiry.iloc[0])]),
 "Long ATM put": lambda u: (lambda ch, c2: [(1, atm(ch, "PE"), ch.expiry.iloc[0])]),
 "Long 25-delta call": lambda u: (lambda ch, c2: [(1, by_delta(ch, "CE", .25), ch.expiry.iloc[0])]),
 "Bull call spread (ATM / +gap)": lambda u: (lambda ch, c2: [(1, atm(ch, "CE"), ch.expiry.iloc[0]), (-1, strike_off(ch, "CE", atm(ch, "CE"), gap(u)), ch.expiry.iloc[0])]),
 "Bear put spread (ATM / -gap)": lambda u: (lambda ch, c2: [(1, atm(ch, "PE"), ch.expiry.iloc[0]), (-1, strike_off(ch, "PE", atm(ch, "PE"), -gap(u)), ch.expiry.iloc[0])]),
 "Bull put credit spread (25d / -gap)": lambda u: (lambda ch, c2: [(-1, by_delta(ch, "PE", .25), ch.expiry.iloc[0]), (1, strike_off(ch, "PE", by_delta(ch, "PE", .25), -gap(u)), ch.expiry.iloc[0])]),
 "Bear call credit spread (25d / +gap)": lambda u: (lambda ch, c2: [(-1, by_delta(ch, "CE", .25), ch.expiry.iloc[0]), (1, strike_off(ch, "CE", by_delta(ch, "CE", .25), gap(u)), ch.expiry.iloc[0])]),
 "Long straddle (ATM)": lambda u: (lambda ch, c2: [(1, atm(ch, "CE"), ch.expiry.iloc[0]), (1, atm(ch, "PE"), ch.expiry.iloc[0])]),
 "Short straddle (ATM)": lambda u: (lambda ch, c2: [(-1, atm(ch, "CE"), ch.expiry.iloc[0]), (-1, atm(ch, "PE"), ch.expiry.iloc[0])]),
 "Long strangle (25d)": lambda u: (lambda ch, c2: [(1, by_delta(ch, "CE", .25), ch.expiry.iloc[0]), (1, by_delta(ch, "PE", .25), ch.expiry.iloc[0])]),
 "Short strangle (16d)": lambda u: (lambda ch, c2: [(-1, by_delta(ch, "CE", .16), ch.expiry.iloc[0]), (-1, by_delta(ch, "PE", .16), ch.expiry.iloc[0])]),
 "Iron condor (16d short / +-gap wings)": lambda u: (lambda ch, c2: [(-1, by_delta(ch, "CE", .16), ch.expiry.iloc[0]), (1, strike_off(ch, "CE", by_delta(ch, "CE", .16), gap(u)), ch.expiry.iloc[0]),
                                                           (-1, by_delta(ch, "PE", .16), ch.expiry.iloc[0]), (1, strike_off(ch, "PE", by_delta(ch, "PE", .16), -gap(u)), ch.expiry.iloc[0])]),
 "Iron butterfly (ATM short / +-gap wings)": lambda u: (lambda ch, c2: [(-1, atm(ch, "CE"), ch.expiry.iloc[0]), (-1, atm(ch, "PE"), ch.expiry.iloc[0]),
                                                           (1, strike_off(ch, "CE", atm(ch, "CE"), gap(u)), ch.expiry.iloc[0]), (1, strike_off(ch, "PE", atm(ch, "PE"), -gap(u)), ch.expiry.iloc[0])]),
 "Long call butterfly (ATM +-gap)": lambda u: (lambda ch, c2: [(1, strike_off(ch, "CE", atm(ch, "CE"), -gap(u)), ch.expiry.iloc[0]), (-2, atm(ch, "CE"), ch.expiry.iloc[0]),
                                                           (1, strike_off(ch, "CE", atm(ch, "CE"), gap(u)), ch.expiry.iloc[0])]),
 "Calendar (sell near ATM call, buy next-month ATM call)": lambda u: (lambda ch, c2: None if c2 is None or c2.empty else
                                                           [(-1, atm(ch, "CE"), ch.expiry.iloc[0]), (1, strike_off(c2, "CE", atm(ch, "CE"), 0), c2.expiry.iloc[0])]),
 "Diagonal (sell near 30d call, buy next-month ATM call)": lambda u: (lambda ch, c2: None if c2 is None or c2.empty else
                                                           [(-1, by_delta(ch, "CE", .30), ch.expiry.iloc[0]), (1, strike_off(c2, "CE", atm(ch, "CE"), 0), c2.expiry.iloc[0])]),
}
manage_credit = lambda entry, pnl: (pnl >= 0.5 * (-entry)) or (pnl <= -2 * (-entry)) if entry < 0 else False
res = {}; trades_store = {}
for u in ["NIFTY", "BANKNIFTY"]:
    for nm, fn in STRATS.items():
        T = run_strategy(u, fn(u), nm); res[f"{u} monthly | {nm}"] = summarize(T); trades_store[f"{u}|{nm}"] = T
        print(u, nm, {k: v for k, v in res[f"{u} monthly | {nm}"].items() if k != "regimes"}, flush=True)
    for nm in ["Short strangle (16d)", "Iron condor (16d short / +-gap wings)", "Bull put credit spread (25d / -gap)", "Short straddle (ATM)"]:
        T = run_strategy(u, STRATS[nm](u), nm, manage=manage_credit); res[f"{u} monthly | {nm} + 50% target / 2x stop"] = summarize(T)
        print(u, nm, "+manage", {k: v for k, v in res[f"{u} monthly | {nm} + 50% target / 2x stop"].items() if k != "regimes"}, flush=True)
for nm in ["Short strangle (16d)", "Iron condor (16d short / +-gap wings)", "Long straddle (ATM)", "Short straddle (ATM)", "Long ATM call", "Long ATM put", "Bull put credit spread (25d / -gap)"]:
    T = run_strategy("NIFTY", STRATS[nm]("NIFTY"), nm, cycle="weekly"); res[f"NIFTY weekly | {nm}"] = summarize(T)
    print("NIFTY weekly", nm, {k: v for k, v in res[f"NIFTY weekly | {nm}"].items() if k != "regimes"}, flush=True)
OUT["B_strategies"] = res
pd.concat({k: v for k, v in trades_store.items()}).to_csv(_SLR + "research/results/s3_trades%s.csv" % ("_flat" if FLAT else ""))
if not FLAT:
  for u in MET: MET[u].to_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv")
json.dump(OUT, open(_SLR + "research/results/results_s3_options%s.json" % ("_flat200" if FLAT else ""), "w"), indent=1, default=str)
for k in OUT:
    if not k.startswith("B_"): print(k, json.dumps(OUT[k], default=str)[:1500])
