"""Section 3C: futures intelligence on NSE F&O bhavcopies (2016-2026) + futures trading/risk logic (2005-2026)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
D = _SLR + "data/"
def ld(n): return pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")
SPOT = {"NIFTY": ld("NIFTY"), "BANKNIFTY": ld("BANK")}
FU = pd.read_parquet(D + "futs.parquet"); FU = FU[FU.close > 0]
OUT = {}

def continuous(sym, inst):
    """near-month continuous futures: roll to next contract 2 trading days before expiry; returns use the same contract day-to-day."""
    f = FU[(FU.sym == sym) & (FU.inst == inst)].copy()
    if f.empty: return None
    dates = sorted(f.date.unique()); rows = []
    piv = f.pivot_table(index="date", columns="expiry", values="close"); oi = f.groupby("date").oi.sum()
    exps = sorted(piv.columns)
    prev_c, prev_px = None, None
    for i, t in enumerate(piv.index):
        live = [e for e in exps if e >= t and piv.at[t, e] == piv.at[t, e]]
        if not live: continue
        near = live[0]
        bdays_to_exp = ((piv.index > t) & (piv.index <= near)).sum()
        cur = live[1] if (bdays_to_exp < 2 and len(live) > 1) else near
        ret = np.nan
        if prev_c is not None and prev_c in piv.columns:
            p_prev = piv[prev_c].iloc[i-1] if i > 0 else np.nan; p_now = piv.at[t, prev_c]
            if p_prev == p_prev and p_now == p_now and p_prev > 0: ret = p_now / p_prev - 1
        rows.append(dict(date=t, contract=cur, px=piv.at[t, cur], ret=ret, oi=oi.get(t, np.nan),
                         near=near, near_px=piv.at[t, near], next_px=piv.at[t, live[1]] if len(live) > 1 else np.nan, next_exp=live[1] if len(live) > 1 else None))
        prev_c = cur
    C = pd.DataFrame(rows).set_index("date"); C["ret"] = C.ret.fillna(0); C["cum"] = (1 + C.ret).cumprod()
    return C

# ---------- C1 basis & cost of carry, and does basis predict returns?
for u in ["NIFTY", "BANKNIFTY"]:
    C = continuous(u, "FUTIDX"); S = SPOT[u].c.reindex(C.index)
    T = ((pd.to_datetime(C.near) - C.index.to_series()).dt.days.clip(lower=1)) / 365
    basis = np.log(C.near_px / S) / T
    ok = T * 365 >= 7
    b = basis[ok]
    fwd5 = S.shift(-5) / S - 1; fwd20 = S.shift(-20) / S - 1
    z = (b - b.rolling(60).mean()) / b.rolling(60).std()
    q = pd.qcut(z.dropna(), 5, labels=["cheapest basis", "2", "3", "4", "richest basis"])
    cal = (np.log(C.next_px / C.near_px) / ((pd.to_datetime(C.next_exp) - pd.to_datetime(C.near)).dt.days / 365)).replace([np.inf, -np.inf], np.nan)
    OUT[f"C1_basis_{u}"] = dict(days=int(ok.sum()), avg_annual_carry_pct=round(b.mean()*100, 2), median=round(b.median()*100, 2),
        share_days_backwardation=round((b < 0).mean()*100, 1), avg_calendar_spread_annual_pct=round(cal.mean()*100, 2),
        by_basis_z={str(k): dict(n=len(g), up5=round((fwd5.reindex(g.index) > 0).mean()*100, 1), avg20=round(fwd20.reindex(g.index).mean()*100, 2)) for k, g in z.dropna().groupby(q)},
        basis_vs_next_month_return_corr=round(b.corr(fwd20), 3))

# ---------- C2 rollover %: OI share in next contract 3 trading days before expiry -> next month's return
roll = []
for (sym, inst), f in FU.groupby(["sym", "inst"]):
    exps = sorted(f.expiry.unique())
    days = sorted(f.date.unique())
    for i, e in enumerate(exps[:-1]):
        before = [d for d in days if d < e]
        if len(before) < 3: continue
        t = before[-3]; g = f[f.date == t]
        near = g[g.expiry == e].oi.sum(); nxt = g[g.expiry == exps[i + 1]].oi.sum()
        p0 = g[g.expiry == exps[i + 1]].close; p1 = f[(f.expiry == exps[i + 1])].sort_values("date").close
        if near + nxt <= 0 or p0.empty or p1.empty: continue
        roll.append(dict(sym=sym, inst=inst, e=e, roll=nxt / (near + nxt), ret_next=p1.iloc[-1] / p0.iloc[0] - 1))
R = pd.DataFrame(roll)
for inst in ["FUTIDX", "FUTSTK"]:
    r = R[R.inst == inst].copy()
    r["dev"] = r.roll - r.groupby("sym").roll.transform(lambda x: x.rolling(6, min_periods=3).mean().shift())
    r = r.dropna(); r["q"] = pd.qcut(r.dev, 3, labels=["low rollover", "normal", "high rollover"])
    OUT[f"C2_rollover_{inst}"] = dict(n=len(r), avg_rollover=round(r.roll.mean()*100, 1),
        by_rollover={str(k): dict(n=len(g), up=round((g.ret_next > 0).mean()*100, 1), avg=round(g.ret_next.mean()*100, 2)) for k, g in r.groupby("q", observed=True)})

# ---------- C3 OI-price combinations (long build-up etc.) -> forward returns (index futures and pooled stock futures)
def oi_price(sym, inst):
    C = continuous(sym, inst)
    if C is None or len(C) < 300: return None
    dP = C.ret; dOI = C.oi.pct_change()
    lab = np.select([(dP > 0) & (dOI > 0), (dP > 0) & (dOI < 0), (dP < 0) & (dOI > 0), (dP < 0) & (dOI < 0)],
                    ["Long build-up (price up, OI up)", "Short covering (price up, OI down)", "Short build-up (price down, OI up)", "Long unwinding (price down, OI down)"], "flat")
    cum = C.cum; f5 = cum.shift(-5) / cum - 1; f20 = cum.shift(-20) / cum - 1
    # strong versions: OI change in top 20% of its own history
    strong = dOI.abs() > dOI.abs().rolling(250, min_periods=60).quantile(0.8)
    return pd.DataFrame({"lab": lab, "f5": f5, "f20": f20, "strong": strong}).dropna()
for inst, syms in [("FUTIDX", ["NIFTY", "BANKNIFTY"]), ("FUTSTK", sorted(FU[FU.inst == "FUTSTK"].sym.unique()))]:
    parts = [x for x in (oi_price(s, inst) for s in syms) if x is not None]
    A = pd.concat(parts); base = dict(up5=round((A.f5 > 0).mean()*100, 1), avg5=round(A.f5.mean()*100, 3))
    tab = {}
    for k, g in A.groupby("lab"):
        if k == "flat": continue
        gs = g[g.strong]
        tab[k] = dict(n=len(g), up5=round((g.f5 > 0).mean()*100, 1), avg5=round(g.f5.mean()*100, 3), avg20=round(g.f20.mean()*100, 2),
                      strong_n=len(gs), strong_up5=round((gs.f5 > 0).mean()*100, 1), strong_avg5=round(gs.f5.mean()*100, 3))
    OUT[f"C3_oi_price_{inst}"] = dict(symbols=len(parts), base=base, combos=tab)

# ---------- C4 expiry effects on Nifty
S = SPOT["NIFTY"]; r = S.c.pct_change()
exps = sorted(pd.to_datetime(FU[(FU.inst == "FUTIDX") & (FU.sym == "NIFTY")].expiry.unique()))
exps = [e for e in exps if e in S.index]
is_exp = r.index.isin(exps); wk = pd.Series(False, index=r.index)
for e in exps: wk[(r.index <= e) & (r.index > e - pd.Timedelta(days=7))] = True
rr = r[r.index >= "2016"]
OUT["C4_expiry_effects_NIFTY"] = {lab: dict(days=int(m.sum()), avg_ret=round(rr[m].mean()*100, 3), avg_abs_ret=round(rr[m].abs().mean()*100, 3), up=round((rr[m] > 0).mean()*100, 1))
    for lab, m in [("monthly expiry day", is_exp[r.index >= "2016"]), ("expiry week (excl. day)", (wk & ~is_exp)[r.index >= "2016"]), ("other days", (~wk)[r.index >= "2016"])]}

# ---------- C5 futures trading logic: trend + stops + volatility sizing (Nifty & Bank Nifty, 2005-2026, futures carry & costs)
def ctrl(u, use_stop, use_vol, use_trend=True):
    df = SPOT[u]; c = df.c; h, l = df.h, df.l
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1); atr = tr.rolling(20).mean()
    s200, s50, m12 = c.rolling(200).mean(), c.rolling(50).mean(), c / c.shift(252) - 1
    A = pd.Series(np.nan, index=c.index); A[(c > s200*1.02) & (m12 > 0)] = 1; A[(c < s200*0.98) | (m12 < 0)] = 0; A = A.ffill().fillna(0)
    F = pd.Series(np.nan, index=c.index); F[(A == 1) & (c > s50*1.01)] = 1; F[(A == 0) | (c < s50*0.99)] = 0; F = F.ffill().fillna(0)
    if not use_trend: F = pd.Series(1.0, index=c.index)
    pos = np.zeros(len(c)); inpos = False; peak = 0; stopped_until = None
    for i in range(len(c)):
        sig = F.iloc[i] == 1
        if inpos:
            peak = max(peak, c.iloc[i])
            if not sig or (use_stop and c.iloc[i] < peak - 3 * atr.iloc[i]):
                inpos = False; stopped_until = (sig and use_stop)
        else:
            if sig and not stopped_until: inpos, peak = True, c.iloc[i]
            if not sig: stopped_until = False
            elif stopped_until and c.iloc[i] >= c.iloc[max(0, i-20):i].max(): inpos, peak, stopped_until = True, c.iloc[i], False
        pos[i] = 1.0 if inpos else 0.0
    pos = pd.Series(pos, index=c.index)
    if use_vol:
        rv = np.log(c).diff().ewm(alpha=0.06).std() * np.sqrt(252); pos = pos * (0.14 / rv).clip(upper=1.5)
    held = pos.shift(1).fillna(0); dr = c.pct_change().fillna(0); dt = 1 / 252
    turn = held.diff().abs().fillna(0)
    ret = held * (dr - 0.052 * dt) + 0.06 * dt - turn * 0.0007
    ret = ret[ret.index >= "2005"]; e = (1 + ret).cumprod(); yrs = len(ret) / 252
    mon = (1 + ret).resample("ME").prod() - 1
    return dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1), Sharpe=round(ret.mean()/ret.std()*np.sqrt(252), 2),
                worst_month=round(mon.min()*100, 1), avg_exposure=round(held[held.index >= "2005"].mean(), 2))
for u in ["NIFTY", "BANKNIFTY"]:
    OUT[f"C5_futures_logic_{u}"] = {
        "Always long 1x": ctrl(u, False, False, use_trend=False), "Always long, volatility-sized (14% target)": ctrl(u, False, True, use_trend=False),
        "F1 trend": ctrl(u, False, False), "F1 + 3xATR trailing stop": ctrl(u, True, False),
        "F1 + volatility sizing": ctrl(u, False, True), "F1 + stop + volatility sizing": ctrl(u, True, True)}
json.dump(OUT, open(_SLR + "research/results/results_s3_futures.json", "w"), indent=1, default=str)
print(json.dumps(OUT, indent=1, default=str))
