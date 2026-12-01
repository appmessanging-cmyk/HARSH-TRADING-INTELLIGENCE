"""H-2026-12-01-49: opening gap and closing-auction (CAS) study, user request 1-Dec-2026. Pass rules fixed before running.
Material change vs failed P5-X03/X04 (gap -> first 30 min / rest of day, 2022-26 intraday, Bonferroni): 20 years of daily data
(2006-2026), only LARGE gaps (|gap| >= 0.75% / 1% / 1.5%), split by India VIX regime, and both 'follow' and 'fade'.
 T1  trade: index (NIFTY, BANK, SENSEX) open -> same-day close, cost 0.10% (double 0.20%).
     PASS = 2-star or better (old rule) in BOTH 2006-15 and 2016-26 with normal costs; still 2-star with double cost;
            beats ALL days' open->close by >= 5 win points in both decades; >= 15 trades in each decade.
 T2  CAS auction jump (since 3-Aug-2026): jump = official close / last free price (3:14 PM) - 1, NIFTY and BANKNIFTY. Descriptive only:
     only ~80 sessions exist, so nothing here can become a strategy (Category D); it measures how much a 3:15-3:30 signal can be wrong.
Writes research/results/results_h49_cas_gap.json and h49_gap_cells.csv."""
import os as _os, sys, json, numpy as np, pandas as pd
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
sys.path.insert(0, _SLR + "research/code"); import guard
guard.check("event_conditional_swing_index_stock")
D_ = _SLR + "data/"; SPLIT = pd.Timestamp("2016-01-01")
def load(n):
    x = pd.read_csv(D_ + n + ".csv", parse_dates=["t"]).set_index("t").sort_index(); x = x[~x.index.duplicated()]
    return x[(x.c > 0) & (x.o > 0)][["o", "h", "l", "c"]].astype(float)
vix = load("VIX").c
def st(x):
    x = np.asarray(x); w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100 if len(x) else np.nan, rr=(w.mean() / -l.mean()) if len(w) and len(l) else (np.inf if len(w) else 0.0),
                pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else (np.inf if len(w) else 0.0))
def stars(m):
    w, rr, pf = m["win"], m["rr"], m["pf"]
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
rows = []
for n in ("NIFTY", "BANK", "SENSEX"):
    X = load(n); X = X[X.index >= "2006-01-01"]
    X = X[(X.o != X.c) | (X.h != X.l)]                 # drop rows with no intraday data (open == close == high == low)
    gap = X.o / X.c.shift(1) - 1; oc = (X.c / X.o - 1) * 100; v = vix.reindex(X.index).ffill().shift(1)   # VIX known before the open
    for g in (0.0075, 0.01, 0.015):
        for d in ("UP", "DOWN"):
            sel = (gap >= g) if d == "UP" else (gap <= -g)
            for reg, rq in (("any VIX", v.notna() | v.isna()), ("VIX < 20", v < 20), ("VIX >= 20", v >= 20)):
                for how in ("follow", "fade"):
                    sg = (1 if d == "UP" else -1) * (1 if how == "follow" else -1)
                    m = sel & rq; r = sg * oc[m]; base = sg * oc
                    A, B = r[r.index < SPLIT], r[r.index >= SPLIT]
                    a, b = st(A - 0.10), st(B - 0.10); a2, b2 = st(A - 0.20), st(B - 0.20)
                    ba, bb = st(base[base.index < SPLIT] - 0.10), st(base[base.index >= SPLIT] - 0.10)
                    weak = dict(win=min(a["win"], b["win"]), rr=min(a["rr"], b["rr"]), pf=min(a["pf"], b["pf"]))
                    hard = dict(win=min(a2["win"], b2["win"]), rr=min(a2["rr"], b2["rr"]), pf=min(a2["pf"], b2["pf"]))
                    ok = (a["n"] >= 15 and b["n"] >= 15 and stars(weak) >= 2 and stars(hard) >= 2 and a["win"] >= ba["win"] + 5 and b["win"] >= bb["win"] + 5)
                    rows.append(dict(index=n, gap=f"{'+' if d == 'UP' else '-'}{g * 100:g}%", vix=reg, trade=how, n_2006_15=a["n"], n_2016_26=b["n"],
                                     win_a=round(a["win"], 1), win_b=round(b["win"], 1), rr=round(weak["rr"], 2), pf=round(weak["pf"], 2), stars=stars(weak),
                                     hard_stars=stars(hard), base_win_a=round(ba["win"], 1), base_win_b=round(bb["win"], 1), avg_b=round(float(B.mean() - 0.10), 3) if len(B) else None, passed=bool(ok)))
G = pd.DataFrame(rows); G.to_csv(_SLR + "research/results/h49_gap_cells.csv", index=False)
# T2: CAS auction jump
cas = {}
for n, f in (("NIFTY", "NIFTY"), ("BANKNIFTY", "BANKNIFTY")):
    I = pd.read_parquet(D_ + f"intraday/{f}.parquet"); I.index = pd.to_datetime(I.index)
    I = I[I.index >= "2026-08-03"]; last = I[I.index.time <= pd.Timestamp("15:14").time()].groupby(I[I.index.time <= pd.Timestamp("15:14").time()].index.date).c.last()
    off = load("NIFTY" if n == "NIFTY" else "BANK").c; off.index = off.index.date
    j = ((off.reindex(last.index) / last - 1) * 100).dropna()
    nxt = load("NIFTY" if n == "NIFTY" else "BANK"); gapn = (nxt.o / nxt.c.shift(1) - 1) * 100; gapn.index = gapn.index.date
    gn = gapn.shift(-1).reindex(j.index)
    cas[n] = dict(sessions=int(len(j)), mean_abs_jump_pct=round(float(j.abs().mean()), 3), max_abs_jump_pct=round(float(j.abs().max()), 3),
                  days_jump_over_0_3pct=int((j.abs() > 0.3).sum()), corr_jump_vs_next_gap=round(float(np.corrcoef(j[gn.notna()], gn.dropna())[0, 1]), 3) if gn.notna().sum() > 5 else None,
                  biggest=[dict(date=str(k), jump_pct=round(float(v_), 2)) for k, v_ in j.abs().sort_values(ascending=False).head(5).items()])
P = G[G.passed]
out = dict(hypothesis="H-2026-12-01-49", created=str(pd.Timestamp.now(tz="UTC")), cells=len(G), passed=len(P), passing=P.to_dict("records"),
           best_by_pf=G.sort_values(["stars", "pf"], ascending=False).head(10).to_dict("records"), cas_auction_jump=cas,
           verdict=("PASSED cells exist - candidate only, needs forward paper trading" if len(P) else "FAILED: no gap rule passed (Category C)") +
                   "; CAS jump study is descriptive (Category D, ~80 sessions)")
json.dump(out, open(_SLR + "research/results/results_h49_cas_gap.json", "w"), indent=1, default=str)
print("cells", len(G), "passed", len(P)); print(G.sort_values(["stars", "pf"], ascending=False).head(12).to_string()); print(json.dumps(cas, indent=1, default=str))
