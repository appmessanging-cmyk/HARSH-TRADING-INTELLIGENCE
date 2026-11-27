"""H-2026-11-28-29: the worst strategies (>= 95% of trades lose) and their opposite, NIFTY/BANKNIFTY, 2019-2026, real NSE closes.
Worst = BUY an out-of-the-money option a few days before expiry and hold to expiry. Opposite = SELL the same option and hold to expiry.
Long P&L = intrinsic at expiry - entry close. Short = minus that, less a flat cost of Rs 200 per lot (in points)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
SPOT = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}; COSTPTS = {"NIFTY": 200 / 65, "BANKNIFTY": 200 / 30}
rows = []
for u in ["NIFTY", "BANKNIFTY"]:
    P = pd.read_parquet(_SLR + f"data/opt_{u}.parquet", columns=["date", "expiry", "strike", "type", "px", "contracts", "S"]); P = P[(P.date >= "2019-01-01") & (P.px > 0)].rename(columns={"px": "close"})   # all listed strikes (settle price if untraded) - no survivorship
    sp = SPOT[u]; days = sp.index
    for e, g in P.groupby("expiry"):
        if e > pd.Timestamp("2026-11-27"): continue
        Se = sp.asof(e) if e >= days[0] else np.nan
        if np.isnan(Se): continue
        gd = sorted(g.date.unique())
        for k in [1, 2, 3, 5, 7]:                    # sessions before expiry
            if len(gd) <= k: continue
            d = gd[-1 - k] if gd[-1] == e else (gd[-k] if len(gd) >= k else None)
            if d is None: continue
            x = g[g.date == d]; S0 = float(x.S.iloc[0])
            for typ in ("CE", "PE"):
                for otm in [1, 2, 3, 4, 5, 6, 8]:
                    K = S0 * (1 + otm / 100) if typ == "CE" else S0 * (1 - otm / 100)
                    c = x[x.type == typ]
                    if c.empty: continue
                    r = c.iloc[(c.strike - K).abs().argmin()]
                    if abs(r.strike / K - 1) > 0.01: continue
                    pay = max(Se - r.strike, 0) if typ == "CE" else max(r.strike - Se, 0)
                    rows.append(dict(und=u, expiry=e, entry=d, sessions=k, type=typ, otm=otm, strike=r.strike, prem=float(r.close), payoff=pay, long_pnl=pay - float(r.close), short_pnl=float(r.close) - pay - COSTPTS[u]))
R = pd.DataFrame(rows); R.to_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", index=False)
G = R.groupby(["und", "type", "sessions", "otm"]).apply(lambda g: pd.Series(dict(n=len(g), long_loss_pct=round((g.long_pnl <= 0).mean() * 100, 1), short_win_pct=round((g.short_pnl > 0).mean() * 100, 1),
    avg_prem=round(g.prem.mean(), 1), short_avg_pts=round(g.short_pnl.mean(), 2), short_total_pts=round(g.short_pnl.sum(), 0), short_worst_pts=round(g.short_pnl.min(), 0),
    worst_as_x_premium=round(-g.short_pnl.min() / max(g.prem.mean(), 0.01), 1), short_win_2019_23=round((g[g.entry < "2024-01-01"].short_pnl > 0).mean() * 100, 1),
    short_win_2024_26=round((g[g.entry >= "2024-01-01"].short_pnl > 0).mean() * 100, 1), short_avg_2024_26=round(g[g.entry >= "2024-01-01"].short_pnl.mean(), 2)))).reset_index()
G.to_csv(_SLR + "research/results/h29_fail95_table.csv", index=False)
W = G[(G.long_loss_pct >= 95) & (G.n >= 100)].sort_values("short_avg_pts", ascending=False)
json.dump(dict(worst_95=W.to_dict("records")), open(_SLR + "research/results/results_h29.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
print("cells with >=95% losing (n>=100):", len(W)); print(W.to_string(index=False))
