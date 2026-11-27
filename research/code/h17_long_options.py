import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
from scipy.stats import norm
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
R, Q = 0.065, 0.012
def bs(S, K, T, s, call=True):
    d1 = (np.log(S / K) + (R - Q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return S * np.exp(-Q * T) * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2) if call else K * np.exp(-R * T) * norm.cdf(-d2) - S * np.exp(-Q * T) * norm.cdf(-d1)
DAYS = [90, 120, 150, 180, 190, 195, 215, 255, 365, 500, 750, 1000, 1250]
STRK = [("CALL", 0.80), ("CALL", 0.90), ("CALL", 1.00), ("CALL", 1.05), ("PUT", 1.00), ("PUT", 0.95)]
vix = S2.VIX.copy(); nif = S2.NIFTY.c
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
U = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}; U.update({k: S2.STOCKS[k].c for k in sorted(liq, key=liq.get, reverse=True)[:30]})
rows = []
for u, c in U.items():
    c = c[c.index >= "2005-01-01"]; rv = np.log(c).diff().rolling(60).std() * np.sqrt(252)
    iv = (vix.reindex(c.index).ffill() / 100) if u == "NIFTY" else None
    if u == "BANKNIFTY": iv = vix.reindex(c.index).ffill() / 100 * 1.25
    ivs = iv.fillna(rv * 1.15) if iv is not None else rv * 1.15
    n200 = (nif > nif.rolling(200).mean()).reindex(c.index).ffill(); dd = (nif / nif.rolling(252).max() - 1).reindex(c.index).ffill(); vx = vix.reindex(c.index).ffill()
    idx = c.index; ent = range(250, len(idx), 5)
    for i in ent:
        t0 = idx[i]
        if t0 > pd.Timestamp("2024-06-30"): break
        S, s = c.iloc[i], ivs.iloc[i]
        if not (s == s and s > 0): continue
        for D in DAYS:
            te = t0 + pd.Timedelta(days=D); j = idx.searchsorted(te)
            if j >= len(idx): continue
            ST = c.iloc[j]; T = D / 365
            for typ, m in STRK:
                K = S * m; prem = bs(S, K, T, s, typ == "CALL"); pay = max(ST - K, 0) if typ == "CALL" else max(K - ST, 0)
                rows.append((u, t0, D, typ, m, prem / S, pay / prem - 1, vx.iloc[i], bool(n200.iloc[i]) if n200.iloc[i] == n200.iloc[i] else None, dd.iloc[i]))
X = pd.DataFrame(rows, columns=["und", "date", "days", "type", "mny", "prem_pct", "ret", "vix", "nifty_up200", "nifty_dd"])
X["kind"] = np.where(X.und.isin(["NIFTY", "BANKNIFTY"]), X.und, "STOCKS(30)")
X.to_parquet(_SLR + "research/results/h17_long_option_trades.parquet")
conds = {"all days": lambda d: np.ones(len(d), bool), "VIX>25": lambda d: d.vix > 25, "Nifty below 200-DMA": lambda d: d.nifty_up200 == False, "Nifty >=10% below 52w high": lambda d: d.nifty_dd <= -0.10}
out = []
for cn, f in conds.items():
    for (k, D, typ, m), g in X[f(X)].groupby(["kind", "days", "type", "mny"]):
        blocks = max(1, int((g.date.max() - g.date.min()).days / D))
        out.append(dict(cond=cn, underlying=k, days=D, option=f"{typ} {int(m * 100)}%", n=len(g), indep_periods=blocks, p_profit=round(float((g.ret > 0).mean()) * 100, 1),
                        avg_ret=round(float(g.ret.mean()) * 100, 1), median_ret=round(float(g.ret.median()) * 100, 1), worst=round(float(g.ret.min()) * 100, 1), avg_premium_pct_of_spot=round(float(g.prem_pct.mean()) * 100, 1)))
O = pd.DataFrame(out); O.to_csv(_SLR + "research/results/h17_long_option_table.csv", index=False)
hits = O[(O.p_profit >= 85) & (O.indep_periods >= 5) & (O.n >= 50)].sort_values(["p_profit", "avg_ret"], ascending=False)
json.dump(dict(hits=hits.to_dict(orient="records"), best_per_underlying=O.sort_values("p_profit", ascending=False).groupby("underlying").head(5).to_dict(orient="records")), open(_SLR + "research/results/results_h17_long_options.json", "w"), indent=1)
pd.set_option("display.width", 230); pd.set_option("display.max_rows", 80)
print("CELLS >= 85% (>= 5 independent periods):", len(hits)); print(hits.head(40).to_string(index=False))
print("\nBEST per underlying group:"); print(O[O.indep_periods >= 5].sort_values("p_profit", ascending=False).groupby("underlying").head(6).to_string(index=False))
