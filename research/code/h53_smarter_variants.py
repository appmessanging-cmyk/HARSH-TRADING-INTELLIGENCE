"""H-2026-12-08-53: smarter versions of the +0.80 rules (pre-registered in research/registry/H-2026-12-08-53_plus080_smarter_variants.json).
Real NSE daily option prices 2016-2026. Each variant is compared with its own-mode baseline (intraday-touch or close-only) in 2016-22 and 2023-26."""
import os, sys, glob, json, numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../..")) + "/"
sys.path.insert(0, ROOT + "research/code"); import guard
guard.check("plus080_monthly_put_spread_hedge"); guard.check("plus080_monthly_call_spread"); guard.check("plus080_stop_variants")
R = ROOT + "research/results/"; LOT = {"NIFTY": 65, "BANKNIFTY": 30}; COST = 200
SP = {"NIFTY": pd.read_csv(ROOT + "data/NIFTY.csv", parse_dates=["t"]).set_index("t").c, "BANKNIFTY": pd.read_csv(ROOT + "data/BANK.csv", parse_dates=["t"]).set_index("t").c}
cols = ["date", "sym", "expiry", "strike", "type", "open", "high", "low", "close", "settle", "contracts"]
parts = [pd.read_parquet(f, columns=cols) for f in sorted(glob.glob(ROOT + "data/opt_hist/*.parquet"))]
for u in SP: parts.append(pd.read_parquet(ROOT + f"data/opt_{u}.parquet", columns=cols))
O = pd.concat(parts, ignore_index=True); O["date"] = pd.to_datetime(O.date); O["expiry"] = pd.to_datetime(O.expiry)
O = O.drop_duplicates(["date", "sym", "expiry", "strike", "type"], keep="last")
tr = O.contracts.fillna(0) > 0
O["px"] = np.where(tr, O.close, O.settle.fillna(0))     # same as H-22: an untraded day uses the settlement price; old bhavcopies carry a stale CLOSE, so rows without a settle price are dropped
O["hi"] = np.where(tr, O.high, O.px); O["lo"] = np.where(tr, O.low, O.px); O["op"] = np.where(tr & (O.open > 0), O.open, O.px)
O = O[O.px > 0]
C = {k: g.set_index("date")[["op", "hi", "lo", "px"]].sort_index() for k, g in O.groupby(["sym", "expiry", "strike", "type"])}
BYDAY = {k: g for k, g in O.groupby(["sym", "date"])}
CAL = SP["NIFTY"].index; r1 = SP["NIFTY"].pct_change()
first, last = O.date.min(), O.date.max()
trig = [d for d in CAL if first <= d <= last and r1.get(d, 0) >= 0.008]
def nonoverlap(ds, gap):
    keep, prev = [], None
    for d in ds:
        if prev is None or np.busday_count(prev.date(), d.date()) > gap: keep.append(d); prev = d
    return keep
def pick(sym, d, typ, target_strike):
    g = BYDAY.get((sym, d))
    if g is None: return None
    g = g[(g.type == typ) & ((g.expiry - d).dt.days >= 20)]
    if g.empty: return None
    e = g.expiry.min(); g = g[g.expiry == e]; K = g.strike.iloc[(g.strike - target_strike).abs().argmin()]
    return (sym, e, K, typ)
def path(key, d, W):
    s = C.get(key)
    if s is None or d not in s.index: return None, None
    nxt = CAL[(CAL > d) & (CAL <= last)][:W]
    if len(nxt) < W: return None, None          # only trades whose whole holding window is in the data
    return float(s.loc[d, "px"]), s.reindex(nxt).dropna()
def single(key, d, W, tg, sl, seller, mode):
    """seller: buy back at p0*tg (tg<1) / stop p0*sl (sl>1). buyer: sell at p0*tg (tg>1) / stop p0*sl (sl<1)."""
    p0, P = path(key, d, W)
    if p0 is None or P is None or len(P) == 0 or p0 <= 0: return None
    T, S = p0 * tg, p0 * sl; ex = None; why = "time"
    for _, x in P.iterrows():
        o, h, l, c = x.op, x.hi, x.lo, x.px
        if mode == "close": h = l = o = c
        adverse_gap = o >= S if seller else o <= S
        adverse = h >= S if seller else l <= S
        fav_gap = o <= T if seller else o >= T
        fav = l <= T if seller else h >= T
        if adverse_gap: ex, why = o, "stop"; break
        if adverse: ex, why = S, "stop"; break
        if fav_gap: ex, why = o, "target"; break
        if fav: ex, why = T, "target"; break
    if ex is None: ex = float(P.px.iloc[-1])
    pnl = (p0 - ex) if seller else (ex - p0)
    return pnl * LOT[key[0]] - COST, why, p0
