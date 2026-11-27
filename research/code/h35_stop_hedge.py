"""H-2026-11-28-35: 50-DMA Sell-Put (sell NIFTY PUT 3% OTM, 7 sessions before weekly expiry, only when NIFTY > 50-DMA) with stop-losses and hedges.
Stop: buy back when the put's daily HIGH reaches premium x (1 + s); fill at the stop price, or at the OPEN if it gaps above. Hedge: also buy a put b% OTM (same expiry).
Per lot = 65 units; Rs 200 cost per leg (stop exit counts as a leg)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
LOT, COST = 65, 200
T = pd.read_csv(_SLR + "research/results/h34_best_nifty_trades.csv", parse_dates=["entry", "expiry"])
P = pd.read_parquet(_SLR + "data/opt_NIFTY.parquet", columns=["date", "expiry", "strike", "type", "open", "high", "low", "close", "settle", "contracts", "S"])
P = P[(P.type == "PE") & (P.date >= "2019-01-01")]; P["px"] = np.where(P.contracts > 0, P.close, P.settle)
P["hi"] = np.where(P.contracts > 0, P.high, P.px); P["op"] = np.where((P.contracts > 0) & (P.open > 0), P.open, P.px)
G = {k: g.sort_values("date") for k, g in P.groupby(["expiry", "strike"])}
sp = S2.NIFTY.c
def path(e, k, d):
    g = G.get((e, k)); return None if g is None else g[g.date > d]
STOPS = [None, 0.2, 0.3, 0.5, 1.0, 2.0, 3.0]; HEDGES = [None, 5, 6, 8]
rows = []
for t in T.itertuples():
    pa = path(t.expiry, t.strike, t.entry); prem = t.prem; Se = float(sp.asof(t.expiry))
    ex0 = G.get((t.expiry, t.strike)); S0 = float(ex0[ex0.date == t.entry].S.iloc[0]) if ex0 is not None and (ex0.date == t.entry).any() else np.nan
    for h in HEDGES:
        hk = hp = None
        if h is not None:
            day = P[(P.date == t.entry) & (P.expiry == t.expiry)]
            if day.empty or np.isnan(S0): continue
            r = day.iloc[(day.strike - S0 * (1 - h / 100)).abs().argmin()]; hk, hp = float(r.strike), float(r.px)
        hedge_pay = (max(hk - Se, 0) - hp) if h is not None else 0.0
        for s in STOPS:
            legs = 1 + (h is not None); pnl = None
            if s is not None and pa is not None and len(pa):
                lvl = prem * (1 + s)
                for row in pa.itertuples():
                    if row.date >= t.expiry: break
                    if row.op >= lvl: pnl = prem - row.op; break
                    if row.hi >= lvl: pnl = prem - lvl; break
                if pnl is not None:
                    legs += 1
                    if h is not None:                                   # close hedge at the same day's price
                        hg = path(t.expiry, hk, t.entry); hrow = hg[hg.date == row.date] if hg is not None else None
                        hedge_pay = (float(hrow.px.iloc[0]) - hp) if hrow is not None and len(hrow) else hedge_pay
                        legs += 1
            if pnl is None: pnl = prem - t.payoff
            rows.append(dict(entry=t.entry, stop=("none" if s is None else f"+{int(s * 100)}%"), hedge=("none" if h is None else f"buy {h}% OTM put"),
                             rs=(pnl + hedge_pay) * LOT - COST * legs, stopped=pnl != prem - t.payoff))
R = pd.DataFrame(rows); R["per"] = np.where(R.entry < "2023-01-01", "2019-22", "2023-26")
S = R.groupby(["hedge", "stop"]).apply(lambda g: pd.Series(dict(trades=len(g), win_pct=round((g.rs > 0).mean() * 100, 1), win_2019_22=round((g[g.per == "2019-22"].rs > 0).mean() * 100, 1),
    win_2023_26=round((g[g.per == "2023-26"].rs > 0).mean() * 100, 1), avg_rs=round(g.rs.mean()), avg_win_rs=round(g[g.rs > 0].rs.mean()), avg_loss_rs=round(g[g.rs <= 0].rs.mean()) if (g.rs <= 0).any() else 0,
    worst_rs=round(g.rs.min()), total_rs=round(g.rs.sum()), stopped_pct=round(g.stopped.mean() * 100, 1), losing_years=int((g.groupby(g.entry.dt.year).rs.sum() < 0).sum())))).reset_index()
S.to_csv(_SLR + "research/results/h35_stop_hedge.csv", index=False); json.dump(S.to_dict("records"), open(_SLR + "research/results/results_h35.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); print(S.to_string(index=False))
