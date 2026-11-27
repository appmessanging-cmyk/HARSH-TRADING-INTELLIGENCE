"""H-2026-11-28-33: defined-risk version of the Lost Strategy opposite: SELL an OTM put (a%) and BUY a further OTM put (b%) as protection, k sessions before expiry, hold to expiry.
Also call spreads and iron condors. Max loss is capped (width - credit). 2019-2026, dev 2019-2022 / test 2023-2026. Net of Rs 200 per leg per lot."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
R = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"]); COST = {"NIFTY": 200 / 65, "BANKNIFTY": 200 / 30}
R["gross_short"] = R.prem - R.payoff
P = R.pivot_table(index=["und", "expiry", "entry", "sessions", "type"], columns="otm", values=["gross_short", "strike", "prem"]).reset_index()
rows = []
for (u, typ, k), g in P.groupby(["und", "type", "sessions"]):
    for a in [1, 2, 3, 4, 5, 6]:
        for b in [2, 3, 4, 5, 6, 8]:
            if b <= a: continue
            s = g[("gross_short", a)] - g[("gross_short", b)] - 2 * COST[u]; credit = g[("prem", a)] - g[("prem", b)]; width = (g[("strike", a)] - g[("strike", b)]).abs()
            m = s.notna() & credit.notna() & (credit > 0)
            if m.sum() < 100: continue
            s, cr, w, ent = s[m], credit[m], width[m], g.loc[m, ("entry", "")]
            d = (ent < "2023-01-01").values
            rows.append(dict(und=u, type=typ, sessions=k, sell_otm=a, buy_otm=b, n=int(m.sum()), win=(s > 0).mean() * 100, win_dev=(s[d] > 0).mean() * 100, win_test=(s[~d] > 0).mean() * 100,
                             avg_pts=s.mean(), avg_dev=s[d].mean(), avg_test=s[~d].mean(), worst=s.min(), avg_credit=cr.mean(), avg_width=w.mean(), avg_return_on_risk_pct=(s / (w - cr).clip(lower=1)).mean() * 100))
# iron condor: put a / b and call a / b same day
Q = []
for (u, k), g in P.groupby(["und", "sessions"]):
    pe = g[g.type == "PE"].set_index("expiry"); ce = g[g.type == "CE"].set_index("expiry")
    for a in [2, 3, 4, 5]:
        for b in [a + 1, a + 2, a + 3]:
            if b not in [2, 3, 4, 5, 6, 8]: continue
            try: s = (pe[("gross_short", a)] - pe[("gross_short", b)]) + (ce[("gross_short", a)] - ce[("gross_short", b)]) - 4 * COST[u]
            except KeyError: continue
            s = s.dropna()
            if len(s) < 100: continue
            d = (s.index < "2023-01-01")
            Q.append(dict(und=u, type="IRON CONDOR", sessions=k, sell_otm=a, buy_otm=b, n=len(s), win=(s > 0).mean() * 100, win_dev=(s[d] > 0).mean() * 100, win_test=(s[~d] > 0).mean() * 100,
                          avg_pts=s.mean(), avg_dev=s[d].mean(), avg_test=s[~d].mean(), worst=s.min()))
A = pd.concat([pd.DataFrame(rows), pd.DataFrame(Q)], ignore_index=True); A.to_csv(_SLR + "research/results/h33_spread95.csv", index=False)
ok = A[(A.win_dev >= 95) & (A.win_test >= 95) & (A.avg_dev > 0) & (A.avg_test > 0)].sort_values("avg_test", ascending=False)
json.dump(ok.round(3).to_dict("records"), open(_SLR + "research/results/results_h33.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); print("cells >=95% both periods & positive both:", len(ok)); print(ok.round(2).head(25).to_string(index=False))
print("\nnear (>=93% both, positive both):"); print(A[(A.win_dev >= 93) & (A.win_test >= 93) & (A.avg_dev > 0) & (A.avg_test > 0)].sort_values("win", ascending=False).round(2).head(15).to_string(index=False))
