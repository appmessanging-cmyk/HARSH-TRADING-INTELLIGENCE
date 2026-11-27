"""H-2026-11-27-25: (a) bearish mirror of the +0.80 Strategy (Nifty down-day -> PUT), (b) option-buy setups that FAIL >= 95% and their opposite (sell),
(c) any setup with reward >= 5x risk at >= 90% probability. Real NSE option prices (h22 paths). Non-overlapping trades for (a)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
T = pd.read_parquet(_SLR + "research/results/h22_rr_paths.parquet"); T["date"] = pd.to_datetime(T.date); nif = S2.NIFTY.c; T["r1"] = nif.pct_change().reindex(T.date).values
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill(); T["vix"] = vix.reindex(T.date).values
TG = [5, 10, 15, 20, 30, 40, 60, 100]; ST = [5, 10, 15, 20, 25, 30, 40, 50]
def res(sub, t, s, pess=True):
    it = sub[f"t{t}"].values; is_ = sub[f"s{s}"].values; amb = (it == is_) & (it < 99)
    win = (it < is_) | (amb & (not pess)); loss = (is_ < it) | (amb & pess)
    return np.where(win, t / 100, np.where(loss, -s / 100, sub.close_ret.values)), win
def nonoverlap(dates, gap):
    keep = []; last = None
    for d in sorted(set(dates)):
        if last is None or np.busday_count(last.date(), d.date()) > gap: keep.append(d); last = d
    return keep
out = {}
# (a) bearish mirror + bullish reference, NIFTY & BANKNIFTY, thresholds, PUT/CALL
A = []
for u in ["NIFTY", "BANKNIFTY"]:
    for side, typ, sgn in [("bull +", "CE", 1), ("bear -", "PE", -1), ("bear - (buy CALL, bounce)", "CE", -1)]:
        for thr in [0.008, 0.01, 0.0125, 0.015, 0.02]:
            for W in [5, 10, 20]:
                sub = T[(T.und == u) & (T.type == typ) & (T.bucket == "FAR") & (T.W == W) & (sgn * T.r1 >= thr)]
                s1 = sub[sub.date.isin(nonoverlap(sub.date, W))]
                for t, s in [(30, 30), (40, 40), (30, 15), (40, 20), (60, 30), (100, 50)]:
                    r, w = res(s1, t, s); yr = pd.Series(r).groupby(s1.date.dt.year.values).mean(); d = s1.date < "2024-07-01"
                    A.append(dict(und=u, side=side, thr=thr, W=W, T=t, S=s, n=len(r), win=round(w.mean() * 100, 1), ev=round(r.mean() * 100, 2), ev_dev=round(r[d.values].mean() * 100, 2), ev_rec=round(r[~d.values].mean() * 100, 2) if (~d).any() else None, yrs_pos=f"{(yr > 0).sum()}/{len(yr)}"))
A = pd.DataFrame(A); A.to_csv(_SLR + "research/results/h25_bear_mirror.csv", index=False)
# (b) failures >= 95% and their opposite. Long fails = stop before target (optimistic for long on same-day ties -> conservative for the short).
COND = {"ALL": lambda d: np.ones(len(d), bool), "VIX>20": lambda d: d.vix > 20, "VIX<13": lambda d: d.vix < 13, "Nifty +1.5%": lambda d: d.r1 > 0.015, "Nifty -1.5%": lambda d: d.r1 < -0.015}
B = []
for kind, mask in [("index", T.und.isin(["NIFTY", "BANKNIFTY"])), ("stock", ~T.und.isin(["NIFTY", "BANKNIFTY"]))]:
    for c, f in COND.items():
        base = T[mask & f(T)]
        for (typ, bucket, W), sub in base.groupby(["type", "bucket", "W"]):
            for t in TG:
                for s in ST:
                    r, w = res(sub, t, s, pess=False); fail = 1 - w.mean()
                    if fail < 0.95: continue
                    short = -r; d = (sub.date < "2024-07-01").values
                    B.append(dict(kind=kind, cond=c, type=typ, bucket=bucket, W=W, long_target=t, long_stop=s, n=len(r), long_fail_pct=round(fail * 100, 1),
                                  opposite="SELL the option: profit +%d%% of premium if it falls %d%%, loss -%d%% if it rises %d%%" % (s, s, t, t),
                                  short_win_pct=round(fail * 100, 1), short_ev_pct=round(short.mean() * 100, 2), short_ev_dev=round(short[d].mean() * 100, 2), short_ev_rec=round(short[~d].mean() * 100, 2) if (~d).any() else None,
                                  short_worst_pct=round(short.min() * 100, 1)))
B = pd.DataFrame(B); B.to_csv(_SLR + "research/results/h25_fail95_opposite.csv", index=False)
# (c) reward >= 5x risk
C = []
for kind, mask in [("index", T.und.isin(["NIFTY", "BANKNIFTY"])), ("stock", ~T.und.isin(["NIFTY", "BANKNIFTY"]))]:
    for c, f in COND.items():
        base = T[mask & f(T)]
        for (typ, bucket, W), sub in base.groupby(["type", "bucket", "W"]):
            for t in TG:
                for s in ST:
                    if t / s < 5: continue
                    r, w = res(sub, t, s, pess=False)
                    C.append(dict(kind=kind, cond=c, type=typ, bucket=bucket, W=W, T=t, S=s, RR=f"1:{t / s:g}", n=len(r), win_pct_optimistic=round(w.mean() * 100, 1), ev=round(r.mean() * 100, 2)))
C = pd.DataFrame(C).sort_values("win_pct_optimistic", ascending=False); C.to_csv(_SLR + "research/results/h25_rr5.csv", index=False)
out = dict(bear=A[(A.side != "bull +")].sort_values("ev", ascending=False).head(20).to_dict("records"),
           fail95_count=len(B), fail95_best_opposite=B.sort_values("short_ev_pct", ascending=False).head(15).to_dict("records") if len(B) else [],
           rr5_best=C.head(10).to_dict("records"))
json.dump(out, open(_SLR + "research/results/results_h25.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 100)
print("BEAR / mirror (NIFTY, W10):"); print(A[(A.und == "NIFTY") & (A.W == 10) & (A.T.isin([40, 30])) & (A.S.isin([20, 15]))].to_string(index=False))
print("\nBest bear cells:"); print(pd.DataFrame(out["bear"]).to_string(index=False))
print("\nFAIL>=95% cells:", len(B)); print(B.sort_values("short_ev_pct", ascending=False).head(15).drop(columns="opposite").to_string(index=False) if len(B) else "")
print("\nRR>=5 best:"); print(C.head(10).to_string(index=False))
