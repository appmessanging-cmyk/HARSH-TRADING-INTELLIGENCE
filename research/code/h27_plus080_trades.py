"""Trade lists for the +0.80 Strategy (buy NIFTY ATM monthly CALL after Nifty >= +0.8% day; +40% / -20%; 10 sessions) and the +0.80 Sell-Put
(sell NIFTY ATM monthly PUT; buy back at -20% (profit) or +60% (stop); 5 sessions). Real NSE prices, non-overlapping, same-day tie = loss."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
T = pd.read_parquet(_SLR + "research/results/h22_rr_paths.parquet"); T["date"] = pd.to_datetime(T.date); nif = S2.NIFTY.c; T["r1"] = nif.pct_change().reindex(T.date).values
T["bn1"] = S2.INDICES["BANK"].c.pct_change().reindex(T.date).values
def nonoverlap(dates, gap):
    keep = []; last = None
    for d in sorted(set(dates)):
        if last is None or np.busday_count(last.date(), d.date()) > gap: keep.append(d); last = d
    return keep
out = {}
for name, und, typ, W, a_col, b_col, gain, loss, sign in [("plus080_call", "NIFTY", "CE", 10, "t40", "s20", 0.40, -0.20, 1), ("plus080_sellput", "NIFTY", "PE", 5, "s20", "t60", 0.20, -0.60, -1),
                                                          ("plus080_bn_sellput", "BANKNIFTY", "PE", 5, "s20", "t60", 0.20, -0.60, -1),
                                                          ("plus080_bn_sellput_own", "BANKNIFTY", "PE", 5, "s20", "t60", 0.20, -0.60, -1),
                                                          ("plus080_bn_sellput_either", "BANKNIFTY", "PE", 5, "s20", "t60", 0.20, -0.60, -1)]:
    trig = (T.bn1 >= 0.01) if name.endswith("_own") else ((T.r1 >= 0.008) | ((T.bn1 >= 0.01) & (T.bn1 < 0.015))) if name.endswith("_either") else (T.r1 >= 0.008)
    sub = T[(T.und == und) & (T.type == typ) & (T.bucket == "FAR") & (T.W == W) & trig]; s = sub[sub.date.isin(nonoverlap(sub.date, W))].copy()
    a, b = s[a_col].values, s[b_col].values; tie = (a == b) & (a < 99)
    s["result_pct"] = np.where(a < b, gain, np.where((b < a) | tie, loss, sign * s.close_ret.values)) * 100
    s["outcome"] = np.where(a < b, "TARGET", np.where((b < a) | tie, "STOP", "TIME EXIT")); s["exit_session"] = np.where(a < b, a + 1, np.where(b < 99, b + 1, W))
    s["nifty_move_pct"] = (s.r1 * 100).round(2); s["banknifty_move_pct"] = (s.bn1 * 100).round(2)
    s["trigger"] = np.where(s.r1 >= 0.008, "Nifty +0.80%", "BankNifty +1.0%"); s["premium"] = s.p0.round(1)
    L = s[["date", "trigger", "nifty_move_pct", "banknifty_move_pct", "premium", "outcome", "exit_session", "result_pct"]].copy(); L["date"] = L.date.dt.date.astype(str); L["result_pct"] = L.result_pct.round(1)
    L.to_csv(_SLR + f"research/results/h27_{name}_trades.csv", index=False)
    yr = s.groupby(s.date.dt.year).result_pct.mean(); d_ = s.date < "2024-07-01"
    out[name] = dict(n=len(L), win_pct=round(float((L.outcome == "TARGET").mean() * 100), 1), profitable_pct=round(float((L.result_pct > 0).mean() * 100), 1), avg_pct=round(float(L.result_pct.mean()), 2),
                     years_positive=f"{int((yr > 0).sum())}/{len(yr)}", worst_pct=float(L.result_pct.min()), avg_2016_24=round(float(s[d_].result_pct.mean()), 2), avg_2024_26=round(float(s[~d_].result_pct.mean()), 2),
                     profitable_2016_24=round(float((s[d_].result_pct > 0).mean() * 100), 1), profitable_2024_26=round(float((s[~d_].result_pct > 0).mean() * 100), 1), n_2024_26=int((~d_).sum()),
                     target_hits=int((L.outcome == "TARGET").sum()), stops=int((L.outcome == "STOP").sum()), time_exits=int((L.outcome == "TIME EXIT").sum()), avg_exit_session=round(float(s.exit_session.mean()), 1), by_year={int(k): round(float(v), 1) for k, v in yr.items()})
    print(name, out[name])
json.dump(out, open(_SLR + "research/results/results_h27_plus080.json", "w"), indent=1)
