"""H-2026-11-28-31: 'Lost Strategy' on the 30 stocks (monthly expiries): BUY a stock PUT/CALL x% out-of-the-money k sessions before expiry, hold to expiry.
Opposite = SELL it. All listed strikes (settle price if untraded). 2019-2026. Cost: 1% of premium + Rs 200 per lot converted with the live lot size is not available historically,
so a conservative 3% of the stock price x 0.001 (~Rs 200 on a typical lot) is charged in price points."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
O = pd.read_parquet(_SLR + "data/opt_STK.parquet", columns=["sym", "date", "expiry", "strike", "type", "close", "settle", "contracts"]); O = O[O.sym.isin(TOP) & (O.date >= "2019-01-01")]
O["px"] = np.where(O.contracts > 0, O.close, O.settle); O = O[O.px > 0]
rows = []
for s, g0 in O.groupby("sym"):
    sp = S2.STOCKS[s].c
    for e, g in g0.groupby("expiry"):
        if e > pd.Timestamp("2026-11-27") or e < sp.index[0]: continue
        Se = float(sp.asof(e)); gd = sorted(g.date.unique())
        for k in [3, 5, 7, 10]:
            if len(gd) <= k: continue
            d = gd[-1 - k] if gd[-1] == e else gd[-k]
            x = g[g.date == d]; S0 = float(sp.asof(d))
            for typ in ("PE", "CE"):
                c = x[x.type == typ]
                if c.empty: continue
                for otm in [5, 8, 10, 12, 15]:
                    K = S0 * (1 - otm / 100) if typ == "PE" else S0 * (1 + otm / 100); r = c.iloc[(c.strike - K).abs().argmin()]
                    if abs(r.strike / K - 1) > 0.025: continue
                    pay = max(r.strike - Se, 0) if typ == "PE" else max(Se - r.strike, 0); cost = S0 * 0.0003 + 0.01 * r.px
                    rows.append(dict(stock=s, expiry=e, entry=d, sessions=k, type=typ, otm=otm, prem=float(r.px), prem_pct=float(r.px) / S0 * 100, long_pnl=pay - r.px, short_pnl=r.px - pay - cost, short_pnl_pct_spot=(r.px - pay - cost) / S0 * 100))
R = pd.DataFrame(rows); R.to_csv(_SLR + "research/results/h31_lost_stock_trades.csv", index=False)
G = R.groupby(["type", "sessions", "otm"]).apply(lambda g: pd.Series(dict(n=len(g), long_loss_pct=round((g.long_pnl <= 0).mean() * 100, 1), short_win_pct=round((g.short_pnl > 0).mean() * 100, 1),
    short_win_2019_23=round((g[g.entry < "2024-01-01"].short_pnl > 0).mean() * 100, 1), short_win_2024_26=round((g[g.entry >= "2024-01-01"].short_pnl > 0).mean() * 100, 1),
    avg_prem_pct=round(g.prem_pct.mean(), 3), short_avg_pct_spot=round(g.short_pnl_pct_spot.mean(), 3), short_worst_pct_spot=round(g.short_pnl_pct_spot.min(), 2),
    stocks_positive=int((g.groupby("stock").short_pnl.sum() > 0).sum())))).reset_index()
G.to_csv(_SLR + "research/results/h31_lost_stock_table.csv", index=False)
json.dump(G.to_dict("records"), open(_SLR + "research/results/results_h31.json", "w"), indent=1, default=str)
pd.set_option("display.width", 220); print(G[G.long_loss_pct >= 95].sort_values("short_avg_pct_spot", ascending=False).to_string(index=False))
