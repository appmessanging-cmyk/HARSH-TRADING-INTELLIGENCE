"""95% range prediction (H-2026-11-28-30). 'NIFTY will NOT trade below L (or above U) in the next N sessions', using the daily low/high.
L = close x exp(-z x sigma20 x sqrt(N)); z fitted on 2019-2022 for 96%, checked on 2023-2026."""
import os, json, numpy as np, pandas as pd
import common
from common import tag
def build(spot):
    R = pd.read_csv(common.ROOT + "research/results/h30_predict95.csv") if os.path.exists(common.ROOT + "research/results/h30_predict95.csv") else pd.DataFrame()
    out = []
    for u in ("NIFTY", "BANKNIFTY"):
        c = spot[u].c; sig = float(np.log(c).diff().rolling(20).std().iloc[-1]); px = float(c.iloc[-1])
        for N in (1, 3, 5, 7, 10, 20):
            for side in ("down", "up"):
                r = R[(R.und == u) & (R.N == N) & (R.side == side)]
                if r.empty: continue
                r = r.iloc[0]; lvl = px * np.exp((-1 if side == "down" else 1) * r.z * sig * np.sqrt(N))
                out.append(dict(und=u, sessions=N, side=side, level=round(float(lvl), 1), pct=round((lvl / px - 1) * 100, 2), close=round(px, 1), sigma_daily_pct=round(sig * 100, 2),
                                hit_2019_22=float(r.hit_2019_22), hit_2023_26=float(r.hit_2023_26), worst_year=float(r.worst_year),
                                text=f"{u} will NOT {'fall below' if side == 'down' else 'rise above'} {lvl:,.0f} ({(lvl / px - 1) * 100:+.1f}%) in the next {N} session{'s' if N > 1 else ''}"))
    import m9_pattern_scanner as m9
    for s in m9.TOP30:
        f = common.ROOT + f"data/stk/{s}.csv"
        if not os.path.exists(f) or R[R.und == s].empty: continue
        c = pd.read_csv(f, parse_dates=["t"]).set_index("t").c; sig = float(np.log(c).diff().rolling(20).std().iloc[-1]); px = float(c.iloc[-1])
        for N in (7,):
            for side in ("down", "up"):
                r = R[(R.und == s) & (R.N == N) & (R.side == side)]
                if r.empty: continue
                r = r.iloc[0]; lvl = px * np.exp((-1 if side == "down" else 1) * r.z * sig * np.sqrt(N))
                out.append(dict(und=s, sessions=N, side=side, level=round(float(lvl), 1), pct=round((lvl / px - 1) * 100, 2), close=round(px, 1), sigma_daily_pct=round(sig * 100, 2),
                                hit_2019_22=float(r.hit_2019_22), hit_2023_26=float(r.hit_2023_26), worst_year=float(r.worst_year), kind="stock",
                                text=f"{s} will NOT {'fall below' if side == 'down' else 'rise above'} {lvl:,.1f} in the next {N} sessions"))
    return tag(dict(predictions=out, as_of=str(spot["NIFTY"].c.index[-1].date()), how="Uses the daily LOW/HIGH (not even touched). sigma = 20-day realised volatility at today's close. Fitted 2019-2022, checked 2023-2026."),
               "EXPERIMENTAL", "H-2026-11-28-30")
