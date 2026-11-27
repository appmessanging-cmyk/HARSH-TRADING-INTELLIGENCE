"""FII / participant positioning test (NSE participant-wise open interest, daily, 2011-2026).
Does FII index-futures positioning LEAD Nifty (useful) or FOLLOW it (useless for prediction)?
Do positioning extremes (FII very short / very long; retail clients very long / very short) give better odds?"""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, os, json, numpy as np, pandas as pd
D = _SLR + "data/"
rows = []
for f in sorted(glob.glob(D + "nse_poi/2*.csv")):
    try:
        df = pd.read_csv(f, skiprows=1); df.columns = [c.strip() for c in df.columns]
        df["Client Type"] = df["Client Type"].astype(str).str.strip()
        r = {"t": pd.Timestamp(os.path.basename(f)[:8])}
        for who in ["FII", "Client", "Pro", "DII"]:
            x = df[df["Client Type"].str.upper() == who.upper()]
            if x.empty: continue
            x = x.iloc[0]
            g = lambda c: float(str(x[c]).replace(",", ""))
            r[f"{who}_fut_long"], r[f"{who}_fut_short"] = g("Future Index Long"), g("Future Index Short")
            r[f"{who}_call_long"], r[f"{who}_put_long"] = g("Option Index Call Long"), g("Option Index Put Long")
            r[f"{who}_call_short"], r[f"{who}_put_short"] = g("Option Index Call Short"), g("Option Index Put Short")
        rows.append(r)
    except Exception: pass
P = pd.DataFrame(rows).set_index("t").sort_index()
nifty = pd.read_csv(D + "NIFTY.csv", parse_dates=["t"], index_col="t")["c"]
P = P[P.index.isin(nifty.index)]
for who in ["FII", "Client", "Pro"]:
    P[f"{who}_ratio"] = P[f"{who}_fut_long"] / (P[f"{who}_fut_long"] + P[f"{who}_fut_short"])
    # options: bullish exposure = calls long + puts short, bearish = puts long + calls short
    P[f"{who}_opt_bull"] = (P[f"{who}_call_long"] + P[f"{who}_put_short"]) / (P[f"{who}_call_long"] + P[f"{who}_put_short"] + P[f"{who}_put_long"] + P[f"{who}_call_short"])
px = nifty.reindex(P.index)
OUT = {"days": len(P), "from": str(P.index[0].date()), "to": str(P.index[-1].date())}

# 1) lead or lag?  correlation of 5-day change in FII ratio with PAST vs FUTURE 5/20-day Nifty returns
d5 = P["FII_ratio"].diff(5)
ll = {}
for h in [5, 20]:
    past = px / px.shift(h) - 1; fut = px.shift(-h) / px - 1
    ll[f"{h}d"] = dict(corr_with_past_return=round(d5.corr(past), 3), corr_with_future_return=round(d5.corr(fut), 3))
OUT["lead_or_lag"] = ll

# 2) extremes: forward returns by bucket (thresholds from the past only: rolling 1-year percentile)
def pct_rank(s): return s.rolling(250, min_periods=120).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
res = {}
for who, col in [("FII futures long-ratio", "FII_ratio"), ("Client (retail) futures long-ratio", "Client_ratio"),
                 ("FII options bullishness", "FII_opt_bull"), ("Client options bullishness", "Client_opt_bull")]:
    pr = pct_rank(P[col]); tab = {}
    for lab, m in [("Bottom 10% of past year (most bearish)", pr <= 0.10), ("10-30%", (pr > .1) & (pr <= .3)), ("Middle 30-70%", (pr > .3) & (pr <= .7)),
                   ("70-90%", (pr > .7) & (pr <= .9)), ("Top 10% of past year (most bullish)", pr > 0.90)]:
        row = {}
        for h in [5, 20, 60]:
            f = (px.shift(-h) / px - 1)[m].dropna()
            if len(f) >= 20: row[h] = dict(up=round((f > 0).mean()*100, 1), med=round(f.median()*100, 2), indep=round(len(f)/h, 1))
        tab[lab] = row
    res[who] = tab
# absolute FII levels too (popular rule of thumb)
tab = {}
for lab, m in [("FII ratio < 25% (heavily short)", P.FII_ratio < .25), ("25-40%", (P.FII_ratio >= .25) & (P.FII_ratio < .40)),
               ("40-60%", (P.FII_ratio >= .40) & (P.FII_ratio < .60)), ("> 60% (heavily long)", P.FII_ratio >= .60)]:
    row = {}
    for h in [5, 20, 60]:
        f = (px.shift(-h) / px - 1)[m].dropna()
        if len(f) >= 20: row[h] = dict(up=round((f > 0).mean()*100, 1), med=round(f.median()*100, 2), indep=round(len(f)/h, 1), days=len(f))
    tab[lab] = row
res["FII futures long-ratio (absolute levels)"] = tab
OUT["buckets"] = res
base = {h: round(((px.shift(-h) / px - 1).dropna() > 0).mean()*100, 1) for h in [5, 20, 60]}
OUT["base_any_day"] = base
# 3) a simple rule: long Nifty when FII ratio is rising (5-day change > 0) vs always long, with costs
r = px.pct_change().fillna(0); cr = 1.06 ** (1/252) - 1
def sim(pos):
    held = pos.shift(1).fillna(0); turn = held.diff().abs().fillna(0)
    ret = held * r + (1 - held) * cr - turn * 0.0007 - (turn > 0) * 35 / 1e6
    e = (1 + ret).cumprod(); yrs = len(ret) / 252
    return dict(CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2), maxDD=round((e/e.cummax()-1).min()*100, 1), Sharpe=round(ret.mean()/ret.std()*np.sqrt(252), 2), switches=int((turn > 0).sum()))
OUT["rules"] = {"Always long Nifty": sim(pd.Series(1.0, index=px.index)),
                "Long only when FII ratio rose over last 5 days": sim((d5 > 0).astype(float)),
                "Long unless FII ratio in top 10% of past year (contrarian)": sim((pct_rank(P.FII_ratio) <= 0.9).astype(float)),
                "Long only when FII ratio in bottom 30% of past year (contrarian buy)": sim((pct_rank(P.FII_ratio) <= 0.3).astype(float))}
OUT["now"] = {k: round(float(P[k].iloc[-1]), 3) for k in ["FII_ratio", "Client_ratio", "FII_opt_bull", "Client_opt_bull"]}
OUT["now"]["FII_ratio_pct_of_past_year"] = round(float(pct_rank(P.FII_ratio).iloc[-1]) * 100, 1)
OUT["now"]["as_of"] = str(P.index[-1].date())
json.dump(OUT, open(_SLR + "research/results/results_fii.json", "w"), indent=1, default=str)
print(OUT["days"], OUT["from"], OUT["to"]); print("lead/lag:", ll); print("base:", base)
for who, tab in res.items():
    print("==", who)
    for lab, row in tab.items(): print(f"   {lab:42}", " | ".join(f"{h}d up {x['up']}% (med {x['med']}%, n {x['indep']})" for h, x in row.items()))
for k, v in OUT["rules"].items(): print(k, v)
print("now:", OUT["now"])
