"""H-2026-11-29-43: search for NEW strategies that meet the user's star rule (history only, 2006-2026).
Instruments: 15 NSE indices + the F&O stocks with data from 2006. Signals: event / mean-reversion / fear / calendar patterns (no standalone trend
filters, no stock momentum selection - both blocked by guard). Trade: buy at the signal day's close, exit after k sessions at the close
(futures-like, % of price), 0.10% round-trip cost, ONE trade at a time (no overlapping trades).
Star rule (weaker of 2006-2015 / 2016-2026): 3 = win>=85, R:R>=3, P/L>=3 | 2 = (win>=80,R:R>=3,P/L>=3) or (R:R>=1.5,P/L>=2) | 1 = rest.
Minimum 10 trades in EACH period. Writes research/results/h43_star_search.csv and results_h43_new_strategies.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, glob, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2, guard
guard.check("event_conditional_swing_index_stock")
COST = 0.10; START = "2006-01-01"; SPLIT = "2016-01-01"
vix = S2.VIX
INS = {k: v[["o", "h", "l", "c"]] for k, v in S2.INDICES.items()}
for f in glob.glob(_SLR + "data/stk/*.csv"):
    x = pd.read_csv(f); x["t"] = pd.to_datetime(x.t); x = x.set_index("t")[["o", "h", "l", "c"]].dropna()
    if x.index[0] <= pd.Timestamp("2006-06-30"): INS["STK:" + _os.path.basename(f)[:-4]] = x
def rsi(c, n):
    d = c.diff(); u = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + u / dn)
def signals(D, is_index):
    c, o, h, l = D.c, D.o, D.h, D.l; r = c.pct_change(); m200 = c.rolling(200).mean(); hi252 = c.rolling(252).max(); dd = c / hi252 - 1
    r2 = rsi(c, 2); bbl = c.rolling(20).mean() - 2 * c.rolling(20).std(); ibs = (c - l) / (h - l).replace(0, np.nan)
    down = (r < 0).astype(int); streak = down.groupby((down == 0).cumsum()).cumsum()
    S = {"RSI2<5": r2 < 5, "RSI2<10 & above 200DMA": (r2 < 10) & (c > m200), "3 red days in a row": streak == 3, "5 red days in a row": streak == 5,
         "20-day low & above 200DMA": (c <= c.rolling(20).min()) & (c > m200), "fell 3%+ in a day": r <= -0.03, "fell 5%+ in 5 days": c.pct_change(5) <= -0.05,
         "fell 8%+ in 10 days": c.pct_change(10) <= -0.08, "10% below 52w high (first day)": (dd <= -0.10) & (dd.shift() > -0.10),
         "15% below 52w high (first day)": (dd <= -0.15) & (dd.shift() > -0.15), "20% below 52w high (first day)": (dd <= -0.20) & (dd.shift() > -0.20),
         "30% below 52w high (first day)": (dd <= -0.30) & (dd.shift() > -0.30), "below lower Bollinger band": c < bbl, "below lower Bollinger & above 200DMA": (c < bbl) & (c > m200),
         "closed near day low (IBS<0.1) & above 200DMA": (ibs < 0.1) & (c > m200), "gap down 1.5%+": o / c.shift() - 1 <= -0.015, "gap down 1.5%+ & closed green": (o / c.shift() - 1 <= -0.015) & (c > o),
         "last trading day of month": c.index.to_series().dt.month.shift(-1, fill_value=0).values != c.index.month,
         "10% below 200DMA": c / m200 - 1 <= -0.10, "20% below 200DMA": c / m200 - 1 <= -0.20, "3 red weeks then a green day": (c.pct_change(15) <= -0.04) & (r > 0) & (streak.shift() >= 2)}
    if is_index:
        v = vix.reindex(c.index).ffill()
        S.update({"India VIX above 25": v > 25, "India VIX above 30": v > 30, "India VIX jumped 20%+ in a day": v.pct_change() >= 0.20, "VIX above 25 & market green": (v > 25) & (r > 0)})
    return {k: pd.Series(s, index=c.index).fillna(False).astype(bool) for k, s in S.items()}
def trades(c, sig, k):
    idx = np.flatnonzero(sig.values); out = []; nxt = 0; cv = c.values; dt = c.index
    for i in idx:
        if i < nxt or i + k >= len(cv) or dt[i] < pd.Timestamp(START): continue
        out.append((dt[i], (cv[i + k] / cv[i] - 1) * 100 - COST)); nxt = i + k + 1
    return out
def st(x):
    x = np.asarray(x); w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100 if len(x) else np.nan, rr=(w.mean() / -l.mean()) if len(l) and len(w) else (np.inf if len(w) else 0),
                pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else (np.inf if len(w) else 0), avg=x.mean() if len(x) else np.nan)
def stars(w, rr, pf):
    if w >= 90 and rr >= 20 and pf >= 5: return 5
    if w >= 80 and rr >= 20 and pf >= 5: return 4
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
rows = []
for name, D in INS.items():
    D = D[D.index >= "2004-01-01"]; c = D.c
    for sn, sig in signals(D, not name.startswith("STK:")).items():
        for k in (5, 10, 20, 40, 60, 120, 250):
            T = trades(c, sig, k)
            if len(T) < 20: continue
            a = [x for d, x in T if d < pd.Timestamp(SPLIT)]; b = [x for d, x in T if d >= pd.Timestamp(SPLIT)]
            if len(a) < 10 or len(b) < 10: continue
            A, B, C = st(a), st(b), st([x for _, x in T])
            w, rr, pf = min(A["win"], B["win"]), min(A["rr"], B["rr"]), min(A["pf"], B["pf"])
            rows.append(dict(instrument=name.replace("STK:", ""), kind="stock" if name.startswith("STK:") else "index", signal=sn, hold=k, trades=C["n"], n_a=A["n"], n_b=B["n"],
                             win=w, rr=rr, pf=pf, avg_pct=C["avg"], win_a=A["win"], win_b=B["win"], pf_a=A["pf"], pf_b=B["pf"], worst=min(x for _, x in T), stars=stars(w, rr, pf)))
R = pd.DataFrame(rows); R.to_csv(_SLR + "research/results/h43_star_search.csv", index=False)
print("cells tested:", len(R)); print(R.stars.value_counts().sort_index(ascending=False).to_string())
