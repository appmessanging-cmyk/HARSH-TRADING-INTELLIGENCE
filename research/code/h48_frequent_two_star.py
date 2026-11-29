"""H-2026-11-30-48: FREQUENT 2-star strategies (user request). Two kinds:
 (1) one rule applied to all 40 F&O stocks at once (a 'basket rule'): fires on many days because some stock usually qualifies;
 (2) index rules on tradable indices (NIFTY, BANK, SENSEX futures) with short holds.
Uses the H-44 signal library and exits. Old star rule (weaker of 2006-15 / 2016-26): 3 = win>=85, R:R>=3, P/L>=3;
2 = (win>=80, R:R>=3, P/L>=3) or (R:R>=1.5 and P/L>=2).
Pass rules fixed before running:
 F. frequency: fires on >= 30 trading days a year AND >= 30 trades a year (one open trade per stock at a time);
 S. 2-star or better in BOTH decades with normal costs;
 B. still 2-star with DOUBLE costs and entry at the NEXT day's open;
 C. beats entering on any day with the same exit (pooled the same way) by >= 5 win points or profit/loss x1.3 in both decades;
 Y. trades in every year 2006-2026 except at most two.
Writes research/results/h48_frequent_all.csv and results_h48_frequent.json."""
import os as _os, sys, json, numpy as np, pandas as pd
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2, guard
import h44_pattern_atlas as H
guard.check("event_conditional_swing_index_stock")
SPLIT = np.datetime64("2016-01-01"); START = pd.Timestamp("2006-01-01")
HOLDS = [1, 2, 3, 5, 10, 20]; TPSL = [(2, 1), (3, 1.5), (4, 2), (5, 2.5), (3, 3), (5, 5)]
EX = [f"hold {k}" for k in HOLDS] + [f"+{a}% / -{b}%" for a, b in TPSL]

def exits(D, cost, next_open):
    """Like H-44 but the entry price can be the next day's open (entry index i+1)."""
    c, o, h, l = D.c.values, D.o.values, D.h.values, D.l.values; N = len(c); E = {}
    ent = np.r_[o[1:], np.nan] if next_open else c; s0 = 1 if next_open else 0
    for k in HOLDS:
        j = np.arange(N) + k; ok = j < N; jj = np.minimum(j, N - 1)
        ret = (c[jj] / ent - 1) * 100
        E[("LONG", f"hold {k}")] = (jj, np.where(ok, ret - cost, np.nan)); E[("SHORT", f"hold {k}")] = (jj, np.where(ok, -ret - cost, np.nan))
    for a, b in TPSL:
        for side in ("LONG", "SHORT"):
            jj = np.full(N, -1); rr = np.full(N, np.nan)
            for d in range(1 + s0, 21 + s0):
                idx = np.arange(N - d); op = jj[idx] < 0
                if not op.any(): break
                i = idx[op]; e = ent[i]
                if side == "LONG": hs = l[i + d] <= e * (1 - b / 100); ht = h[i + d] >= e * (1 + a / 100)
                else: hs = h[i + d] >= e * (1 + b / 100); ht = l[i + d] <= e * (1 - a / 100)
                stop = hs; tgt = ht & ~hs
                jj[i[stop]] = i[stop] + d; rr[i[stop]] = -b - cost; jj[i[tgt]] = i[tgt] + d; rr[i[tgt]] = a - cost
                if d == 20 + s0:
                    rest = i[~(stop | tgt)]; jj[rest] = rest + d; mv = (c[rest + d] / e[~(stop | tgt)] - 1) * 100
                    rr[rest] = (mv if side == "LONG" else -mv) - cost
            E[(side, f"+{a}% / -{b}%")] = (jj, rr)
    return E

def st(x):
    x = np.asarray(x)
    if len(x) == 0: return dict(n=0, win=np.nan, rr=0.0, pf=0.0)
    w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100, rr=(w.mean() / -l.mean()) if len(l) and len(w) else (np.inf if len(w) else 0.0), pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else (np.inf if len(w) else 0.0))
def stars(m):
    w, rr, pf = m["win"], m["rr"], m["pf"]
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
def weak(d, r):
    a = r[d < SPLIT]; b = r[d >= SPLIT]; A, B = st(a), st(b)
    return dict(win=min(A["win"], B["win"]), rr=min(A["rr"], B["rr"]), pf=min(A["pf"], B["pf"]), win_a=A["win"], win_b=B["win"], pf_a=A["pf"], pf_b=B["pf"], n=len(r))

