"""H-2026-11-28-39 (SYS-4.0 audit, answers the two external audits): the full truth for every deployed strategy.
For each rule: base rate vs the rule (does the filter beat random days of the same count?), slippage sensitivity (selling at the
bid / buying at the ask), worst-5% average (expected shortfall), a crash stress test, the closing-time check, and what was never tested.
Writes research/results/results_h39_truth.json, read by the dashboard and the phone app."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
rng = np.random.default_rng(39)
c = S2.NIFTY.c; r1 = c.pct_change(); vix = S2.VIX; LOT = 65; SPOT = float(c.iloc[-1])
out = {}

# ---------- closing-time check (1-minute NIFTY 2022-2026): does the 3:20 PM reading match the close?
I = pd.read_parquet(_SLR + "data/intraday/NIFTY.parquet").sort_index(); day = I.index.normalize(); t = I.index.time
cl = I.c.groupby(day).last(); a20 = I.c[t >= pd.Timestamp("15:20").time()].groupby(day[t >= pd.Timestamp("15:20").time()]).first()
D = pd.DataFrame({"cl": cl, "a20": a20, "prev": cl.shift()}).dropna()
def agree(th):
    live = D.a20 / D.prev - 1 >= th if th else D.a20 > D.prev; fin = D.cl / D.prev - 1 >= th if th else D.cl > D.prev
    return dict(days=len(D), signal_at_320_still_true_at_close_pct=round(float(fin[live].mean() * 100), 1), missed_because_it_turned_true_after_320_pct=round(float((~live[fin]).mean() * 100), 1))
timing = {"green": agree(0), "plus080": agree(0.008)}
out["timing_check"] = dict(timing, note="NIFTY level only. The option price at 3:20 PM vs the option close was NOT tested (no historical intraday option prices).")

# ---------- SELL-80 index rules (weekly NIFTY puts held to expiry, h29 trades, real NSE closes, Rs 200/leg included)
T = pd.read_csv(_SLR + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry", "expiry"])
def st(s):
    s = s * LOT; w, l = s[s > 0], s[s <= 0]
    return dict(win_pct=round(float((s > 0).mean() * 100), 1), avg_rs=round(float(s.mean())), avg_win_rs=round(float(w.mean())) if len(w) else 0,
                avg_loss_rs=round(float(l.mean())) if len(l) else 0, win_to_loss=round(float(w.mean() / -l.mean()), 1) if len(l) and l.mean() < 0 else None)
for rid, k, otm, f, timing_key in [("SELL-80 #1", 3, 3, lambda d: d.r1 > 0, "green"), ("SELL-80 #2", 3, 3, lambda d: d.r1 >= 0.008, "plus080"),
                                   ("SELL-80 #3", 3, 4, lambda d: d.r1 >= 0.008, "plus080"), ("SELL-80 #4", 7, 5, lambda d: (d.vix < 16) & (d.r1 > 0), "green")]:
    a = T[(T.und == "NIFTY") & (T.type == "PE") & (T.sessions == k) & (T.otm == otm)].copy(); a["r1"] = r1.reindex(a.entry).values; a["vix"] = vix.reindex(a.entry).values
    sel = a[f(a)]; rule = st(sel.short_pnl); base = st(a.short_pnl)
    R = [st(a.sample(len(sel), random_state=int(rng.integers(1e9))).short_pnl) for _ in range(2000)]
    p_win = float(np.mean([r["win_pct"] >= rule["win_pct"] for r in R])); p_avg = float(np.mean([r["avg_rs"] >= rule["avg_rs"] for r in R]))
    slip = {f"{s}": st(sel.short_pnl - s) for s in (0.5, 1.0, 2.0)}
    s = sel.short_pnl * LOT; es = float(s.nsmallest(max(1, int(len(s) * 0.05))).mean())
    fall = float((c / c.shift(k) - 1).loc["2009":].min()); stress = max(0.0, -fall - otm / 100) * SPOT * LOT
    margin_est = round(0.12 * SPOT * LOT)   # rough SPAN+exposure for a short OTM index option; the broker's number rules
    yrs = sel.groupby(sel.entry.dt.year).short_pnl.sum() * LOT
    verdict = "CONDITIONAL" if (p_win < 0.05 and p_avg < 0.05 and slip["1.0"]["win_pct"] >= 75) else ("REJECTED" if p_avg >= 0.2 else "CONDITIONAL")
    reasons = []
    if p_avg >= 0.2: reasons.append(f"the filter is no better than random weeks (p={p_avg:.2f}); selling every week did as well")
    if slip["1.0"]["win_pct"] < 80: reasons.append(f"with Rs 1 worse fills the win rate falls to {slip['1.0']['win_pct']}%")
    reasons.append(f"one crash like the worst {k}-session fall since 2009 ({fall * 100:.1f}%) would lose about Rs {stress:,.0f} per lot")
    reasons.append("2023-26 was used when choosing this rule, so it is not a clean out-of-sample test; only the forward record from now on is untouched")
    out[rid] = dict(trades=len(sel), avg_premium_pts=round(float(sel.prem.mean()), 1), rule=rule, all_weeks_baseline=base, random_filter_p_win=round(p_win, 3), random_filter_p_avg=round(p_avg, 3),
                    slippage=slip, expected_shortfall_5pct_rs=round(es), worst_trade_rs=round(float(s.min())), crash_stress_rs=-round(stress), crash_stress_basis=f"worst {k}-session NIFTY fall since 2009: {fall * 100:.1f}%",
                    margin_estimate_rs=margin_est, losing_years=[int(y) for y, v in yrs.items() if v < 0], timing=timing[timing_key], status=verdict, reasons=reasons,
                    not_tested=["option bid/ask at entry (only closes are in the data)", "option price at 3:20 PM vs close", "margin calls during a crash", "the 2016-2018 period (this trade file starts in 2019)"])

# ---------- stock SELL-80 (#9-#11): slippage as a share of premium
_p31 = _SLR + "research/results/h31_lost_stock_trades.csv"
if not _os.path.exists(_p31): _p31 = "/home/user/strategy-lab/research/results/h31_lost_stock_trades.csv"   # large trade file kept in the research workspace
S = pd.read_csv(_p31, parse_dates=["entry"])
for rid, typ, k, otm in [("SELL-80 #9", "PE", 10, 12), ("SELL-80 #10", "CE", 7, 12), ("SELL-80 #11", "PE", 7, 10)]:
    x = S[(S.type == typ) & (S.sessions == k) & (S.otm == otm)]
    sl = {f"{p}%": round(float(((x.short_pnl_pct_spot - x.prem_pct * p / 100) > 0).mean() * 100), 1) for p in (5, 10, 20)}
    out[rid] = dict(avg_premium_pct_of_share=round(float(x.prem_pct.mean()), 3), win_if_fill_worse_by_pct_of_premium=sl, status="CONDITIONAL",
                    reasons=["stock option premiums this far out are tiny (about 0.2-0.4% of the share price), so bid/ask gaps can wipe out most of the edge",
                             "the filter (50/200-DMA, red/green day) was chosen after a search of many combinations",
                             "stock options are settled by delivery if in the money at expiry", "results include only the 30 stocks most liquid in 2022-24, which favours stocks that survived"],
                    not_tested=["real bid/ask", "earnings and corporate events", "delivery settlement cost"])

# ---------- +0.80 family (h27 trade files; buying/selling at the close, target/stop on daily high/low)
for rid, f, side in [("I7", "h27_plus080_call_trades.csv", "BUY"), ("I8", "h27_plus080_sellput_trades.csv", "SELL"), ("I9", "h27_plus080_bn_sellput_either_trades.csv", "SELL")]:
    x = pd.read_csv(_SLR + "research/results/" + f)
    res = {}
    for pct in (1, 2, 4):        # fills worse by pct of premium, on entry and exit
        r = x.result_pct - 2 * pct
        res[f"{pct}%"] = dict(win_pct=round(float((r > 0).mean() * 100), 1), avg_pct=round(float(r.mean()), 2))
    out[rid] = dict(trades=len(x), win_if_fills_worse=res, timing=timing["plus080"], status="CONDITIONAL",
                    reasons=["2024-26 trades were looked at while building the rule; the forward record is the only clean test",
                             "same-day target+stop was counted as a loss (conservative)", "costs (~1% of premium) are NOT included in the headline numbers"],
                    not_tested=["option price at 3:20 PM vs close", "gap risk beyond the stop (stop assumed filled at the stop price)"])

# ---------- BUY-80 and rare events: real-price check
_po = _SLR + "data/opt_NIFTY.parquet"
P = pd.read_parquet(_po, columns=["date", "type", "strike", "S", "T", "contracts"])
if P.date.min() > pd.Timestamp("2017-01-01") and _os.path.exists("/home/user/strategy-lab/data/opt_NIFTY.parquet"):   # deploy copy is trimmed (2025-06+); use the full 2016-2026 file
    P = pd.read_parquet("/home/user/strategy-lab/data/opt_NIFTY.parquet", columns=["date", "type", "strike", "S", "T", "contracts"])
OPT_RANGE = f"{P.date.min().date()} to {P.date.max().date()}"
q = P[(P.type == "CE") & (P.contracts > 0) & (P["T"] > 0.4) & ((P.strike / P.S - 0.8).abs() < 0.03)]
out["BUY-80"] = dict(status="INSUFFICIENT", real_trades_found=int(len(q)), option_data_range=OPT_RANGE, max_days_to_expiry_in_data=round(float(P["T"].max() * 365)),
                     reasons=[f"our NSE option file ({OPT_RANGE}) only contains contracts up to about {P['T'].max() * 365:.0f} days to expiry, so NIFTY calls 5+ months out are NOT in our data at all ({len(q)} rows); the BUY-80 prices are model values (Black-Scholes with India VIX). NSE does list long-dated NIFTY options, but they trade thinly and we have no history of their prices",
                              "about 13 separate fear episodes 2009-2022; many entry days belong to the same episode", "deep in-the-money long-dated options may have no seller at a fair price"],
                     not_tested=["real fills", "bid/ask", "liquidity on the day VIX passes 25"])
out["FOREX"] = dict(status="INSUFFICIENT", reasons=["tested on Yahoo spot FX daily bars, not on a contract you can trade on NSE", "no broker, spread, swap or lot size modelled"], not_tested=["NSE currency futures/options prices"])
out["LOST-NIFTY"] = dict(status="CONDITIONAL", reasons=["same structure as SELL-80: many small wins, one crash week lost -1,738 pts (about Rs 1.1 lakh per lot) in March 2020"], not_tested=["bid/ask"])
out["I1"] = dict(status="INSUFFICIENT", reasons=["only 8 crash episodes 2009-2022 - too few to trust a percentage", "option prices are model values (Black-Scholes with India VIX), not traded prices; paying 1.25x fair price turns 8/8 into 6/8", "on a VIX-30 day option spreads are very wide"], not_tested=["real fills on crash days", "bid/ask"])
out["I5"] = dict(status="CONDITIONAL", reasons=["real NSE monthly option closes 2016-2024, but target and stop were checked on daily closes, not intraday", "76.6% is target-before-stop, not profit after costs; the headline does not include costs or worse fills", "rule shape was picked after looking at 2016-2024"], not_tested=["bid/ask at entry", "intraday stop fills"])
out["I6"] = dict(status="CONDITIONAL", reasons=["wins only 46.5% of months - most months lose; the average is carried by a few big months", "the holdout profit factor 4.3 comes from only 15 trades", "a long straddle loses steadily in calm markets"], not_tested=["bid/ask on both legs", "IV crush after events"])
out["I11"] = dict(status="CONDITIONAL", reasons=["stock option premiums 10% out of the money are tiny, so bid/ask gaps can wipe out much of the edge", "stock options settle by delivery if in the money at expiry", "results use the 30 stocks most liquid in 2022-24 (survivors)", "same short-put crash risk as SELL-80: rare large losses"], not_tested=["real bid/ask", "earnings and corporate events", "delivery cost"])
out["STOCK-1:2"] = dict(status="CONDITIONAL", reasons=["each stock pattern was picked from a scan of many patterns, so some winners are luck (multiple testing)", "needs at least 5 past wins and 30% win rate on both periods - small samples per stock", "stock option bid/ask can be wide; the plan assumes buying at the last traded price"], not_tested=["real bid/ask", "earnings days"])
# ---------- Round 4 (h40) consequences: risk-budget check for naked short options (system rule: 1% of capital = Rs 25,000 per trade)
_p40 = _SLR + "research/results/results_h40_round4.json"
if _os.path.exists(_p40):
    R40 = json.load(open(_p40))
    for rid in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3"):
        b = R40[rid]["B"]; a = R40[rid]["A"]["statistics"]; cr = b["scenarios_today"]["results"][2]
        out[rid]["round4"] = dict(worst_open_loss_rs=b["worst_intraday_loss_rs"], worst_open_loss_close_rs=b["worst_real_mark_to_market_loss_rs"], worst_trade_entry=b["worst_trade_entry"],
                                  crash_minus13_loss_rs=cr["loss_per_lot_rs"], times_risk_budget=cr["times_risk_budget"], p_welch=a["p_welch_mean"], bonferroni=a["bonferroni_threshold"])
        out[rid]["status"] = "REJECTED"
        out[rid]["reasons"] = [f"REAL-MONEY RISK CHECK FAILED: a one-day -13% crash would lose about Rs {-cr['loss_per_lot_rs']:,} per lot = {cr['times_risk_budget']}x the Rs 25,000 risk budget (1% of capital)",
                               f"worst loss while a trade was open: Rs {-b['worst_intraday_loss_rs']:,} per lot (entered {b['worst_trade_entry']}, election-result crash next day); the trade recovered by expiry, so 'worst trade' hid it",
                               f"vs other weeks, after correcting for the {R40['meta']['cells_searched_when_rules_were_found']:,} cells searched (needs p < {a['bonferroni_threshold']}): the higher WIN RATE is significant (p = {a['p_binomial_win']}), the higher AVERAGE PROFIT is not (p = {a['p_welch_mean']})"] + out[rid]["reasons"]
for rid, why in (("SELL-80 #9", "a stock can fall 20-30% in days; one lot of a naked stock put can lose lakhs, far above the Rs 25,000 risk budget"),
                 ("SELL-80 #10", "naked stock call: a 20-30% jump loses far above the Rs 25,000 risk budget"),
                 ("SELL-80 #11", "a stock can fall 20-30% in days; one lot can lose far above the Rs 25,000 risk budget"),
                 ("I11", "a stock can fall 20-30% in days; one lot can lose far above the Rs 25,000 risk budget"),
                 ("LOST-NIFTY", "history worst about Rs 1.1 lakh per lot (Mar-2020) = 4.5x the Rs 25,000 risk budget")):
    if rid in out: out[rid]["status"] = "REJECTED"; out[rid]["reasons"] = ["REAL-MONEY RISK CHECK FAILED: " + why] + out[rid]["reasons"]
out["SWING #1"] = dict(status="CONDITIONAL", reasons=["35 trades over 15 years - a small sample", "Divi's Lab is a long-term winner that is in today's F&O list, which favours survivors", "no stop: a 60-session hold can lose what the stock falls (worst -16.6%)", "passed the H-46 audit: double costs and next-day entry still 2-star, better than buying on any day"], not_tested=["earnings-day gaps on their own", "futures roll costs"])
out["meta"] = dict(created=str(pd.Timestamp.now(tz="UTC")), labels={"APPROVED": "passed an untouched test and the forward record", "CONDITIONAL": "worked in history but needs the forward record; trade small or paper",
                                                                    "REJECTED": "failed a check (edge or real-money risk); shown only for information", "INSUFFICIENT": "cannot be checked with real prices"},
                   approved_count=0, why_none_approved="No strategy has a forward (after 28-Nov-2026) record yet. Every number is from history that was also used to pick the rule.")
json.dump(out, open(_SLR + "research/results/results_h39_truth.json", "w"), indent=1, default=str)
for k_, v in out.items():
    if isinstance(v, dict) and "status" in v: print(k_, v["status"], "|", (v.get("rule") or {}).get("win_pct", ""), "| slip1:", (v.get("slippage") or {}).get("1.0", {}).get("win_pct", ""), "|", v.get("crash_stress_rs", ""))
