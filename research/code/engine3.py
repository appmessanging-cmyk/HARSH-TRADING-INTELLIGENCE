"""Round 3: MCX-style commodities in INR (international futures x USD/INR, from Yahoo) + final all-asset bundle.
Rules fixed in advance; in-sample 2004-2014, out-of-sample 2015-2026."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import runpy, json, math, numpy as np, pandas as pd, io, contextlib
D = _SLR + "data/"
with contextlib.redirect_stdout(io.StringIO()):
    E2 = runpy.run_path(_SLR + "research/code/engine2.py")
run_w, st, full, rets = E2["run_w"], E2["st"], E2["full"], E2["rets"]
FUT = 0.0006          # MCX: CTT 0.05% sell + exchange/GST/stamp + 1 tick slippage, per side (approx)

def yf(s): return pd.read_csv(D + f"yf_{s}.csv", parse_dates=["t"], index_col="t")["c"]
fx = yf("INR=X")
names = {"CRUDE": "CL=F", "NATGAS": "NG=F", "COPPER": "HG=F", "GOLD": "GC=F", "SILVER": "SI=F"}
P = {}
for k, s in names.items():
    p = yf(s); p = p.where(p > 0).ffill()                 # Apr-2020 negative crude print treated as untradeable
    idx = p.index.intersection(fx.index)
    P[k] = (p.reindex(idx) * fx.reindex(idx)).dropna()
P = pd.concat(P, axis=1).ffill().dropna()
P = P[P.index >= "2004-01-01"]
R = P.pct_change().fillna(0).clip(-0.35, 0.35)            # guard against roll/print glitches
OUT = {"commodity_data": [str(P.index[0].date()), str(P.index[-1].date()), len(P)]}

sma200, sma50 = P.rolling(200).mean(), P.rolling(50).mean(); m6 = P / P.shift(126) - 1
def hyst(on, off):
    x = pd.DataFrame(np.nan, index=P.index, columns=P.columns); x[on] = 1; x[off] = 0; return x.ffill().fillna(0)
T = hyst((P > sma200 * 1.02) & (m6 > 0), (P < sma200 * 0.98) | (m6 < 0))       # trend
F = hyst((T == 1) & (P > sma50 * 1.01), (T == 0) | (P < sma50 * 0.99))          # trend + 50-DMA fast exit
vol = R.rolling(60).std() * math.sqrt(252)
iv = (1 / vol).div((1 / vol).sum(axis=1), axis=0).fillna(0)                      # inverse-vol weights

res = {}
for c in P.columns:
    one = pd.DataFrame(0.0, index=P.index, columns=P.columns)
    for nm, W in [("buy & hold", 1.0), ("trend 200-DMA+6m", T[c]), ("trend + 50-DMA exit", F[c])]:
        w = one.copy(); w[c] = W
        r, H = run_w(R, w, FUT); res[f"{c} {nm}"] = full(r, H); rets[f"{c} {nm}"] = r
def addp(nm, W):
    r, H = run_w(R, W, FUT); res[nm] = full(r, H); rets[nm] = r
addp("Commodity basket buy & hold (equal weight)", pd.DataFrame(0.2, index=P.index, columns=P.columns))
addp("Commodity trend portfolio (inverse-vol, each with own trend)", iv * T)
addp("Commodity trend portfolio + 50-DMA exits", iv * F)
# rotation: top 2 by 6m momentum among those in trend, monthly
me = set(P.index[P.index.get_indexer(P.resample("ME").last().index, method="ffill")])
Wr = pd.DataFrame(0.0, index=P.index, columns=P.columns); cur = pd.Series(0.0, index=P.columns)
for d in P.index:
    if d in me:
        sc = m6.loc[d][T.loc[d] == 1].dropna(); cur = pd.Series(0.0, index=P.columns)
        if len(sc): cur[sc.nlargest(2).index] = 1 / 2
    Wr.loc[d] = cur * T.loc[d]
addp("Commodity rotation (top 2 by 6-m momentum, in trend)", Wr)
OUT["commodities"] = res

# ---- final all-asset bundle, 2005-2026 (fixed weights, monthly rebalance approximated by daily fixed mix)
nf = "F1 A + exit below 50-DMA"; sb = [k for k in rets if k.startswith("B with F1")][0]
btc = rets["BTC 40-week trend"]
bundles = {
 "Final bundle: 40% Nifty F1 + 25% Sector F1 + 35% Commodity trend": {nf: .40, sb: .25, "Commodity trend portfolio (inverse-vol, each with own trend)": .35},
 "Final bundle + 5% BTC trend (Nifty 38 / Sector 24 / Commodity 33 / BTC 5)": {nf: .38, sb: .24, "Commodity trend portfolio (inverse-vol, each with own trend)": .33, "BTC": .05},
}
def align(cols):
    """Join return series from different holiday calendars without losing days: compound to value curves,
    put them on the union of dates (carry the last value on a market holiday), then take returns again."""
    eq = pd.concat({k: (1 + v).cumprod() for k, v in cols.items()}, axis=1, sort=True).ffill()
    start = max(v.index[0] for k, v in cols.items() if k != "BTC"); eq = eq[eq.index >= start].bfill()   # BTC sleeve sits in 0% cash before Aug-2017
    return eq.pct_change().fillna(0)
fin = {}
for bn, wts in bundles.items():
    cols = {}
    for k, w in wts.items():
        if k == "BTC":   # weekly series -> spread each weekly return evenly across that week's trading days
            daily = rets[nf].index
            cols[k] = btc
        else: cols[k] = rets[k]
    M = align(cols); M = M[M.index >= "2005-01-01"]
    rr = sum(M[k] * w for k, w in wts.items()); rets[bn] = rr
    fin[bn] = dict(all=st(rr, None, 261), IS=st(rr, None, 261, "2005", "2014-12-31"), OOS=st(rr, None, 261, "2015-01-01", "2100"))
bh = rets["Nifty buy & hold"]
fin["Nifty buy & hold"] = dict(all=st(bh[bh.index >= "2005-01-01"]), IS=st(bh, None, 252, "2005", "2014-12-31"), OOS=st(bh, None, 252, "2015-01-01", "2100"))
FB = list(bundles)[0]
M = align({"Nifty F1": rets[nf], "Sector F1": rets[sb], "Commodity trend": rets["Commodity trend portfolio (inverse-vol, each with own trend)"]}).resample("W").apply(lambda x: (1+x).prod()-1)
OUT["final_corr"] = M.corr().round(2).to_dict()
# Monte Carlo on final bundle monthly returns (6-month blocks, 10-year paths)
mret = (1 + rets[FB]).resample("ME").prod() - 1; rng = np.random.default_rng(11); dds, cg = [], []
for _ in range(10000):
    idx = []
    while len(idx) < 120: s = rng.integers(0, len(mret) - 6); idx += range(s, s + 6)
    x = mret.values[idx[:120]]; e = np.cumprod(1 + x); dds.append((e / np.maximum.accumulate(e) - 1).min()); cg.append(e[-1] ** 0.1 - 1)
OUT["final_mc"] = dict(maxDD_median=round(np.median(dds)*100, 1), maxDD_1in20=round(np.percentile(dds, 5)*100, 1),
                       CAGR_median=round(np.median(cg)*100, 1), CAGR_p5=round(np.percentile(cg, 5)*100, 1), prob_loss_decade=round(np.mean(np.array(cg) < 0)*100, 1))
yr = align({"Nifty B&H": bh, "Final bundle": rets[FB]})
yr = yr[yr.index >= "2005-01-01"]
OUT["final_yearly"] = {str(y): {k: round(((1 + g[k]).prod() - 1) * 100, 1) for k in g} for y, g in yr.groupby(yr.index.year)}
OUT["final"] = fin
OUT["now"] = {c: dict(trend=int(T[c].iloc[-1]), fast=int(F[c].iloc[-1]), m6=round(m6[c].iloc[-1]*100, 1),
                      vs200=round((P[c].iloc[-1]/sma200[c].iloc[-1]-1)*100, 1)) for c in P.columns}
def curve(r, start):
    r = r[r.index >= start]; e = (1 + r).cumprod().resample("ME").last(); return [[str(i)[:7], round(float(v), 4)] for i, v in e.items()]
OUT["curves"] = {"final": {k: curve(rets[k], "2005-01-01") for k in ["Nifty buy & hold", FB, "Commodity trend portfolio (inverse-vol, each with own trend)"]}}
json.dump(OUT, open(_SLR + "research/results/results_round3.json", "w"), indent=1, default=str)
f = lambda s: f"{s['CAGR']}%/{s['MaxDD']}%/Sh{s['Sharpe']}" + (f"/T{s['Trades']}/W{s['Win']}" if 'Trades' in s else "")
for k, v in res.items(): print(f"{k:62}", "ALL", f(v['all']), "| IS", f(v['IS']), "| OOS", f(v['OOS']))
for k, v in fin.items(): print(f"{k:62}", "ALL", f(v['all']), "| IS", f(v['IS']), "| OOS", f(v['OOS']))
print(OUT["final_corr"]); print(OUT["final_mc"]); print(OUT["now"]); print(OUT["final_yearly"]); print(OUT["commodity_data"])
