"""H-2026-12-10-55: expected profit per trade for every strategy (user rule, 10-Dec-2026: "min profit should be 3000 probable, then the
trade should be executed").

For each strategy, take the HISTORICAL AVERAGE RESULT PER TRADE from the same files the star rating (H-42) uses, in the unit the test used:
  pct_premium : average % of the option premium (or share price for SWING) per trade -> Rs = % x entry price x quantity - Rs 200 cost
  rs_lot      : average Rs per lot, already after the Rs 200 cost (H-50 / H-53)          -> Rs = value x lots
  pct_spot    : average % of the share value per trade (stock option selling, H-37), already after costs -> Rs = % x spot x quantity
  (entries marked net=True are already after costs; no Rs 200 is taken again)
Where two test periods exist, the WEAKER period average is used (conservative). A strategy whose trade file is not in this repo gets no
number; the gate then treats it as "not confirmed" (never as a pass).
This is descriptive history only: nothing is tuned, no threshold is fitted. Whether the minimum-profit gate (Rs 3,000, changed by the user to Rs 1,400 on 10-Dec-2026) helps is a FORWARD question
(registry H-2026-12-10-55, guard.assert_forward_only). Writes research/results/results_h55_expected_profit.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import guard
guard.check("min_expected_profit_gate")
R = _SLR + "research/results/"
E = {}
def put(k, kind, v, n, basis, **kw):
    if v is None or not np.isfinite(v): return
    E[k] = dict(kind=kind, value=round(float(v), 3), trades=int(n), basis=basis, **kw)
def tryrun(f):
    try: f()
    except FileNotFoundError as e: print("missing source:", str(e)[-80:])

# note: H-50 averages are all years (H-50 does not store per-period averages)
# SELL-80 #1-#4, I10 (no stop) and #5-#8 (BANKNIFTY monthly, +200% stop): H-50 average Rs per lot, after the Rs 200 cost
H50 = {(r["rule"], r["stop"]): r for r in json.load(open(R + "results_h50.json"))["rows"]}
for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #4", "I10"):
    r = H50[(k, "none")]; put(k, "rs_lot", r["avg_rs"], r["trades"], "H-50 average Rs per lot, no stop (the live rule), real NSE closes, Rs 200 cost")
for k in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8"):
    r = H50[(k + " (BN monthly)", "+200%")]; put(k, "rs_lot", r["avg_rs"], r["trades"], "H-50 average Rs per lot, monthly BANKNIFTY, +200% stop, Rs 200 per leg")

# +0.80 rules: % of premium per trade, weaker of 2016-22 / 2023-26
for f, k in [("h27_plus080_call_trades.csv", "I7"), ("h27_plus080_sellput_trades.csv", "I8"), ("h27_plus080_bn_sellput_either_trades.csv", "I9")]:
    def _f(f=f, k=k):
        x = pd.read_csv(R + f, parse_dates=["date"]); a, b = x[x.date < "2023"].result_pct.mean(), x[x.date >= "2023"].result_pct.mean()
        put(k, "pct_premium", min(a, b), len(x), "average %% of premium per trade, weaker of 2016-22 (%.1f%%) / 2023-26 (%.1f%%), real NSE prices" % (a, b))
    tryrun(_f)

# I7S (I7 as a bull call spread): H-53 C1 on closes, Rs per lot, weaker period
def _i7s():
    v = pd.read_csv(R + "h53_variant_trades.csv", parse_dates=["date"]); v = v[(v.rule == "I7") & (v.variant == "C1_spread_close")]
    a, b = v[v.date < "2023"].pnl.mean(), v[v.date >= "2023"].pnl.mean()
    put("I7S", "rs_lot", min(a, b), len(v), "H-53 I7 bull call spread on closes, average Rs per lot, weaker of 2016-22 (%d) / 2023-26 (%d)" % (a, b))
tryrun(_i7s)

# long-dated BUY-80 / I3 / I12 / I13: average % of premium (all years; model prices)
def _c():
    C = pd.read_csv(R + "h38_long_buy_pf3.csv")
    for k, (u, d, sk, c) in {"BUY-80 #1": ("NIFTY", 215, "80%", "VIX>25"), "BUY-80 #2": ("NIFTY", 190, "80%", "VIX>25"), "BUY-80 #3": ("NIFTY", 365, "90%", "VIX>25"),
                             "BUY-80 #4": ("BANKNIFTY", 255, "80%", "VIX>25"), "BUY-80 #5": ("TCS", 90, "80%", "VIX>25"), "BUY-80 #6": ("NIFTY", 500, "80%", "VIX>25"),
                             "I12": ("NIFTY", 1250, "80%", "VIX>25"), "I13": ("BANKNIFTY", 1250, "80%", "DD<=-15%"), "I3": ("NIFTY", 1000, "80%", "below 200DMA")}.items():
        r = C[(C.und == u) & (C.days == d) & (C.strike == sk) & (C.cond == c)].iloc[0]
        put(k, "pct_premium", r.avg, r.n, "average % of premium per trade, all years, model prices (long-dated options not in NSE data)")
tryrun(_c)

# stock option selling SELL-80 #9-#11: average % of share value per trade (H-37), all years
def _b():
    B = pd.read_csv(R + "h37_stock_pf3.csv")
    for k, (ty, s, o, f) in {"SELL-80 #9": ("PE", 10, 12, "stock < 50DMA & stock > 200DMA"), "SELL-80 #10": ("CE", 7, 12, "stock down day & Nifty up day"), "SELL-80 #11": ("PE", 7, 10, "stock < 50DMA & stock > 200DMA")}.items():
        x = B[(B.type == ty) & (B.sessions == s) & (B.otm == o) & (B.filt == f)].iloc[0]
        put(k, "pct_spot", x.avg_pct_spot, x.n, "average % of share value per trade after costs, all years, real NSE closes", otm=o, type=ty, net=True)
tryrun(_b)

# crash rules (few episodes, model prices)
def _i1():
    d = pd.read_csv(R + "h20_crash_trade_detail.csv"); d = d[(d.strike_pct == 80) & (d.days == 215)]
    put("I1", "pct_premium", d.final_ret.mean(), len(d), "average % of premium, 8 crash episodes 2009-2022, model prices")
tryrun(_i1)
def _i4():
    h = pd.read_csv(R + "h19_crash_table.csv").query("und == 'NIFTY' and days == 90 and mny == 0.8 and ratio == 1.0 and cond == 'DD <= -15% AND VIX >= 25'").iloc[0]
    put("I4", "pct_premium", h.avg, h.episodes, "average % of premium, 8 episodes 2000-2022, model prices")
tryrun(_i4)
put("I5", "pct_premium", 0.766 * 20 - 0.234 * 70, 431, "rule statistics: 76.6% reach +20%, the rest -70% (431 trades 2016-24)")
put("SWING #1", "pct_premium", 8.8, 35, "average +8.8% of the share price per trade after the 0.15% cost (H-43/H-46)", net=True)
# I2 (h17 parquet), I6 (p6 units not per lot), I11 (h31 file) - not in this repo / unit not per trade: no number (gate = not confirmed)

out = dict(id="H-2026-12-10-55", created=str(pd.Timestamp.now(tz="UTC")), min_expected_profit_rs=json.load(open(_SLR + "system/config.json")).get("min_expected_profit_rs"),
           rule="expected profit of a trade = historical average result per trade x this trade's size (entry price x quantity, or lots), minus the Rs 200 cost where the history excludes it",
           strategies=E, missing=sorted({"I2", "I6", "I11"} - set(E)))
json.dump(out, open(R + "results_h55_expected_profit.json", "w"), indent=1)
for k, v in E.items(): print(k, v["kind"], v["value"], v["trades"])
