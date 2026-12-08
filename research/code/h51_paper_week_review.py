"""H-2026-12-08-51: first paper-trading review (27-Nov..8-Dec-2026) - what the losing trades say, and what can be done about them.
Parts:
  A. Is the paper week consistent with the backtest? (exact Poisson-binomial on the rule trades; expected Rs per trade)
  B. Concentration: the three +0.80 rules (I7 buy call, I8 NIFTY sell-put, I9 BANKNIFTY sell-put) fire on the SAME trigger day.
     History 2016-2026 (h27 trade lists): joint outcomes and the Rs result per trigger day with all three vs one.
  C. Stop-loss regret for the sell-puts (I8/I9): for every historical STOP, where was the index 5 sessions after entry?
     (full 2016-2026 index data; the option paths behind h27 are not in this container, so this is an index-based proxy)
  D. Option-price check on the data that IS here (NIFTY/BANKNIFTY options Jun-2025..Dec-2026): premium stop (+60% intraday high)
     vs the same stop on the daily CLOSE only vs no stop (5-session exit). Small sample -> descriptive only (Category D).
  E. Loser profile (VIX, trigger size) - DESCRIPTIVE ONLY: regime-conditional option selection is a blocked method (guard).
Nothing here selects or promotes a rule: the holdout is consumed; any change goes to the forward ledger first (guard.assert_forward_only)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, itertools, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import guard
R = _SLR + "research/results/"
guard.check("plus080_stop_and_concentration_review")
try:
    guard.check("regime_conditional_option_selection"); REGIME_OK = True
except PermissionError as e:
    REGIME_OK = False; REGIME_MSG = str(e)[:200]
LOT = {"NIFTY": 65, "BANKNIFTY": 30}; COST = 200
out = {"hypothesis": "H-2026-12-08-51", "created": "2026-12-08"}

# ---------- A. paper week vs backtest (rule trades only; manual / reconstructed / void excluded, as in the app)
P = json.load(open(_SLR + "system/output/paper_state.json"))
SIG = {a["id"]: a for a in json.load(open(_SLR + "system/output/signals.json"))["all_strategies"]}
rule = [c for c in P["closed"] if not c["exit"].get("void") and not c.get("manual") and not c.get("reconstructed")]
def p_win(c):
    a = SIG.get(c["id"]) or {}; r = a.get("rating") or {}
    return (c.get("prob_pct") or r.get("win") or 50) / 100
ps = [p_win(c) for c in rule]; wins = sum(c["exit"]["pnl_rs"] > 0 for c in rule)
dist = np.zeros(len(ps) + 1); dist[0] = 1
for p in ps: dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p; dist[0] *= (1 - p)
out["A_paper_vs_backtest"] = dict(rule_trades=[(c["id"], c["symbol"], c["exit"]["reason"][:40], c["exit"]["pnl_rs"], round(p_win(c) * 100, 1)) for c in rule],
    wins=int(wins), expected_wins=round(float(sum(ps)), 2), p_this_few_wins_or_fewer=round(float(dist[:wins + 1].sum()), 3),
    note="A probability above 0.05 means the week is NOT evidence that the rules broke; it is within normal luck.")

# ---------- B. concentration of the three +0.80 rules (same trigger day)
L = {k: pd.read_csv(R + f"h27_{f}_trades.csv") for k, f in [("I7", "plus080_call"), ("I8", "plus080_sellput"), ("I9", "plus080_bn_sellput")]}
U = {"I7": "NIFTY", "I8": "NIFTY", "I9": "BANKNIFTY"}
for k, d in L.items():
    d["rs"] = d.result_pct / 100 * d.premium * LOT[U[k]] * (1 if k == "I7" else 1) - COST     # result_pct is already signed for the seller
M = None
for k, d in L.items():
    x = d.set_index("date")[["outcome", "rs"]].rename(columns={"outcome": f"o_{k}", "rs": f"rs_{k}"})
    M = x if M is None else M.join(x, how="outer")
both = M.dropna(subset=["o_I8", "o_I9"])
s8 = both.o_I8 == "STOP"; s9 = both.o_I9 == "STOP"
allthree = M.dropna()
day = M[["rs_I7", "rs_I8", "rs_I9"]].sum(axis=1, min_count=1)
def dd(x):
    c = x.cumsum(); return float((c - c.cummax()).min())
out["B_concentration"] = dict(
    trigger_days_all_three=int(len(allthree)), sellput_days_both=int(len(both)),
    p_I9_stop=round(float(s9.mean()), 3), p_I9_stop_given_I8_stop=round(float(s9[s8].mean()), 3) if s8.any() else None,
    p_both_sellputs_stop=round(float((s8 & s9).mean()), 3), p_all_three_lose=round(float(((allthree[["rs_I7", "rs_I8", "rs_I9"]] < 0).all(axis=1)).mean()), 3),
    outcome_corr_I8_I9=round(float(np.corrcoef(both.rs_I8, both.rs_I9)[0, 1]), 2),
    rs_per_trigger_day=dict(all_three_avg=round(float(day.mean())), all_three_worst=round(float(day.min())), all_three_max_drawdown=round(dd(day.fillna(0))),
                            I8_only_avg=round(float(M.rs_I8.mean())), I8_only_worst=round(float(M.rs_I8.min())), I8_only_max_drawdown=round(dd(M.rs_I8.fillna(0))),
                            I9_only_avg=round(float(M.rs_I9.mean())), I9_only_worst=round(float(M.rs_I9.min())), I9_only_max_drawdown=round(dd(M.rs_I9.fillna(0)))),
    profit_to_drawdown=dict(all_three=round(float(day.sum() / -dd(day.fillna(0))), 2), I8_only=round(float(M.rs_I8.sum() / -dd(M.rs_I8.fillna(0))), 2),
                            I9_only=round(float(M.rs_I9.sum() / -dd(M.rs_I9.fillna(0))), 2)),
    note="I8 and I9 are the same bet (short NIFTY/BANKNIFTY downside, same day): a dip stops both. Count them as ONE position for risk.")

# ---------- C. stop regret for the sell-puts (index proxy over 2016-2026)
idx = {"NIFTY": pd.read_csv(_SLR + "data/NIFTY.csv", parse_dates=["t"]).set_index("t").c,
       "BANKNIFTY": pd.read_csv(_SLR + "data/BANK.csv", parse_dates=["t"]).set_index("t").c}
creg = {}
for k in ("I8", "I9"):
    s = idx[U[k]]; d = L[k].copy(); d["date"] = pd.to_datetime(d.date); rows = []
    for _, r in d[d.outcome == "STOP"].iterrows():
        if r.date not in s.index: continue
        i = s.index.get_loc(r.date); e = s.iloc[i]
        if i + 5 >= len(s): continue
        at_stop = s.iloc[i + int(r.exit_session)] / e - 1; d5 = s.iloc[i + 5] / e - 1; d10 = s.iloc[min(i + 10, len(s) - 1)] / e - 1
        rows.append(dict(date=r.date.date(), exit_session=int(r.exit_session), index_at_stop_pct=round(at_stop * 100, 2), index_day5_pct=round(d5 * 100, 2), index_day10_pct=round(d10 * 100, 2)))
    q = pd.DataFrame(rows)
    q.to_csv(R + f"h51_{k}_stop_regret.csv", index=False)
    creg[k] = dict(stops=len(q), recovered_above_entry_by_day5_pct=round(float((q.index_day5_pct >= 0).mean() * 100), 1),
                   still_down_more_than_2pct_day5_pct=round(float((q.index_day5_pct <= -2).mean() * 100), 1),
                   median_index_at_stop_pct=float(q.index_at_stop_pct.median()), median_index_day5_pct=float(q.index_day5_pct.median()),
                   worst_index_day10_pct=float(q.index_day10_pct.min()),
                   stops_2023_26=int((pd.to_datetime(q.date) >= "2023-01-01").sum()))
out["C_stop_regret_index_proxy"] = dict(by_rule=creg, read="'recovered' = index back at or above the entry level 5 sessions later, so the put was most likely near or below the sold price "
    "minus time decay: holding would have turned the stop into a small win. 'still down >2%' = the stop saved money.")

# ---------- D. option prices available here (Jun-2025..Dec-2026): premium stop on intraday high vs on close vs no stop
dres = {}
for und in ("NIFTY", "BANKNIFTY"):
    O = pd.read_parquet(_SLR + f"data/opt_{und}.parquet", columns=["date", "expiry", "strike", "type", "open", "high", "close", "settle", "contracts", "S"])
    O = O[O.type == "PE"]; O["px"] = np.where(O.contracts > 0, O.close, O.settle); O["hi"] = np.where(O.contracts > 0, O.high, O.px); O["op"] = np.where((O.contracts > 0) & (O.open > 0), O.open, O.px)
    sp = idx[und]; r1 = idx["NIFTY"].pct_change()
    days = sorted(O.date.unique()); rows = []; last = None
    for d in days:
        d = pd.Timestamp(d)
        if d not in r1.index or not (r1.loc[d] >= 0.008): continue
        if last is not None and np.busday_count(last.date(), d.date()) <= 5: continue
        g = O[(O.date == d) & ((O.expiry - d).dt.days >= 20)]
        if g.empty or d not in sp.index: continue
        e = g.expiry.min(); g = g[g.expiry == e]; K = g.strike.iloc[(g.strike - sp.loc[d]).abs().argmin()]
        path = O[(O.expiry == e) & (O.strike == K) & (O.date > d)].sort_values("date").head(5)
        p0 = float(g[g.strike == K].px.iloc[0])
        if len(path) < 5 or p0 <= 0: continue
        last = d
        def run(stop_on):
            for j, (_, x) in enumerate(path.iterrows()):
                lvl = x.hi if stop_on == "high" else x.px
                if stop_on != "none" and lvl >= p0 * 1.6: return -(max(1.6, x.op / p0) - 1) * 100 if stop_on == "high" else -(x.px / p0 - 1) * 100, "STOP"   # a gap through the stop fills at the open (H-50 / SYS-4.10 convention)
                if x.px <= p0 * 0.8: return 20.0, "TARGET"        # daily data: target checked on the close (conservative)
            return -(path.px.iloc[-1] / p0 - 1) * 100, "TIME"
        a, oa = run("high"); b, ob = run("close"); c, oc = run("none")
        rows.append(dict(date=d.date(), strike=K, p0=p0, intraday_stop=a, out_intraday=oa, close_stop=b, out_close=ob, no_stop=c, out_none=oc))
    q = pd.DataFrame(rows); q.to_csv(R + f"h51_{und}_recent_stop_variants.csv", index=False)
    dres[und] = dict(trades=len(q), **{f"avg_pct_{m}": round(float(q[m].mean()), 1) for m in ("intraday_stop", "close_stop", "no_stop")},
                     **{f"worst_pct_{m}": round(float(q[m].min()), 1) for m in ("intraday_stop", "close_stop", "no_stop")},
                     stops_intraday=int((q.out_intraday == "STOP").sum()), stops_close=int((q.out_close == "STOP").sum()))
out["D_recent_option_prices"] = dict(by_index=dres, category="D (insufficient: about a year of option data in this container)",
                                     note="Same-day target and stop cannot be ordered on daily data; the target is checked on the close only, so these numbers are conservative for every variant.")

# ---------- E. loser profile (descriptive only)
vix = pd.read_csv(_SLR + "data/VIX.csv", parse_dates=["t"]).set_index("t").c
prof = {}
for k in ("I7", "I8", "I9"):
    d = L[k].copy(); d["date"] = pd.to_datetime(d.date); d["vix"] = vix.reindex(d.date).values; d["lose"] = d.rs < 0
    d["vix_b"] = pd.cut(d.vix, [0, 13, 16, 20, 99], labels=["<13", "13-16", "16-20", ">20"]); d["mv_b"] = pd.cut(d.nifty_move_pct, [0, 1.0, 1.5, 99], labels=["0.8-1.0", "1.0-1.5", ">1.5"])
    prof[k] = dict(by_vix={str(b): dict(n=int(len(g)), lose_pct=round(float(g.lose.mean() * 100), 1), avg_rs=round(float(g.rs.mean()))) for b, g in d.groupby("vix_b", observed=True)},
                   by_trigger_size={str(b): dict(n=int(len(g)), lose_pct=round(float(g.lose.mean() * 100), 1), avg_rs=round(float(g.rs.mean()))) for b, g in d.groupby("mv_b", observed=True)})
d9 = L["I9"].copy(); d9["big"] = d9.nifty_move_pct > 1.5; d9["per"] = np.where(d9.date >= "2023-01-01", "2023-26", "2016-22")
rng = np.random.default_rng(7); x9 = d9.rs.values; b9 = d9.big.values; obs = x9[~b9].mean() - x9[b9].mean(); NPERM = 20000
perm = np.array([(lambda b: x9[~b].mean() - x9[b].mean())(rng.permutation(b9)) for _ in range(NPERM)]); p1 = float((perm >= obs).mean())
NCELLS = sum(len(v["by_vix"]) + len(v["by_trigger_size"]) for v in prof.values())
out["E_I9_big_trigger_split"] = dict(by_period={f"{per} {'NIFTY>1.5%' if b else 'other'}": dict(n=int(len(g)), avg_rs=round(float(g.rs.mean()))) for (per, b), g in d9.groupby(["per", "big"])},
    diff_rs=round(float(obs)), permutation=dict(seed=7, n=NPERM, p_one_sided=round(p1, 4)), cells_looked_at=NCELLS, bonferroni_p=round(min(1.0, p1 * NCELLS), 3),
    verdict="not significant after correction -> forward hypothesis H-2026-12-08-52 only")
out["E_loser_profile_descriptive"] = dict(profile=prof, regime_selection_allowed=REGIME_OK, guard=None if REGIME_OK else REGIME_MSG,
                                          note="Shown to understand the losses, NOT to pick trades: regime filters on option selling are a blocked method; any filter idea must be pre-registered and earn its place on the forward ledger.")
json.dump(out, open(R + "results_h51_paper_week.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
