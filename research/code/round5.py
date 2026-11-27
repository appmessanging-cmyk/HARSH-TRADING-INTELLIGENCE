"""Round 5: BSE Sensex, individual large-cap stocks, and 'pitch conditions' (VIX and trend regimes)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import runpy, io, contextlib, glob, os, json, math, numpy as np, pandas as pd
D = _SLR + "data/"
with contextlib.redirect_stdout(io.StringIO()):
    E2 = runpy.run_path(_SLR + "research/code/engine2.py")
run_w, st, full = E2["run_w"], E2["st"], E2["full"]
EQ = 0.0015
def load(p): return pd.read_csv(p, parse_dates=["t"], index_col="t")["c"].astype(float)
OUT = {}

def rules(px):
    s200, s50 = px.rolling(200).mean(), px.rolling(50).mean(); m12 = px / px.shift(252) - 1
    def hy(on, off):
        p = pd.Series(np.nan, index=px.index); p[on] = 1; p[off] = 0; return p.ffill().fillna(0)
    A = hy((px > s200*1.02) & (m12 > 0), (px < s200*0.98) | (m12 < 0))
    F1 = hy((A == 1) & (px > s50*1.01), (A == 0) | (px < s50*0.99))
    return A, F1

def hit_table(px, vix=None):
    t = {}; s200 = px.rolling(200).mean()
    for h in [20, 60, 90, 126, 252]:
        f = (px.shift(-h) / px - 1).dropna(); ab = (px > s200).reindex(f.index) & s200.reindex(f.index).notna()
        t[h] = dict(all=round((f > 0).mean()*100, 1), above200=round((f[ab] > 0).mean()*100, 1), below200=round((f[~ab & s200.reindex(f.index).notna()] > 0).mean()*100, 1))
    return t

# ---------- Sensex
sx = load(D + "SENSEX.csv"); OUT["sensex_data"] = [str(sx.index[0].date()), str(sx.index[-1].date()), len(sx)]
OUT["sensex_hit"] = hit_table(sx)
Rs = sx.pct_change().fillna(0).to_frame("S"); A, F1 = rules(sx); sres = {}
for nm, pos in [("Sensex buy & hold", pd.Series(1.0, index=sx.index)), ("Sensex trend (200-DMA + 12m)", A), ("Sensex trend + 50-DMA exit (F1)", F1)]:
    r, H = run_w(Rs, pos.to_frame("S"), EQ); sres[nm] = full(r, H)
OUT["sensex"] = sres

# ---------- Pitch conditions on Nifty (VIX regime x trend regime)
nifty = load(D + "NIFTY.csv"); vix = load(D + "VIX.csv").reindex(nifty.index).ffill()
s200 = nifty.rolling(200).mean(); pitch = {}
vb = pd.cut(vix, [0, 13, 17, 22, 30, 200], labels=["VIX <13 (calm)", "13-17", "17-22", "22-30", "VIX >30 (panic)"])
for h in [20, 60, 126]:
    f = nifty.shift(-h) / nifty - 1
    df = pd.DataFrame({"f": f, "vb": vb, "tr": np.where(nifty > s200, "above 200-DMA", "below 200-DMA")}).dropna()
    df = df[df.index >= "2009-03-01"]
    g = df.groupby(["vb", "tr"], observed=True)["f"]
    pitch[h] = {f"{a} · {b}": dict(up=round((v > 0).mean()*100, 1), median=round(v.median()*100, 2), days=len(v), indep=round(len(v)/h, 1)) for (a, b), v in g}
OUT["pitch"] = pitch

# ---------- Individual stocks
stocks = {}
for p in sorted(glob.glob(D + "stk/*.csv")):
    s = load(p); s = s[~s.index.duplicated()]
    if len(s) < 800: continue
    r = s.pct_change()
    nr = nifty.pct_change().reindex(s.index)
    fixes = r[(r.abs() > 0.30) & ((r - nr).abs() > 0.25)].index          # split / bonus jumps: rescale history before
    for t in fixes:
        i = s.index.get_loc(t); f = s.iloc[i] / s.iloc[i-1]; s.iloc[:i] = s.iloc[:i] * f
    if len(fixes) > 3: OUT.setdefault("excluded_bad_data", []).append(os.path.basename(p)[:-4]); continue
    stocks[os.path.basename(p)[:-4]] = (s, len(fixes))
OUT["stocks_n"] = len(stocks); OUT["corporate_action_fixes"] = {k: v[1] for k, v in stocks.items() if v[1]}
per = {}; rets_bh, rets_f1 = {}, {}
for k, (s, _) in stocks.items():
    R1 = s.pct_change().fillna(0).to_frame("X"); A, F1 = rules(s)
    rb, _ = run_w(R1, pd.Series(1.0, index=s.index).to_frame("X"), EQ)
    rf, Hf = run_w(R1, F1.to_frame("X"), EQ)
    per[k] = dict(bh=st(rb), f1=st(rf, Hf), start=str(s.index[0].date()))
    rets_bh[k], rets_f1[k] = rb, rf
OUT["stocks_each"] = per
bh_c = np.array([v["bh"]["CAGR"] for v in per.values()]); f1_c = np.array([v["f1"]["CAGR"] for v in per.values()])
bh_d = np.array([v["bh"]["MaxDD"] for v in per.values()]); f1_d = np.array([v["f1"]["MaxDD"] for v in per.values()])
OUT["stocks_summary"] = dict(stocks=len(per), median_CAGR_bh=round(float(np.median(bh_c)), 2), median_CAGR_f1=round(float(np.median(f1_c)), 2),
                             f1_beats_bh_return=int((f1_c > bh_c).sum()), median_DD_bh=round(float(np.median(bh_d)), 1), median_DD_f1=round(float(np.median(f1_d)), 1),
                             f1_smaller_DD=int((f1_d > bh_d).sum()))
# equal-weight portfolios (each stock enters when its history starts)
Mb = pd.concat(rets_bh, axis=1, sort=True); Mf = pd.concat(rets_f1, axis=1, sort=True)
pb = Mb.mean(axis=1, skipna=True); pf = Mf.mean(axis=1, skipna=True)
# cross-sectional momentum: top 10 by 12-1 month return, monthly, only when Nifty F1 is on
P = pd.concat({k: v[0] for k, v in stocks.items()}, axis=1, sort=True).ffill(); RP = P.pct_change().fillna(0)
score = P.shift(21) / P.shift(252) - 1
_, nF1 = rules(nifty); nF1 = nF1.reindex(P.index).ffill().fillna(0)
me = set(P.index[P.index.get_indexer(P.resample("ME").last().index, method="ffill")])
W = pd.DataFrame(0.0, index=P.index, columns=P.columns); pick = pd.Series(0.0, index=P.columns)
for d in P.index:
    if d in me:
        sc = score.loc[d].dropna(); pick = pd.Series(0.0, index=P.columns)
        if len(sc) >= 20: pick[sc.nlargest(10).index] = 0.1
    W.loc[d] = pick * nF1.loc[d]
rm, Hm = run_w(RP, W, EQ); rm = rm[rm.index >= "2002-01-01"]; Hm = Hm.loc[rm.index]
pb = pb[pb.index >= "2002-01-01"]; pf = pf[pf.index >= "2002-01-01"]
OUT["stock_portfolios"] = {"Equal-weight 49 large caps, buy & hold": full(pb), "Equal-weight, each with its own trend + 50-DMA exit": full(pf),
                           "Top-10 momentum (12-1 m), monthly, only when Nifty F1 is on": full(rm, Hm)}
OUT["momentum_now"] = list((score.iloc[-1].dropna().nlargest(10).round(3) * 100).items())
OUT["stock_signals_now"] = {k: int(rules(v[0])[1].iloc[-1]) for k, v in stocks.items()}
json.dump(OUT, open(_SLR + "research/results/results_round5.json", "w"), indent=1, default=str)
f = lambda s: f"{s['CAGR']}%/{s['MaxDD']}%/Sh{s['Sharpe']}"
print(OUT["sensex_data"], json.dumps(OUT["sensex_hit"]))
for k, v in sres.items(): print(k, "ALL", f(v["all"]), "| IS", f(v["IS"]), "| OOS", f(v["OOS"]))
for h, t in pitch.items():
    print("H", h); [print("   ", k, v) for k, v in t.items()]
print(OUT["stocks_summary"], OUT["corporate_action_fixes"])
for k, v in OUT["stock_portfolios"].items(): print(k, "ALL", f(v["all"]), "| IS", f(v["IS"]), "| OOS", f(v["OOS"]))
print(OUT["momentum_now"]); print(sum(OUT["stock_signals_now"].values()), "of", len(stocks), "stocks have F1 ON")
