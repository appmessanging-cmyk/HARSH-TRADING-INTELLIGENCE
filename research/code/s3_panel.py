"""Build the NIFTY and BANKNIFTY options panel from NSE F&O bhavcopies (2016-2026):
per date, expiry and strike: price (close if traded else settle), forward (same-expiry future, else carry-implied),
T, implied vol (Black-76), delta, gamma, vega, theta. Also save index/stock futures."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, numpy as np, pandas as pd
from scipy.stats import norm
D = _SLR + "data/"
R = 0.065
files = sorted(glob.glob(D + "fo/*.csv.gz"))
spot = {"NIFTY": pd.read_csv(D + "NIFTY.csv", parse_dates=["t"], index_col="t").c, "BANKNIFTY": pd.read_csv(D + "BANK.csv", parse_dates=["t"], index_col="t").c}
def b76(F, K, T, s, cp):
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T); df = np.exp(-R * T)
    return np.where(cp == 1, df * (F * norm.cdf(d1) - K * norm.cdf(d2)), df * (K * norm.cdf(-d2) - F * norm.cdf(-d1)))
def implied_vol(P, F, K, T, cp):
    lo = np.full(len(P), 0.01); hi = np.full(len(P), 3.0)
    for _ in range(60):
        mid = (lo + hi) / 2; v = b76(F, K, T, mid, cp); up = v > P; hi = np.where(up, mid, hi); lo = np.where(up, lo, mid)
    iv = (lo + hi) / 2
    intrinsic = np.exp(-R * T) * np.maximum(cp * (F - K), 0)
    return np.where((P <= intrinsic + 1e-6) | (iv > 2.95) | (iv < 0.011), np.nan, iv)
opts, futs = [], []
for f in files:
    d = pd.read_csv(f, parse_dates=["expiry", "date"])
    futs.append(d[d.inst.isin(["FUTIDX", "FUTSTK"])])
    so = d[d.inst == "OPTSTK"]; so = so[so.contracts > 0]
    opts.append(("STK", so))
    for u in ["NIFTY", "BANKNIFTY"]:
        o = d[(d.inst == "OPTIDX") & (d.sym == u)].copy()
        t = d.date.iloc[0]
        if o.empty or t not in spot[u].index: continue
        S = spot[u].loc[t]
        fu = d[(d.inst == "FUTIDX") & (d.sym == u)].set_index("expiry").close
        fu = fu[fu > 0]
        near = fu.sort_index()
        if len(near):
            Tn = max((near.index[0] - t).days, 1) / 365; carry = np.log(near.iloc[0] / S) / Tn
        else: carry = 0.05
        o["T"] = np.maximum((o.expiry - t).dt.days, 0.5) / 365
        o["F"] = [fu.get(e, np.nan) for e in o.expiry]
        o["F"] = o.F.fillna(S * np.exp(carry * o["T"]))
        o["S"] = S
        o["px"] = np.where(o.contracts > 0, o.close, o.settle)
        o = o[(o.px > 0) & (o.strike > S * 0.7) & (o.strike < S * 1.3)]
        cp = np.where(o.type == "CE", 1, -1)
        o["iv"] = implied_vol(o.px.values, o.F.values, o.strike.values, o["T"].values, cp)
        s = o.iv.values; T = o["T"].values; F = o.F.values; K = o.strike.values
        d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); df_ = np.exp(-R * T)
        o["delta"] = np.where(cp == 1, df_ * norm.cdf(d1), df_ * (norm.cdf(d1) - 1))
        o["gamma"] = df_ * norm.pdf(d1) / (F * s * np.sqrt(T)); o["vega"] = df_ * F * norm.pdf(d1) * np.sqrt(T) / 100
        o["theta"] = -df_ * F * norm.pdf(d1) * s / (2 * np.sqrt(T)) / 365
        opts.append((u, o[["date", "sym", "expiry", "strike", "type", "open", "high", "low", "close", "settle", "px", "contracts", "oi", "chg_oi", "S", "F", "T", "iv", "delta", "gamma", "vega", "theta"]]))
for u in ["NIFTY", "BANKNIFTY"]:
    P = pd.concat([o for k, o in opts if k == u]); P.to_parquet(D + f"opt_{u}.parquet") if hasattr(P, "to_parquet") else None
    print(u, len(P), P.date.min(), P.date.max(), "iv ok %", round(P.iv.notna().mean() * 100, 1))
pd.concat([o for k, o in opts if k == "STK"]).to_parquet(D + "opt_STK.parquet")
F_ = pd.concat(futs); F_.to_parquet(D + "futs.parquet"); print("futures rows", len(F_))
