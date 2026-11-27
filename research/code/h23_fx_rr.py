"""H-2026-11-27-23: Forex target-before-stop probability by risk-reward, 11 pairs, daily, 2004-2026.
Entry = signal-day close. Target/stop in ATR(14) multiples. Checked from next day. Same-day target+stop = stop (pessimistic).
Dev 2004-2016 (find), Test 2017-2026 (check). Random-walk benchmark: P = S/(T+S)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import glob, json, numpy as np, pandas as pd
P = {}
for f in sorted(glob.glob(_SLR + "data/fx/*.csv")):
    d = pd.read_csv(f, parse_dates=["t"]).drop_duplicates("t").set_index("t").sort_index()
    d = d[(d.h >= d[["o", "c"]].max(axis=1) * 0.9999) & (d.l <= d[["o", "c"]].min(axis=1) * 1.0001) & (d.h > d.l) & (d.index >= "2004-01-01")]
    d = d[(d.c.pct_change().abs() < 0.08)]; P[f.split("/")[-1][:-4]] = d
def rsi(c, n):
    g = c.diff(); u = g.clip(lower=0).ewm(alpha=1 / n).mean(); dn = (-g.clip(upper=0)).ewm(alpha=1 / n).mean(); return 100 - 100 / (1 + u / dn)
SIG = {}
def signals(d):
    c, h, l = d.c, d.h, d.l; atr = (pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)).rolling(14).mean()
    m200 = c.rolling(200).mean(); r2 = rsi(c, 2); ret = c.diff() / atr
    S = {"ALL": (pd.Series(True, c.index), 1),
         "trend up (>200DMA) long": (c > m200, 1), "trend down short": (c < m200, -1),
         "RSI2<5 long": (r2 < 5, 1), "RSI2>95 short": (r2 > 95, -1),
         "RSI2<5 & >200DMA long": ((r2 < 5) & (c > m200), 1), "RSI2>95 & <200DMA short": ((r2 > 95) & (c < m200), -1),
         "20d high breakout long": (c >= c.rolling(20).max(), 1), "20d low breakout short": (c <= c.rolling(20).min(), -1),
         "big down day >2ATR long": (ret < -2, 1), "big up day >2ATR short": (ret > 2, -1),
         "big up day >2ATR long": (ret > 2, 1), "big down day >2ATR short": (ret < -2, -1),
         "3 down closes long": ((c.diff() < 0).rolling(3).sum() == 3, 1), "3 up closes short": ((c.diff() > 0).rolling(3).sum() == 3, -1),
         "ALL short": (pd.Series(True, c.index), -1)}
    return atr, S
TS = [(0.05, 2), (0.1, 2), (0.1, 3), (0.05, 3), (0.25, 1), (0.5, 1), (1, 1), (0.5, 0.5), (1, 0.5), (2, 1), (1.5, 1.5), (2, 2), (3, 1.5), (4, 2)]   # (target ATR, stop ATR)
HOLD = [5, 20, 60]
rows = []
for pair, d in P.items():
    atr, S = signals(d); c, h, l = d.c.values, d.h.values, d.l.values; A = atr.values; n = len(d); idx = d.index
    for name, (mask, side) in S.items():
        ii = np.where(mask.fillna(False).values & ~np.isnan(A))[0]
        for i in ii:
            for H in HOLD:
                j = min(n, i + 1 + H)
                if j - (i + 1) < H: continue
                hh, ll = h[i + 1:j], l[i + 1:j]
                fav = (hh - c[i]) / A[i] if side == 1 else (c[i] - ll) / A[i]; adv = (c[i] - ll) / A[i] if side == 1 else (hh - c[i]) / A[i]
                endr = ((c[j - 1] - c[i]) if side == 1 else (c[i] - c[j - 1])) / A[i]
                for T_, S_ in TS:
                    wt = np.where(fav >= T_)[0]; ws = np.where(adv >= S_)[0]
                    it = wt[0] if len(wt) else 999; is_ = ws[0] if len(ws) else 999
                    res = T_ if it < is_ else (-S_ if is_ < 999 else max(min(endr, T_), -S_))
                    rows.append((pair, name, idx[i].year, H, T_, S_, it < is_, res))
R = pd.DataFrame(rows, columns=["pair", "sig", "yr", "H", "T", "S", "win", "res"]); R["per"] = np.where(R.yr <= 2016, "dev", "test")
R.to_parquet(_SLR + "research/results/h23_fx_trades.parquet")
G = R.groupby(["sig", "H", "T", "S", "per"]).agg(n=("win", "size"), p=("win", "mean"), ev=("res", "mean")).unstack("per")
G.columns = [f"{a}_{b}" for a, b in G.columns]; G = G.reset_index(); G["rw_benchmark"] = G.S / (G["T"] + G.S); G["RR"] = "1:" + (G["T"] / G.S).round(2).astype(str)
G["edge_dev"] = G.p_dev - G.rw_benchmark; G["edge_test"] = G.p_test - G.rw_benchmark
G.to_csv(_SLR + "research/results/h23_fx_matrix.csv", index=False)
best = G[(G.n_dev >= 200) & (G.n_test >= 100)].sort_values("p_test", ascending=False)
summ = {"max_prob_test_any_RR": best.head(10).round(4).to_dict("records"),
        "best_RR_1to1_or_better": G[(G["T"] >= G.S) & (G.n_dev >= 200)].sort_values("edge_dev", ascending=False).head(10).round(4).to_dict("records"),
        "positive_ev_both_periods": G[(G.ev_dev > 0) & (G.ev_test > 0) & (G.n_dev >= 200) & (G.n_test >= 100)].sort_values("ev_test", ascending=False).head(20).round(4).to_dict("records")}
json.dump(summ, open(_SLR + "research/results/results_h23_fx.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250)
print(best.head(15)[["sig", "H", "T", "S", "RR", "n_dev", "p_dev", "p_test", "rw_benchmark", "ev_dev", "ev_test"]].round(3).to_string(index=False))
print("\n1:1 or better, top dev edge:"); print(pd.DataFrame(summ["best_RR_1to1_or_better"])[["sig", "H", "T", "S", "n_dev", "p_dev", "p_test", "rw_benchmark", "ev_dev", "ev_test"]].to_string(index=False))
print("\npositive EV both periods:"); print(pd.DataFrame(summ["positive_ev_both_periods"])[["sig", "H", "T", "S", "n_dev", "n_test", "p_dev", "p_test", "rw_benchmark", "ev_dev", "ev_test"]].to_string(index=False) if summ["positive_ev_both_periods"] else "none")
