"""H-2026-11-27-28: +0.80 Strategy on BANKNIFTY and the 30 stocks. Trigger = the underlying's own day move >= threshold (and, separately, Nifty's move).
BUY ATM CALL (expiry >= 20 days) +40% / -20%, 10 sessions; SELL ATM PUT -20% / +60%, 5 sessions. Non-overlapping per underlying; same-day tie = loss."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
T = pd.read_parquet(_SLR + "research/results/h22_rr_paths.parquet"); T["date"] = pd.to_datetime(T.date)
SP = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}; SP.update({k: v.c for k, v in S2.STOCKS.items()})
T["own"] = np.nan
for u, g in T.groupby("und"):
    if u in SP: T.loc[g.index, "own"] = SP[u].pct_change().reindex(g.date).values
T["nif"] = S2.NIFTY.c.pct_change().reindex(T.date).values
def nonoverlap(dates, gap):
    keep = []; last = None
    for d in sorted(set(dates)):
        if last is None or np.busday_count(last.date(), d.date()) > gap: keep.append(d); last = d
    return keep
def run(sub, kind):
    if kind == "call": a, b, g, l, sg, W = "t40", "s20", .40, -.20, 1, 10
    else: a, b, g, l, sg, W = "s20", "t60", .20, -.60, -1, 5
    s = sub[sub.W == W]; s = s[s.date.isin(nonoverlap(s.date, W))]
    if not len(s): return None
    x, y = s[a].values, s[b].values; tie = (x == y) & (x < 99)
    r = np.where(x < y, g, np.where((y < x) | tie, l, sg * s.close_ret.values)); return s.assign(r=r)
rows = []; per_stock = []
for trig in ["own", "nif"]:
    for thr in [0.008, 0.01, 0.015, 0.02, 0.03]:
        for kind in ["call", "put_sell"]:
            typ = "CE" if kind == "call" else "PE"
            for grp in ["BANKNIFTY", "NIFTY", "STOCKS (30)"]:
                base = T[(T.type == typ) & (T.bucket == "FAR") & (T[trig] >= thr)]
                base = base[~base.und.isin(["NIFTY", "BANKNIFTY"])] if grp.startswith("STOCKS") else base[base.und == grp]
                parts = [run(g, kind) for _, g in base.groupby("und")]; parts = [p for p in parts if p is not None]
                if not parts: continue
                s = pd.concat(parts); r = s.r.values; yr = s.groupby(s.date.dt.year).r.mean(); d = (s.date < "2024-07-01").values
                rows.append(dict(trigger="own move" if trig == "own" else "Nifty move", thr=thr, strategy=kind, und=grp, n=len(r), win=round(float((r >= (0.40 if kind == "call" else 0.20) - 1e-9).mean() * 100), 1),
                                 profitable=round(float((r > 0).mean() * 100), 1), avg=round(float(r.mean() * 100), 2), avg_dev=round(float(r[d].mean() * 100), 2), avg_rec=round(float(r[~d].mean() * 100), 2) if (~d).any() else None,
                                 years_pos=f"{int((yr > 0).sum())}/{len(yr)}"))
                if grp.startswith("STOCKS") and trig == "own" and kind == "call" and thr in (0.015, 0.02, 0.03):
                    for u, g in s.groupby("und"): per_stock.append(dict(thr=thr, stock=u, n=len(g), win=round(float((g.r >= 0.4 - 1e-9).mean() * 100), 1), avg=round(float(g.r.mean() * 100), 1), avg_rec=round(float(g[g.date >= "2024-07-01"].r.mean() * 100), 1) if (g.date >= "2024-07-01").any() else None))
R = pd.DataFrame(rows); R.to_csv(_SLR + "research/results/h28_plus080_bn_stocks.csv", index=False); PS = pd.DataFrame(per_stock); PS.to_csv(_SLR + "research/results/h28_plus080_per_stock.csv", index=False)
json.dump(dict(table=R.to_dict("records"), per_stock=PS.to_dict("records")), open(_SLR + "research/results/results_h28.json", "w"), indent=1, default=str)
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 200)
print(R.to_string(index=False))
for thr in (0.015, 0.02, 0.03):
    x = PS[PS.thr == thr]; print(f"\nown >= {thr*100:.1f}% call per stock: positive {int((x.avg > 0).sum())}/{len(x)}, recent positive {int((x.avg_rec > 0).sum())}/{x.avg_rec.notna().sum()}")
