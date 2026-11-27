"""H-2026-11-28-37: stocks - sell OTM put/call to expiry (h31 trades) with filters; keep cells with win >= 80% AND avg win >= 3x avg loss in BOTH 2019-22 and 2023-26."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, itertools, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
R = pd.read_csv(_SLR + "research/results/h31_lost_stock_trades.csv", parse_dates=["entry", "expiry"])
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill(); nc = S2.NIFTY.c
for s in R.stock.unique():
    c = S2.STOCKS[s].c; m = R.stock == s
    R.loc[m, "r1"] = c.pct_change().reindex(R.loc[m, "entry"]).values * 100; R.loc[m, "m50"] = (c > c.rolling(50).mean()).reindex(R.loc[m, "entry"]).values
    R.loc[m, "m200"] = (c > c.rolling(200).mean()).reindex(R.loc[m, "entry"]).values; R.loc[m, "rv20"] = (np.log(c).diff().rolling(20).std() * np.sqrt(252) * 100).reindex(R.loc[m, "entry"]).values
R["vix"] = vix.reindex(R.entry).values; R["nr1"] = nc.pct_change().reindex(R.entry).values * 100; R["n50"] = (nc > nc.rolling(50).mean()).reindex(R.entry).values
F = {"none": lambda d: np.ones(len(d), bool), "stock up day": lambda d: d.r1 > 0, "stock down day": lambda d: d.r1 < 0, "stock > 50DMA": lambda d: d.m50 == True, "stock < 50DMA": lambda d: d.m50 == False,
     "stock > 200DMA": lambda d: d.m200 == True, "VIX<16": lambda d: d.vix < 16, "VIX<20": lambda d: d.vix < 20, "Nifty up day": lambda d: d.nr1 > 0, "Nifty > 50DMA": lambda d: d.n50 == True,
     "stock rv20<25": lambda d: d.rv20 < 25, "stock rv20<35": lambda d: d.rv20 < 35}
base = list(F.items()); combos = base + [(f"{a} & {b}", (lambda fa, fb: lambda d: fa(d) & fb(d))(fa, fb)) for (a, fa), (b, fb) in itertools.combinations(base[1:], 2)]
def st(x):
    w, l = x[x > 0], x[x <= 0]
    return (x > 0).mean() * 100, (w.mean() / -l.mean()) if len(l) and len(w) and l.mean() < 0 else np.inf, (w.sum() / -l.sum()) if len(l) and l.sum() < 0 else np.inf
rows = []
for (typ, k, otm), g in R.groupby(["type", "sessions", "otm"]):
    for fn, f in combos:
        x = g[f(g).astype(bool)]
        if len(x) < 200: continue
        d = (x.entry < "2023-01-01").values; v = x.short_pnl_pct_spot.values
        if d.sum() < 100 or (~d).sum() < 100: continue
        wd, rd, pd_ = st(v[d]); wt, rt, pt = st(v[~d]); wa, ra, pa = st(v)
        rows.append(dict(type=typ, sessions=k, otm=otm, filt=fn, n=len(x), win_dev=wd, win_test=wt, rr_dev=rd, rr_test=rt, pf_all=pa, avg_pct_spot=v.mean(), avg_win=v[v > 0].mean(), avg_loss=v[v <= 0].mean() if (v <= 0).any() else 0,
                         worst_pct_spot=v.min(), stocks_pos=int((x.groupby("stock").short_pnl.sum() > 0).sum()), stocks=x.stock.nunique()))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h37_stock_pf3.csv", index=False)
ok = A[(A.win_dev >= 80) & (A.win_test >= 80) & (A.rr_dev >= 3) & (A.rr_test >= 3)]
json.dump(ok.round(4).to_dict("records"), open(_SLR + "research/results/results_h37.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 80)
print("stock cells meeting both:", len(ok), "of", len(A)); print(ok.sort_values("pf_all", ascending=False).round(3).head(30).to_string(index=False))
