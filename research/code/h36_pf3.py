"""H-2026-11-28-36: win rate >= 80% AND profit at least 3x loss.
Two readings: (A) per trade: average win >= 3 x average loss; (B) overall: total profit >= 3 x total loss (profit factor >= 3).
Search: sell-put cells x regime filters (h29 trades, 2019-26), required in BOTH 2019-22 and 2023-26."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, itertools, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2

R = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"])
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
for u, D in [("NIFTY", S2.NIFTY), ("BANKNIFTY", S2.INDICES["BANK"])]:
    c = D.c; feat = pd.DataFrame({"m200": c > c.rolling(200).mean(), "m50": c > c.rolling(50).mean(), "rv20": np.log(c).diff().rolling(20).std() * np.sqrt(252) * 100,
                                  "dd20": (c / c.rolling(20).max() - 1) * 100, "r5": c.pct_change(5) * 100, "r1": c.pct_change() * 100})
    m = R.und == u
    for col in feat: R.loc[m, col] = feat[col].reindex(R.loc[m, "entry"]).values
R["vix"] = vix.reindex(R.entry).values
FILT = {"none": lambda d: np.ones(len(d), bool)}
for v in [14, 16, 18, 20]: FILT[f"VIX<{v}"] = (lambda v: lambda d: d.vix < v)(v)
FILT["above 200DMA"] = lambda d: d.m200 == True; FILT["above 50DMA"] = lambda d: d.m50 == True
for r in [12, 15, 18]: FILT[f"rv20<{r}"] = (lambda r: lambda d: d.rv20 < r)(r)
FILT["dd20>-3%"] = lambda d: d.dd20 > -3; FILT["5d move>-2%"] = lambda d: d.r5 > -2; FILT["up day"] = lambda d: d.r1 > 0; FILT["Nifty +0.8% day"] = lambda d: d.r1 >= 0.8
base = list(FILT.items()); combos = base + [(f"{a} & {b}", (lambda fa, fb: lambda d: fa(d) & fb(d))(fa, fb)) for (a, fa), (b, fb) in itertools.combinations(base[1:], 2)]
def st(s):
    w, l = s[s > 0], s[s <= 0]
    return dict(win=(s > 0).mean() * 100, pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else np.inf, rr=(w.mean() / -l.mean()) if len(l) and len(w) and l.mean() < 0 else np.inf, avg=s.mean())
rows = []
for (u, typ, k, otm), g in R.groupby(["und", "type", "sessions", "otm"]):
    for fn, f in combos:
        x = g[f(g).astype(bool)]
        if len(x) < 60: continue
        d = (x.entry < "2023-01-01").values
        if d.sum() < 30 or (~d).sum() < 30: continue
        s = x.short_pnl.values; a, b, al = st(s[d]), st(s[~d]), st(s)
        rows.append(dict(und=u, type=typ, sessions=k, otm=otm, filt=fn, n=len(x), n_dev=int(d.sum()), n_test=int((~d).sum()), win_dev=a["win"], win_test=b["win"], pf_dev=a["pf"], pf_test=b["pf"], pf_all=al["pf"],
                         rr_dev=a["rr"], rr_test=b["rr"], avg_pts=al["avg"], worst=s.min()))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h36_pf3.csv", index=False)
okB = A[(A.win_dev >= 80) & (A.win_test >= 80) & (A.pf_dev >= 3) & (A.pf_test >= 3)]
okA = A[(A.win_dev >= 80) & (A.win_test >= 80) & (A.rr_dev >= 3) & (A.rr_test >= 3)]
dq = A[(A.win_dev >= 80) & (A.pf_dev >= 3) & (A.n_dev >= 40)].sort_values("pf_dev", ascending=False)
json.dump(dict(B_both=okB.round(3).to_dict("records"), A_both=okA.round(3).to_dict("records"), dev_selected=dq.head(15).round(3).to_dict("records")), open(_SLR + "research/results/results_h36.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 60)
print("A (per-trade avg win >= 3x avg loss, win>=80% both):", len(okA)); print(okA.round(2).head(10).to_string(index=False))
print("\nB (profit factor >= 3, win>=80% both):", len(okB), "of", len(A)); print(okB.sort_values("pf_all", ascending=False).round(2).head(20).to_string(index=False))
print("\nDEV-SELECTED (chosen on 2019-22 only):"); print(dq.head(15).round(2).to_string(index=False)); print((dq.head(15).pf_test >= 3).sum(), "of 15 also PF>=3 in test;", ((dq.head(15).pf_test >= 3) & (dq.head(15).win_test >= 80)).sum(), "also win>=80")
