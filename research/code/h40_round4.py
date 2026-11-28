"""H-2026-11-28-40 (Audit Round 4, requested by the external auditor): evidence, execution and risk validation of SELL-80 #1-#3.
A. Independent trade-level reconstruction from the raw NSE option file (price type at entry, gross/net, drawdown, yearly, regime),
   slippage applied in the correct direction, a year-stratified permutation test, analytic tests, bootstrap CI and a correction for
   the 8,578 cells searched when the rules were found.
B. Crash and margin survival: real day-by-day mark-to-market along every trade path, Black-Scholes repricing of crash scenarios,
   post-crash margin, correlated firing, comparison with the Rs 25,000 risk budget. Defined-risk alternative shown for information.
C. 3:20 PM execution: rule re-run using the 3:20 PM NIFTY reading (2022-26); option prices at 3:20 PM do not exist in our data.
Writes research/results/results_h40_round4.json and h40_sell80_trades.csv. History only - nothing here is selection on forward data."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, math, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
rng = np.random.default_rng(40); LOT = 65; COST = 200.0; N_SEARCHED = int(len(pd.read_csv(_SLR + "research/results/h36_pf3.csv")))
CAP = 2_500_000; RISK_BUDGET = 25_000
c = S2.NIFTY.c; r1 = c.pct_change(); vix = S2.VIX.reindex(c.index).ffill()
OPT = _SLR + "data/opt_NIFTY.parquet"
if pd.read_parquet(OPT, columns=["date"]).date.min() > pd.Timestamp("2017-01-01"): OPT = "/home/user/strategy-lab/data/opt_NIFTY.parquet"
P = pd.read_parquet(OPT, columns=["date", "expiry", "strike", "type", "close", "settle", "px", "contracts", "S", "high"])
P = P[P.type == "PE"]
T = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"])
T = T[(T.und == "NIFTY") & (T.type == "PE")].copy(); T["r1"] = r1.reindex(T.entry).values; T["vix"] = vix.reindex(T.entry).values
RULES = {"SELL-80 #1": (3, 3, lambda d: d.r1 > 0, 0.0), "SELL-80 #2": (3, 3, lambda d: d.r1 >= 0.008, 0.008), "SELL-80 #3": (3, 4, lambda d: d.r1 >= 0.008, 0.008)}
out = dict(meta=dict(created=str(pd.Timestamp.now(tz="UTC")), option_file_range=f"{P.date.min().date()} to {P.date.max().date()}", cells_searched_when_rules_were_found=N_SEARCHED,
                     bonferroni_alpha=0.05 / N_SEARCHED, lot=LOT, cost_rs_per_trade=COST, capital_rs=CAP, risk_budget_rs=RISK_BUDGET))

def metrics(net):
    net = pd.Series(net).reset_index(drop=True); w, l = net[net > 0], net[net <= 0]; cum = net.cumsum(); dd = (cum - cum.cummax()).min()
    return dict(trades=len(net), win_pct=round(float((net > 0).mean() * 100), 1), expectancy_rs=round(float(net.mean())), median_rs=round(float(net.median())),
                profit_factor=round(float(w.sum() / -l.sum()), 2) if l.sum() < 0 else None, total_rs=round(float(net.sum())), max_drawdown_rs=round(float(dd)),
                worst_rs=round(float(net.min())), expected_shortfall_5pct_rs=round(float(net.nsmallest(max(1, int(len(net) * .05))).mean())))
def bs_put(S, K, T, sig, r=0.065):
    if T <= 0: return max(K - S, 0.0)
    d1 = (math.log(S / K) + (r + sig * sig / 2) * T) / (sig * math.sqrt(T)); d2 = d1 - sig * math.sqrt(T)
    N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    return K * math.exp(-r * T) * N(-d2) - S * N(-d1)

trades_all = []
for rid, (k, otm, f, th) in RULES.items():
    pool = T[(T.sessions == k) & (T.otm == otm)].copy()
    # ---- A1: price type at entry, straight from the raw NSE file
    m = pool.merge(P.rename(columns={"date": "entry"}), on=["entry", "expiry", "strike"], how="left")
    m["price_type"] = np.where(m.contracts.fillna(0) > 0, "traded close (official close of a traded contract)", np.where(m.settle.notna(), "settlement price (contract did NOT trade that day)", "missing"))
    m["prem_matches_file"] = (m.prem - m.px).abs() < 0.051
    pool = m
    pool["gross_rs"] = (pool.prem - pool.payoff) * LOT; pool["net_rs"] = pool.gross_rs - COST
    sel = pool[f(pool)].sort_values("entry").copy(); sel["rule"] = rid; trades_all.append(sel)
    A = dict(trades=len(sel), period=f"{sel.entry.min().date()} to {sel.entry.max().date()}",
             price_type_counts=sel.price_type.value_counts().to_dict(), premium_matches_raw_file_pct=round(float(sel.prem_matches_file.mean() * 100), 1),
             median_contracts_traded_at_entry=float(sel.contracts.median()),
             exit="held to expiry and cash-settled at the final settlement price: no exit order, so no exit bid/ask; loss = intrinsic value at expiry",
             gross=metrics(sel.gross_rs), net=metrics(sel.net_rs))
    # slippage: SELL at entry -> you receive less (bid below close); exit has no fill (cash settlement). Rs 200 cost stays.
    A["slippage_entry_only_correct_direction"] = {f"Rs {s} worse": metrics(sel.net_rs - s * LOT) for s in (0.5, 1.0, 2.0)}
    A["yearly_net_rs"] = {int(y): dict(trades=int(len(g)), total=round(float(g.net_rs.sum())), win_pct=round(float((g.net_rs > 0).mean() * 100), 1)) for y, g in sel.groupby(sel.entry.dt.year)}
    A["by_vix_regime"] = {lab: metrics(g.net_rs) for lab, g in sel.groupby(pd.cut(sel.vix, [0, 13, 16, 20, 99], labels=["VIX<13", "13-16", "16-20", "VIX>20"]), observed=True) if len(g)}
    # ---- A2: statistics. Null: the filter carries no information; the rule's trades are like other weeks of the SAME year (time structure kept)
    pool["yr"] = pool.entry.dt.year; sel["yr"] = sel.entry.dt.year; need = sel.yr.value_counts()
    obs_mean, obs_win = sel.net_rs.mean(), (sel.net_rs > 0).mean()
    pm, pw = [], []
    G = {y: pool[pool.yr == y].net_rs.values for y in need.index}
    for _ in range(20000):
        s = np.concatenate([rng.choice(G[y], n, replace=False) for y, n in need.items()]); pm.append(s.mean()); pw.append((s > 0).mean())
    pm, pw = np.array(pm), np.array(pw)
    p_mean = float((np.sum(pm >= obs_mean) + 1) / (len(pm) + 1)); p_win = float((np.sum(pw >= obs_win) + 1) / (len(pw) + 1))
    rest = pool.loc[~pool.index.isin(sel.index)].net_rs
    diff = obs_mean - rest.mean(); se = math.sqrt(sel.net_rs.var() / len(sel) + rest.var() / len(rest)); z = diff / se
    p_welch = 0.5 * math.erfc(z / math.sqrt(2))
    p0 = (rest > 0).mean(); n = len(sel); kx = int((sel.net_rs > 0).sum())
    from math import comb
    p_binom = float(sum(comb(n, i) * p0 ** i * (1 - p0) ** (n - i) for i in range(kx, n + 1)))
    bs = [rng.choice(sel.net_rs.values, n).mean() - rng.choice(rest.values, len(rest)).mean() for _ in range(5000)]
    A["statistics"] = dict(null_hypothesis="the entry filter has no information: rule trades behave like other weeks of the same structure in the same calendar year",
                           randomisation="20,000 draws, same number of trades per calendar year from all weeks of the same structure (keeps year/regime mix and the weekly structure)",
                           compared="net Rs per lot after Rs 200 cost (mean) and win rate", rule_mean_rs=round(float(obs_mean)), other_weeks_mean_rs=round(float(rest.mean())),
                           effect_rs_per_trade=round(float(diff)), effect_95ci_rs=[round(float(np.percentile(bs, 2.5))), round(float(np.percentile(bs, 97.5)))],
                           p_permutation_mean=round(p_mean, 5), p_permutation_win=round(p_win, 5), p_welch_mean=float(f"{p_welch:.3g}"), p_binomial_win=float(f"{p_binom:.3g}"),
                           smallest_p_possible_with_20000_draws=round(1 / 20001, 6), bonferroni_threshold=float(f"{0.05 / N_SEARCHED:.3g}"),
                           survives_bonferroni_mean=bool(p_welch < 0.05 / N_SEARCHED), survives_bonferroni_win=bool(p_binom < 0.05 / N_SEARCHED),
                           caveat="weekly trades overlap in market conditions; #2 is a subset of #1 (same contract, stricter filter), so the three tests are not independent")
    # ---- B1: real mark-to-market along each trade path (daily settle/close of the same contract, raw NSE file)
    worst_path, worst_hi = [], []
    for _, t in sel.iterrows():
        q = P[(P.expiry == t.expiry) & (P.strike == t.strike) & (P.date > t.entry) & (P.date < t.expiry)]
        mtm = ((q.px - t.prem) * LOT).max() if len(q) else 0.0
        hi = ((q.high.where(q.contracts > 0) - t.prem) * LOT).max() if len(q) else 0.0
        worst_path.append(max(float(mtm), float(-t.gross_rs), 0.0)); worst_hi.append(max(float(hi if hi == hi else 0.0), float(mtm), 0.0))
    sel["worst_mtm_loss_rs"] = worst_path; sel["worst_intraday_loss_rs"] = worst_hi
    iw = sel.worst_mtm_loss_rs.idxmax(); tw = sel.loc[iw]
    B = dict(worst_real_mark_to_market_loss_rs=-round(float(sel.worst_mtm_loss_rs.max())), worst_intraday_loss_rs=-round(float(sel.worst_intraday_loss_rs.max())),
             worst_trade_entry=str(tw.entry.date()), worst_trade_contract=f"NIFTY {tw.expiry.date()} {int(tw.strike)} PUT sold at {tw.prem}", final_result_of_that_trade_rs=round(float(tw.net_rs)),
             trades_with_open_loss_over_risk_budget=int((sel.worst_intraday_loss_rs > RISK_BUDGET).sum()),
             note="open loss while the trade was running (real NSE daily close, and the day's high for traded contracts). The trade later recovered to a win at expiry, so the 'worst trade' figure hid it. A stop-loss or a margin call would have turned it into a real loss.")
    S0 = float(c.iloc[-1]); K = round(S0 * (1 - otm / 100) / 50) * 50; sig0 = float(vix.iloc[-1]) / 100; T0 = k / 252
    prem0 = bs_put(S0, K, T0, sig0)
    scen = []
    for name, drop, iv, t_left in [("1-day gap -5%, IV 30%", .05, .30, (k - 1) / 252), ("1-day gap -8%, IV 45%", .08, .45, (k - 1) / 252),
                                   ("1-day crash -13% (like 23-Mar-2020), IV 70%", .13, .70, (k - 1) / 252), ("worst 3-session fall since 2009 (-14.9%), at expiry", .149, .70, 0.0)]:
        S1 = S0 * (1 - drop); v1 = bs_put(S1, K, t_left, iv); loss = (v1 - prem0) * LOT
        margin_after = (v1 + 0.10 * S1) * LOT      # rough: option value + ~10% of notional; brokers often raise margin further in a crash
        scen.append(dict(scenario=name, nifty_after=round(S1), option_value_after=round(v1, 1), loss_per_lot_rs=-round(loss), margin_after_crash_rs_est=round(margin_after),
                         cash_needed_loss_plus_margin_rs=round(loss + margin_after), times_risk_budget=round(loss / RISK_BUDGET, 1), pct_of_capital=round(loss / CAP * 100, 1)))
    B["scenarios_today"] = dict(spot=round(S0), strike=K, premium_model=round(prem0, 1), iv_now_pct=round(sig0 * 100, 1), results=scen)
    B["risk_budget_check"] = "FAIL" if max(-s["loss_per_lot_rs"] for s in scen) > RISK_BUDGET else "PASS"
    out[rid] = dict(A=A, B=B)

# ---- B2: correlated firing - how often do #1, #2 and #3 enter on the same day
X = pd.concat(trades_all)
days = X.groupby("entry").rule.apply(set)
both = int(sum(1 for s in days if {"SELL-80 #1", "SELL-80 #2", "SELL-80 #3"} <= s))
worst_combined = sum(-out[r]["B"]["scenarios_today"]["results"][2]["loss_per_lot_rs"] for r in RULES)
out["correlation"] = dict(days_all_three_enter=both, days_any=int(len(days)), note="#2 and #1 sell the SAME contract on those days; #3 sells a strike 1% lower. Running all three = 3 lots of nearly the same risk.",
                          combined_loss_one_lot_each_in_minus13pct_crash_rs=-round(worst_combined), times_risk_budget=round(worst_combined / RISK_BUDGET, 1))
# ---- B3: defined-risk alternative (information only; not deployed; bull put spreads failed before without a filter: P3W)
alt = {}
for w_ in (1, 2):
    s3 = T[(T.sessions == 3) & (T.otm == 3)][["entry", "expiry", "strike", "prem", "payoff", "short_pnl", "r1"]]
    lg = T[(T.sessions == 3) & (T.otm == 3 + w_)][["entry", "expiry", "strike", "prem", "payoff"]]
    j = s3.merge(lg, on=["entry", "expiry"], suffixes=("", "_l")); j = j[j.r1 > 0]
    net = ((j.prem - j.payoff) - (j.prem_l - j.payoff_l)) * LOT - 2 * COST
    maxloss = ((j.strike - j.strike_l) - (j.prem - j.prem_l)) * LOT + 2 * COST
    alt[f"sell 3% / buy {3 + w_}% put spread on #1 days"] = dict(metrics(net), max_loss_per_lot_rs=-round(float(maxloss.median())), within_risk_budget=bool(maxloss.median() < RISK_BUDGET))
out["defined_risk_alternative_information_only"] = alt

# ---- C: 3:20 PM version (NIFTY 1-minute 2022-26)
I = pd.read_parquet(_SLR + "data/intraday/NIFTY.parquet").sort_index(); day = I.index.normalize(); tt = I.index.time
a20 = I.c[tt >= pd.Timestamp("15:20").time()].groupby(day[tt >= pd.Timestamp("15:20").time()]).first()
cl_prev = c.shift().reindex(a20.index); r320 = (a20 / cl_prev - 1)
C = {}
for rid, (k, otm, f, th) in RULES.items():
    pool = T[(T.sessions == k) & (T.otm == otm) & (T.entry >= a20.index.min())].copy(); pool["r320"] = r320.reindex(pool.entry).values
    pool["net_rs"] = (pool.prem - pool.payoff) * LOT - COST; pool = pool[pool.r320.notna()]
    close_rule = pool[(pool.r1 > th) if th == 0 else (pool.r1 >= th)]
    at320 = pool[(pool.r320 > th) if th == 0 else (pool.r320 >= th)]
    C[rid] = dict(period=f"{pool.entry.min().date()} to {pool.entry.max().date()}", close_based=metrics(close_rule.net_rs), decided_at_320pm=metrics(at320.net_rs),
                  entered_at_320_but_close_said_no=int((~at320.index.isin(close_rule.index)).sum()), missed_because_signal_came_after_320=int((~close_rule.index.isin(at320.index)).sum()))
out["C_320pm"] = dict(results=C, option_price_at_320="NEEDS DATA - only index 1-minute data exists; option entry still uses the option's closing price",
                      intraday_files=sorted(_os.listdir(_SLR + "data/intraday")))

X.drop(columns=[c_ for c_ in ("yr",) if c_ in X], errors="ignore")[["rule", "entry", "expiry", "strike", "prem", "price_type", "contracts", "payoff", "gross_rs", "net_rs", "worst_mtm_loss_rs", "worst_intraday_loss_rs", "r1", "vix"]] \
    .to_csv(_SLR + "research/results/h40_sell80_trades.csv", index=False)
json.dump(out, open(_SLR + "research/results/results_h40_round4.json", "w"), indent=1, default=str)
for r in RULES:
    a, b = out[r]["A"], out[r]["B"]
    print(r, a["trades"], a["price_type_counts"], "net", a["net"]["win_pct"], a["net"]["expectancy_rs"], "dd", a["net"]["max_drawdown_rs"], "| p", a["statistics"]["p_permutation_mean"], a["statistics"]["p_welch_mean"], a["statistics"]["survives_bonferroni_mean"],
          "| worst path", b["worst_real_mark_to_market_loss_rs"], b["worst_intraday_loss_rs"], b["trades_with_open_loss_over_risk_budget"], "| -13% crash", b["scenarios_today"]["results"][2]["loss_per_lot_rs"], b["risk_budget_check"])
print(out["correlation"]); print(json.dumps(out["defined_risk_alternative_information_only"])); print(json.dumps(C)[:900])
