"""Long-horizon multi-asset strategy lab: NSE indices, sector rotation, gold (MCX proxy), crypto.
All signals use data up to close t; positions are applied from t+1 (no look-ahead)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import numpy as np, pandas as pd, json, math
D = _SLR + "data/"
CAPITAL = 1_000_000          # Rs 10 lakh notional
FIXED = 35                   # user's Rs 35 per order
CASH_YIELD = 0.06            # liquid fund, INR
OUT = {}

def load(n):
    df = pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")
    return df["c"].astype(float)

def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    p = k / n; d = 1 + z*z/n; c = p + z*z/(2*n); h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))
    return ((c-h)/d, (c+h)/d)

def run(px, pos, cost_side, cash_yield=CASH_YIELD, ppy=252, mult=1.0):
    """px: price series, pos: target weight decided at close t (0..1). Returns daily equity, trades."""
    pos = pos.reindex(px.index).fillna(0)
    held = pos.shift(1).fillna(0)                         # trade at next bar
    r = px.pct_change().fillna(0)
    cash_r = (1 + cash_yield) ** (1/ppy) - 1
    turn = held.diff().abs().fillna(held.abs())
    cost = turn * (cost_side*mult) + (turn > 0) * (FIXED*mult / CAPITAL)
    ret = held * r + (1 - held) * cash_r - cost
    eq = (1 + ret).cumprod()
    # trade list (entries/exits on held)
    trades = []; inpos = False
    for t, h in held.items():
        if h > 0 and not inpos: inpos, e = True, t
        elif h == 0 and inpos:
            inpos = False; trades.append((e, t, eq.loc[t] / eq.shift(1).loc[e] - 1 if e != eq.index[0] else eq.loc[t]-1))
    if inpos: trades.append((e, held.index[-1], eq.iloc[-1] / eq.shift(1).loc[e] - 1))
    return eq, ret, trades, held

def stats(eq, ret, trades=None, held=None, ppy=252):
    yrs = len(ret) / ppy
    cagr = eq.iloc[-1] ** (1/yrs) - 1
    dd = (eq / eq.cummax() - 1).min()
    sh = ret.mean() / ret.std() * math.sqrt(ppy) if ret.std() > 0 else np.nan
    s = dict(CAGR=round(cagr*100, 2), MaxDD=round(dd*100, 1), Sharpe=round(sh, 2), Calmar=round(cagr/abs(dd), 2) if dd < 0 else None)
    if held is not None: s["TimeInMkt%"] = round(held.gt(0).mean()*100, 0)
    if trades is not None and len(trades):
        rr = np.array([t[2] for t in trades]); w = rr[rr > 0]; l = rr[rr <= 0]
        lo, hi = wilson(len(w), len(rr))
        s.update(Trades=len(rr), HitRate=round(len(w)/len(rr)*100, 1), HitCI=f"{lo*100:.0f}-{hi*100:.0f}%",
                 AvgWin=round(w.mean()*100, 2) if len(w) else 0, AvgLoss=round(l.mean()*100, 2) if len(l) else 0,
                 Payoff=round(w.mean()/abs(l.mean()), 2) if len(w) and len(l) else None,
                 ExpectancyPct=round(rr.mean()*100, 2))
    return s

def period(eq, ret, a, b, ppy=252):
    m = (ret.index >= a) & (ret.index <= b)
    r = ret[m]; e = (1 + r).cumprod()
    return stats(e, r, ppy=ppy)

def trend_pos(px, n=200, mom=252, buffer=0.0):
    sma = px.rolling(n).mean(); m = px / px.shift(mom) - 1
    pos = pd.Series(np.nan, index=px.index)
    pos[(px > sma*(1+buffer)) & (m > 0)] = 1
    pos[(px < sma*(1-buffer)) | (m < 0)] = 0
    return pos.ffill().fillna(0)

# ---------------------------------------------------------------- 1. Nifty: direction base rates & random-walk
nifty = load("NIFTY"); vix = load("VIX")
lr = np.log(nifty).diff().dropna()
OUT["data"] = {"nifty": [str(nifty.index[0].date()), str(nifty.index[-1].date()), len(nifty)],
               "vix": [str(vix.index[0].date()), str(vix.index[-1].date()), len(vix)]}
sma200 = nifty.rolling(200).mean()
hz = {}
for h in [1, 5, 20, 60, 90, 126, 252]:
    fwd = (nifty.shift(-h) / nifty - 1).dropna()
    up = fwd.gt(0)
    above = (nifty > sma200).reindex(fwd.index) & sma200.reindex(fwd.index).notna()
    below = (nifty <= sma200).reindex(fwd.index) & sma200.reindex(fwd.index).notna()
    hz[h] = dict(PctUp_all=round(up.mean()*100, 1), PctUp_above200=round(up[above].mean()*100, 1),
                 PctUp_below200=round(up[below].mean()*100, 1),
                 Median=round(fwd.median()*100, 2), Worst=round(fwd.min()*100, 1), Best=round(fwd.max()*100, 1))
OUT["horizon_hit_rates"] = hz
# variance ratio: VR(q)=Var(q-period)/ (q*Var(1-period)); >1 trending, <1 mean-reverting
vr = {}
for q in [5, 20, 60, 126, 252]:
    rq = lr.rolling(q).sum()[q-1::q]                    # non-overlapping
    vr[q] = round(rq.var() / (q * lr.var()), 3)
OUT["variance_ratio"] = vr
# 60-day window phases: first 10 vs middle vs last 10 trading days (non-overlapping 60-day blocks)
blk = []
arr = lr.values
for s in range(0, len(arr) - 60, 60):
    b = arr[s:s+60]; blk.append((b[:10].sum(), b[10:50].sum(), b[50:].sum(), b.sum()))
blk = np.array(blk)
OUT["window60_phases"] = dict(blocks=len(blk),
    first10=dict(mean=round(blk[:,0].mean()*100,2), up=round((blk[:,0]>0).mean()*100,1), sd=round(blk[:,0].std()*100,2)),
    middle40=dict(mean=round(blk[:,1].mean()*100/4,2), up=round((blk[:,1]>0).mean()*100,1)),
    last10=dict(mean=round(blk[:,2].mean()*100,2), up=round((blk[:,2]>0).mean()*100,1), sd=round(blk[:,2].std()*100,2)),
    corr_first10_vs_rest=round(np.corrcoef(blk[:,0], blk[:,1]+blk[:,2])[0,1], 3))
# month phase (calendar): trading day 1-10 vs last 10
dfm = pd.DataFrame({"r": nifty.pct_change()}).dropna()
g = dfm.groupby(dfm.index.to_period("M"))
dfm["td"] = g.cumcount() + 1; dfm["tdr"] = g["r"].transform("count") - dfm["td"] + 1
dfm["phase"] = np.select([dfm.td <= 10, dfm.tdr <= 10], ["first10", "last10"], "middle")
OUT["month_phase_daily"] = {k: dict(meanbp=round(v.mean()*1e4, 1), up=round((v > 0).mean()*100, 1), n=len(v))
                            for k, v in dfm.groupby("phase")["r"]}
# Nov-Dec seasonality
mr = nifty.resample("ME").last().pct_change().dropna()
OUT["month_of_year"] = {int(m): dict(avg=round(v.mean()*100, 2), up=round((v > 0).mean()*100, 0), n=len(v))
                        for m, v in mr.groupby(mr.index.month)}

# ---------------------------------------------------------------- 2. Strategies
EQ_COST, FUT_COST, CRY_COST = 0.0015, 0.0005, 0.0010
res = {}; curves = {}
eq, rt, tr, hd = run(nifty, pd.Series(1.0, index=nifty.index), EQ_COST)
res["Nifty buy & hold"] = stats(eq, rt, tr, hd); curves["Nifty buy & hold"] = eq
for n in [150, 200, 250]:
    for mom in [126, 252]:
        p = trend_pos(nifty, n, mom, 0.02)
        eq, rt, tr, hd = run(nifty, p, EQ_COST)
        key = f"A Nifty trend {n}DMA+{mom//21}m mom"
        res[key] = stats(eq, rt, tr, hd)
        if n == 200 and mom == 252:
            curves["A Nifty trend (200DMA+12m)"] = eq; A_ret = rt
            res[key]["IS_2000_14"] = period(eq, rt, "2000", "2014-12-31"); res[key]["OOS_2015_26"] = period(eq, rt, "2015", "2026-12-31")
            eq2, rt2, tr2, hd2 = run(nifty, p, EQ_COST, mult=2.0); res[key + " @2x cost"] = stats(eq2, rt2, tr2, hd2)
            eqf, rtf, trf, hdf = run(nifty, p, FUT_COST); res[key + " via futures cost"] = stats(eqf, rtf, trf, hdf)
bh_is = period(curves["Nifty buy & hold"], run(nifty, pd.Series(1.0, index=nifty.index), EQ_COST)[1], "2000", "2014-12-31")
bh_oos = period(curves["Nifty buy & hold"], run(nifty, pd.Series(1.0, index=nifty.index), EQ_COST)[1], "2015", "2026-12-31")
res["Nifty buy & hold"]["IS_2000_14"] = bh_is; res["Nifty buy & hold"]["OOS_2015_26"] = bh_oos

# D: VIX panic sleeve -> event study + strategy (enter 5 sessions after spike, hold 60 sessions)
v5 = vix / vix.shift(5) - 1
spike = v5 > 0.5
ev = []; last = None
for t in spike[spike].index:
    if last is None or (t - last).days > 60:
        ev.append(t); last = t
evs = []
for t in ev:
    i = nifty.index.get_indexer([t], method="ffill")[0]
    row = {"date": str(t.date())}
    for h in [5, 10, 20, 60, 90]:
        if i + h < len(nifty): row[f"r{h}"] = round((nifty.iloc[i+h] / nifty.iloc[i] - 1)*100, 2)
    j = i + 5
    if j + 60 < len(nifty): row["enter_d5_hold60"] = round((nifty.iloc[j+60] / nifty.iloc[j] - 1)*100, 2)
    evs.append(row)
E = pd.DataFrame(evs)
summ = {}
for c in [c for c in E.columns if c != "date"]:
    x = E[c].dropna(); lo, hi = wilson((x > 0).sum(), len(x))
    summ[c] = dict(n=len(x), up=round((x > 0).mean()*100, 0), CI=f"{lo*100:.0f}-{hi*100:.0f}%", mean=round(x.mean(), 2), worst=round(x.min(), 1))
OUT["vix_spike_events"] = dict(summary=summ, events=evs)

# B: sector momentum rotation (monthly, top 3 by 6m-ex-1m return, only when Nifty trend on)
secs = ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]
S = pd.concat({s: load(s) for s in secs}, axis=1).reindex(nifty.index).ffill()
OUT["sector_start"] = {s: str(S[s].first_valid_index().date()) for s in secs}
def rotation(topk=3, look=126, skip=21, filt=True, mult=1.0):
    me = S.resample("ME").last().index
    me = [S.index[S.index.get_indexer([d], method="ffill")[0]] for d in me]
    score = S.shift(skip) / S.shift(look) - 1
    on = trend_pos(nifty, 200, 252, 0.02)
    W = pd.DataFrame(0.0, index=S.index, columns=secs); cur = pd.Series(0.0, index=secs)
    for d in S.index:
        if d in me:
            sc = score.loc[d].dropna()
            cur = pd.Series(0.0, index=secs)
            if len(sc) >= 5 and (not filt or on.loc[d] == 1):
                cur[sc.nlargest(topk).index] = 1.0/topk
        W.loc[d] = cur
    held = W.shift(1).fillna(0); r = S.pct_change().fillna(0)
    cash_r = (1+CASH_YIELD)**(1/252)-1
    turn = held.diff().abs().sum(axis=1).fillna(0)
    ntr = (held.diff().abs() > 1e-9).sum(axis=1).fillna(0)
    ret = (held*r).sum(axis=1) + (1-held.sum(axis=1))*cash_r - turn*EQ_COST*mult - ntr*FIXED*mult/CAPITAL
    start = S.dropna(thresh=5).index[look+5]
    ret = ret[ret.index >= start]; eq = (1+ret).cumprod()
    return eq, ret, held.loc[ret.index]
for k in [2, 3, 4]:
    for look in [126, 252]:
        eq, rt, hd = rotation(k, look)
        s = stats(eq, rt); s["TimeInMkt%"] = round(hd.sum(axis=1).gt(0).mean()*100, 0)
        res[f"B Sector rotation top{k} {look//21}m"] = s
        if k == 3 and look == 126:
            curves["B Sector rotation (top3, 6m)"] = eq; B_ret = rt
            res[f"B Sector rotation top{k} {look//21}m"]["IS"] = period(eq, rt, "2000", "2014-12-31")
            res[f"B Sector rotation top{k} {look//21}m"]["OOS_2015_26"] = period(eq, rt, "2015", "2026-12-31")
eq, rt, hd = rotation(3, 126, filt=False); res["B Sector rotation top3 6m NO trend filter"] = stats(eq, rt)
eq, rt, hd = rotation(3, 126, mult=2.0); res["B Sector rotation top3 6m @2x cost"] = stats(eq, rt)

# C: Gold (GOLDBEES = MCX gold proxy) trend
gold = load("GOLDBEES")
gold = gold[gold.index >= "2015-01-01"]   # Upstox has no GOLDBEES bars for 2011-2014
# remove obvious split jump (GOLDBEES 1:100 split 2019?) by detecting >40% single-day moves
jr = gold.pct_change()
for t in jr[jr.abs() > 0.4].index:
    f = gold.loc[t] / gold.shift(1).loc[t]; gold.loc[:gold.index[gold.index.get_loc(t)-1]] *= f
eq, rt, tr, hd = run(gold, pd.Series(1.0, index=gold.index), EQ_COST); res["Gold (GOLDBEES) buy & hold"] = stats(eq, rt, tr, hd); curves["Gold buy & hold"] = eq
for n in [150, 200, 250]:
    p = trend_pos(gold, n, 126, 0.02); eq, rt, tr, hd = run(gold, p, EQ_COST)
    res[f"C Gold trend {n}DMA+6m"] = stats(eq, rt, tr, hd)
    if n == 200: curves["C Gold trend (200DMA+6m)"] = eq; C_ret = rt
OUT["gold_split_fixes"] = [str(t.date()) for t in jr[jr.abs() > 0.4].index]

# MCX live contract check vs GOLDBEES
try:
    mg = load("MCXGOLD"); both = pd.concat([mg.pct_change(), gold.pct_change()], axis=1).dropna()
    OUT["mcx_gold_vs_goldbees"] = dict(days=len(both), corr=round(both.corr().iloc[0, 1], 3), first=str(mg.index[0].date()))
except Exception as e: OUT["mcx_gold_vs_goldbees"] = str(e)
try:
    sb = load("SILVERBEES"); OUT["silverbees"] = [str(sb.index[0].date()), len(sb)]
    eq, rt, tr, hd = run(sb, pd.Series(1.0, index=sb.index), EQ_COST); res["Silver (SILVERBEES) buy & hold"] = stats(eq, rt, tr, hd)
    p = trend_pos(sb, 200, 126, 0.02); eq, rt, tr, hd = run(sb, p, EQ_COST); res["C2 Silver trend 200DMA+6m"] = stats(eq, rt, tr, hd)
except Exception as e: OUT["silverbees"] = str(e)

# Crypto: BTC weekly 40-week SMA (~200d) trend
btc_c = [float(x) for x in open(D + "btc_weekly_closes.txt").read().split()]
btc = pd.Series(btc_c, index=pd.date_range("2017-08-14", periods=len(btc_c), freq="7D"))
eq, rt, tr, hd = run(btc, pd.Series(1.0, index=btc.index), CRY_COST, cash_yield=0.0, ppy=52); res["BTC buy & hold (weekly)"] = stats(eq, rt, tr, hd, ppy=52)
for n in [30, 40, 50]:
    sma = btc.rolling(n).mean(); p = (btc > sma).astype(float); p[sma.isna()] = 0
    eq, rt, tr, hd = run(btc, p, CRY_COST, cash_yield=0.0, ppy=52); res[f"X BTC trend {n}-week SMA"] = stats(eq, rt, tr, hd, ppy=52)
    if n == 40:
        res[f"X BTC trend {n}-week SMA"]["IS_2017_21"] = period(eq, rt, "2017", "2021-12-31", ppy=52)
        res[f"X BTC trend {n}-week SMA"]["OOS_2022_26"] = period(eq, rt, "2022", "2026-12-31", ppy=52)
        btc_eq = eq
res["BTC buy & hold (weekly)"]["IS_2017_21"] = period(*run(btc, pd.Series(1.0, index=btc.index), CRY_COST, 0.0, 52)[:2], "2017", "2021-12-31", ppy=52)
res["BTC buy & hold (weekly)"]["OOS_2022_26"] = period(*run(btc, pd.Series(1.0, index=btc.index), CRY_COST, 0.0, 52)[:2], "2022", "2026-12-31", ppy=52)
curves["X BTC trend (40w)"] = btc_eq

# ---------------------------------------------------------------- 3. Bundle (INR sleeves), monthly rebalanced weights
R = pd.concat({"A": A_ret, "B": B_ret, "C": C_ret}, axis=1).dropna()
bund = 0.45*R.A + 0.30*R.B + 0.25*R.C
beq = (1+bund).cumprod(); res["BUNDLE 45% A + 30% B + 25% Gold-trend"] = stats(beq, bund)
res["BUNDLE 45% A + 30% B + 25% Gold-trend"]["OOS_2015_26"] = period(beq, bund, "2015", "2026-12-31")
bh = nifty.pct_change().reindex(R.index).fillna(0); res["Nifty B&H same window as bundle"] = stats((1+bh).cumprod(), bh); OUT["bundle_window"]=[str(R.index[0].date()),str(R.index[-1].date())]
for nm,col in [("A alone",R.A),("B alone",R.B),("C alone",R.C)]: res[nm+" same window"]=stats((1+col).cumprod(),col)
curves["BUNDLE"] = beq
OUT["bundle_corr"] = R.corr().round(2).to_dict()
# block bootstrap of bundle monthly returns: distribution of 10y max DD and CAGR
mret = (1+bund).resample("ME").prod()-1; rng = np.random.default_rng(7); dds = []; cg = []
for _ in range(10000):
    idx = []
    while len(idx) < 120:
        s = rng.integers(0, len(mret)-6); idx += list(range(s, s+6))
    x = mret.values[idx[:120]]; e = np.cumprod(1+x); dds.append((e/np.maximum.accumulate(e)-1).min()); cg.append(e[-1]**(1/10)-1)
OUT["bundle_montecarlo_10y"] = dict(maxDD_median=round(np.median(dds)*100, 1), maxDD_p95=round(np.percentile(dds, 5)*100, 1),
                                    CAGR_p5=round(np.percentile(cg, 5)*100, 1), CAGR_median=round(np.median(cg)*100, 1),
                                    prob_CAGR_below_0=round(np.mean(np.array(cg) < 0)*100, 1))
# yearly returns table
yr = pd.DataFrame({k: (v.resample("YE").last().pct_change() if True else None) for k, v in
                   {"Nifty B&H": curves["Nifty buy & hold"], "A trend": curves["A Nifty trend (200DMA+12m)"],
                    "B rotation": curves["B Sector rotation (top3, 6m)"], "Gold trend": curves["C Gold trend (200DMA+6m)"],
                    "Bundle": beq}.items()})
OUT["yearly"] = {str(i.year): {k: (None if pd.isna(v) else round(v*100, 1)) for k, v in r.items()} for i, r in yr.iterrows()}
OUT["results"] = res
# current signals (as of last close)
OUT["now"] = dict(nifty=round(nifty.iloc[-1], 1), nifty_sma200=round(sma200.iloc[-1], 1), nifty_12m=round((nifty.iloc[-1]/nifty.iloc[-253]-1)*100, 1),
                  A_signal=int(trend_pos(nifty, 200, 252, 0.02).iloc[-1]), vix=round(vix.iloc[-1], 2), vix_5d_chg=round(v5.iloc[-1]*100, 1),
                  gold_signal=int(trend_pos(gold, 200, 126, 0.02).iloc[-1]),
                  btc=btc.iloc[-1], btc_40w=round(btc.rolling(40).mean().iloc[-1]), sector_top3=list((S.shift(21)/S.shift(126)-1).iloc[-1].nlargest(3).index),
                  sector_scores={k: round(v*100, 1) for k, v in (S.shift(21)/S.shift(126)-1).iloc[-1].sort_values(ascending=False).items()})
# downsampled curves for charting
OUT["curves"] = {k: {str(d.date()): round(float(v), 4) for d, v in c.resample("ME").last().dropna().items()} for k, c in curves.items()}
json.dump(OUT, open(D + "../results.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in OUT.items() if k not in ("curves", "yearly")}, indent=1, default=str))
