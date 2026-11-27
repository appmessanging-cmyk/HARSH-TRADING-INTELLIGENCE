import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
spot = {"NIFTY": S2.NIFTY.c, "BANKNIFTY": S2.INDICES["BANK"].c}; rows = []
for u in spot:
    P = pd.read_parquet(_SLR + f"data/opt_{u}.parquet", columns=["date", "expiry", "strike", "type", "close", "settle", "high", "low", "contracts", "delta"])
    P["px"] = np.where(P.contracts > 0, P.close, P.settle); P = P[P.px > 0]; P["hi"] = np.where(P.contracts > 0, P.high, P.px); P["lo"] = np.where(P.contracts > 0, P.low, P.px)
    C = {k: g.sort_values("date")[["date", "px", "hi", "lo"]].to_numpy() for k, g in P.groupby(["expiry", "strike", "type"])}
    S = spot[u]; sig = np.log(S).diff().rolling(20).std(); days = sorted(P.date.unique())
    for d in days:
        if d not in S.index: continue
        g = P[P.date == d]
        for typ in ("CE", "PE"):
            for bucket in ("FAR", "NEAR"):
                gt = g[(g.type == typ) & ((g.expiry - d).dt.days >= 20 if bucket == "FAR" else ((g.expiry - d).dt.days < 20) & ((g.expiry - d).dt.days >= 8))]
                if gt.empty: continue
                e = gt.expiry.min(); gt = gt[gt.expiry == e]; K = gt.strike.iloc[(gt.strike - S.loc[d]).abs().argmin()]; arr = C.get((e, K, typ))
                if arr is None: continue
                pos = np.searchsorted(arr[:, 0], d)
                if pos >= len(arr) or arr[pos, 0] != d: continue
                p0 = float(arr[pos, 1]); path = arr[pos + 1:pos + 11]
                if len(path) < 4: continue
                r = path[:, 1].astype(float) / p0 - 1; hi = path[:, 2].astype(float) / p0 - 1; lo = path[:, 3].astype(float) / p0 - 1
                it = np.argmax(hi >= 0.2) if (hi >= 0.2).any() else 99; is_ = np.argmax(lo <= -0.5) if (lo <= -0.5).any() else 99
                final = 0.2 if it < is_ else (-0.5 if is_ <= it and is_ < 99 else r[-1])
                dts = [pd.Timestamp(x) for x in path[:3, 0]]; s0 = S.loc[d]; sg = sig.loc[d] if d in sig.index else np.nan
                und = [(S.get(x, np.nan) / s0 - 1) / sg for x in dts]
                rows.append(dict(und=u, date=d, type=typ, bucket=bucket, final=final, t_idx=it, s_idx=is_, stop_hit=int(is_ < it and is_ < 99), target_hit=int(it < is_),
                                 r1=r[0], r2=r[1], r3=r[2], hit_by1=int(it == 0), hit_by2=int(it <= 1), stop_by1=int(is_ == 0), stop_by3=int(is_ <= 2),
                                 u1=und[0] * (1 if typ == "CE" else -1), u2=und[1] * (1 if typ == "CE" else -1), u3=und[2] * (1 if typ == "CE" else -1)))
    print(u, "done", flush=True)
X = pd.DataFrame(rows); X["date"] = pd.to_datetime(X.date); X.to_parquet(_SLR + "research/results/h18_mid_trade.parquet")
D = X[X.date <= "2024-06-30"]; Rr = X[X.date >= "2024-07-01"]
out = {}
for day in (1, 2, 3):
    rc = f"r{day}"; uc = f"u{day}"
    alive = D[(D.t_idx >= day) & (D.s_idx >= day)]          # neither target nor stop touched during days 1..day (decision taken at that day's close)
    alive = alive.assign(rb=pd.cut(alive[rc], [-1, -0.4, -0.3, -0.2, -0.1, 0, 0.1, 1]), ub=pd.cut(alive[uc], [-9, -1.5, -1, -0.5, 0, 0.5, 9]))
    tab = alive.groupby(["rb", "ub"], observed=True).agg(n=("final", "size"), p_stop=("stop_hit", "mean"), p_target=("target_hit", "mean"), avg_final=("final", "mean"), avg_if_exit_now=(rc, "mean")).reset_index()
    tab = tab[tab.n >= 60]; tab[["p_stop", "p_target"]] *= 100; tab[["avg_final", "avg_if_exit_now"]] *= 100
    out[f"after_day_{day}"] = tab.round(1).astype(str).to_dict(orient="records")
    warn = tab[tab.p_stop >= 70]
    print(f"\n=== After day {day} (still open): buckets with >= 70% later stop ===\n", warn.round(1).to_string(index=False) if len(warn) else "none")
    print(f"--- buckets with highest target probability after day {day} ---\n", tab.sort_values("p_target", ascending=False).head(6).round(1).to_string(index=False))
    # holdout check of the best bucket
    bt = tab.sort_values("p_target", ascending=False).iloc[0]
    ra = Rr[(Rr.t_idx >= day) & (Rr.s_idx >= day)]; ra = ra.assign(rb=pd.cut(ra[rc], [-1, -0.4, -0.3, -0.2, -0.1, 0, 0.1, 1]), ub=pd.cut(ra[uc], [-9, -1.5, -1, -0.5, 0, 0.5, 9]))
    sel = ra[(ra.rb.astype(str) == str(bt.rb)) & (ra.ub.astype(str) == str(bt.ub))]
    print(f"   recent (Jul-2024+) for best bucket {bt.rb}/{bt.ub}: n={len(sel)} p_target={100*sel.target_hit.mean() if len(sel) else float('nan'):.1f}%")
json.dump(out, open(_SLR + "research/results/results_h18_mid_trade.json", "w"), indent=1)
