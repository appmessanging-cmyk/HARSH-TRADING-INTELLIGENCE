"""H-2026-11-28-34: Lost Strategy opposite (sell OTM index put, hold to expiry) with a regime filter chosen on 2019-2022, checked on 2023-2026.
Goal: >= 95% profitable in BOTH periods with positive average. Filters: VIX level, Nifty vs 200/50-DMA, 20-day realised vol, recent drawdown, strike distance in sigma."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, itertools, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
R = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"]); R = R[R.type == "PE"]
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
for u, D in [("NIFTY", S2.NIFTY), ("BANKNIFTY", S2.INDICES["BANK"])]:
    c = D.c; feat = pd.DataFrame({"m200": c > c.rolling(200).mean(), "m50": c > c.rolling(50).mean(), "rv20": np.log(c).diff().rolling(20).std() * np.sqrt(252) * 100,
                                  "dd20": (c / c.rolling(20).max() - 1) * 100, "r5": c.pct_change(5) * 100})
    m = R.und == u
    for col in feat: R.loc[m, col] = feat[col].reindex(R.loc[m, "entry"]).values
R["vix"] = vix.reindex(R.entry).values
FILT = {"none": lambda d: np.ones(len(d), bool)}
for v in [14, 16, 18, 20, 22]: FILT[f"VIX<{v}"] = (lambda v: lambda d: d.vix < v)(v)
FILT["above 200DMA"] = lambda d: d.m200 == True; FILT["above 50DMA"] = lambda d: d.m50 == True; FILT["above 50&200DMA"] = lambda d: (d.m50 == True) & (d.m200 == True)
for r in [12, 15, 18]: FILT[f"rv20<{r}"] = (lambda r: lambda d: d.rv20 < r)(r)
FILT["dd20>-3%"] = lambda d: d.dd20 > -3; FILT["5d move>-2%"] = lambda d: d.r5 > -2
base = list(FILT.items()); combos = base + [(f"{a} & {b}", (lambda fa, fb: lambda d: fa(d) & fb(d))(fa, fb)) for (a, fa), (b, fb) in itertools.combinations(base[1:], 2)]
rows = []
for (u, k, otm), g in R.groupby(["und", "sessions", "otm"]):
    for fn, f in combos:
        x = g[f(g).astype(bool)]
        if len(x) < 80: continue
        d = (x.entry < "2023-01-01").values
        if d.sum() < 40 or (~d).sum() < 40: continue
        s = x.short_pnl.values
        rows.append(dict(und=u, sessions=k, otm=otm, filt=fn, n=len(x), n_dev=int(d.sum()), n_test=int((~d).sum()), win_dev=(s[d] > 0).mean() * 100, win_test=(s[~d] > 0).mean() * 100,
                         avg_dev=s[d].mean(), avg_test=s[~d].mean(), worst_dev=s[d].min(), worst_test=s[~d].min(), avg_prem=x.prem.mean(), weeks_per_year=len(x) / 7.9))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h34_lost_filtered.csv", index=False)
ok = A[(A.win_dev >= 95) & (A.win_test >= 95) & (A.avg_dev > 0) & (A.avg_test > 0)]
# selection rule declared before looking at test: best dev average among dev-qualifying cells, then report its test
dq = A[(A.win_dev >= 95) & (A.avg_dev > 0) & (A.n_dev >= 60)].sort_values("avg_dev", ascending=False)
json.dump(dict(both=ok.round(3).to_dict("records"), dev_selected=dq.head(10).round(3).to_dict("records")), open(_SLR + "research/results/results_h34.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 60)
print("cells passing BOTH:", len(ok), "of", len(A)); print(ok.sort_values("avg_test", ascending=False).round(2).head(25).to_string(index=False))
print("\nDEV-SELECTED (chosen without test) top 10 and their test result:"); print(dq.head(10).round(2).to_string(index=False))
