"""H-2026-12-03-50: user request 3-Dec-2026 - (a) every 3-star+ strategy must carry a stop-loss; (b) BANKNIFTY weekly rules (SELL-80 #5-#8,
NOT TRADABLE since NSE stopped BANKNIFTY weeklies in Nov-2024) re-tested on MONTHLY expiries.
Material change vs H-35/36 stop test (50-DMA sell-put only): applied to SELL-80 #1-#4 and I10 (NIFTY weekly) and to the monthly
BANKNIFTY versions of #5-#8. Method fixed before running (same as H-35): short put; stop = buy back when the put's daily HIGH reaches
premium x (1+s), filled at the stop price, or at the day's OPEN if it gaps above (worse fill); s in {none, +100%, +200%, +300%}.
Rs 200 per leg (a stop exit is a leg). Lot: NIFTY 65, BANKNIFTY 30. Stars: old rule on the WEAKER of 2019-22 / 2023-26.
Also reported: worst single-trade loss per lot vs the Rs 25,000 risk budget, and n per period (< 30 = INSUFFICIENT).
Note (guard): win rate is not used to select the stop level - every level is reported; 'monthly_short_premium_unfiltered' stays
paper-only, these rules are filtered. Writes research/results/h50_stoploss_monthly.csv and results_h50.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2, guard
guard.check("event_conditional_short_put_with_stop")
LOT = {"NIFTY": 65, "BANKNIFTY": 30}; COST = 200; BUDGET = 25000; SPLIT = "2023-01-01"
R = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"]); R = R[R.type == "PE"].copy()
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill(); R["vix"] = vix.reindex(R.entry).values
for u, D in [("NIFTY", S2.NIFTY), ("BANKNIFTY", S2.INDICES["BANK"])]:
    c = D.c; F = pd.DataFrame({"m50": c > c.rolling(50).mean(), "rv20": np.log(c).diff().rolling(20).std() * np.sqrt(252) * 100,
                               "dd20": (c / c.rolling(20).max() - 1) * 100, "r1": c.pct_change() * 100}); m = R.und == u
    for col in F: R.loc[m, col] = F[col].reindex(R.loc[m, "entry"]).values
# monthly expiry = the last listed expiry of its calendar month
mon = R.groupby([R.und, R.expiry.dt.to_period("M")]).expiry.transform("max"); R["monthly"] = R.expiry == mon
RULES = {   # id: (underlying, monthly?, sessions, otm %, filter)
    "SELL-80 #1": ("NIFTY", False, 3, 3, lambda d: d.r1 > 0), "SELL-80 #2": ("NIFTY", False, 3, 3, lambda d: d.r1 >= 0.8),
    "SELL-80 #3": ("NIFTY", False, 3, 4, lambda d: d.r1 >= 0.8), "SELL-80 #4": ("NIFTY", False, 7, 5, lambda d: (d.r1 > 0) & (d.vix < 16)),
    "I10": ("NIFTY", False, 7, 4, lambda d: d.r1 == d.r1),
    "SELL-80 #5 (BN monthly)": ("BANKNIFTY", True, 3, 4, lambda d: (d.dd20 > -3) & (d.r1 > 0)), "SELL-80 #6 (BN monthly)": ("BANKNIFTY", True, 5, 5, lambda d: (d.vix < 16) & (d.r1 > 0)),
    "SELL-80 #7 (BN monthly)": ("BANKNIFTY", True, 7, 6, lambda d: (d.rv20 < 15) & (d.r1 > 0)), "SELL-80 #8 (BN monthly)": ("BANKNIFTY", True, 5, 6, lambda d: (d.vix < 18) & (d.m50 == True))}
PATH = {}
for u in ("NIFTY", "BANKNIFTY"):
    P = pd.read_parquet(_SLR + f"data/opt_{u}.parquet", columns=["date", "expiry", "strike", "type", "open", "high", "close", "settle", "contracts"])
    P = P[(P.type == "PE") & (P.date >= "2019-01-01")]; P["px"] = np.where(P.contracts > 0, P.close, P.settle)
    P["hi"] = np.where(P.contracts > 0, P.high, P.px); P["op"] = np.where((P.contracts > 0) & (P.open > 0), P.open, P.px)
    PATH[u] = {k: g.sort_values("date") for k, g in P.groupby(["expiry", "strike"])}
def st(x):
    x = np.asarray(x, float); w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100 if len(x) else np.nan, rr=(w.mean() / -l.mean()) if len(w) and len(l) and l.mean() < 0 else np.inf,
                pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else np.inf)
def stars(m):
    w, rr, pf = m["win"], m["rr"], m["pf"]
    if w >= 90 and rr >= 20 and pf >= 5: return 5
    if w >= 80 and rr >= 20 and pf >= 5: return 4
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
rows, trades = [], []
for rid, (u, monthly, k, otm, f) in RULES.items():
    T = R[(R.und == u) & (R.sessions == k) & (R.otm == otm) & (R.monthly == monthly if monthly else True)]
    T = T[f(T).fillna(False).astype(bool)]
    for s in (None, 1.0, 2.0, 3.0):
        res = []
        for t in T.itertuples():
            g = PATH[u].get((t.expiry, t.strike)); pnl = None; legs = 1
            if s is not None and g is not None:
                lvl = t.prem * (1 + s)
                for row in g[g.date > t.entry].itertuples():
                    if row.date >= t.expiry: break
                    if row.op >= lvl: pnl = t.prem - row.op; break
                    if row.hi >= lvl: pnl = t.prem - lvl; break
                if pnl is not None: legs = 2
            if pnl is None: pnl = t.prem - t.payoff
            rs = pnl * LOT[u] - COST * legs; res.append((t.entry, rs))
            trades.append(dict(rule=rid, stop="none" if s is None else f"+{int(s * 100)}%", entry=t.entry, expiry=t.expiry, strike=t.strike, prem=t.prem, rs=rs))
        if not res: continue
        e = pd.to_datetime(pd.Series([r[0] for r in res])).values; x = np.array([r[1] for r in res]); a, b = st(x[e < np.datetime64(SPLIT)]), st(x[e >= np.datetime64(SPLIT)])
        W = dict(win=min(a["win"], b["win"]), rr=min(a["rr"], b["rr"]), pf=min(a["pf"], b["pf"]))
        rows.append(dict(rule=rid, stop="none" if s is None else f"+{int(s * 100)}%", trades=len(x), n_2019_22=a["n"], n_2023_26=b["n"], win_2019_22=round(a["win"], 1), win_2023_26=round(b["win"], 1),
                         rr=round(W["rr"], 2), pf=round(W["pf"], 2), stars=stars(W) if a["n"] and b["n"] else None, worst_rs=int(x.min()), avg_rs=int(x.mean()), total_rs=int(x.sum()),
                         worst_within_budget=bool(x.min() >= -BUDGET), enough=bool(a["n"] >= 30 and b["n"] >= 30)))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h50_stoploss_monthly.csv", index=False); pd.DataFrame(trades).to_csv(_SLR + "research/results/h50_trades.csv", index=False)
A["ok3"] = (A.stars >= 3) & A.worst_within_budget & A.enough & (A.stop != "none")
json.dump(dict(hypothesis="H-2026-12-03-50", created=str(pd.Timestamp.now(tz="UTC")), rows=A.to_dict("records"),
               three_star_with_stop=A[A.ok3].to_dict("records")), open(_SLR + "research/results/results_h50.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 100); print(A.drop(columns=["ok3"]).to_string(index=False)); print("3-star WITH a stop, worst within Rs 25,000, 30+ trades per period:", int(A.ok3.sum()))
