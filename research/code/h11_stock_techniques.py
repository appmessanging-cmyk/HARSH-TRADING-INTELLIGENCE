"""H-2026-11-27-11: every common technique on 48 stocks (profit focus)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, warnings, numpy as np, pandas as pd
from scipy.stats import t as tdist
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
VIX = S2.VIX.copy(); NIFTY = S2.NIFTY.c
def rsi(c, n): d = c.diff(); up = d.clip(lower=0).ewm(alpha=1 / n).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n).mean(); return 100 - 100 / (1 + up / dn)
def signals(df):
    o, h, l, c, v = df.o, df.h, df.l, df.c, df.v.replace(0, np.nan); S = {}
    body = c - o; rng = (h - l).replace(0, np.nan); lw = np.minimum(o, c) - l; uw = h - np.maximum(o, c)
    s20, s50, s200 = c.rolling(20).mean(), c.rolling(50).mean(), c.rolling(200).mean(); up200 = c > s200
    sd20 = c.rolling(20).std(); r2, r14 = rsi(c, 2), rsi(c, 14)
    ema12, ema26 = c.ewm(span=12).mean(), c.ewm(span=26).mean(); macd = ema12 - ema26; sig = macd.ewm(span=9).mean()
    ll14, hh14 = l.rolling(14).min(), h.rolling(14).max(); stk = 100 * (c - ll14) / (hh14 - ll14); stk_d = stk.rolling(3).mean()
    tp = (h + l + c) / 3; cci = (tp - tp.rolling(20).mean()) / (0.015 * tp.rolling(20).apply(lambda x: np.abs(x - x.mean()).mean(), raw=True))
    atr14 = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1).rolling(14).mean()
    vix = VIX.reindex(c.index).ffill(); mkt_up = (NIFTY > NIFTY.rolling(200).mean()).reindex(c.index).ffill().fillna(False)
    # ---- candlesticks
    S["Bullish engulfing"] = (body.shift() < 0) & (body > 0) & (o <= c.shift()) & (c >= o.shift())
    S["Hammer"] = (lw >= 2 * body.abs()) & (uw <= 0.3 * body.abs() + 0.1 * rng) & (c < c.rolling(10).mean())
    S["Morning star"] = (body.shift(2) < 0) & (body.shift(1).abs() < 0.3 * body.shift(2).abs()) & (body > 0) & (c > (o.shift(2) + c.shift(2)) / 2)
    S["Piercing line"] = (body.shift() < 0) & (o < l.shift()) & (c > (o.shift() + c.shift()) / 2) & (c < o.shift())
    S["Three white soldiers"] = (body > 0) & (body.shift() > 0) & (body.shift(2) > 0) & (c > c.shift()) & (c.shift() > c.shift(2))
    S["Doji after 3 down days"] = (body.abs() <= 0.1 * rng) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3))
    S["Inside bar breakout up"] = (h.shift(1) <= h.shift(2)) & (l.shift(1) >= l.shift(2)) & (c > h.shift(1))
    S["NR7 breakout up"] = ((h - l).shift() <= (h - l).shift().rolling(7).min()) & (c > h.shift())
    S["Gap down then close green"] = (o < l.shift()) & (c > o)
    S["Bullish marubozu"] = (body > 0) & (body >= 0.9 * rng) & (rng > atr14)
    # ---- indicators
    S["RSI(2) < 10"] = r2 < 10
    S["RSI(2) < 10 and above 200-DMA"] = (r2 < 10) & up200
    S["RSI(14) < 30"] = r14 < 30
    S["RSI(14) crosses up 30"] = (r14 > 30) & (r14.shift() <= 30)
    S["MACD bullish cross"] = (macd > sig) & (macd.shift() <= sig.shift())
    S["MACD cross below zero"] = (macd > sig) & (macd.shift() <= sig.shift()) & (macd < 0)
    S["Golden cross 50/200"] = (s50 > s200) & (s50.shift() <= s200.shift())
    S["20/50 MA cross up"] = (s20 > s50) & (s20.shift() <= s50.shift())
    S["Pullback to 20-DMA in uptrend"] = up200 & (s20 > s50) & (l <= s20) & (c > s20)
    S["Bollinger lower band close"] = c < s20 - 2 * sd20
    S["Bollinger lower band in uptrend"] = (c < s20 - 2 * sd20) & up200
    S["Bollinger squeeze breakout up"] = ((4 * sd20 / s20) <= (4 * sd20 / s20).rolling(120).quantile(0.1)).shift().fillna(False) & (c > s20 + 2 * sd20)
    S["Stochastic < 20 cross up"] = (stk < 20) & (stk > stk_d) & (stk.shift() <= stk_d.shift())
    S["CCI < -100 turns up"] = (cci > -100) & (cci.shift() <= -100)
    S["Williams %R < -90"] = ((hh14 - c) / (hh14 - ll14) * -100) < -90
    S["Donchian 20-day breakout"] = c > h.shift().rolling(20).max()
    S["52-week high breakout"] = c > h.shift().rolling(252).max()
    S["3 down days"] = (c < c.shift()) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3))
    S["5 down days"] = (c.diff() < 0).astype(int).rolling(5).sum() == 5
    S["Close below 10-day low"] = c < l.shift().rolling(10).min()
    S["Fall > 2 ATR in a day"] = (c.shift() - c) > 2 * atr14.shift()
    S["10% below 20-day high in uptrend"] = (c < 0.9 * h.rolling(20).max()) & up200
    # ---- volume
    vr = v / v.rolling(20).mean()
    S["Volume spike up day (>2x)"] = (vr > 2) & (body > 0)
    S["Volume spike down day (>2x)"] = (vr > 2) & (body < 0)
    S["Up day on rising volume above 50-DMA"] = (body > 0) & (vr > 1.5) & (c > s50)
    # ---- VIX / market
    S["VIX > 25"] = vix > 25
    S["VIX first cross above 30"] = (vix > 30) & (vix.shift() <= 30)
    S["VIX up > 20% in a day"] = vix / vix.shift() - 1 > 0.2
    S["VIX falling from > 25 (fear peaked)"] = (vix.shift(5) > 25) & (vix < 0.8 * vix.rolling(10).max())
    S["Nifty below 200-DMA & stock RSI(2)<10"] = (~mkt_up) & (r2 < 10)
    # ---- combinations
    S["Uptrend + hammer"] = S["Hammer"] & up200
    S["Uptrend + bullish engulfing"] = S["Bullish engulfing"] & up200
    S["Uptrend + 3 down days + RSI(2)<10"] = up200 & S["3 down days"] & (r2 < 10)
    S["Market uptrend + stock 52w breakout + volume"] = mkt_up & S["52-week high breakout"] & (vr > 1.5)
    S["Oversold cluster (RSI2<5, BB lower, 3 down)"] = (r2 < 5) & (c < s20 - 2 * sd20) & S["3 down days"]
    return {k: v.fillna(False).astype(bool) for k, v in S.items()}
import os
H = [int(x) for x in os.environ.get("H_LIST", "5,10,20").split(",")]; rows = []
if os.environ.get("TOP30"):
    liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
    S2.STOCKS = {k: S2.STOCKS[k] for k in sorted(liq, key=liq.get, reverse=True)[:30]}; print("TOP30:", list(S2.STOCKS))
for k, df in S2.STOCKS.items():
    df = df[df.index >= "2007-01-01"]
    if len(df) < 1000: continue
    S = signals(df); ent = df.o.shift(-1)
    for h in H:
        fwd = df.c.shift(-h) / ent - 1
        base = pd.DataFrame({"date": df.index, "stock": k, "h": h, "sig": "__BASE__", "r": fwd.values})
        rows.append(base.dropna())
        for nm, m in S.items():
            sel = m.values & fwd.notna().values
            if sel.any(): rows.append(pd.DataFrame({"date": df.index[sel], "stock": k, "h": h, "sig": nm, "r": fwd.values[sel]}))
D = pd.concat(rows, ignore_index=True)
def per(d0, d1): return D[(D.date >= d0) & (D.date <= d1)]
P = {"discovery": per("2008-01-01", "2017-12-31"), "confirmation": per("2018-01-01", "2024-06-30"), "recent_consumed": per("2024-07-01", "2026-12-31")}
COST = 0.0025; out = []
for nm in [s for s in D.sig.unique() if s != "__BASE__"]:
    for h in H:
        rec = dict(signal=nm, h=h)
        for pn, X in P.items():
            s = X[(X.sig == nm) & (X.h == h)]; b = X[(X.sig == "__BASE__") & (X.h == h)]
            if len(s) < 20: rec[pn] = dict(n=int(len(s))); continue
            dm = s.groupby("date").r.mean(); bm = b.groupby("date").r.mean().reindex(dm.index)
            lift_d = (dm - bm).dropna(); tt = lift_d.mean() / (lift_d.std() / np.sqrt(len(lift_d))) if len(lift_d) > 5 and lift_d.std() > 0 else 0
            rec[pn] = dict(n=int(len(s)), win=round(float((s.r > 0).mean()) * 100, 1), avg_gross=round(float(s.r.mean()) * 100, 2), base_win=round(float((b.r > 0).mean()) * 100, 1), base_avg=round(float(b.r.mean()) * 100, 2),
                           lift_avg=round(float(s.r.mean() - b.r.mean()) * 100, 2), net_avg=round(float(s.r.mean() - COST) * 100, 2), p_lift=float(1 - tdist.cdf(tt, max(len(lift_d) - 1, 1))))
        out.append(rec)
ps = np.array([r["discovery"].get("p_lift", 1.0) for r in out]); o_ = np.argsort(ps); m = len(ps); k_ = 0
for i, j in enumerate(o_, 1):
    if ps[j] <= 0.05 * i / m: k_ = i
sig_bh = set(o_[:k_])
for i, r in enumerate(out):
    d, c = r["discovery"], r["confirmation"]
    r["BH_significant_discovery"] = i in sig_bh
    r["verdict"] = ("PASSED (forward candidate)" if i in sig_bh and d.get("lift_avg", 0) > 0 and c.get("n", 0) >= 100 and c.get("lift_avg", -1) > 0 and c.get("net_avg", -1) > 0 else "FAILED")
tag = os.environ.get("OUT_TAG", "")
json.dump(dict(tests=len(out), bh_count=int(k_), results=out), open(_SLR + f"research/results/results_h11_stock_techniques{tag}.json", "w"), indent=1)
if os.environ.get("NINETY"):
    hits = []
    for nm in D.sig.unique():
        for h in H:
            ok = True; info = {}
            for pn in ["discovery", "confirmation"]:
                s_ = P[pn][(P[pn].sig == nm) & (P[pn].h == h)]
                months = s_.date.dt.to_period("M").nunique(); w = (s_.r > 0).mean() * 100 if len(s_) else 0
                info[pn] = (len(s_), months, round(w, 1), round(s_.r.mean() * 100, 2) if len(s_) else None)
                if not (len(s_) >= 100 and months >= 20 and w >= 90): ok = False
            hits.append((nm, h, ok, info))
    best = sorted(hits, key=lambda x: -min(x[3]["discovery"][2], x[3]["confirmation"][2]))[:15]
    print("\n>=90% IN BOTH PERIODS:", [(a, b) for a, b, ok, _ in hits if ok])
    print("TOP 15 by worst-period win rate (n, months, win%, avg%):")
    for a, b, ok, i in best: print(f"  {a:45s} hold {b:3d}d  disc {i['discovery']}  conf {i['confirmation']}")
R = pd.DataFrame([dict(signal=r["signal"], h=r["h"], n_conf=r["confirmation"].get("n"), win_conf=r["confirmation"].get("win"), base_win=r["confirmation"].get("base_win"), avg_conf=r["confirmation"].get("avg_gross"),
                       lift_conf=r["confirmation"].get("lift_avg"), net_conf=r["confirmation"].get("net_avg"), win_disc=r["discovery"].get("win"), lift_disc=r["discovery"].get("lift_avg"), BH=r["BH_significant_discovery"],
                       win_recent=r["recent_consumed"].get("win"), avg_recent=r["recent_consumed"].get("avg_gross"), verdict=r["verdict"]) for r in out])
R.to_csv(_SLR + f"research/results/h11_stock_techniques_table{tag}.csv", index=False)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200)
print("tests", len(out), "BH significant in discovery:", k_, "| PASSED:", (R.verdict.str.startswith("PASSED")).sum())
print("\nTOP 15 BY CONFIRMATION WIN RATE:\n", R.sort_values("win_conf", ascending=False).head(15).to_string(index=False))
print("\nPASSED:\n", R[R.verdict.str.startswith("PASSED")].sort_values("lift_conf", ascending=False).to_string(index=False))
print("\nmax win rate any test (confirmation):", R.win_conf.max())
