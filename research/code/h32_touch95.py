"""H-2026-11-28-32: a '95% success' prediction+trade from 2019. Prediction: 'price will trade at least x% ABOVE today's close within N sessions' (daily high).
Trade: buy at close (futures/stock), sell at +x% when touched, else exit at the N-th close. Filters chosen on 2019-2022, checked on 2023-2026.
Same for the short side ('x% below')."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
def rsi(c, n):
    g = c.diff(); u = g.clip(lower=0).ewm(alpha=1 / n).mean(); d = (-g.clip(upper=0)).ewm(alpha=1 / n).mean(); return 100 - 100 / (1 + u / d)
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
INS = [("NIFTY", S2.NIFTY), ("BANKNIFTY", S2.INDICES["BANK"])] + [(k, S2.STOCKS[k]) for k in TOP]
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill(); nifc = S2.NIFTY.c
rows = []
for u, D in INS:
    D = D[D.index >= "2017-01-01"]; c, h, l = D.c, D.h, D.l
    m200 = c.rolling(200).mean(); m50 = c.rolling(50).mean(); r2 = rsi(c, 2); r14 = rsi(c, 14); r1 = c.pct_change(); dd20 = c / c.rolling(20).max() - 1
    F = {"ALL": pd.Series(True, c.index), "above 200DMA": c > m200, "above 50&200DMA": (c > m50) & (c > m200), "RSI2<10": r2 < 10, "RSI2<10 & above 200DMA": (r2 < 10) & (c > m200),
         "down day <-1%": r1 < -0.01, "down day & above 200DMA": (r1 < -0.01) & (c > m200), "3 down closes & above 200DMA": ((c.diff() < 0).rolling(3).sum() == 3) & (c > m200),
         "5% below 20d high & above 200DMA": (dd20 < -0.05) & (c > m200), "VIX<15 & above 200DMA": (vix.reindex(c.index).values < 15) & (c > m200)}
    for N in [5, 10, 20]:
        fh = pd.concat([h.shift(-k) for k in range(1, N + 1)], axis=1); fl = pd.concat([l.shift(-k) for k in range(1, N + 1)], axis=1); endc = c.shift(-N)
        for x in [0.003, 0.005, 0.01, 0.02]:
            tgt = c * (1 + x); hit = fh.ge(tgt, axis=0); first = hit.values.argmax(axis=1); any_ = hit.values.any(axis=1)
            res = np.where(any_, x, (endc / c - 1).values)                                  # long: take +x when touched else N-day close
            # max adverse before exit (for risk): min low up to the hit day (or N)
            lows = fl.values / c.values[:, None] - 1; mae = np.array([lows[i, :first[i] + 1].min() if any_[i] else lows[i].min() for i in range(len(c))])
            T = pd.DataFrame({"hit": any_, "res": res, "mae": mae}, index=c.index).iloc[:-N]
            T = T[T.index >= "2019-01-01"]
            for fn, fm in F.items():
                m = fm.reindex(T.index).fillna(False).values.astype(bool); t = T[m]
                if len(t) < 30: continue
                dv, ts = t[t.index < "2023-01-01"], t[t.index >= "2023-01-01"]
                if len(dv) < 20 or len(ts) < 15: continue
                rows.append(dict(und=u, kind="index" if u in ("NIFTY", "BANKNIFTY") else "stock", N=N, x_pct=x * 100, filt=fn, n_dev=len(dv), hit_dev=dv.hit.mean() * 100, n_test=len(ts), hit_test=ts.hit.mean() * 100,
                                 ev_dev=dv.res.mean() * 100, ev_test=ts.res.mean() * 100, worst_test=ts.res.min() * 100, mae_p5_test=np.percentile(ts.mae, 5) * 100))
R = pd.DataFrame(rows); R.to_csv(_SLR + "research/results/h32_touch95.csv", index=False)
# pooled across stocks
S = R[R.kind == "stock"].groupby(["N", "x_pct", "filt"]).apply(lambda g: pd.Series(dict(stocks=len(g), n_test=g.n_test.sum(), hit_dev=np.average(g.hit_dev, weights=g.n_dev), hit_test=np.average(g.hit_test, weights=g.n_test),
        ev_dev=np.average(g.ev_dev, weights=g.n_dev), ev_test=np.average(g.ev_test, weights=g.n_test), stocks_hit95=int((g.hit_test >= 95).sum())))).reset_index()
S.to_csv(_SLR + "research/results/h32_touch95_stocks.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 80)
I = R[R.kind == "index"]; ok = I[(I.hit_dev >= 95) & (I.hit_test >= 95) & (I.ev_dev > 0) & (I.ev_test > 0)].sort_values(["x_pct", "ev_test"], ascending=False)
print("INDEX cells >=95% both periods & positive average:", len(ok)); print(ok.round(2).head(30).to_string(index=False))
oks = S[(S.hit_dev >= 95) & (S.hit_test >= 95) & (S.ev_dev > 0) & (S.ev_test > 0)].sort_values(["x_pct", "ev_test"], ascending=False)
print("\nSTOCKS pooled cells >=95% both & positive:", len(oks)); print(oks.round(2).head(30).to_string(index=False))
