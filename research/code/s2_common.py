"""Shared data + causal feature builders for Section 2 research."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, os, numpy as np, pandas as pd
D = _SLR + "data/"
def ohlc(p):
    df = pd.read_csv(p, parse_dates=["t"], index_col="t")[["o", "h", "l", "c", "v"]].astype(float)
    df = df[~df.index.duplicated()].sort_index()
    df = df[(df.c > 0) & (df.h >= df.l)]
    df["o"] = df.o.where(df.o > 0, df.c.shift(1)); return df.dropna()
def adjust_splits(df, ref):
    r = df.c.pct_change(); nr = ref.pct_change().reindex(df.index)
    for t in r[(r.abs() > 0.30) & ((r - nr).abs() > 0.25)].index:
        i = df.index.get_loc(t); f = df.c.iloc[i] / df.c.iloc[i-1]
        df.iloc[:i, :4] *= f; df.iloc[:i, 4] /= f
    return df
NIFTY = ohlc(D + "NIFTY.csv"); VIX = ohlc(D + "VIX.csv").c
INDICES = {"NIFTY": NIFTY, "SENSEX": ohlc(D + "SENSEX.csv")}
for s in ["BANK", "IT", "PHARMA", "FMCG", "AUTO", "METAL", "ENERGY", "REALTY", "MEDIA", "PSUBANK", "INFRA", "MID100", "NEXT50"]:
    INDICES[s] = ohlc(D + s + ".csv")
STOCKS = {}
for p in sorted(glob.glob(D + "stk/*.csv")):
    k = os.path.basename(p)[:-4]
    if k == "BAJFINANCE": continue
    df = adjust_splits(ohlc(p), NIFTY.c)
    if len(df) > 1500: STOCKS[k] = df

def atr(df, n=14):
    tr = pd.concat([df.h - df.l, (df.h - df.c.shift()).abs(), (df.l - df.c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()
def eff_ratio(c, n):
    return (c - c.shift(n)).abs() / c.diff().abs().rolling(n).sum()
def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/n).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/n).mean(); return 100 - 100 / (1 + up / dn)

def base_features(df):
    c = df.c; r = np.log(c).diff(); X = pd.DataFrame(index=df.index)
    for n in [5, 21, 63, 126, 252]: X[f"ret{n}"] = c / c.shift(n) - 1
    for n in [50, 200]: X[f"dist{n}"] = c / c.rolling(n).mean() - 1
    X["rv20"] = r.rolling(20).std() * np.sqrt(252); X["rv60"] = r.rolling(60).std() * np.sqrt(252)
    X["rv_ratio"] = X.rv20 / X.rv20.rolling(252, min_periods=120).median()
    X["dd252"] = c / c.rolling(252, min_periods=120).max() - 1
    X["rsi14"] = rsi(c)
    return X

def pa_features(df):
    """price-action: candle anatomy vs volatility, sequences, gaps, compression, failed breakouts, rejection zones, multi-timeframe"""
    o, h, l, c = df.o, df.h, df.l, df.c; a = atr(df); X = pd.DataFrame(index=df.index)
    rng = (h - l).replace(0, np.nan)
    X["body_atr"] = (c - o) / a; X["uwick_atr"] = (h - np.maximum(o, c)) / a; X["lwick_atr"] = (np.minimum(o, c) - l) / a
    X["clv"] = ((c - l) - (h - c)) / rng                                   # close location value -1..1
    X["clv3"] = X.clv.rolling(3).mean(); X["clv10"] = X.clv.rolling(10).mean()
    X["upcloses5"] = (c > c.shift()).rolling(5).sum()
    X["body3_atr"] = X.body_atr.rolling(3).sum()
    X["gap_atr"] = (o - c.shift()) / a
    X["range_atr"] = (h - l) / a
    X["compression"] = atr(df, 5) / atr(df, 50)                            # volatility squeeze
    X["nr7"] = ((h - l) <= (h - l).rolling(7).min()).astype(float)
    hi20p, lo20p = h.shift(1).rolling(20).max(), l.shift(1).rolling(20).min()
    X["failed_breakout"] = ((h.rolling(3).max() > hi20p.shift(2)) & (c < hi20p.shift(2))).astype(float)
    X["false_breakdown"] = ((l.rolling(3).min() < lo20p.shift(2)) & (c > lo20p.shift(2))).astype(float)
    hi60 = h.rolling(60).max()
    X["rejections60"] = ((h >= hi60.shift(1) * 0.99) & (c < hi60.shift(1) * 0.985)).astype(float).rolling(60).sum()
    X["er20"] = eff_ratio(c, 20); X["er60"] = eff_ratio(c, 60)
    wk = c.rolling(150).mean()                                              # ~30-week average
    X["mtf_pullback"] = ((c > wk) & (c < c.rolling(50).mean())).astype(float)  # weekly up, daily down
    X["mtf_bearrally"] = ((c < wk) & (c > c.rolling(50).mean())).astype(float)
    X["hh_hl"] = ((h.rolling(20).max() > h.shift(20).rolling(20).max()) & (l.rolling(20).min() > l.shift(20).rolling(20).min())).astype(float)
    return X

def vol_features(df):
    v = df.v.replace(0, np.nan); c = df.c; X = pd.DataFrame(index=df.index)
    if v.notna().sum() < 500: return X
    X["vol_rel"] = v / v.rolling(50).mean()
    up = (c > c.shift()).astype(float)
    X["upvol20"] = (v * up).rolling(20).sum() / v.rolling(20).sum()
    obv = (np.sign(c.diff()) * v).fillna(0).cumsum()
    X["obv_vs_price"] = (obv - obv.shift(20)) / v.rolling(20).sum() - np.sign(c / c.shift(20) - 1)   # divergence
    X["climax"] = ((X.vol_rel > 2.5) & ((c / c.shift() - 1).abs() > 2 * c.pct_change().rolling(60).std())).astype(float)
    return X

def targets(df, h):
    c, hi, lo = df.c, df.h, df.l; T = pd.DataFrame(index=df.index)
    f = c.shift(-h) / c - 1
    T["dir"] = (f > 0).astype(float).where(f.notna())
    vol = np.log(c).diff().rolling(60).std() * np.sqrt(h)
    T["beat_drift"] = (f > f.shift(h).rolling(750, min_periods=250).mean()).astype(float).where(f.notna())   # removes the upward drift
    fmax = hi[::-1].rolling(h).max()[::-1].shift(-1) / c - 1; fmin = lo[::-1].rolling(h).min()[::-1].shift(-1) / c - 1
    T["tail_dd"] = (fmin < -1.5 * vol).astype(float).where(fmin.notna() & vol.notna())        # big adverse excursion (vol-scaled)
    T["touch_up"] = (fmax > 1.0 * vol).astype(float).where(fmax.notna() & vol.notna())
    T["big_move"] = (f.abs() > 1.0 * vol).astype(float).where(f.notna() & vol.notna())
    T["fwd"] = f; T["fmin"] = fmin
    return T
