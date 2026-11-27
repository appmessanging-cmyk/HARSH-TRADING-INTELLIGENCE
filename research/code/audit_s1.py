"""Section 1 audit: challenge the reported 55-66% out-of-sample accuracy table.
Checks: (1) recompute; (2) leakage; (3) how much is just upward drift (balanced accuracy, accuracy of DOWN calls);
(4) effective sample size / confidence intervals with overlapping labels; (5) survivorship bias in stocks;
(6) what creates trading value: do the model's states separate DIRECTION or separate RISK (size of losses)?
(7) economic test: does trading the probabilities beat always-long after costs?"""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import runpy, io, contextlib, json, numpy as np, pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
    E = runpy.run_path(_SLR + "model_final.py")
ALL, P, G, H = E["ALL"], E["P"], E["G"], E["H"]
OUT = {}

# (1)+(3)+(4) recompute accuracy, balanced accuracy, down-call accuracy, effective-N confidence interval
def wilson(k, n, z=1.96):
    p = k/n; d = 1+z*z/n; c = p+z*z/(2*n); h = z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)); return (c-h)/d, (c+h)/d
rec = {}
for g in G:
    for h in H:
        d = P[(P.group == g) & (P.h == h)]
        if d.empty: continue
        call_up = d.p > .5; y = d.y == 1
        acc = (call_up == y).mean()
        tpr = (call_up & y).sum() / y.sum(); tnr = (~call_up & ~y).sum() / (~y).sum()
        n_assets = d.asset.nunique(); n_eff = len(d) / h / max(1, n_assets ** 0.5)   # overlap + cross-asset correlation
        lo, hi = wilson(acc * n_eff, n_eff)
        rec[f"{g} | {h}d"] = dict(accuracy=round(acc*100, 1), share_up_days=round(y.mean()*100, 1), share_of_calls_up=round(call_up.mean()*100, 1),
                                  balanced_accuracy=round((tpr + tnr) / 2 * 100, 1), down_calls=int((~call_up).sum()),
                                  down_call_right=round((~y[~call_up]).mean()*100, 1) if (~call_up).any() else None,
                                  effective_independent_obs=round(n_eff, 0), ci95=f"{lo*100:.0f}-{hi*100:.0f}%")
OUT["recomputed"] = rec

# (2) leakage check: every training outcome must be known before the test year starts
leak = []
for g in G:
    Ag = ALL[ALL.group == g]
    for Y in [2012, 2018, 2024]:
        for h in H:
            tr = Ag[Ag[f"known{h}"] < pd.Timestamp(f"{Y}-01-01")]
            leak.append(bool((tr[f"known{h}"] >= pd.Timestamp(f"{Y}-01-01")).any()) or bool((tr.date >= pd.Timestamp(f"{Y}-01-01")).any()))
OUT["leakage_found"] = any(leak)

# (5) survivorship: stocks list = today's large caps. Compare their up-rate with the Nifty index over the same days
st = ALL[ALL.group == "Indian stocks"]; ix = ALL[(ALL.group == "Indian indices") & (ALL.asset == "NIFTY 50")]
OUT["survivorship"] = {f"{h}d": dict(todays_large_caps_up=round(st[f"y{h}"].mean()*100, 1), nifty_index_up=round(ix[f"y{h}"].mean()*100, 1)) for h in H}

# (6) direction vs risk: per state, P(up) spread vs average-loss / tail spread (pooled Indian indices, 60d and 120d)
def fwd(px, h): return px.shift(-h) / px - 1
risk = {}
for h in [60, 120]:
    rows = []
    for a, px in G["Indian indices"].items():
        s = E["states"](px); f = fwd(px, h).reindex(s.index)
        rows.append(pd.DataFrame({"state": s, "f": f}))
    R = pd.concat(rows).dropna()
    t = R.groupby("state")["f"].agg(n="count", up=lambda x: (x > 0).mean()*100, mean=lambda x: x.mean()*100,
                                     worst5=lambda x: x.quantile(0.05)*100, loss_avg=lambda x: x[x < 0].mean()*100)
    t["indep"] = t.n / h; t = t[t.indep >= 10].round(1)
    risk[f"{h}d"] = dict(table=t.sort_values("worst5").to_dict("index"),
                         spread_up_pts=round(t.up.max() - t.up.min(), 1), spread_worst5_pts=round(t.worst5.max() - t.worst5.min(), 1),
                         spread_mean_pts=round(t["mean"].max() - t["mean"].min(), 1))
OUT["direction_vs_risk"] = risk

# (7) economic value: Nifty, size position by the model's 120d probability vs always long vs avoid-worst-state rule
nifty = G["Indian indices"]["NIFTY 50"]; r = nifty.pct_change().fillna(0); cr = 1.06 ** (1/252) - 1
p120 = P[(P.asset == "NIFTY 50") & (P.h == 120)].set_index("date").p.reindex(nifty.index)
s = E["states"](nifty).reindex(nifty.index)
def sim(pos, start="2010-01-01"):
    pos = pos.reindex(nifty.index).ffill().fillna(0)
    held = pos.shift(1).fillna(0); turn = held.diff().abs().fillna(0)
    ret = (held * r + (1 - held) * cr - turn * 0.0007 - (turn > 0) * 35 / 1e6)[nifty.index >= start]
    e = (1 + ret).cumprod(); yrs = len(ret) / 252
    neg = ret[ret < 0]
    return dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1),
                Sharpe=round(ret.mean()/ret.std()*np.sqrt(252), 2), Sortino=round(ret.mean()/neg.std()*np.sqrt(252), 2), time_in=round(held.mean()*100))
crashy = s.str.startswith("Crash|Down") | s.str.startswith("Correction|Down")
OUT["economic"] = {
    "Always long Nifty": sim(pd.Series(1.0, index=nifty.index)),
    "Long when model P(up,120d) > 0.60": sim((p120 > .60).astype(float).where(p120.notna())),
    "Size = model P(up,120d) scaled 0..1 (2p-1, floor 0)": sim(((2 * p120 - 1) * 2).clip(0, 1).where(p120.notna())),
    "Long except in 'Crash/Correction + downtrend' states": sim((~crashy).astype(float).where(s.notna())),
}
json.dump(OUT, open(_SLR + "research/results/results_audit_s1.json", "w"), indent=1, default=str)
for k, v in rec.items(): print(f"{k:34}", v)
print("leakage found:", OUT["leakage_found"]); print("survivorship:", OUT["survivorship"])
for h, v in risk.items():
    print("== states", h, "spread up", v["spread_up_pts"], "| spread worst-5%", v["spread_worst5_pts"], "| spread mean", v["spread_mean_pts"])
    for st_, row in v["table"].items(): print("   ", f"{st_:22}", row)
for k, v in OUT["economic"].items(): print(k, v)