def spread(kS, kL, d, W, tg, sl, seller):
    """Put credit spread (seller=True: short kS, long kL) or call debit spread (seller=False: long kS, short kL). Closes only."""
    a0, A = path(kS, d, W); b0, B = path(kL, d, W)
    if a0 is None or b0 is None or A is None or B is None: return None
    v0 = a0 - b0 if seller else a0 - b0
    if v0 <= 0: return None
    V = (A.px - B.px).dropna()
    if not len(V): return None
    ex, why = None, "time"
    for v in V:
        if seller and v >= v0 * sl: ex, why = v, "stop"; break
        if seller and v <= v0 * tg: ex, why = v, "target"; break
        if not seller and v <= v0 * sl: ex, why = v, "stop"; break
        if not seller and v >= v0 * tg: ex, why = v, "target"; break
    if ex is None: ex = float(V.iloc[-1])
    pnl = (v0 - ex) if seller else (ex - v0)
    return pnl * LOT[kS[0]] - 2 * COST, why, v0
def idx_stop(key, d, W, tg, drop, mode="close"):
    p0, P = path(key, d, W)
    if p0 is None or P is None or not len(P): return None
    s0 = SP[key[0]].get(d); ex, why = None, "time"
    for dd, x in P.iterrows():
        if x.px <= p0 * tg: ex, why = x.px, "target"; break
        if SP[key[0]].get(dd, s0) <= s0 * (1 - drop): ex, why = x.px, "stop"; break
    if ex is None: ex = float(P.px.iloc[-1])
    return (p0 - ex) * LOT[key[0]] - COST, why, p0
rows = []
for und, w_hedge, otm, drop in [("NIFTY", 0.03, 0.02, 0.015), ("BANKNIFTY", 0.04, 0.025, 0.02)]:
    rid = "I8" if und == "NIFTY" else "I9"
    for d in nonoverlap(trig, 5):
        s = SP[und].get(d)
        if s is None: continue
        atm = pick(und, d, "PE", s); hed = pick(und, d, "PE", s * (1 - w_hedge)); ot = pick(und, d, "PE", s * (1 - otm))
        if atm is None: continue
        V = {"S0_intraday": single(atm, d, 5, 0.8, 1.6, True, "intraday"), "S0_close": single(atm, d, 5, 0.8, 1.6, True, "close"),
             "S1_hedged_close": spread(atm, hed, d, 5, 0.8, 1.6, True) if hed and hed[2] < atm[2] and hed[1] == atm[1] else None,
             "S2_otm_intraday": single(ot, d, 5, 0.8, 1.6, True, "intraday") if ot else None, "S2_otm_close": single(ot, d, 5, 0.8, 1.6, True, "close") if ot else None,
             "S3_indexstop_close": idx_stop(atm, d, 5, 0.8, drop), "S5_tight_intraday": single(atm, d, 5, 0.8, 1.4, True, "intraday"),
             "S5_tight_close": single(atm, d, 5, 0.8, 1.4, True, "close")}
        for k, v in V.items():
            if v: rows.append(dict(rule=rid, variant=k, date=d.date(), pnl=round(v[0]), exit=v[1], entry=round(v[2], 2)))
for d in nonoverlap(trig, 10):
    s = SP["NIFTY"].get(d); atm = pick("NIFTY", d, "CE", s); up = pick("NIFTY", d, "CE", s * 1.03)
    if atm is None: continue
    V = {"C0_intraday": single(atm, d, 10, 1.4, 0.8, False, "intraday"), "C0_close": single(atm, d, 10, 1.4, 0.8, False, "close"),
         "C1_spread_close": spread(atm, up, d, 10, 1.4, 0.8, False) if up and up[2] > atm[2] and up[1] == atm[1] else None,
         "C2_wide_intraday": single(atm, d, 10, 1.6, 0.7, False, "intraday"), "C2_wide_close": single(atm, d, 10, 1.6, 0.7, False, "close")}
    for k, v in V.items():
        if v: rows.append(dict(rule="I7", variant=k, date=d.date(), pnl=round(v[0]), exit=v[1], entry=round(v[2], 2)))
T = pd.DataFrame(rows); T.to_csv(R + "h53_variant_trades.csv", index=False)
T["per"] = np.where(pd.to_datetime(T.date) >= "2023-01-01", "2023-26", "2016-22")
def stats(x):
    x = x.values; c = np.cumsum(x); mdd = float((c - np.maximum.accumulate(np.maximum(c, 0))).min()) if len(x) else 0
    L = x[x < 0]
    return dict(n=int(len(x)), win_pct=round(float((x > 0).mean() * 100), 1), avg_rs=round(float(x.mean())), avg_loss_rs=round(float(L.mean())) if len(L) else 0,
                worst_rs=int(x.min()), total_rs=int(x.sum()), max_dd_rs=round(mdd), profit_to_dd=round(float(x.sum() / -mdd), 2) if mdd < 0 else None,
                pf=round(float(x[x > 0].sum() / -L.sum()), 2) if len(L) else None)
