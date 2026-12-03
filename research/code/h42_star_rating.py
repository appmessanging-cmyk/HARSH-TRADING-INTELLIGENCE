"""H-2026-11-28-42: star rating of every strategy, from historical tests only (user's rule, 28-Nov-2026).
For each strategy: win % = the WEAKER of the two test periods, R:R = average win / average loss (weaker period where both exist),
profit/loss = total profit / total loss (weaker period where both exist).
  5 star: win >= 90, R:R >= 20, profit/loss >= 5
  4 star: win >= 80, R:R >= 20, profit/loss >= 5
  3 star: win >= 85, R:R >= 3,  profit/loss >= 3
  2 star: (win >= 80, R:R >= 3, profit/loss >= 3) or (R:R >= 1.5 and profit/loss >= 2)
  1 star: the rest
Inside a star: higher profit/loss first, then higher win %.  Writes research/results/results_h42_stars.json."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
LAB = "/home/user/strategy-lab/research/results/"
def res(name):
    p = _SLR + "research/results/" + name
    return p if _os.path.exists(p) else LAB + name
def st(x):
    x = np.asarray(x, float); w = x[x > 0]; l = x[x <= 0]
    return dict(n=int(len(x)), win=float((x > 0).mean() * 100) if len(x) else float("nan"),
                rr=float(w.mean() / -l.mean()) if len(l) and len(w) and l.mean() < 0 else float("inf"),
                pf=float(w.sum() / -l.sum()) if len(l) and l.sum() < 0 else float("inf"))
def two(a, b, al, how):
    A, B, C = st(a), st(b), st(al)
    return dict(n=C["n"], win=min(A["win"], B["win"]), rr=min(A["rr"], B["rr"]), pf=min(A["pf"], B["pf"]), basis=how)
M = {}
r1 = S2.NIFTY.c.pct_change(); vix = S2.VIX.reindex(S2.NIFTY.c.index).ffill()
T = pd.read_csv(res("h29_otm_expiry_trades.csv"), parse_dates=["entry"]); T = T[(T.und == "NIFTY") & (T.type == "PE")]; T["r1"] = r1.reindex(T.entry).values; T["vix"] = vix.reindex(T.entry).values
P2 = "weaker of 2019-22 / 2023-26, real NSE closes, Rs 200 cost"
for k, q in {"SELL-80 #1": (T.sessions == 3) & (T.otm == 3) & (T.r1 > 0), "SELL-80 #2": (T.sessions == 3) & (T.otm == 3) & (T.r1 >= .008),
             "SELL-80 #3": (T.sessions == 3) & (T.otm == 4) & (T.r1 >= .008), "SELL-80 #4": (T.sessions == 7) & (T.otm == 5) & (T.r1 > 0) & (T.vix < 16),
             "I10": (T.sessions == 7) & (T.otm == 4)}.items():
    x = T[q]; M[k] = two(x[x.entry < "2023"].short_pnl, x[x.entry >= "2023"].short_pnl, x.short_pnl, P2)
H50 = {r["rule"]: r for r in json.load(open(res("results_h50.json")))["rows"] if r["stop"] == "+200%"}      # BANKNIFTY rules: MONTHLY expiry + 200% stop (3-Dec-2026)
for k in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8"):
    x = H50[k + " (BN monthly)"]
    M[k] = dict(n=int(x["trades"]), win=float(min(x["win_2019_22"], x["win_2023_26"])), rr=float(x["rr"]) if x["rr"] not in (None, "inf") else float("inf"), pf=float(x["pf"]) if x["pf"] not in (None, "inf") else float("inf"),
                basis="MONTHLY BANKNIFTY expiry with a +200% stop-loss (H-50), weaker of 2019-22 / 2023-26, real NSE prices, Rs 200 per leg; few trades")
B = pd.read_csv(res("h37_stock_pf3.csv"))
for k, (ty, s, o, f) in {"SELL-80 #9": ("PE", 10, 12, "stock < 50DMA & stock > 200DMA"), "SELL-80 #10": ("CE", 7, 12, "stock down day & Nifty up day"), "SELL-80 #11": ("PE", 7, 10, "stock < 50DMA & stock > 200DMA")}.items():
    x = B[(B.type == ty) & (B.sessions == s) & (B.otm == o) & (B.filt == f)].iloc[0]
    M[k] = dict(n=int(x.n), win=float(min(x.win_dev, x.win_test)), rr=float(min(x.rr_dev, x.rr_test)), pf=float(x.pf_all), basis="weaker of 2019-22 / 2023-26 (profit/loss: all years), real NSE closes")
C = pd.read_csv(res("h38_long_buy_pf3.csv"))
def lb(u, d, sk, c, basis):
    r = C[(C.und == u) & (C.days == d) & (C.strike == sk) & (C.cond == c)].iloc[0]; w = r.win / 100
    return dict(n=int(r.n), win=float(min(r.win_pre2016, r.win_2016on)), rr=float(r.rr), pf=float(w * r.avg_win / ((1 - w) * -r.avg_loss)) if w < 1 else float("inf"), basis=basis)
BB = "weaker of before-2016 / 2016-on win; R:R and profit/loss all years; model prices (long-dated options not in NSE data)"
for k, a in {"BUY-80 #1": ("NIFTY", 215, "80%", "VIX>25"), "BUY-80 #2": ("NIFTY", 190, "80%", "VIX>25"), "BUY-80 #3": ("NIFTY", 365, "90%", "VIX>25"),
             "BUY-80 #4": ("BANKNIFTY", 255, "80%", "VIX>25"), "BUY-80 #5": ("TCS", 90, "80%", "VIX>25"), "BUY-80 #6": ("NIFTY", 500, "80%", "VIX>25"), "I12": ("NIFTY", 1250, "80%", "VIX>25"), "I13": ("BANKNIFTY", 1250, "80%", "DD<=-15%")}.items():
    M[k] = lb(*a, BB)
for f, k in [("h27_plus080_call_trades.csv", "I7"), ("h27_plus080_sellput_trades.csv", "I8"), ("h27_plus080_bn_sellput_either_trades.csv", "I9")]:
    x = pd.read_csv(res(f), parse_dates=["date"]); cut = x.date.quantile(.5)
    M[k] = two(x[x.date < "2023"].result_pct, x[x.date >= "2023"].result_pct, x.result_pct, "weaker of 2016-22 / 2023-26, real NSE prices")
x = pd.read_csv(res("h31_lost_stock_trades.csv"), parse_dates=["entry"]); x = x[(x.type == "PE") & (x.sessions == 10) & (x.otm == 10)]
M["I11"] = two(x[x.entry < "2023"].short_pnl_pct_spot, x[x.entry >= "2023"].short_pnl_pct_spot, x.short_pnl_pct_spot, P2)
t = pd.read_parquet(res("h17_long_option_trades.parquet")); t["date"] = pd.to_datetime(t.date)
g = t[(t.und == "NIFTY") & (t.type == "CALL") & (t.mny == 0.8) & (t.days == 1250)]
M["I2"] = two(g[g.date < "2016"].ret, g[g.date >= "2016"].ret, g.ret, BB.replace("win; R:R and profit/loss all years", "all three"))
M["I3"] = lb("NIFTY", 1000, "80%", "below 200DMA", BB)        # the I3 card buys a ~1,000-day call (was rated on 1,250 days before 30-Nov-2026: corrected)
d = pd.read_csv(res("h20_crash_trade_detail.csv")); d = d[(d.strike_pct == 80) & (d.days == 215)]
M["I1"] = dict(st(d.final_ret), basis="8 crash episodes 2009-2022, model prices")
h = pd.read_csv(res("h19_crash_table.csv")).query("und == 'NIFTY' and days == 90 and mny == 0.8 and ratio == 1.0 and cond == 'DD <= -15% AND VIX >= 25'").iloc[0]
nw = round(h.episodes * h.win / 100); nl = int(h.episodes - nw); aw = (h.episodes * h.avg - nl * h.worst) / nw   # one loss = the worst
M["I4"] = dict(n=int(h.episodes), win=float(h.win), rr=float(aw / -h.worst) if nl else float("inf"), pf=float(nw * aw / (nl * -h.worst)) if nl else float("inf"), basis="8 episodes 2000-2022, model prices; the single loss is the worst episode")
x = pd.read_csv(res("p6_trades_with_regimes.csv"), parse_dates=["t0"]); x = x[x.strat == "BANKNIFTY|Long straddle (ATM)"]
M["I6"] = two(x[x.t0 < "2021"].pnl_flat, x[x.t0 >= "2021"].pnl_flat, x.pnl_flat, "weaker of 2016-20 / 2021-26, real NSE prices, Rs 200 cost")
H43_ = pd.read_csv(res("h43_star_search.csv")); _r = H43_[(H43_.instrument == "DIVISLAB") & (H43_.signal == "closed near day low (IBS<0.1) & above 200DMA") & (H43_.hold == 60)].iloc[0]
M["SWING #1"] = dict(n=int(_r.trades), win=float(_r.win), rr=float(_r.rr), pf=float(_r.pf), basis="weaker of 2006-15 / 2016-26, NSE daily prices, 0.15% cost; passed the H-46 audit")
M["I5"] = dict(n=431, win=76.6, rr=20 / 70, pf=0.766 * 20 / (0.234 * 70), basis="rule statistics (target +20% before stop -70%, 431 trades 2016-24, real NSE prices); trade file not in this repo")

def stars(m):
    w, rr, pf = m["win"], m["rr"], m["pf"]
    if w >= 90 and rr >= 20 and pf >= 5: return 5
    if w >= 80 and rr >= 20 and pf >= 5: return 4
    if w >= 85 and rr >= 3 and pf >= 3: return 3
    if (w >= 80 and rr >= 3 and pf >= 3) or (rr >= 1.5 and pf >= 2): return 2
    return 1
for k, m in M.items(): m["stars"] = stars(m)
order = sorted(M, key=lambda k: (-M[k]["stars"], -min(M[k]["pf"], 1e9), -M[k]["win"]))
for i, k in enumerate(order, 1): M[k]["rank"] = i
fmt = lambda v: None if v == float("inf") else round(v, 2)
out = dict(rule="5: win>=90, R:R>=20, profit/loss>=5 | 4: win>=80, R:R>=20, P/L>=5 | 3: win>=85, R:R>=3, P/L>=3 | 2: (win>=80, R:R>=3, P/L>=3) or (R:R>=1.5, P/L>=2) | 1: rest. Win = weaker test period. Inside a star: higher profit/loss first.",
           created=str(pd.Timestamp.now(tz="UTC")), counts={s: sum(1 for m in M.values() if m["stars"] == s) for s in (5, 4, 3, 2, 1)},
           strategies={k: dict(stars=M[k]["stars"], rank=M[k]["rank"], trades=M[k]["n"], win=round(M[k]["win"], 1), rr=fmt(M[k]["rr"]), pf=fmt(M[k]["pf"]), basis=M[k]["basis"]) for k in order})
json.dump(out, open(_SLR + "research/results/results_h42_stars.json", "w"), indent=1)
print(out["counts"])
for k in order: m = out["strategies"][k]; print(m["stars"], k, m["win"], m["rr"], m["pf"], m["trades"])
