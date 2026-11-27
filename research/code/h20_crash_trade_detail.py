"""H-19 follow-up: per-episode detail of the VIX>=30 crash call, daily model-priced path, stop-loss variants, holding variants."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
from scipy.stats import norm
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
R, Q = 0.065, 0.012
def bs(S, K, T, s):
    T = np.maximum(T, 1e-6); d1 = (np.log(S / K) + (R - Q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return S * np.exp(-Q * T) * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2)
nif = S2.NIFTY.c; vix = S2.VIX.reindex(nif.index).ffill()
eps = []; lo = None
for t in vix.index[(vix >= 30).values]:
    if lo is None or (t - lo).days > 60: eps.append(t)
    lo = t
rows = []; paths = {}
for t0 in eps:
    for D in (180, 215, 255, 365):
        for m in (0.80, 0.85, 0.90):
            te = t0 + pd.Timedelta(days=D); j = nif.index.searchsorted(te)
            if j >= len(nif): continue
            S0 = nif.loc[t0]; K = S0 * m; p0 = bs(S0, K, D / 365, vix.loc[t0] / 100)
            seg = nif.loc[t0:nif.index[j]]; Tleft = np.array([(te - d).days / 365 for d in seg.index]); vv = vix.reindex(seg.index).ffill().values / 100
            val = bs(seg.values, K, Tleft, vv); val[-1] = max(seg.iloc[-1] - K, 0); ret = val / p0 - 1
            rec = dict(episode=str(t0.date()), days=D, strike_pct=int(m * 100), nifty_entry=round(S0, 1), strike=round(K, 0), premium=round(p0, 1), premium_pct=round(p0 / S0 * 100, 1),
                       exit_date=str(seg.index[-1].date()), nifty_exit=round(seg.iloc[-1], 1), final_ret=round(ret[-1] * 100, 1), worst_during=round(ret.min() * 100, 1), best_during=round(ret.max() * 100, 1),
                       days_to_worst=int(np.argmin(ret)))
            for st in (20, 30, 40, 50):
                hit = np.where(ret <= -st / 100)[0]; rec[f"stop{st}_hit"] = bool(len(hit)); rec[f"result_with_stop{st}"] = round((-st if len(hit) else ret[-1] * 100), 1)
            for tg in (25, 50, 100):
                hit = np.where(ret >= tg / 100)[0]; rec[f"target{tg}_hit_day"] = int(hit[0]) if len(hit) else None
            rows.append(rec)
X = pd.DataFrame(rows); X.to_csv(_SLR + "research/results/h20_crash_trade_detail.csv", index=False)
summ = []
for (D, m), g in X.groupby(["days", "strike_pct"]):
    r = dict(days=D, strike_pct=m, episodes=len(g), win_no_stop=round((g.final_ret > 0).mean() * 100), worst_no_stop=g.final_ret.min(), avg_no_stop=round(g.final_ret.mean(), 1), worst_drawdown_during=g.worst_during.min())
    for st in (20, 30, 40, 50): r[f"win_stop{st}"] = round((g[f"result_with_stop{st}"] > 0).mean() * 100); r[f"stops_hit_{st}"] = int(g[f"stop{st}_hit"].sum())
    for tg in (25, 50, 100): r[f"p_reach_{tg}%"] = round(g[f"target{tg}_hit_day"].notna().mean() * 100)
    summ.append(r)
S = pd.DataFrame(summ); pd.set_option("display.width", 250); print(S.to_string(index=False))
best = X[(X.days == 215) & (X.strike_pct == 80)]
print("\nPER EPISODE (215 days, strike 80%):\n", best[["episode", "nifty_entry", "strike", "premium", "premium_pct", "exit_date", "nifty_exit", "final_ret", "worst_during", "days_to_worst", "best_during", "stop30_hit", "stop50_hit", "target50_hit_day", "target100_hit_day"]].to_string(index=False))
json.dump(dict(summary=S.to_dict(orient="records"), episodes_215_80=best.to_dict(orient="records")), open(_SLR + "research/results/results_h20_crash_trade.json", "w"), indent=1, default=str)
