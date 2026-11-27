"""H-2026-11-26-01: does the long ATM call beat its delta-equivalent underlying exposure? Reuses s3_options.py trade logic unchanged."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd, re
src = open(_SLR + "research/code/s3_options.py").read()
head = src.split("# ---------------- A. intelligence")[0]
body = src[src.index("def run_strategy"):src.index("manage_credit =")]
exec(head)
MET = {u: pd.read_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv", parse_dates=[0], index_col=0) for u in ["NIFTY", "BANKNIFTY"]}
# patch: also record entry delta and forward
body = body.replace("trades.append(dict(t0=t0, e=e, pnl=pnl,", "trades.append(dict(d0=legs[0][1].delta, F0=ch.F.iloc[0], ST=ST, t0=t0, e=e, pnl=pnl,")
exec(body)
def boot(x, b=4, n=5000, seed=0):
    rng = np.random.default_rng(seed); x = np.asarray(x); m = len(x); out = []
    for _ in range(n):
        idx = []; 
        while len(idx) < m:
            s = rng.integers(m); L = rng.geometric(1 / b); idx += [(s + k) % m for k in range(L)]
        out.append(x[idx[:m]].mean())
    out = np.array(out); return [round(float(np.percentile(out, 2.5)), 1), round(float(np.percentile(out, 97.5)), 1)], round(float((out <= 0).mean()), 4)
R = {}
for u, cyc in [("NIFTY", "weekly"), ("NIFTY", "monthly"), ("BANKNIFTY", "monthly")]:
    T = run_strategy(u, STRATS["Long ATM call"](u), "Long ATM call", cycle=cyc)
    fut_cost = 200 / T.lot                                   # flat Rs200 round trip per lot, in points
    T["drift_leg"] = T.d0 * (T.ST - T.F0)
    T["B1_fut_pnl"] = T.drift_leg - T.d0 * fut_cost
    T["hedged"] = T.pnl - T.drift_leg
    T["hedged_flat200"] = (T.pnl + 0) - T.drift_leg          # option cost already inside pnl (realistic); flat variant below
    out = {}
    for lab, m in [("full", T.t0 >= "2000"), ("development", T.t0 <= "2024-06-30"), ("holdout", T.t0 >= "2024-07-01")]:
        s = T[m]
        ci, p = boot(s.hedged)
        out[lab] = dict(trades=len(s), option_total_pts=round(s.pnl.sum(), 0), option_avg=round(s.pnl.mean(), 1), win=round((s.pnl > 0).mean() * 100, 1),
                        B1_delta_futures_total_pts=round(s.B1_fut_pnl.sum(), 0), B1_avg=round(s.B1_fut_pnl.mean(), 1),
                        hedged_avg=round(s.hedged.mean(), 1), hedged_total=round(s.hedged.sum(), 0), hedged_ci95=ci, p_one_sided=p,
                        option_minus_B1_total=round((s.pnl - s.B1_fut_pnl).sum(), 0), avg_entry_delta=round(s.d0.mean(), 2))
    full, hold = out["full"], out["holdout"]
    out["verdict"] = "GENUINE OPTIONS EDGE" if (full["p_one_sided"] < 0.0167 and full["hedged_avg"] > 0 and hold["hedged_avg"] > 0) else "NO EDGE BEYOND DRIFT"
    R[f"{u} {cyc} | Long ATM call"] = out
    T.to_csv(_SLR + f"research/results/p3_call_vs_drift_{u}_{cyc}.csv", index=False)
    print(u, cyc, json.dumps(out), flush=True)
json.dump(R, open(_SLR + "research/results/results_p3_call_vs_drift.json", "w"), indent=1)
