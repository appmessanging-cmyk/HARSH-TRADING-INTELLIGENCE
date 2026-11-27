"""H-2026-11-28-38: OPTION BUYING with win >= 80% AND average win >= 3x average loss, in BOTH 2016-2022 and 2023-2026 (h22 real-price paths; same-day target+stop = loss).
Exit: target T% or stop S% or end of hold W. 'Win' = trade result > 0."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
T = pd.read_parquet(_SLR + "research/results/h22_rr_paths.parquet"); T["date"] = pd.to_datetime(T.date); T["kind"] = np.where(T.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock")
nif = S2.NIFTY.c; vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
T["vix"] = vix.reindex(T.date).values; T["r1"] = nif.pct_change().reindex(T.date).values; T["up200"] = (nif > nif.rolling(200).mean()).reindex(T.date).values
T["dd"] = (nif / nif.rolling(252).max() - 1).reindex(T.date).values
SIG = {}
for s in T[T.kind == "stock"].und.unique():
    for nm, m in signals(S2.STOCKS[s][S2.STOCKS[s].index >= "2015-01-01"]).items(): SIG.setdefault(nm, []).append(pd.DataFrame({"und": s, "date": m.index[m.values]}))
SIG = {k: pd.concat(v) for k, v in SIG.items()}
COND = {"ALL": lambda d: d.vix > 0, "VIX>25": lambda d: d.vix > 25, "VIX>20": lambda d: d.vix > 20, "Nifty +0.8%": lambda d: d.r1 >= 0.008, "Nifty +1.5%": lambda d: d.r1 >= 0.015,
        "Nifty -1.5%": lambda d: d.r1 <= -0.015, "Nifty -2.5%": lambda d: d.r1 <= -0.025, "below 200DMA": lambda d: d.up200 == False, "10% below 1y high": lambda d: d.dd <= -0.10, "15% below 1y high & VIX>25": lambda d: (d.dd <= -0.15) & (d.vix > 25)}
TG = [5, 10, 15, 20, 30, 40, 60, 100]; ST = [5, 10, 15, 20, 25, 30, 40, 50]
def ev(sub, t, s):
    it, is_ = sub[f"t{t}"].values, sub[f"s{s}"].values; tie = (it == is_) & (it < 99)
    return np.where(it < is_, t / 100, np.where((is_ < it) | tie, -s / 100, sub.close_ret.values))
rows = []
for kind in ("index", "stock"):
    conds = list(COND) + ([f"sig:{k}" for k in SIG] if kind == "stock" else [])
    for typ in ("CE", "PE"):
        b0 = T[(T.kind == kind) & (T.type == typ)]
        for c in conds:
            sub0 = b0.merge(SIG[c[4:]], on=["und", "date"]) if c.startswith("sig:") else b0[COND[c](b0)]
            for (W, bk), sub in sub0.groupby(["W", "bucket"]):
                d = (sub.date < "2023-01-01").values
                if d.sum() < 40 or (~d).sum() < 25: continue
                for t in TG:
                    for s in ST + [99]:
                        r = ev(sub, t, s) if s != 99 else np.where(sub[f"t{t}"].values < 99, t / 100, sub.close_ret.values)   # 99 = no stop
                        out = []
                        for m in (d, ~d):
                            x = r[m]; w, l = x[x > 0], x[x <= 0]
                            out.append(((x > 0).mean() * 100, (w.mean() / -l.mean()) if len(l) and len(w) and l.mean() < 0 else np.inf, x.mean() * 100))
                        if out[0][0] >= 80 and out[1][0] >= 80 and out[0][1] >= 3 and out[1][1] >= 3:
                            w, l = r[r > 0], r[r <= 0]
                            rows.append(dict(kind=kind, type=typ, cond=c, W=W, bucket=bk, target=t, stop=("none" if s == 99 else s), n=len(r), win_dev=out[0][0], win_test=out[1][0], rr_dev=out[0][1], rr_test=out[1][1],
                                             avg_dev=out[0][2], avg_test=out[1][2], avg_win=w.mean() * 100, avg_loss=l.mean() * 100 if len(l) else 0))
A = pd.DataFrame(rows); A.to_csv(_SLR + "research/results/h38_buy_pf3.csv", index=False)
json.dump(A.round(3).to_dict("records"), open(_SLR + "research/results/results_h38.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 80); print("option-BUY cells meeting 80% & 3x in both periods:", len(A)); print(A.round(2).head(40).to_string(index=False) if len(A) else "")
