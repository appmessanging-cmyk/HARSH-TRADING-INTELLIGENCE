"""H-2026-11-28-41: independent re-derivation (final audit). Rebuilds SELL-80 #1-#3 from the raw NSE option file with DIFFERENT code
paths from h29/h39/h40: NIFTY index calendar for the entry day, NIFTY index close for spot (not the option file's S column), nearest
listed strike, settlement from the NIFTY close on expiry day. Also re-checks the crash-scenario arithmetic by hand and the BUY-80 row count.
Writes research/results/results_h41_independent.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, math, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
OPT = _SLR + "data/opt_NIFTY.parquet"
if pd.read_parquet(OPT, columns=["date"]).date.min() > pd.Timestamp("2017-01-01"): OPT = "/home/user/strategy-lab/data/opt_NIFTY.parquet"
P = pd.read_parquet(OPT, columns=["date", "expiry", "strike", "type", "px", "contracts"]); P = P[(P.type == "PE") & (P.date >= "2019-01-01")]
N = S2.NIFTY.c; cal = N.index; LOT = 65
exps = sorted(e for e in P.expiry.unique() if pd.Timestamp("2019-01-07") <= e <= pd.Timestamp("2026-11-27"))
rows = []
for e in exps:
    e = pd.Timestamp(e)
    if e not in cal: continue
    i = cal.get_loc(e)
    d = cal[i - 3]; S0 = float(N.loc[d]); prev = float(N.iloc[i - 4]); Se = float(N.loc[e])
    x = P[(P.expiry == e) & (P.date == d) & (P.px > 0)]
    if x.empty: continue
    for otm in (3, 4):
        K = S0 * (1 - otm / 100); r = x.iloc[(x.strike - K).abs().argmin()]
        if abs(r.strike / K - 1) > 0.01: continue
        net = (float(r.px) - max(r.strike - Se, 0)) * LOT - 200
        rows.append(dict(expiry=e, entry=d, otm=otm, strike=r.strike, prem=float(r.px), traded=bool(r.contracts > 0), r1=S0 / prev - 1, net=net))
X = pd.DataFrame(rows); out = {}
for rid, otm, th in (("SELL-80 #1", 3, 0.0), ("SELL-80 #2", 3, 0.008), ("SELL-80 #3", 4, 0.008)):
    s = X[(X.otm == otm) & ((X.r1 > th) if th == 0 else (X.r1 >= th))]
    out[rid] = dict(trades=len(s), win_pct=round(float((s.net > 0).mean() * 100), 1), avg_net_rs=round(float(s.net.mean())), worst_rs=round(float(s.net.min())), traded_pct=round(float(s.traded.mean() * 100), 1))
# hand check of the crash scenario for #1 at today's spot (one-day -13%, IV 70%, 2 sessions left)
S0 = float(N.iloc[-1]); K = round(S0 * 0.97 / 50) * 50; v = float(S2.VIX.iloc[-1]) / 100
def put(S, K, T, s, r=0.065):
    if T <= 0: return max(K - S, 0)
    d1 = (math.log(S / K) + (r + s * s / 2) * T) / (s * math.sqrt(T)); d2 = d1 - s * math.sqrt(T); Nf = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
    return K * math.exp(-r * T) * Nf(-d2) - S * Nf(-d1)
p0 = put(S0, K, 3 / 252, v); p1 = put(S0 * 0.87, K, 2 / 252, 0.70)
out["crash_hand_check"] = dict(spot=round(S0), strike=K, premium_before=round(p0, 1), option_after=round(p1, 1), intrinsic_after=round(K - S0 * 0.87, 1), loss_per_lot=-round((p1 - p0) * LOT))
Q = pd.read_parquet(OPT, columns=["date", "type", "strike", "S", "T", "contracts"])
out["buy80_traded_rows"] = int(len(Q[(Q.type == "CE") & (Q.contracts > 0) & (Q["T"] > 0.4) & ((Q.strike / Q.S - 0.8).abs() < 0.03)]))
out["buy80_rows_any_strike_5m_plus_traded"] = int(len(Q[(Q.type == "CE") & (Q.contracts > 0) & (Q["T"] > 0.4)]))
json.dump(out, open(_SLR + "research/results/results_h41_independent.json", "w"), indent=1, default=str); print(json.dumps(out, indent=1))