S = {}
for (rule, var, per), g in T.groupby(["rule", "variant", "per"]): S.setdefault(rule, {}).setdefault(var, {})[per] = stats(g.pnl)
for (rule, var), g in T.groupby(["rule", "variant"]): S[rule][var]["all"] = stats(g.pnl)
BASE = {"intraday": {"I8": "S0_intraday", "I9": "S0_intraday", "I7": "C0_intraday"}, "close": {"I8": "S0_close", "I9": "S0_close", "I7": "C0_close"}}
verdict = {}
for rule, vs in S.items():
    for var, st in vs.items():
        if var.startswith(("S0", "C0")): continue
        b = S[rule][BASE["close" if var.endswith("close") else "intraday"][rule]]; ok = True; why = []
        for per in ("2016-22", "2023-26"):
            v, bb = st.get(per), b.get(per)
            if not v or not bb: ok = False; why.append(f"{per}: no trades"); continue
            checks = {"worst smaller": v["worst_rs"] > bb["worst_rs"], "avg loss smaller": v["avg_loss_rs"] > bb["avg_loss_rs"],
                      "profit/DD higher": (v["profit_to_dd"] or -9) > (bb["profit_to_dd"] or -9), "avg Rs >= 80% of base": v["avg_rs"] >= 0.8 * bb["avg_rs"] if bb["avg_rs"] > 0 else v["avg_rs"] >= bb["avg_rs"]}
            for k, c in checks.items():
                if not c: ok = False; why.append(f"{per}: {k} FAILED")
        verdict[f"{rule} {var}"] = dict(passed=ok, failed_checks=why)
RPR = {}
for rule, und, w in [("I8", "NIFTY", 0.03), ("I9", "BANKNIFTY", 0.04)]:
    for per in ("2016-22", "2023-26", "all"):
        q = T[(T.rule == rule) & ((T.per == per) | (per == "all"))]; sp_ = pd.to_datetime(q.date).map(SP[und])
        h = q[q.variant == "S1_hedged_close"]; hs = sp_[h.index]; maxloss = ((hs * w - h.entry) * LOT[und]).mean()
        n = q[q.variant == "S0_intraday"]; marg = (0.10 * sp_[n.index] * LOT[und]).mean()
        RPR[f"{rule} {per}"] = dict(spread_avg_max_loss_rs=round(float(maxloss)), spread_return_per_trade_pct=round(float(h.pnl.mean() / maxloss * 100), 2),
                                    naked_margin_assumed_rs=round(float(marg)), naked_return_per_trade_pct=round(float(n.pnl.mean() / marg * 100), 2))
out = dict(return_per_rupee_at_risk=dict(note="spread: capital = (strike width - credit) x lot; naked: ASSUMED margin 10% of notional (estimate, not broker data)", by=RPR),
           hypothesis="H-2026-12-08-53", data=f"{first.date()}..{last.date()}", triggers=len(trig), stats=S, verdict=verdict)
json.dump(out, open(R + "results_h53_smarter_variants.json", "w"), indent=1, default=str)
for rule in S:
    print("\n==", rule)
    for var in sorted(S[rule]):
        a = S[rule][var]
        print(f"{var:22s}", " | ".join(f"{p}: n{a[p]['n']} win{a[p]['win_pct']} avg{a[p]['avg_rs']} avgL{a[p]['avg_loss_rs']} worst{a[p]['worst_rs']} P/DD{a[p]['profit_to_dd']}" for p in ("2016-22", "2023-26") if p in a))
print(json.dumps(verdict, indent=1))
# ---- forward-only view (Part 8 governance): the same variants on trigger days from the forward start, for the H-54 shadow test
H54_START = "2026-12-09"      # first session after H-54 was registered (30-Nov-2026 was already seen, so it is excluded)
fw = T[pd.to_datetime(T.date) >= pd.Timestamp(H54_START)]
if len(fw):
    guard.assert_forward_only(H54_START, "H-54 shadow comparison")
    fwd = {f"{r} {v}": stats(g.pnl) for (r, v), g in fw.groupby(["rule", "variant"])}
    out["forward_since_" + H54_START] = fwd; json.dump(out, open(R + "results_h53_smarter_variants.json", "w"), indent=1, default=str)
    print("forward:", json.dumps(fwd))
else:
    print("forward: no trigger day with a full path since", H54_START)
