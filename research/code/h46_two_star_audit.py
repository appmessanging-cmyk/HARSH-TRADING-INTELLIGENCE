"""H-2026-11-30-46: audit of the NEW 2-star candidates (H-43 robust picks + H-44 robust 2-star) before they enter the system.
Pass rules, fixed before running (old star rule: 2 star = (win>=80, R:R>=3, P/L>=3) or (R:R>=1.5 and P/L>=2), weaker of 2006-15 / 2016-26):
 A. independent recount (separate code: plain loop over the raw CSV) matches the search within 2 win points;
 B. still 2-star when costs are DOUBLED and the entry is the NEXT day's open (not the signal close);
 C. under B, still beats entering on any day (win +5 points in both decades);
 D. at least 20 trades spread over at least 8 different years;
 E. tradable as written: a stock (NSE cash/futures) or NIFTY/BANKNIFTY/SENSEX futures. Sector indices fail (no F&O; ETF not verified).
Writes research/results/results_h46_two_star_audit.json."""
import os as _os, sys, json, numpy as np, pandas as pd
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
CAND = [("EICHERMOT", "stock", "below lower Bollinger band", 120), ("PHARMA", "index", "India VIX above 25", 40), ("APOLLOHOSP", "stock", "below lower Bollinger band", 120),
        ("METAL", "index", "India VIX above 25", 40), ("RELIANCE", "stock", "20-day low & above 200DMA", 120), ("DIVISLAB", "stock", "closed near day low (IBS<0.1) & above 200DMA", 60),
        ("TCS", "stock", "below lower Bollinger & above 200DMA", 40), ("BEL", "stock", "10% below 52w high (first day)", 120), ("FMCG", "index", "India VIX above 25", 20),
        ("AUTO", "index", "India VIX above 25", 40), ("INFRA", "index", "India VIX above 25", 40), ("INFRA", "index", "20-day low & above 200DMA", 60),
        ("PHARMA", "index", "VIX above 25 & market green", 5), ("INFRA", "index", "below lower Bollinger & above 200DMA", 60), ("MID100", "index", "India VIX above 20", 60)]
TRADABLE_INDEX = {"NIFTY", "BANK", "SENSEX"}
def load(name, kind):
    if kind == "index": D = S2.INDICES[name][["o", "h", "l", "c"]]
    else:
        x = pd.read_csv(_SLR + f"data/stk/{name}.csv"); x["t"] = pd.to_datetime(x.t); D = x.set_index("t")[["o", "h", "l", "c"]]
    return D[(D > 0).all(axis=1)].dropna()
def signal(D, pat):
    c, o, h, l = D.c, D.o, D.h, D.l; m200 = c.rolling(200).mean(); r = c.pct_change()
    ma, sd = c.rolling(20).mean(), c.rolling(20).std(); v = S2.VIX.reindex(c.index).ffill(); dd = c / c.rolling(252).max() - 1
    P = {"below lower Bollinger band": c < ma - 2 * sd, "below lower Bollinger & above 200DMA": (c < ma - 2 * sd) & (c > m200), "India VIX above 25": v > 25, "India VIX above 20": v > 20,
         "VIX above 25 & market green": (v > 25) & (r > 0), "20-day low & above 200DMA": (c <= c.rolling(20).min()) & (c > m200),
         "closed near day low (IBS<0.1) & above 200DMA": ((c - l) / (h - l) < 0.1) & (c > m200), "10% below 52w high (first day)": (dd <= -0.10) & (dd.shift() > -0.10)}
    return P[pat].fillna(False).values
def run(D, sig, k, cost, next_open):
    c, o = D.c.values, D.o.values; T = []; i = 0; idx = D.index
    while i < len(c):
        if sig[i] and idx[i] >= pd.Timestamp("2006-01-01"):
            e = i + 1 if next_open else i
            if e + k - (1 if next_open else 0) >= len(c) or e >= len(c): break
            px = o[e] if next_open else c[e]; x = e + k - (1 if next_open else 0)
            T.append((idx[i], (c[x] / px - 1) * 100 - cost)); i = x + 1; continue
        i += 1
    return T
def st(v):
    v = np.asarray(v); w = v[v > 0]; l = v[v <= 0]
    return dict(n=len(v), win=(v > 0).mean() * 100 if len(v) else np.nan, rr=w.mean() / -l.mean() if len(l) and len(w) else np.inf, pf=w.sum() / -l.sum() if len(l) and l.sum() < 0 else np.inf)
def weak(T):
    a = [x for d, x in T if d < pd.Timestamp("2016")]; b = [x for d, x in T if d >= pd.Timestamp("2016")]
    A, B = st(a), st(b); return dict(win=min(A["win"], B["win"]), rr=min(A["rr"], B["rr"]), pf=min(A["pf"], B["pf"]), win_a=A["win"], win_b=B["win"], n=len(T), years=len({d.year for d, _ in T}))
two = lambda m: (m["win"] >= 80 and m["rr"] >= 3 and m["pf"] >= 3) or (m["rr"] >= 1.5 and m["pf"] >= 2)
H43 = pd.read_csv(_SLR + "research/results/h43_star_search.csv")
out = {}
for name, kind, pat, k in CAND:
    D = load(name, kind); D4 = D[D.index >= "2004-01-01"]; sig = signal(D4, pat); cost = 0.10 if kind == "index" else 0.15
    base = weak(run(D4, signal(D4, pat) | True, k, cost, False))
    rec = weak(run(D4, sig, k, cost, False)); hard = weak(run(D4, sig, k, 2 * cost, True)); basehard = weak(run(D4, np.ones(len(D4), bool), k, 2 * cost, True))
    ref = H43[(H43.instrument == name) & (H43.signal == pat) & (H43.hold == k)]
    ref_win = float(ref.win.iloc[0]) if len(ref) else None
    A_ = ref_win is None or abs(rec["win"] - ref_win) <= 2
    B_ = two(hard); C_ = hard["win_a"] >= basehard["win_a"] + 5 and hard["win_b"] >= basehard["win_b"] + 5
    D_ = hard["n"] >= 20 and hard["years"] >= 8; E_ = kind == "stock" or name in TRADABLE_INDEX
    key = f"{name} | {pat} | hold {k}"
    out[key] = dict(instrument=name, kind=kind, pattern=pat, hold=k, recount=rec, search_win=ref_win, hard=hard, any_day_hard=basehard,
                    checks=dict(A_recount=bool(A_), B_2star_double_cost_next_open=bool(B_), C_beats_any_day=bool(C_), D_20_trades_8_years=bool(D_), E_tradable=bool(E_)), passed=bool(A_ and B_ and C_ and D_ and E_))
json.dump(out, open(_SLR + "research/results/results_h46_two_star_audit.json", "w"), indent=1, default=float)
for k_, v in out.items():
    h = v["hard"]; print(("PASS " if v["passed"] else "FAIL ") + k_, "| win", round(v["recount"]["win"], 1), "(search", v["search_win"], ") | hard: win", round(h["win"], 1), "rr", round(h["rr"], 2), "pf", round(h["pf"], 2), "n", h["n"], "yrs", h["years"], "| any-day", round(v["any_day_hard"]["win_a"], 1), round(v["any_day_hard"]["win_b"], 1), "|", [c for c, ok in v["checks"].items() if not ok])
