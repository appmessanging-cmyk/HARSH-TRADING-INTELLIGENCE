"""H-2026-11-27-22 analysis: target/stop matrix (incl. 1:1 and 1:2) for option buying after each pattern. Pessimistic = same-session target+stop counted as stop.
Dev = entries <= 2024-06-30, Recent = 2024-07-01..2026. Gross of costs; a 3%-of-premium round-trip cost line is also shown."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
T = pd.read_parquet(_SLR + "research/results/h22_rr_paths.parquet"); T["date"] = pd.to_datetime(T.date); T["kind"] = np.where(T.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock")
nif = S2.NIFTY.c; up200 = nif > nif.rolling(200).mean(); vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
T["up200"] = up200.reindex(T.date).values; T["vix"] = vix.reindex(T.date).values; T["r1"] = nif.pct_change().reindex(T.date).values
TG = [5, 10, 15, 20, 30, 40, 60, 100]; ST = [5, 10, 15, 20, 25, 30, 40, 50]; NA = 99
SIG = {}
for s in T[T.kind == "stock"].und.unique():
    for nm, m in signals(S2.STOCKS[s][S2.STOCKS[s].index >= "2015-01-01"]).items(): SIG.setdefault(nm, []).append(pd.DataFrame({"und": s, "date": m.index[m.values]}))
SIG = {k: pd.concat(v) for k, v in SIG.items()}
COND = {"ALL": lambda d: np.ones(len(d), bool), "VIX>20": lambda d: d.vix > 20, "VIX>25": lambda d: d.vix > 25, "Nifty above 200-DMA": lambda d: d.up200 == True,
        "Nifty below 200-DMA": lambda d: d.up200 == False, "after Nifty -1.5% day": lambda d: d.r1 < -0.015, "after Nifty +1.5% day": lambda d: d.r1 > 0.015}
def stats(sub):
    out = []; rec = sub.date >= "2024-07-01"
    for t in TG:
        it = sub[f"t{t}"].values
        for s in ST:
            if not (0.5 <= t / s <= 3): continue
            is_ = sub[f"s{s}"].values; cl = sub.close_ret.values
            win = it < is_; loss = is_ < it; amb = (it == is_) & (it < NA)
            pes = np.where(win, t / 100, np.where(loss | amb, -s / 100, cl)); opt = np.where(win | amb, t / 100, np.where(loss, -s / 100, cl))
            r = dict(T=t, S=s, RR=f"1:{t / s:g}")
            for nm, m in (("dev", ~rec), ("rec", rec)):
                r[f"n_{nm}"] = int(m.sum()); r[f"win_{nm}"] = round(win[m].mean() * 100, 1) if m.any() else None; r[f"amb_{nm}"] = round(amb[m].mean() * 100, 1) if m.any() else None
                r[f"ev_{nm}"] = round(pes[m].mean() * 100, 2) if m.any() else None; r[f"evopt_{nm}"] = round(opt[m].mean() * 100, 2) if m.any() else None
            out.append(r)
    return out
rows = []
for kind in ("stock", "index"):
    for typ in ("CE", "PE"):
        base = T[(T.kind == kind) & (T.type == typ)]
        conds = list(COND) + ([f"sig:{k}" for k in SIG] if kind == "stock" else [])
        for c in conds:
            sub0 = base.merge(SIG[c[4:]], on=["und", "date"]) if c.startswith("sig:") else base[COND[c](base)]
            for (W, b), sub in sub0.groupby(["W", "bucket"]):
                if (sub.date < "2024-07-01").sum() < 150: continue
                for r in stats(sub): rows.append(dict(kind=kind, type=typ, cond=c, W=W, bucket=b, **r))
        print(kind, typ, len(rows), flush=True)
M = pd.DataFrame(rows); M.to_csv(_SLR + "research/results/h22_rr_matrix.csv", index=False)
ok = M[(M.n_dev >= 200) & (M.n_rec >= 50)].copy()
ok["pos_both"] = (ok.ev_dev > 0) & (ok.ev_rec > 0); ok["pos_both_after_cost"] = (ok.ev_dev > 3) & (ok.ev_rec > 3)
summ = {"cells": len(ok), "positive_both_gross": int(ok.pos_both.sum()), "positive_both_after_3pct_cost": int(ok.pos_both_after_cost.sum()),
        "best_1to1": ok[ok["T"] == ok.S].sort_values("ev_dev", ascending=False).head(15).to_dict("records"),
        "best_1to2": ok[ok["T"] == 2 * ok.S].sort_values("ev_dev", ascending=False).head(15).to_dict("records"),
        "positive_after_cost": ok[ok.pos_both_after_cost].sort_values("ev_rec", ascending=False).head(40).to_dict("records")}
json.dump(summ, open(_SLR + "research/results/results_h22_rr.json", "w"), indent=1, default=str)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200)
cols = ["kind", "type", "cond", "W", "bucket", "RR", "T", "S", "n_dev", "win_dev", "amb_dev", "ev_dev", "n_rec", "win_rec", "ev_rec", "evopt_rec"]
print("cells", summ["cells"], "pos both gross", summ["positive_both_gross"], "pos both after 3% cost", summ["positive_both_after_3pct_cost"])
print("\nBEST 1:1 (by dev EV)"); print(pd.DataFrame(summ["best_1to1"])[cols].to_string(index=False))
print("\nBEST 1:2"); print(pd.DataFrame(summ["best_1to2"])[cols].to_string(index=False))
print("\nPOSITIVE AFTER 3% COST BOTH PERIODS"); print(pd.DataFrame(summ["positive_after_cost"])[cols].to_string(index=False) if summ["positive_after_cost"] else "none")