INS = H.load(); nifty_r = S2.INDICES["NIFTY"].c.pct_change(); vix = S2.VIX
groups = {"STOCK BASKET": [k for k, (_, ix) in INS.items() if not ix], **{k: [k] for k in ("NIFTY", "BANK", "SENSEX")}}
cache = {}
for name, (D, ix) in INS.items():
    if name not in sum(groups.values(), []): continue
    D = D[D.index >= "2004-01-01"]; cost = 0.10 if ix else 0.15
    cache[name] = dict(D=D, sig=H.signals(D, ix, nifty_r, vix), E=exits(D, cost, False), E2=exits(D, 2 * cost, True), dates=D.index.values)
rows = []
for g, members in groups.items():
    keys = set().union(*[set(cache[m]["sig"].keys()) for m in members])
    for side, pat in keys:
        for ex in EX:
            P = {"n": [], "h": [], "b": []}; fire_days = set()
            for m in members:
                C = cache[m]; s = C["sig"].get((side, pat))
                if s is None: continue
                si = np.flatnonzero(s.values); dts = C["dates"]
                fire_days.update(dts[si][dts[si] >= np.datetime64(START)].tolist())
                for tag, E in (("n", C["E"]), ("h", C["E2"])):
                    d, r = H.pick(si, E[(side, ex)], dts); P[tag].append((d, r))
                d, r = H.pick(np.arange(len(dts)), C["E"][(side, ex)], dts); P["b"].append((d, r))
            if not P["n"]: continue
            cat = lambda L: (np.concatenate([x[0] for x in L]) if L else np.array([], "datetime64[ns]"), np.concatenate([x[1] for x in L]) if L else np.array([]))
            dn, rn = cat(P["n"]); dh, rh = cat(P["h"]); db, rb = cat(P["b"])
            if len(rn) < 300: continue
            yrs = 2026.9 - 2006; N_, Hh, Bb = weak(dn, rn), weak(dh, rh), weak(db, rb)
            years_with = len(set(pd.DatetimeIndex(dn).year))
            rows.append(dict(group=g, side=side, pattern=pat, exit=ex, trades=len(rn), trades_per_year=len(rn) / yrs, fire_days_per_year=len(fire_days) / yrs,
                             win=N_["win"], rr=N_["rr"], pf=N_["pf"], win_a=N_["win_a"], win_b=N_["win_b"], stars=stars(N_),
                             hard_win=Hh["win"], hard_rr=Hh["rr"], hard_pf=Hh["pf"], hard_stars=stars(Hh), base_win_a=Bb["win_a"], base_win_b=Bb["win_b"], base_pf_a=Bb["pf_a"], base_pf_b=Bb["pf_b"],
                             pf_a=N_["pf_a"], pf_b=N_["pf_b"], years=years_with, avg=float(np.mean(rn))))
A = pd.DataFrame(rows)
A["F"] = (A.fire_days_per_year >= 30) & (A.trades_per_year >= 30)
A["S"] = A.stars >= 2
A["B"] = A.hard_stars >= 2
A["C"] = (((A.win_a >= A.base_win_a + 5) & (A.win_b >= A.base_win_b + 5)) | ((A.pf_a >= 1.3 * A.base_pf_a) & (A.pf_b >= 1.3 * A.base_pf_b)))
A["Y"] = A.years >= 19
A["passed"] = A.F & A.S & A.B & A.C & A.Y
A.to_csv(_SLR + "research/results/h48_frequent_all.csv", index=False)
P_ = A[A.passed].sort_values(["stars", "pf"], ascending=False)
json.dump(dict(cells=len(A), frequent=int(A.F.sum()), frequent_2star=int((A.F & A.S).sum()), survive_hard=int((A.F & A.S & A.B).sum()), passed=len(P_),
               passing=P_.round(3).to_dict("records")), open(_SLR + "research/results/results_h48_frequent.json", "w"), indent=1, default=float)
print("cells", len(A), "| frequent", int(A.F.sum()), "| frequent & 2-star", int((A.F & A.S).sum()), "| + hard", int((A.F & A.S & A.B).sum()), "| + beats any-day", int((A.F & A.S & A.B & A.C).sum()), "| passed", len(P_))
pd.set_option("display.width", 250)
print(P_[["group", "side", "pattern", "exit", "trades_per_year", "fire_days_per_year", "win", "rr", "pf", "hard_win", "hard_rr", "hard_pf", "base_win_a", "base_win_b"]].round(2).head(40).to_string())
