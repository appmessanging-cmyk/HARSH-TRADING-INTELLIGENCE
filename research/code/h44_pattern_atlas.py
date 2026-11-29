"""H-2026-11-29-44: Pattern Atlas - one complete, deep search for market-habit patterns with >= 65% win rate (user request).
Universe: 15 NSE indices + 49 F&O stocks, daily 2006-2026 (indicators warm up from 2004).
Sides: long patterns (weakness / fear / calendar) and short patterns (strength / exhaustion), each traded in its own direction.
Exits (18): hold 1,2,3,5,10,20,40,60 sessions at the close; target/stop pairs (%) 1/1, 2/1, 2/2, 3/1.5, 3/3, 4/2, 5/2.5, 5/5, 8/4, 10/5
  checked on later days' high/low (both in one day = stop), else exit at the close after 20 sessions.
Trades: entry at the signal day's close, one trade at a time per pattern, cost 0.10% (index) / 0.15% (stock) round trip.
Discipline:
  1. found on 2006-2015 AND re-checked on 2016-2026 (>= 15 trades in each); win % = the weaker period; both periods profitable;
  2. must beat entering on ANY day with the same exit (win +5 points and profit/loss x1.3, in both periods);
  3. robustness: a neighbouring exit of the same pattern must also pass;
  4. multiple testing: one-sided binomial test of the 2016-2026 wins vs that period's any-day win rate, Benjamini-Hochberg q over every cell tested.
Star rule as agreed (weaker period): 5/4/3/2/1. Blocked methods (standalone trend filter, stock momentum selection, breakout labels) not used.
Writes research/results/h44_atlas_all.csv (every cell), h44_atlas_patterns.csv (passing), results_h44_atlas.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, glob, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2, guard
guard.check("event_conditional_swing_index_stock")
START, SPLIT, END = pd.Timestamp("2006-01-01"), pd.Timestamp("2016-01-01"), pd.Timestamp("2026-12-31")
HOLDS = [1, 2, 3, 5, 10, 20, 40, 60]
TPSL = [(1, 1), (2, 1), (2, 2), (3, 1.5), (3, 3), (4, 2), (5, 2.5), (5, 5), (8, 4), (10, 5)]
EXITS = [f"hold {k}" for k in HOLDS] + [f"+{a}% / -{b}%" for a, b in TPSL]
NEIGH = {}
for i, k in enumerate(HOLDS): NEIGH[f"hold {k}"] = [f"hold {HOLDS[j]}" for j in (i - 1, i + 1) if 0 <= j < len(HOLDS)]
for a, b in TPSL: NEIGH[f"+{a}% / -{b}%"] = [f"+{c}% / -{d}%" for c, d in TPSL if (c, d) != (a, b) and abs(c / d - a / b) < 0.6 and 0.5 <= c / a <= 2]

def load():
    INS = {k: (v[["o", "h", "l", "c"]].dropna(), True) for k, v in S2.INDICES.items()}
    for f in glob.glob(_SLR + "data/stk/*.csv"):
        x = pd.read_csv(f); x["t"] = pd.to_datetime(x.t); x = x.set_index("t")[["o", "h", "l", "c"]].dropna()
        x = x[(x > 0).all(axis=1)]
        if x.index[0] <= pd.Timestamp("2006-06-30"): INS[_os.path.basename(f)[:-4]] = (x, False)
    return INS

def rsi(c, n):
    d = c.diff(); u = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + u / dn)

def signals(D, is_index, nifty_r, vix):
    c, o, h, l = D.c, D.o, D.h, D.l; r = c.pct_change(); m200 = c.rolling(200).mean(); m50 = c.rolling(50).mean(); up = c > m200
    hi252 = c.rolling(252).max(); dd = c / hi252 - 1; r2 = rsi(c, 2); r14 = rsi(c, 14); sd20 = c.rolling(20).std(); ma20 = c.rolling(20).mean()
    ibs = (c - l) / (h - l).replace(0, np.nan); gap = o / c.shift() - 1
    dn = (r < 0).astype(int); upd = (r > 0).astype(int)
    rs = dn.groupby((dn == 0).cumsum()).cumsum(); gs = upd.groupby((upd == 0).cumsum()).cumsum()
    m = c.index.month; nxt_m = np.r_[m[1:], 0]; prv_m = np.r_[0, m[:-1]]; dow = c.index.dayofweek
    L = {  # long patterns
        "RSI(2) below 5": r2 < 5, "RSI(2) below 10 in an uptrend": (r2 < 10) & up, "RSI(2) below 15 in an uptrend": (r2 < 15) & up, "RSI(14) below 30": r14 < 30,
        "RSI(14) below 30 in an uptrend": (r14 < 30) & up, "3 red days in a row": rs == 3, "4 red days in a row": rs == 4, "5 red days in a row": rs == 5,
        "3 red days in a row in an uptrend": (rs == 3) & up, "fell 2%+ in a day": r <= -0.02, "fell 3%+ in a day": r <= -0.03, "fell 2%+ in a day in an uptrend": (r <= -0.02) & up,
        "fell 4%+ in 3 days": c.pct_change(3) <= -0.04, "fell 5%+ in 5 days": c.pct_change(5) <= -0.05, "fell 8%+ in 10 days": c.pct_change(10) <= -0.08,
        "fell 5%+ in 5 days in an uptrend": (c.pct_change(5) <= -0.05) & up, "20-day low in an uptrend": (c <= c.rolling(20).min()) & up, "10-day low in an uptrend": (c <= c.rolling(10).min()) & up,
        "below lower Bollinger band": c < ma20 - 2 * sd20, "below lower Bollinger band in an uptrend": (c < ma20 - 2 * sd20) & up, "2.5 std below 20-day average": c < ma20 - 2.5 * sd20,
        "closed at the day's low (IBS<0.1)": ibs < 0.1, "closed at the day's low in an uptrend": (ibs < 0.1) & up, "closed at the day's low after a red day": (ibs < 0.1) & (r.shift() < 0),
        "gap down 1%+": gap <= -0.01, "gap down 1.5%+ and closed green": (gap <= -0.015) & (c > o), "gap down 1%+ in an uptrend": (gap <= -0.01) & up,
        "10% below 52-week high (first day)": (dd <= -0.10) & (dd.shift() > -0.10), "15% below 52-week high (first day)": (dd <= -0.15) & (dd.shift() > -0.15),
        "20% below 52-week high (first day)": (dd <= -0.20) & (dd.shift() > -0.20), "10% below 200-DMA": c / m200 - 1 <= -0.10, "pullback to 50-DMA in an uptrend": (l <= m50) & (c > m50) & up,
        "last trading day of the month": nxt_m != m, "first trading day of the month": prv_m != m, "last 3 days + first 2 days of month": (np.r_[m[3:], 0, 0, 0] != m) | (np.r_[0, 0, m[:-2]] != m),
        "Monday": dow == 0, "Friday": dow == 4, "November-December (start of Nov)": (m == 11) & (prv_m != 11), "inside day after a red day": (h < h.shift()) & (l > l.shift()) & (r.shift() < 0),
    }
    if not is_index:
        nr = nifty_r.reindex(c.index)
        L.update({"stock red while NIFTY green": (r < 0) & (nr > 0), "stock fell 3%+ while NIFTY fell less than 1%": (r <= -0.03) & (nr > -0.01), "stock 5-day return 5% worse than NIFTY": (c.pct_change(5) - (1 + nr).rolling(5).apply(np.prod, raw=True) + 1) <= -0.05})
    if is_index:
        v = vix.reindex(c.index).ffill()
        L.update({"India VIX above 20": v > 20, "India VIX above 25": v > 25, "India VIX above 30": v > 30, "India VIX jumped 15%+ in a day": v.pct_change() >= 0.15,
                  "India VIX above 25 and market green": (v > 25) & (r > 0), "India VIX falls back below 20 after being above 25": (v < 20) & (v.rolling(20).max() > 25) & (v.shift() >= 20)})
    S = {  # short patterns (sell / short futures)
        "RSI(2) above 95": r2 > 95, "RSI(2) above 95 in a downtrend": (r2 > 95) & ~up, "3 green days in a row in a downtrend": (gs == 3) & ~up, "5 green days in a row": gs == 5,
        "rose 3%+ in a day in a downtrend": (r >= 0.03) & ~up, "above upper Bollinger band in a downtrend": (c > ma20 + 2 * sd20) & ~up, "10% above 200-DMA": c / m200 - 1 >= 0.10,
        "15% above 200-DMA": c / m200 - 1 >= 0.15, "gap up 1.5%+ and closed red": (gap >= 0.015) & (c < o), "closed at the day's high in a downtrend": (ibs > 0.9) & ~up,
    }
    out = {("LONG", k): pd.Series(np.asarray(s, bool), index=c.index).fillna(False) for k, s in L.items()}
    out.update({("SHORT", k): pd.Series(np.asarray(s, bool), index=c.index).fillna(False) for k, s in S.items()})
    return out

def exits(D, cost):
    """For every entry day i: (exit index, % return) for every exit rule, long and short."""
    c, h, l = D.c.values, D.h.values, D.l.values; N = len(c); E = {}
    for k in HOLDS:
        j = np.minimum(np.arange(N) + k, N - 1); ok = np.arange(N) + k < N
        ret = (c[j] / c - 1) * 100
        E[("LONG", f"hold {k}")] = (j, np.where(ok, ret - cost, np.nan)); E[("SHORT", f"hold {k}")] = (j, np.where(ok, -ret - cost, np.nan))
    H = 20
    for a, b in TPSL:
        for side in ("LONG", "SHORT"):
            jj = np.full(N, -1); rr = np.full(N, np.nan)
            for d in range(1, H + 1):
                idx = np.arange(N - d); open_ = jj[idx] < 0
                if not open_.any(): break
                i = idx[open_]; e = c[i]
                if side == "LONG": hs = l[i + d] <= e * (1 - b / 100); ht = h[i + d] >= e * (1 + a / 100)
                else: hs = h[i + d] >= e * (1 + b / 100); ht = l[i + d] <= e * (1 - a / 100)
                stop = hs; tgt = ht & ~hs
                jj[i[stop]] = i[stop] + d; rr[i[stop]] = -b - cost; jj[i[tgt]] = i[tgt] + d; rr[i[tgt]] = a - cost
                if d == H:
                    rest = i[~(stop | tgt)]; jj[rest] = rest + H; mv = (c[rest + H] / c[rest] - 1) * 100
                    rr[rest] = (mv if side == "LONG" else -mv) - cost
            E[(side, f"+{a}% / -{b}%")] = (jj, rr)
    return E

def pick(sig_idx, E, dates):
    j, r = E; out_d, out_r = [], []; nxt = 0
    for i in sig_idx:
        if i < nxt or j[i] < 0 or np.isnan(r[i]) or dates[i] < START: continue
        out_d.append(dates[i]); out_r.append(r[i]); nxt = j[i] + 1
    return np.array(out_d, dtype="datetime64[ns]"), np.array(out_r)

def stt(x):
    if len(x) == 0: return dict(n=0, win=np.nan, rr=np.nan, pf=np.nan, avg=np.nan)
    w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=(x > 0).mean() * 100, rr=(w.mean() / -l.mean()) if len(l) and len(w) else (np.inf if len(w) else 0.0),
                pf=(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else (np.inf if len(w) else 0.0), avg=x.mean())

def run_one(args):
    name, D, is_index, nifty_r, vix = args
    D = D[D.index >= "2004-01-01"]; cost = 0.10 if is_index else 0.15
    dates = D.index.values; E = exits(D, cost); SG = signals(D, is_index, nifty_r, vix); rows = []
    base = {}
    for key, e in E.items():
        d, r = pick(np.arange(len(D)), e, dates); a = r[d < np.datetime64(SPLIT)]; b = r[d >= np.datetime64(SPLIT)]
        base[key] = (stt(a), stt(b))
    for (side, sn), s in SG.items():
        si = np.flatnonzero(s.values)
        if len(si) < 30: continue
        for ex in EXITS:
            d, r = pick(si, E[(side, ex)], dates)
            a = r[d < np.datetime64(SPLIT)]; b = r[d >= np.datetime64(SPLIT)]
            if len(a) < 15 or len(b) < 15: continue
            A, B = stt(a), stt(b); BA, BB = base[(side, ex)]
            rows.append(dict(instrument=name, kind="index" if is_index else "stock", side=side, pattern=sn, exit=ex, trades=len(r), n_a=A["n"], n_b=B["n"],
                             win_a=A["win"], win_b=B["win"], win=min(A["win"], B["win"]), rr=min(A["rr"], B["rr"]), pf=min(A["pf"], B["pf"]), avg_a=A["avg"], avg_b=B["avg"],
                             avg=float(np.mean(r)), worst=float(np.min(r)), best=float(np.max(r)), base_win_a=BA["win"], base_win_b=BB["win"], base_pf_a=BA["pf"], base_pf_b=BB["pf"],
                             wins_b=int((b > 0).sum()), first=str(pd.Timestamp(d[0]).date()), last=str(pd.Timestamp(d[-1]).date())))
    return rows

def stars(w, rr, pf):
    if w >= 90 and rr >= 20 and pf >= 5: return 5
    if w >= 80 and rr >= 20 and pf >= 5: return 4
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1

if __name__ == "__main__":
    from scipy.stats import binomtest
    INS = load(); nifty_r = S2.INDICES["NIFTY"].c.pct_change(); vix = S2.VIX
    jobs = [(k, D, ix, nifty_r, vix) for k, (D, ix) in INS.items()]
    with Pool(4) as P: res = P.map(run_one, jobs)
    A = pd.DataFrame([r for rr in res for r in rr])
    A["p_b"] = [binomtest(int(w), int(n), min(max(bw / 100, 1e-6), 1 - 1e-6), alternative="greater").pvalue for w, n, bw in zip(A.wins_b, A.n_b, A.base_win_b.fillna(50))]
    o = np.argsort(A.p_b.values); m = len(A); q = np.empty(m); prev = 1.0
    for rank, i in enumerate(o[::-1]):
        k = m - rank; prev = min(prev, A.p_b.values[i] * m / k); q[i] = prev
    A["q_bh"] = q; A["stars"] = [stars(w, r, p) for w, r, p in zip(A.win, A.rr, A.pf)]
    A["beats_base"] = (A.win_a >= A.base_win_a + 5) & (A.win_b >= A.base_win_b + 5) & (A.pf.replace(np.inf, 1e9) >= 1.3 * np.maximum(A.base_pf_a, A.base_pf_b).replace(np.inf, 1e9))
    A["core"] = (A.win >= 65) & (A.avg_a > 0) & (A.avg_b > 0) & (A.pf >= 1.3) & A.beats_base
    key = A.set_index(["instrument", "side", "pattern", "exit"]).core
    A["robust"] = [any(key.get((i, s, p, nb), False) for nb in NEIGH[e]) for i, s, p, e in zip(A.instrument, A.side, A.pattern, A.exit)]
    A["passes"] = A.core & A.robust
    A.to_csv(_SLR + "research/results/h44_atlas_all.csv", index=False)
    Pp = A[A.passes].sort_values(["stars", "q_bh", "win"], ascending=[False, True, False]); Pp.to_csv(_SLR + "research/results/h44_atlas_patterns.csv", index=False)
    print("cells:", m, "| core:", int(A.core.sum()), "| passing (robust):", len(Pp), "| significant q<0.10:", int((Pp.q_bh < 0.10).sum()))
    print(Pp.stars.value_counts().sort_index(ascending=False).to_string())
