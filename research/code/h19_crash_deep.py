import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
from scipy.stats import norm
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
R, Q = 0.065, 0.012
def bs(S, K, T, s):
    d1 = (np.log(S / K) + (R - Q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return S * np.exp(-Q * T) * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2)
nif = S2.NIFTY.c; vix = S2.VIX.reindex(nif.index).ffill(); dd = nif / nif.rolling(252, min_periods=120).max() - 1; f20 = nif / nif.shift(20) - 1
rv = np.log(nif).diff().rolling(60).std() * np.sqrt(252)
COND = {f"Nifty DD <= -{x}%": dd <= -x / 100 for x in (10, 15, 20, 25, 30)}
COND.update({f"VIX >= {x}": vix >= x for x in (20, 25, 30, 35, 40)})
COND.update({"Nifty -10% in 20 days": f20 <= -0.10, "DD <= -15% AND VIX >= 25": (dd <= -0.15) & (vix >= 25), "DD <= -20% AND VIX >= 30": (dd <= -0.20) & (vix >= 30)})
def episodes(mask):
    out = []; last_on = None
    for t in mask.index[mask.fillna(False).values]:
        if last_on is None or (t - last_on).days > 60: out.append(t)
        last_on = t
    return out
UND = {"NIFTY": (nif, 1.0), "BANKNIFTY": (S2.INDICES["BANK"].c, 1.25)}
DAYS = [30, 60, 90, 120, 150, 180, 215, 255, 365, 500]; MNY = [0.80, 0.85, 0.90, 0.95, 1.00]; KR = [1.0, 1.25, 1.5, 2.0, 3.0]
rows = []
for cn, mask in COND.items():
    eps = episodes(mask)
    for u, (c, ivm) in UND.items():
        for t0 in eps:
            if t0 not in c.index: continue
            S = c.loc[t0]; s = (vix.loc[t0] / 100 * ivm) if vix.loc[t0] == vix.loc[t0] else rv.loc[t0] * 1.15 * ivm
            if not (s == s and s > 0): continue
            for D in DAYS:
                te = t0 + pd.Timedelta(days=D); j = c.index.searchsorted(te)
                if j >= len(c): continue
                ST = c.iloc[j]
                for m in MNY:
                    prem = bs(S, S * m, D / 365, s); pay = max(ST - S * m, 0)
                    for k in KR: rows.append((cn, u, str(t0.date()), D, m, k, pay / (prem * k) - 1, prem / S))
X = pd.DataFrame(rows, columns=["cond", "und", "episode", "days", "mny", "ratio", "ret", "prem_pct"])
X.to_csv(_SLR + "research/results/h19_crash_episodes.csv", index=False)
G = X.groupby(["cond", "und", "days", "mny", "ratio"]).agg(episodes=("ret", "size"), win=("ret", lambda r: round((r > 0).mean() * 100, 1)), avg=("ret", lambda r: round(r.mean() * 100, 1)),
                                                          worst=("ret", lambda r: round(r.min() * 100, 1))).reset_index()
G.to_csv(_SLR + "research/results/h19_crash_table.csv", index=False)
best = G[(G.episodes >= 6) & (G.win >= 90)].sort_values(["ratio", "win", "episodes", "avg"], ascending=[False, False, False, False])
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 120)
print("EPISODE counts per condition:", {c: len(episodes(m)) for c, m in COND.items()})
print("\n>= 90% episode win rate with >= 6 episodes (all ratios):", len(best))
print(best.head(60).to_string(index=False))
r1 = G[(G.ratio == 1.0) & (G.episodes >= 6)].sort_values(["win", "avg"], ascending=False)
print("\nTOP fair-price (ratio 1.0) rules:\n", r1.head(25).to_string(index=False))
json.dump(dict(episodes={c: [str(t.date()) for t in episodes(m)] for c, m in COND.items()}, best=best.head(100).to_dict(orient="records")), open(_SLR + "research/results/results_h19_crash.json", "w"), indent=1)
