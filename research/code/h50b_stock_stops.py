"""H-2026-12-03-50b: same stop-loss test as H-50 (user request 3-Dec-2026), for the STOCK option sellers SELL-80 #9, #10, #11 and I11.
Trades = h31 (30 liquid stocks, monthly expiries, 2019-2026). Strike recovered as the listed strike (same expiry/type) whose entry-day price
equals the recorded premium, nearest to spot x (1 -/+ otm%). Stop = buy back when the option's daily HIGH reaches premium x (1+s),
fill at the stop or at the OPEN if it gaps above; s in {none, +100%, +200%, +300%}. P&L in % of the share price at entry (as h31/h42),
cost as in h31 plus the same cost again for a stop exit. Stars: old rule, weaker of 2019-22 / 2023-26 (profit/loss: all years as h42).
Writes research/results/h50b_stock_stops.csv; rows are appended to results_h50.json under 'stock_rows'."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2, guard
guard.check("event_conditional_short_put_with_stop")
LAB = "/home/user/strategy-lab/"
def res(n): p = _SLR + "research/results/" + n; return p if _os.path.exists(p) else LAB + "research/results/" + n
R = pd.read_csv(res("h31_lost_stock_trades.csv"), parse_dates=["entry", "expiry"])
nc = S2.NIFTY.c
for s in R.stock.unique():
    c = S2.STOCKS[s].c; m = R.stock == s
    R.loc[m, "r1"] = c.pct_change().reindex(R.loc[m, "entry"]).values * 100; R.loc[m, "m50"] = (c > c.rolling(50).mean()).reindex(R.loc[m, "entry"]).values
    R.loc[m, "m200"] = (c > c.rolling(200).mean()).reindex(R.loc[m, "entry"]).values; R.loc[m, "S0"] = c.reindex(R.loc[m, "entry"]).values
R["nr1"] = nc.pct_change().reindex(R.entry).values * 100
RULES = {"SELL-80 #9": ("PE", 10, 12, lambda d: (d.m50 == False) & (d.m200 == True)), "SELL-80 #10": ("CE", 7, 12, lambda d: (d.r1 < 0) & (d.nr1 > 0)),
         "SELL-80 #11": ("PE", 7, 10, lambda d: (d.m50 == False) & (d.m200 == True)), "I11": ("PE", 10, 10, lambda d: d.r1 == d.r1)}
sel = pd.concat([R[(R.type == t) & (R.sessions == k) & (R.otm == o)][f(R[(R.type == t) & (R.sessions == k) & (R.otm == o)]).fillna(False).astype(bool)].assign(rule=rid) for rid, (t, k, o, f) in RULES.items()])
O = pd.read_parquet(_SLR + "data/opt_STK.parquet" if _os.path.exists(_SLR + "data/opt_STK.parquet") else LAB + "data/opt_STK.parquet",
                    columns=["sym", "date", "expiry", "strike", "type", "open", "high", "close", "settle", "contracts"])
O = O[O.sym.isin(sel.stock.unique()) & O.expiry.isin(sel.expiry.unique()) & O.type.isin(["PE", "CE"])]
O["px"] = np.where(O.contracts > 0, O.close, O.settle); O["hi"] = np.where(O.contracts > 0, O.high, O.px); O["op"] = np.where((O.contracts > 0) & (O.open > 0), O.open, O.px)
G = {k: g.sort_values("date") for k, g in O.groupby(["sym", "expiry", "type", "strike"])}
DAY = {k: g for k, g in O.groupby(["sym", "expiry", "type", "date"])}
def st(x):
    x = np.asarray(x, float); w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100 if len(x) else np.nan, rr=(w.mean() / -l.mean()) if len(w) and len(l) and l.mean() < 0 else np.inf, pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else np.inf)
def stars(m):
    w, rr, pf = m["win"], m["rr"], m["pf"]
    if w >= 90 and rr >= 20 and pf >= 5: return 5
    if w >= 80 and rr >= 20 and pf >= 5: return 4
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
rows, miss = [], 0
for rid in RULES:
    T = sel[sel.rule == rid]
    for s in (None, 1.0, 2.0, 3.0):
        out = []
        for t in T.itertuples():
            payoff = t.long_pnl + t.prem; cost = (t.prem - payoff) - t.short_pnl; pnl = None; legs = 1
            if s is not None:
                d = DAY.get((t.stock, t.expiry, t.type, t.entry))
                if d is None or not len(d): miss += 1
                else:
                    K = t.S0 * (1 - t.otm / 100) if t.type == "PE" else t.S0 * (1 + t.otm / 100)
                    c = d[np.isclose(d.px, t.prem, atol=0.051)]; c = c if len(c) else d
                    k = float(c.iloc[(c.strike - K).abs().argmin()].strike); g = G.get((t.stock, t.expiry, t.type, k)); lvl = t.prem * (1 + s)
                    if g is not None:
                        for row in g[g.date > t.entry].itertuples():
                            if row.date >= t.expiry: break
                            if row.op >= lvl: pnl = t.prem - row.op; break
                            if row.hi >= lvl: pnl = t.prem - lvl; break
                    if pnl is not None: legs = 2
            if pnl is None: pnl = t.prem - payoff
            out.append((t.entry, (pnl - cost * legs) / t.S0 * 100))
        e = pd.to_datetime(pd.Series([o[0] for o in out])).values; x = np.array([o[1] for o in out])
        a, b, al = st(x[e < np.datetime64("2023-01-01")]), st(x[e >= np.datetime64("2023-01-01")]), st(x)
        W = dict(win=min(a["win"], b["win"]), rr=min(a["rr"], b["rr"]), pf=al["pf"])
        rows.append(dict(rule=rid, stop="none" if s is None else f"+{int(s * 100)}%", trades=len(x), n_2019_22=a["n"], n_2023_26=b["n"], win_2019_22=round(a["win"], 1), win_2023_26=round(b["win"], 1),
                         rr=round(W["rr"], 2), pf=round(W["pf"], 2), stars=stars(W), worst_pct_of_share=round(float(x.min()), 2), avg_pct=round(float(x.mean()), 3)))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h50b_stock_stops.csv", index=False)
J = json.load(open(_SLR + "research/results/results_h50.json")); J["stock_rows"] = A.to_dict("records"); J["stock_missing_entry_day"] = miss
json.dump(J, open(_SLR + "research/results/results_h50.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); print(A.to_string(index=False)); print("entry-day rows missing:", miss)
