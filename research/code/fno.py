"""Futures & options backtest on Nifty (index) and stock futures, 2009-2026.
Options are priced with Black-Scholes using an IV surface built from India VIX and calibrated on today's real
Upstox Nifty option chain (ATM IV = 0.83 x VIX; put skew +0.45 vol pts per 1% OTM; call skew flat to 5% OTM then +0.4).
Monthly cycles: open the day after the previous expiry, ~21 trading days to expiry, settle at intrinsic or exit on a stop.
Costs per leg per side: Rs 35 brokerage (lot 75), slippage max(0.5 pt, 2% of premium), STT 0.15% of premium on sells,
0.125% of intrinsic on ITM settlement."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, math, glob, os, numpy as np, pandas as pd
from math import log, sqrt, exp, erf
D = _SLR + "data/"
def ld(p): s = pd.read_csv(p, parse_dates=["t"], index_col="t")["c"].astype(float); return s[~s.index.duplicated()].sort_index()
N = lambda x: 0.5 * (1 + erf(x / sqrt(2)))
R, Q, LOT, FIX = 0.065, 0.013, 75, 35
import sys
ATM_K = float(sys.argv[1]) if len(sys.argv) > 1 else 0.83
def iv(vix, m, side):
    base = ATM_K * vix; k = vix / 17.7
    if side == "P": sk = 0.45 * max(0, -m * 100)
    else: sk = 0.40 * max(0, m * 100 - 5)
    return (base + sk * k) / 100
def bs(S, K, T, sig, side):
    if T <= 0: return max(0.0, S - K) if side == "C" else max(0.0, K - S)
    d1 = (log(S / K) + (R - Q + sig * sig / 2) * T) / (sig * sqrt(T)); d2 = d1 - sig * sqrt(T)
    if side == "C": return S * exp(-Q * T) * N(d1) - K * exp(-R * T) * N(d2)
    return K * exp(-R * T) * N(-d2) - S * exp(-Q * T) * N(-d1)
def delta(S, K, T, sig, side):
    d1 = (log(S / K) + (R - Q + sig * sig / 2) * T) / (sig * sqrt(T))
    return exp(-Q * T) * (N(d1) if side == "C" else N(d1) - 1)
def strike_for_delta(S, T, vix, target, side):
    best = None
    for K in np.arange(round(S * 0.7 / 50) * 50, round(S * 1.3 / 50) * 50, 50):
        if (side == "P" and K > S) or (side == "C" and K < S): continue
        dl = abs(delta(S, K, T, iv(vix, K / S - 1, side), side))
        if best is None or abs(dl - target) < abs(best[1] - target): best = (K, dl)
    return best[0]
def cost(prem, sell):    # per leg per side, in index points
    return FIX / LOT + max(0.5, 0.02 * prem) + (0.0015 * prem if sell else 0)

nifty = ld(D + "NIFTY.csv"); vix = ld(D + "VIX.csv").reindex(nifty.index).ffill()
px = nifty[nifty.index >= "2009-03-02"]; vx = vix.reindex(px.index).ffill()
s200, s50, m12 = nifty.rolling(200).mean(), nifty.rolling(50).mean(), nifty / nifty.shift(252) - 1
A = pd.Series(np.nan, index=nifty.index); A[(nifty > s200*1.02) & (m12 > 0)] = 1; A[(nifty < s200*0.98) | (m12 < 0)] = 0; A = A.ffill().fillna(0)
F1 = pd.Series(np.nan, index=nifty.index); F1[(A == 1) & (nifty > s50*1.01)] = 1; F1[(A == 0) | (nifty < s50*0.99)] = 0; F1 = F1.ffill().fillna(0)

# ---- check the pricing model against today's real chain
chk = []
ch = json.load(open(D + "chain_2026-12-29.json"))["data"]; S0 = ch[0]["underlying_spot_price"]; T0 = 33 / 365; V0 = 17.67
for x in ch:
    K = x["strike_price"]
    for side, key in [("P", "put_options"), ("C", "call_options")]:
        md = x[key]["market_data"]
        if md["oi"] > 100000 and md["ltp"] > 5 and ((side == "P" and 0.88 < K / S0 < 1) or (side == "C" and 1 < K / S0 < 1.08)):
            model = bs(S0, K, T0, iv(V0, K / S0 - 1, side), side); chk.append((K, side, md["ltp"], round(model, 1), round(model / md["ltp"] - 1, 3)))
OUT = {"pricing_check": dict(n=len(chk), median_abs_err_pct=round(float(np.median([abs(c[4]) for c in chk])) * 100, 1), sample=chk[::max(1, len(chk)//8)])}

# ---- option strategies
idx = px.index; cycles = list(range(0, len(idx) - 22, 21))
def run(name, legs_fn, capital_fn, filt=None, stop_mult=None):
    trades = []
    for c in cycles:
        t0 = idx[c]; S = px.iloc[c]; v = vx.iloc[c]; ex = c + 21
        if filt is not None and not filt(t0): continue
        T = 30 / 365
        legs = legs_fn(S, T, v)                    # list of (side, K, qty)  qty +1 long, -1 short ; side 'F' = future
        if legs is None: continue
        entry = []; cr = 0.0; c_cost = 0.0
        for side, K, q in legs:
            if side == "F": entry.append(S); continue
            p = bs(S, K, T, iv(v, K / S - 1, side), side); entry.append(p); cr += -q * p; c_cost += cost(p, q < 0)
        cap = capital_fn(S, legs, cr)
        exit_i = ex; stopped = False
        if stop_mult:
            for j in range(c + 1, ex):
                Sj = px.iloc[j]; vj = vx.iloc[j]; Tj = (ex - j) / 21 * 30 / 365
                val = sum(-q * bs(Sj, K, Tj, iv(vj, K / Sj - 1, side), side) for side, K, q in legs if side != "F")
                if cr - val <= -stop_mult * cr: exit_i = j; stopped = True; break
        Se = px.iloc[exit_i]; ve = vx.iloc[exit_i]; Te = 0 if not stopped else (ex - exit_i) / 21 * 30 / 365
        pnl = -c_cost
        for (side, K, q), e in zip(legs, entry):
            if side == "F": pnl += q * (Se - S) - q * S * (R - Q) * 21 / 252 * 0 - 2 * (FIX / LOT) - (0.0005 * Se if q > 0 else 0); continue
            xp = bs(Se, K, Te, iv(ve, K / Se - 1, side), side)
            pnl += q * (xp - e)
            if stopped: pnl -= cost(xp, q > 0)
            elif xp > 0: pnl -= 0.00125 * xp + FIX / LOT
        trades.append(dict(date=t0, ret=pnl / cap, stopped=stopped))
    T_ = pd.DataFrame(trades).set_index("date")
    r = T_.ret; eq = (1 + r).cumprod(); yrs = (idx[-1] - idx[0]).days / 365.25 * len(r) / len(cycles)
    w = r[r > 0]; l = r[r <= 0]
    def seg(a, b):
        x = r[(r.index >= a) & (r.index <= b)]; e = (1 + x).cumprod()
        return dict(trades=len(x), win=round((x > 0).mean()*100, 1), avg_month=round(x.mean()*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1)) if len(x) else {}
    return dict(trades=len(r), win=round(len(w)/len(r)*100, 1), avg_win=round(w.mean()*100, 2) if len(w) else 0, avg_loss=round(l.mean()*100, 2) if len(l) else 0,
                payoff=round(w.mean()/abs(l.mean()), 2) if len(w) and len(l) else None, avg_month=round(r.mean()*100, 2), worst_month=round(r.min()*100, 1),
                CAGR=round((eq.iloc[-1] ** (1 / ((idx[-1] - idx[0]).days / 365.25)) - 1) * 100, 2) if eq.iloc[-1] > 0 else -100.0,
                maxDD=round((eq / eq.cummax() - 1).min()*100, 1), stopped_pct=round(T_.stopped.mean()*100, 1),
                IS_2009_14=seg("2009", "2014-12-31"), OOS_2015_26=seg("2015", "2026-12-31"), mar_2020=round(r[(r.index >= "2020-02-01") & (r.index <= "2020-03-31")].sum()*100, 1)), r

calm = lambda t: 11 <= vx.loc[t] <= 25 and vx.loc[t] / vx.shift(5).loc[t] < 1.2
trend_on = lambda t: F1.loc[t] == 1
S = {}; rets = {}
def strangle(S_, T, v): return [("P", strike_for_delta(S_, T, v, .16, "P"), -1), ("C", strike_for_delta(S_, T, v, .16, "C"), -1)]
def condor(S_, T, v):
    kp, kc = strike_for_delta(S_, T, v, .16, "P"), strike_for_delta(S_, T, v, .16, "C")
    return [("P", kp, -1), ("P", kp - 300, 1), ("C", kc, -1), ("C", kc + 300, 1)]
def bullput(S_, T, v):
    kp = strike_for_delta(S_, T, v, .25, "P"); return [("P", kp, -1), ("P", kp - 300, 1)]
def covered(S_, T, v): return [("F", S_, 1), ("C", strike_for_delta(S_, T, v, .25, "C"), -1)]
def protective(S_, T, v): return [("F", S_, 1), ("P", strike_for_delta(S_, T, v, .25, "P"), 1)]
def straddle(S_, T, v): K = round(S_ / 50) * 50; return [("C", K, 1), ("P", K, 1)]
def fut(S_, T, v): return [("F", S_, 1)]
margin_naked = lambda S_, legs, cr: 0.15 * S_
spread_risk = lambda S_, legs, cr: max(300 - cr, 50)
notional = lambda S_, legs, cr: S_
premium = lambda S_, legs, cr: max(-cr, 1)
tests = [
    ("Short strangle 16-delta (naked), every month", strangle, margin_naked, None, None),
    ("Short strangle 16-delta, calm-VIX filter + 2x-credit stop", strangle, margin_naked, calm, 2),
    ("Iron condor 16-delta, 300-pt wings, every month", condor, spread_risk, None, None),
    ("Iron condor 16-delta, calm-VIX filter + 2x-credit stop", condor, spread_risk, calm, 2),
    ("Bull put spread 25-delta, every month", bullput, spread_risk, None, None),
    ("Bull put spread 25-delta, only when Nifty F1 trend is ON", bullput, spread_risk, trend_on, None),
    ("Nifty futures long (1x), every month", fut, notional, None, None),
    ("Nifty futures long, only when F1 trend is ON", fut, notional, trend_on, None),
    ("Covered call: long future + short 25-delta call", covered, notional, None, None),
    ("Protective put: long future + long 25-delta put", protective, notional, None, None),
    ("Long straddle ATM, only when VIX < 13", straddle, premium, lambda t: vx.loc[t] < 13, None),
]
for nm, f, cf, fl, sm in tests:
    S[nm], rets[nm] = run(nm, f, cf, fl, sm)
OUT["options"] = S
# VIX vs realised: the volatility risk premium
rv = np.log(px).diff().rolling(21).std().shift(-21) * sqrt(252) * 100
vrp = (0.83 * vx - rv).dropna()
OUT["vol_premium"] = dict(atm_iv_minus_realised_avg=round(vrp.mean(), 2), share_of_days_iv_above_realised=round((vrp > 0).mean()*100, 1))

# ---- stock & index futures with the F1 rule, 1x / 2x / 3x leverage (futures carry and costs)
def fut_trend(s, L, filt=True):
    s200, s50, m12 = s.rolling(200).mean(), s.rolling(50).mean(), s / s.shift(252) - 1
    a = pd.Series(np.nan, index=s.index); a[(s > s200*1.02) & (m12 > 0)] = 1; a[(s < s200*0.98) | (m12 < 0)] = 0; a = a.ffill().fillna(0)
    f = pd.Series(np.nan, index=s.index); f[(a == 1) & (s > s50*1.01)] = 1; f[(a == 0) | (s < s50*0.99)] = 0; f = f.ffill().fillna(0)
    pos = (f if filt else pd.Series(1.0, index=s.index)).shift(1).fillna(0) * L
    r = s.pct_change().fillna(0); dt = 1 / 252
    turn = pos.diff().abs().fillna(0)
    ret = pos * (r - (R - Q) * dt) + R * dt * 0.92 - turn * 0.0007 - (turn > 0) * FIX / 1e6   # margin cash earns ~6%
    ret = ret[ret.index >= "2005-01-01"]; e = (1 + ret).cumprod(); yrs = len(ret) / 252
    return dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2) if e.iloc[-1] > 0 else -100.0, maxDD=round((e/e.cummax()-1).min()*100, 1),
                Sharpe=round(ret.mean()/ret.std()*sqrt(252), 2))
FU = {}
for nm, s in [("Nifty", nifty), ("Bank Nifty", ld(D + "BANK.csv"))]:
    for L in [1, 2, 3]:
        FU[f"{nm} futures, F1 trend, {L}x"] = fut_trend(s, L)
    FU[f"{nm} futures, always long, 1x"] = fut_trend(s, 1, False)
stk = {}
for p in sorted(glob.glob(D + "stk/*.csv")):
    k = os.path.basename(p)[:-4]
    if k == "BAJFINANCE": continue
    s = ld(p); r = s.pct_change(); nr = nifty.pct_change().reindex(s.index)
    for t in r[(r.abs() > 0.30) & ((r - nr).abs() > 0.25)].index:
        i = s.index.get_loc(t); s.iloc[:i] *= s.iloc[i] / s.iloc[i-1]
    if len(s[s.index >= "2005"]) > 1000: stk[k] = (fut_trend(s, 1), fut_trend(s, 1, False))
FU["Stock futures, F1 trend 1x (median of stocks)"] = {m: round(float(np.median([v[0][m] for v in stk.values()])), 2) for m in ["CAGR", "maxDD", "Sharpe"]}
FU["Stock futures, always long 1x (median of stocks)"] = {m: round(float(np.median([v[1][m] for v in stk.values()])), 2) for m in ["CAGR", "maxDD", "Sharpe"]}
OUT["futures"] = FU; OUT["futures_stock_count"] = len(stk)
json.dump(OUT, open(_SLR + f"research/results/results_fno_{ATM_K}.json", "w"), indent=1, default=str)
print("pricing check:", OUT["pricing_check"]); print("vol premium:", OUT["vol_premium"])
for k, v in S.items(): print(f"{k:62}", {kk: vv for kk, vv in v.items() if kk not in ('IS_2009_14', 'OOS_2015_26')}, "| OOS", v["OOS_2015_26"])
for k, v in FU.items(): print(f"{k:50}", v)
