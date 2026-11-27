"""H-2026-11-27-13: buy ATM stock calls on every technique signal; real NSE prices."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, _SLR + "research/code")
import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read()
exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])          # reuse the exact signal definitions
liq = {k: float((df.c * df.v)[(df.index >= "2022-01-01") & (df.index <= "2024-06-30")].median()) for k, df in S2.STOCKS.items()}
TOP = sorted(liq, key=liq.get, reverse=True)[:30]
O = pd.read_parquet(_SLR + "data/opt_STK.parquet", columns=["sym", "expiry", "strike", "type", "close", "settle", "contracts", "date"])
O = O[O.sym.isin(TOP) & (O.type == "CE")]; O["px"] = np.where(O.contracts > 0, O.close, O.settle); O = O[O.px > 0]
G = {s: g.set_index(["date", "expiry", "strike"]).px.sort_index() for s, g in O.groupby("sym")}
EXP = {s: np.array(sorted(g.expiry.unique())) for s, g in O.groupby("sym")}
STR = {s: g.groupby(["date", "expiry"]).strike.apply(np.array) for s, g in O.groupby("sym")}
rows = []
for s in TOP:
    if s not in G: continue
    df = S2.STOCKS[s]; df = df[df.index >= "2016-01-01"]; Sg = signals(df); idx = df.index
    base = pd.Series(False, index=idx); base.iloc[::5] = True; Sg["__ANY DAY__"] = base
    ser = G[s]; ex = EXP[s]; stk = STR[s]
    for nm, m in Sg.items():
        for i in np.where(m.values)[0]:
            if i + 1 >= len(idx): continue
            t1 = idx[i + 1]; spot = df.c.iloc[i + 1]
            for h in (5, 10, 20):
                if i + 1 + h >= len(idx): continue
                t2 = idx[i + 1 + h]; cand = ex[ex >= t2 + pd.Timedelta(days=3)]
                if not len(cand): continue
                e = cand[0]
                try: ks = stk.loc[(t1, e)]
                except KeyError: continue
                K = ks[np.abs(ks - spot).argmin()]
                try: p0 = ser.loc[(t1, e, K)]
                except KeyError: continue
                try: p1 = ser.loc[(t2, e, K)]
                except KeyError:
                    sub = ser.xs((e, K), level=[1, 2]); sub = sub[(sub.index > t1) & (sub.index <= t2)]
                    if not len(sub): continue
                    p1 = sub.iloc[-1]
                rows.append((s, nm, h, t1, float(p0), float(p1)))
T = pd.DataFrame(rows, columns=["stock", "signal", "h", "date", "p0", "p1"]); T["ret"] = T.p1 / T.p0 - 1
T.to_csv(_SLR + "research/results/h13_stock_option_trades.csv", index=False)
out = []
for (nm, h), g in T.groupby(["signal", "h"]):
    dv, rc = g[g.date <= "2024-06-30"], g[g.date >= "2024-07-01"]
    out.append(dict(signal=nm, h=h, n=len(dv), months=int(dv.date.dt.to_period("M").nunique()), win=round(float((dv.ret > 0).mean()) * 100, 1), avg_ret_on_premium=round(float(dv.ret.mean()) * 100, 1),
                    median_ret=round(float(dv.ret.median()) * 100, 1), n_recent=len(rc), win_recent=round(float((rc.ret > 0).mean()) * 100, 1) if len(rc) else None,
                    passed=bool(len(dv) >= 100 and dv.date.dt.to_period("M").nunique() >= 20 and (dv.ret > 0).mean() >= 0.9)))
R = pd.DataFrame(out).sort_values("win", ascending=False); R.to_csv(_SLR + "research/results/h13_stock_option_buying_table.csv", index=False)
json.dump(dict(trades=len(T), passed=R[R.passed].to_dict(orient="records"), top=R.head(20).to_dict(orient="records"), any_day=R[R.signal == "__ANY DAY__"].to_dict(orient="records")), open(_SLR + "research/results/results_h13_stock_option_buying.json", "w"), indent=1)
pd.set_option("display.width", 220)
print("trades", len(T)); print("ANY DAY baseline:\n", R[R.signal == "__ANY DAY__"].to_string(index=False))
print("TOP 20 by win rate (min 100 trades):\n", R[R.n >= 100].head(20).to_string(index=False)); print("PASSED >=90%:", R.passed.sum())
