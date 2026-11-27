"""Round 2: faster exits for the Nifty trend sleeve, applied to sector rotation and the bundle; ETH + BTC/ETH rotation.
Variants are fixed in advance. The winner is picked on 2000-2014 Sharpe only, then judged on 2015-2026."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import numpy as np, pandas as pd, json, math
D = _SLR + "data/"
CAPITAL, FIXED, CASH = 1_000_000, 35, 0.06
EQ, CRY = 0.0015, 0.0010

def load(n): return pd.read_csv(D + n + ".csv", parse_dates=["t"], index_col="t")["c"].astype(float)
def wilson(k, n, z=1.96):
    if n == 0: return (np.nan, np.nan)
    p = k/n; d = 1+z*z/n; c = p+z*z/(2*n); h = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)); return ((c-h)/d, (c+h)/d)

def run_w(R, W, cost, cash=CASH, ppy=252, mult=1.0):
    """R: DataFrame of asset returns, W: target weights decided at close t (applied t+1)."""
    W = W.reindex(R.index).fillna(0); H = W.shift(1).fillna(0)
    turn = H.diff().abs().fillna(H.abs()); ntr = (turn > 1e-9).sum(axis=1)
    cr = (1+cash)**(1/ppy)-1
    ret = (H*R).sum(axis=1) + (1-H.sum(axis=1))*cr - turn.sum(axis=1)*cost*mult - ntr*FIXED*mult/CAPITAL
    return ret, H

def trades_from(ret, H):
    inpos = H.sum(axis=1) > 0; out = []; s = None
    for t, v in inpos.items():
        if v and s is None: s = t
        elif not v and s is not None:
            out.append(float((1+ret.loc[s:t]).prod()-1)); s = None
    if s is not None: out.append(float((1+ret.loc[s:]).prod()-1))
    return np.array(out)

def st(ret, H=None, ppy=252, a=None, b=None):
    if a: ret = ret[(ret.index >= a) & (ret.index <= b)]; H = None if H is None else H.loc[ret.index]
    eq = (1+ret).cumprod(); yrs = len(ret)/ppy
    cagr = eq.iloc[-1]**(1/yrs)-1; dd = (eq/eq.cummax()-1).min(); sh = ret.mean()/ret.std()*math.sqrt(ppy)
    s = dict(CAGR=round(cagr*100, 2), MaxDD=round(dd*100, 1), Sharpe=round(sh, 2))
    if H is not None:
        tr = trades_from(ret, H); s["TimeInMkt"] = round((H.sum(axis=1) > 0).mean()*100)
        if len(tr) > 1:
            w = tr[tr > 0]; l = tr[tr <= 0]; lo, hi = wilson(len(w), len(tr))
            s.update(Trades=len(tr), Win=round(len(w)/len(tr)*100, 1), WinCI=f"{lo*100:.0f}-{hi*100:.0f}%",
                     Payoff=round(w.mean()/abs(l.mean()), 2) if len(w) and len(l) else None)
    return s

def full(ret, H=None, ppy=252, split=("2014-12-31", "2015-01-01")):
    return dict(all=st(ret, H, ppy), IS=st(ret, H, ppy, "1900", split[0]), OOS=st(ret, H, ppy, split[1], "2100"))

nifty = load("NIFTY"); vix = load("VIX").reindex(nifty.index).ffill()
Rn = nifty.pct_change().fillna(0).to_frame("N")
sma200 = nifty.rolling(200).mean(); sma50 = nifty.rolling(50).mean(); sma100 = nifty.rolling(100).mean()
m12 = nifty/nifty.shift(252)-1; m6 = nifty/nifty.shift(126)-1
hi20 = nifty.rolling(20).max()
rv20 = nifty.pct_change().rolling(20).std()*math.sqrt(252)

def hyst(on, off):
    p = pd.Series(np.nan, index=nifty.index); p[on] = 1; p[off] = 0; return p.ffill().fillna(0)

A = hyst((nifty > sma200*1.02) & (m12 > 0), (nifty < sma200*0.98) | (m12 < 0))   # baseline
V = {}
V["A0 baseline: 200-DMA + 12m momentum"] = A
# F1 dual speed: also exit on a close below the 50-DMA, re-enter above it while A is on
V["F1 A + exit below 50-DMA"] = hyst((A == 1) & (nifty > sma50*1.01), (A == 0) | (nifty < sma50*0.99))
# F2 trailing stop 8% from highest close since entry; re-enter on a new 20-day high while A is on
p = np.zeros(len(nifty)); inpos = False; peak = 0
for i in range(len(nifty)):
    c = nifty.iloc[i]
    if inpos:
        peak = max(peak, c)
        if A.iloc[i] == 0 or c < peak*0.92: inpos = False
    else:
        if A.iloc[i] == 1 and c >= hi20.iloc[i]: inpos, peak = True, c
    p[i] = 1.0 if inpos else 0.0
V["F2 A + 8% trailing stop"] = pd.Series(p, index=nifty.index)
# F3 volatility target 14% while A is on (weight changes only in steps of 0.25 to limit churn)
w = (0.14/rv20).clip(upper=1.0).fillna(0); w = (w*4).round()/4
V["F3 A + vol-target 14%"] = A*w
# F4 VIX brake (only from 2009, when India VIX exists): exit if VIX > 25 or VIX up >30% in 5 days; back when VIX < 20
vb = pd.Series(np.nan, index=nifty.index)
vb[(vix > 25) | (vix/vix.shift(5)-1 > 0.30)] = 0; vb[(vix < 20)] = 1; vb = vb.ffill().fillna(1)
V["F4 A + India VIX brake"] = A*vb
# F5 faster trend: 100-DMA + 6m momentum
V["F5 100-DMA + 6m momentum"] = hyst((nifty > sma100*1.02) & (m6 > 0), (nifty < sma100*0.98) | (m6 < 0))
# F6 200-DMA only (no momentum condition, faster re-entry)
V["F6 200-DMA only"] = hyst(nifty > sma200*1.02, nifty < sma200*0.98)

OUT = {"rules_fixed_before_results": list(V.keys())}
res = {}; rets = {}
r, H = run_w(Rn, pd.Series(1.0, index=nifty.index).to_frame("N"), EQ); res["Nifty buy & hold"] = full(r, H); rets["Nifty buy & hold"] = r
for k, pos in V.items():
    r, H = run_w(Rn, pos.to_frame("N"), EQ); res[k] = full(r, H); rets[k] = r
    r2, _ = run_w(Rn, pos.to_frame("N"), EQ, mult=2.0); res[k]["x2cost_all"] = st(r2)
# crash test: how each rule did in the sharp falls
crashes = {"2008 GFC": ("2008-01-08", "2009-03-09"), "2011 slide": ("2010-11-05", "2011-12-20"), "2015-16": ("2015-03-04", "2016-02-29"),
           "2020 Covid": ("2020-01-17", "2020-03-23"), "2022": ("2021-10-18", "2022-06-17"), "2024-25": ("2024-09-26", "2025-03-03"), "2026": ("2026-01-01", "2026-11-23")}
crash = {}
for name, (a, b) in crashes.items():
    crash[name] = {k: round(((1+rets[k][(rets[k].index > a) & (rets[k].index <= b)]).prod()-1)*100, 1) for k in rets}
OUT["crash_windows"] = crash
# choose by IS Sharpe only
cands = [k for k in V if k != "A0 baseline: 200-DMA + 12m momentum"]
best = max(cands, key=lambda k: res[k]["IS"]["Sharpe"])
OUT["chosen_by_2000_14_sharpe"] = best
OUT["nifty_rules"] = res

# ---- apply chosen exit to sector rotation and the bundle
secs = ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]
S = pd.concat({s: load(s) for s in secs}, axis=1).reindex(nifty.index).ffill()
RS = S.pct_change().fillna(0)
score = S.shift(21)/S.shift(126)-1
me = set(S.index[S.index.get_indexer(S.resample("ME").last().index, method="ffill")])
def rotation(filt, monthly_only=False):
    W = pd.DataFrame(0.0, index=S.index, columns=secs); cur = pd.Series(0.0, index=secs); picks = pd.Series(0.0, index=secs)
    for d in S.index:
        if d in me:
            sc = score.loc[d].dropna(); picks = pd.Series(0.0, index=secs)
            if len(sc) >= 5: picks[sc.nlargest(3).index] = 1/3
        cur = picks * filt.loc[d]          # filter checked daily so the fast exit acts between rebalances
        W.loc[d] = cur
    return W
start = S.dropna(thresh=5).index[131]
rot = {}
for nm, f in [("B with A0 filter", V["A0 baseline: 200-DMA + 12m momentum"]), (f"B with {best.split(' ')[0]} filter", V[best]), ("B no filter", pd.Series(1.0, index=nifty.index))]:
    r, H = run_w(RS, rotation(f), EQ); r = r[r.index >= start]; H = H.loc[r.index]; rot[nm] = full(r, H); rets[nm] = r
OUT["rotation"] = rot
gold = load("GOLDBEES"); gold = gold[gold.index >= "2015-01-01"]
g200 = gold.rolling(200).mean(); g6 = gold/gold.shift(126)-1
gp = pd.Series(np.nan, index=gold.index); gp[(gold > g200*1.02) & (g6 > 0)] = 1; gp[(gold < g200*0.98) | (g6 < 0)] = 0; gp = gp.ffill().fillna(0)
rg, Hg = run_w(gold.pct_change().fillna(0).to_frame("G"), gp.to_frame("G"), EQ); rets["Gold trend"] = rg
bund = {}
for nm, a, b in [("Bundle v1 (A0)", "A0 baseline: 200-DMA + 12m momentum", "B with A0 filter"),
                 (f"Bundle v2 ({best.split(' ')[0]})", best, f"B with {best.split(' ')[0]} filter")]:
    R3 = pd.concat([rets[a], rets[b], rets["Gold trend"]], axis=1).dropna(); R3 = R3[R3.index >= "2015-01-01"]
    rr = 0.45*R3.iloc[:, 0]+0.30*R3.iloc[:, 1]+0.25*R3.iloc[:, 2]; bund[nm] = st(rr); rets[nm] = rr
bh = rets["Nifty buy & hold"]; bund["Nifty buy & hold 2015-26"] = st(bh[bh.index >= "2015-01-01"])
OUT["bundle"] = bund

# ---- crypto
def wk(f): return pd.Series([float(x) for x in open(D+f).read().split()], index=pd.date_range("2017-08-14", periods=484, freq="7D"))
btc, eth = wk("btc_weekly_closes.txt"), wk("eth_weekly_closes.txt")
P = pd.concat({"BTC": btc, "ETH": eth}, axis=1); RC = P.pct_change().fillna(0)
sma40 = P.rolling(40).mean(); mom12 = P/P.shift(12)-1
crypto = {}
def addc(nm, W):
    r, H = run_w(RC, W, CRY, cash=0.0, ppy=52); crypto[nm] = full(r, H, ppy=52, split=("2021-12-31", "2022-01-01")); rets[nm] = r
addc("BTC buy & hold", pd.DataFrame({"BTC": 1.0, "ETH": 0.0}, index=P.index))
addc("ETH buy & hold", pd.DataFrame({"BTC": 0.0, "ETH": 1.0}, index=P.index))
addc("50/50 BTC+ETH buy & hold", pd.DataFrame({"BTC": 0.5, "ETH": 0.5}, index=P.index))
tb = (P > sma40).astype(float).where(sma40.notna(), 0)
addc("BTC 40-week trend", pd.DataFrame({"BTC": tb.BTC, "ETH": 0.0}))
addc("ETH 40-week trend", pd.DataFrame({"BTC": 0.0, "ETH": tb.ETH}))
addc("50/50, each with its own 40-week trend", tb*0.5)
# rotation: hold the coin with the stronger 12-week momentum, only if it is above its 40-week average; else the other if above; else cash
Wr = pd.DataFrame(0.0, index=P.index, columns=["BTC", "ETH"])
for d in P.index:
    m = mom12.loc[d]
    if m.isna().any() or sma40.loc[d].isna().any(): continue
    order = m.sort_values(ascending=False).index
    for c in order:
        if tb.loc[d, c] == 1: Wr.loc[d, c] = 1.0; break
addc("Rotation: stronger 12-week momentum, above 40-week avg", Wr)
# fast exit for crypto: 40-week trend + 25% trailing stop from peak since entry
p2 = pd.DataFrame(0.0, index=P.index, columns=["BTC", "ETH"])
for c in ["BTC", "ETH"]:
    inpos = False; peak = 0
    for i, d in enumerate(P.index):
        px = P.loc[d, c]
        if inpos:
            peak = max(peak, px)
            if tb.loc[d, c] == 0 or px < peak*0.75: inpos = False
        elif tb.loc[d, c] == 1 and (i < 4 or px >= P[c].iloc[max(0, i-4):i].max()): inpos, peak = True, px
        p2.loc[d, c] = 0.5 if inpos else 0.0
addc("50/50 trend + 25% trailing stop", p2)
OUT["crypto"] = crypto
OUT["crypto_now"] = dict(btc=btc.iloc[-1], btc40=round(sma40.BTC.iloc[-1]), eth=eth.iloc[-1], eth40=round(sma40.ETH.iloc[-1], 1),
                         mom12={k: round(v*100, 1) for k, v in mom12.iloc[-1].items()})
OUT["now"] = {k: int(v.iloc[-1] > 0) for k, v in V.items()}
OUT["now"]["vix"] = round(vix.iloc[-1], 2)
# curves for charts (monthly, rebased)
def curve(r, start): r = r[r.index >= start]; e = (1+r).cumprod(); e = e.resample("ME").last(); return [[str(i)[:7], round(float(v), 4)] for i, v in e.items()]
OUT["curves"] = dict(
    nifty={k: curve(rets[k], "2001-01-01") for k in ["Nifty buy & hold", "A0 baseline: 200-DMA + 12m momentum", best]},
    bundle={k: curve(rets[k], "2015-01-01") for k in ["Nifty buy & hold"] + list(bund.keys())[:2]},
    crypto={k: curve(rets[k], "2018-06-01") for k in ["BTC buy & hold", "ETH buy & hold", "Rotation: stronger 12-week momentum, above 40-week avg", "50/50, each with its own 40-week trend"]})
json.dump(OUT, open(_SLR + "research/results/results_round2.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in OUT.items() if k != "curves"}, indent=1, default=str))
