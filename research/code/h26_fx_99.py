"""H-2026-11-27-26: Forex 99% search. Tiny target vs wide stop (in ATR), long holds, with trend/RSI filters. Same-day target+stop = stop. 11 pairs, 2004-2026."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, json, numpy as np, pandas as pd
def rsi(c, n=2):
    g = c.diff(); u = g.clip(lower=0).ewm(alpha=1 / n).mean(); dn = (-g.clip(upper=0)).ewm(alpha=1 / n).mean(); return 100 - 100 / (1 + u / dn)
TS = [(0.02, 3), (0.05, 3), (0.05, 5), (0.1, 5), (0.05, 10), (0.1, 10), (0.2, 10), (0.25, 5), (0.5, 10), (0.05, 20)]; H = 250; rows = []
for f in sorted(glob.glob(_SLR + "data/fx/*.csv")):
    p = f.split("/")[-1][:-4]; d = pd.read_csv(f, parse_dates=["t"]).drop_duplicates("t").set_index("t").sort_index()
    d = d[(d.h >= d[["o", "c"]].max(axis=1) * 0.9999) & (d.l <= d[["o", "c"]].min(axis=1) * 1.0001) & (d.h > d.l) & (d.index >= "2004-01-01")]; d = d[d.c.pct_change().abs() < 0.08]
    c, h, l = d.c.values, d.h.values, d.l.values; atr = pd.concat([d.h - d.l, (d.h - d.c.shift()).abs(), (d.l - d.c.shift()).abs()], axis=1).max(axis=1).rolling(14).mean().values
    m200 = d.c.rolling(200).mean().values; r2 = rsi(d.c).values; n = len(d)
    S = {"ALL long": (np.ones(n, bool), 1), "ALL short": (np.ones(n, bool), -1), "trend long": (c > m200, 1), "trend short": (c < m200, -1),
         "trend+RSI2<5 long": ((c > m200) & (r2 < 5), 1), "trend+RSI2>95 short": ((c < m200) & (r2 > 95), -1)}
    for nm, (m, side) in S.items():
        for i in np.where(m & ~np.isnan(atr) & ~np.isnan(m200))[0][::1]:
            if i + 1 + H > n: break
            A = atr[i]; hh, ll = h[i + 1:i + 1 + H], l[i + 1:i + 1 + H]
            fav = (hh - c[i]) / A if side == 1 else (c[i] - ll) / A; adv = (c[i] - ll) / A if side == 1 else (hh - c[i]) / A
            for T_, S_ in TS:
                wt = np.argmax(fav >= T_) if (fav >= T_).any() else 9999; ws = np.argmax(adv >= S_) if (adv >= S_).any() else 9999
                win = wt < ws; res = T_ if win else (-S_ if ws < 9999 else ((c[i + H] - c[i]) / A * side))
                rows.append((p, nm, d.index[i].year, T_, S_, win, res, wt if win else -1))
R = pd.DataFrame(rows, columns=["pair", "sig", "yr", "T", "S", "win", "res", "days"]); R["per"] = np.where(R.yr <= 2016, "dev", "test")
G = R.groupby(["sig", "T", "S"]).agg(n=("win", "size"), prob=("win", "mean"), ev_atr=("res", "mean"), median_days_to_target=("days", lambda x: float(np.median(x[x >= 0])) if (x >= 0).any() else None)).reset_index()
P = R.groupby(["sig", "T", "S", "per"]).win.mean().unstack(); G = G.merge(P.reset_index().rename(columns={"dev": "prob_dev", "test": "prob_test"}), on=["sig", "T", "S"])
G["ev_after_spread_0.02ATR"] = G.ev_atr - 0.02; G["RR"] = "1:" + (G["T"] / G.S).round(3).astype(str)
G = G.sort_values("prob", ascending=False); G.to_csv(_SLR + "research/results/h26_fx_99.csv", index=False)
json.dump(G.head(30).round(4).to_dict("records"), open(_SLR + "research/results/results_h26_fx_99.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); print(G.head(25).round(4).to_string(index=False))
