"""FINAL MODEL: 'Market Weather' probability model.
For every market and every day it gives P(up) over 30, 60, 90, 120 and 180 trading days,
from the market's current 'pitch' (state) and how markets in the same group behaved in that state BEFORE that day.
States combine everything that tested useful: crash regime (normal / correction / crash / fear-peaked),
trend (above/below 200-DMA) and 3-month momentum. Walk-forward: each test year uses only past data."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, os, json, numpy as np, pandas as pd
D = _SLR + "data/"
def ld(p): s = pd.read_csv(p, parse_dates=["t"], index_col="t")["c"].astype(float); return s[~s.index.duplicated()].sort_index().where(lambda x: x > 0).ffill().dropna()
nifty = ld(D + "NIFTY.csv")
G = {"Indian indices": {}, "Indian stocks": {}, "MCX commodities (INR)": {}, "Crypto": {}}
G["Indian indices"]["NIFTY 50"] = nifty; G["Indian indices"]["SENSEX"] = ld(D + "SENSEX.csv")
for s in ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]:
    G["Indian indices"]["NIFTY " + s] = ld(D + s + ".csv")
for p in sorted(glob.glob(D + "stk/*.csv")):
    k = os.path.basename(p)[:-4]
    if k == "BAJFINANCE": continue
    s = ld(p); r = s.pct_change(); nr = nifty.pct_change().reindex(s.index)
    for t in r[(r.abs() > 0.30) & ((r - nr).abs() > 0.25)].index:
        i = s.index.get_loc(t); s.iloc[:i] *= s.iloc[i] / s.iloc[i-1]
    G["Indian stocks"][k] = s
fx = ld(D + "yf_INR=X.csv")
for k, s in {"CRUDEOIL": "CL=F", "NATURALGAS": "NG=F", "COPPER": "HG=F", "GOLD": "GC=F", "SILVER": "SI=F"}.items():
    p = ld(D + f"yf_{s}.csv"); i = p.index.intersection(fx.index); G["MCX commodities (INR)"][k] = (p.reindex(i) * fx.reindex(i)).dropna()
G["Crypto"]["BTC"] = ld(D + "yf_BTC-USD.csv"); G["Crypto"]["ETH"] = ld(D + "yf_ETH-USD.csv")
H = [30, 60, 90, 120, 180]

def states(px):
    hi = px.rolling(252, min_periods=120).max(); dd = px / hi - 1
    r = px.pct_change(); rv = r.rolling(20).std(); rvm = rv.rolling(252, min_periods=120).median(); vpk = rv.rolling(30).max()
    in_crash = (dd <= -0.20).rolling(60, min_periods=1).max().astype(bool)
    fear_peaked = in_crash & (vpk > 2 * rvm) & (rv < 0.7 * vpk)
    reg = np.select([fear_peaked, dd <= -0.20, dd <= -0.10], ["FearPeaked", "Crash", "Correction"], "Normal")
    trend = np.where(px > px.rolling(200).mean(), "Up", "Down")
    mom = np.where(px / px.shift(63) - 1 > 0, "+", "-")
    st = pd.Series([f"{a}|{b}|{c}" for a, b, c in zip(reg, trend, mom)], index=px.index)
    valid = hi.notna() & px.rolling(200).mean().notna() & px.shift(63).notna()
    return st[valid]

rows = []
for g, assets in G.items():
    for a, px in assets.items():
        st = states(px)
        df = pd.DataFrame({"group": g, "asset": a, "state": st})
        for h in H:
            f = px.shift(-h) / px - 1
            df[f"y{h}"] = (f.reindex(st.index) > 0).astype(float).where(f.reindex(st.index).notna())
            df[f"known{h}"] = pd.Series(px.index, index=px.index).shift(-h).reindex(st.index)   # date the outcome became known
        rows.append(df.reset_index().rename(columns={"t": "date", "index": "date"}))
ALL = pd.concat(rows, ignore_index=True)

M = 50   # shrinkage: thin states are pulled toward the group's base rate
def table(train, h):
    tr = train.dropna(subset=[f"y{h}"]); base = tr[f"y{h}"].mean()
    t = tr.groupby("state")[f"y{h}"].agg(["sum", "count"])
    t["p"] = (t["sum"] + base * M) / (t["count"] + M); t["indep"] = t["count"] / h
    return t, base

# walk-forward 2010-2026: for each test year, train only on outcomes known before 1 Jan of that year
pred = []
for g in G:
    Ag = ALL[ALL.group == g]
    for Y in range(2010, 2027):
        test = Ag[Ag.date.dt.year == Y]
        if test.empty: continue
        for h in H:
            train = Ag[Ag[f"known{h}"] < pd.Timestamp(f"{Y}-01-01")]
            if train[f"y{h}"].notna().sum() < 500: continue
            t, base = table(train, h)
            p = test.state.map(t["p"]).fillna(base); n_ind = test.state.map(t["indep"]).fillna(0)
            pred.append(pd.DataFrame({"group": g, "asset": test.asset, "date": test.date, "h": h, "p": p.values, "base": base,
                                      "indep": n_ind.values, "y": test[f"y{h}"].values}))
P = pd.concat(pred, ignore_index=True).dropna(subset=["y"])

def evaluate(df):
    acc = ((df.p > .5) == (df.y == 1)).mean(); always = df.y.mean()
    brier = ((df.p - df.y) ** 2).mean(); brier0 = ((df.base - df.y) ** 2).mean()
    conf = df[((df.p >= .75) | (df.p <= .35)) & (df.indep >= 20)]
    cacc = ((conf.p > .5) == (conf.y == 1)).mean() if len(conf) else np.nan
    hi = df[(df.p >= .80) & (df.indep >= 20)]
    return dict(days=len(df), accuracy=round(acc*100, 1), always_up=round(max(always, 1-always)*100, 1),
                skill_vs_base=round((1 - brier/brier0)*100, 1),
                confident_share=round(len(conf)/len(df)*100, 1), confident_accuracy=round(cacc*100, 1) if len(conf) else None,
                p80_share=round(len(hi)/len(df)*100, 1), p80_right=round(hi.y.mean()*100, 1) if len(hi) else None)
res = {}
for g in G:
    for h in H:
        d = P[(P.group == g) & (P.h == h)]
        if len(d): res[f"{g} | {h}d"] = evaluate(d)
# calibration (all groups, 60d)
cal = {}
d60 = P[P.h == 60]
for lo, hi in [(0, .35), (.35, .5), (.5, .6), (.6, .7), (.7, .8), (.8, 1.01)]:
    s = d60[(d60.p >= lo) & (d60.p < hi)]
    if len(s): cal[f"{lo:.2f}-{min(hi,1):.2f}"] = dict(share=round(len(s)/len(d60)*100, 1), actual_up=round(s.y.mean()*100, 1))

# today's forecast: train on everything known now
today = {}
tabs = {}
for g in G:
    Ag = ALL[ALL.group == g]
    for h in H: tabs[(g, h)] = table(Ag, h)
for g, assets in G.items():
    for a in assets:
        last = ALL[(ALL.group == g) & (ALL.asset == a)].iloc[-1]
        row = {"as_of": str(last.date.date()), "state": last.state}
        for h in H:
            t, base = tabs[(g, h)]
            row[f"P_up_{h}d"] = round(float(t["p"].get(last.state, base)) * 100, 1)
            row[f"history_{h}d"] = round(float(t["indep"].get(last.state, 0)), 1)
        today[f"{g} | {a}"] = row
# strongest states (for the rulebook)
book = {}
for g in G:
    t, base = tabs[(g, 60)]; t = t[t.indep >= 20].sort_values("p", ascending=False)
    book[g] = dict(base=round(base*100, 1), best=[(s, round(r.p*100, 1), round(r.indep, 1)) for s, r in t.head(3).iterrows()],
                   worst=[(s, round(r.p*100, 1), round(r.indep, 1)) for s, r in t.tail(3).iterrows()])
OUT = dict(walk_forward_2010_2026=res, calibration_60d=cal, today=today, rulebook_60d=book, shrinkage_M=M)
json.dump(OUT, open(_SLR + "research/results/results_model_final.json", "w"), indent=1, default=str)
for k, v in res.items(): print(f"{k:34}", v)
print("calibration 60d:", cal)
for g, b in book.items(): print(g, b)
for k, v in today.items():
    if "stocks" not in k: print(k, v)
