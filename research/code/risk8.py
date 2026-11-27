"""Risk reduction as a separate objective. Each mechanism has fixed, pre-specified settings (no tuning on results).
A) Exposure overlays on always-long Nifty futures, Bank Nifty futures and an equal-weight 48-stock portfolio (2005-2026, dev <=2018, holdout >=2019).
B) Option-trade filters on real NSE option trades (2016-2026) from Section 3.
Metrics: CAGR, max drawdown, Sharpe, Calmar, CVaR 5% (daily), worst month, return retained, drawdown reduction."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from s2_common import NIFTY, INDICES, STOCKS, VIX, atr, eff_ratio
OUT = {}
EVENTS = pd.to_datetime(["2016-02-29", "2017-02-01", "2018-02-01", "2019-02-01", "2019-07-05", "2020-02-01", "2021-02-01", "2022-02-01", "2023-02-01",
                         "2024-02-01", "2024-07-23", "2025-02-01", "2026-02-01",                              # Union Budgets
                         "2009-05-16", "2014-05-16", "2019-05-23", "2024-06-04",                              # general-election results
                         "2008-01-21", "2016-11-08", "2016-06-24", "2020-03-23"])                             # known shock days (for event-window tests only)
SCHEDULED = EVENTS[:17]
def perf(r):
    r = r.dropna(); e = (1 + r).cumprod(); y = len(r) / 252
    if len(r) < 100: return {}
    mon = (1 + r).resample("ME").prod() - 1; dd = (e / e.cummax() - 1).min()
    cagr = e.iloc[-1] ** (1 / y) - 1
    return dict(CAGR=round(cagr*100, 2), maxDD=round(dd*100, 1), Sharpe=round(r.mean()/r.std()*np.sqrt(252), 2), Calmar=round(cagr/abs(dd), 2),
                CVaR5_daily=round(r[r <= r.quantile(0.05)].mean()*100, 2), worst_month=round(mon.min()*100, 1))
def overlays(df, name):
    c = df.c; r = c.pct_change().fillna(0); lr = np.log(c).diff()
    ewv = lr.ewm(alpha=0.06).std() * np.sqrt(252); rv20 = lr.rolling(20).std() * np.sqrt(252); rvm = rv20.rolling(252, min_periods=120).median()
    hi = c.rolling(252, min_periods=60).max(); dd = c / hi - 1; s200 = c.rolling(200).mean(); s50 = c.rolling(50).mean()
    # M1 high-risk score (drawdown depth + vol stress + below trend), each 0/1, risk = mean; exposure = 1 - 0.5*risk
    risk = ((dd < -0.10).astype(float) + (rv20 > 1.5 * rvm).astype(float) + (c < s200).astype(float)) / 3
    M = {}
    M["M1 High-risk score: cut size by up to 50%"] = 1 - 0.5 * risk
    M["M2 Volatility targeting (14%)"] = (0.14 / ewv).clip(upper=1.0)
    # M3 CUSUM volatility-expansion alarm -> half size for 20 days
    z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); S = 0; alarm = pd.Series(0.0, index=c.index); hold = 0
    for t, v in z.items():
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: hold = 20; S = 0
        alarm[t] = 1.0 if hold > 0 else 0.0; hold = max(0, hold - 1)
    M["M3 Volatility-expansion alarm (CUSUM): half size 20 days"] = 1 - 0.5 * alarm
    # M4 avoid low-quality entries: after a 10%+ fall, stay at half size until price is back above the 50-day average
    poor = (dd < -0.10) & (c < s50)
    M["M4 Avoid low-quality re-entry: half size while <50-DMA after a 10% fall"] = 1 - 0.5 * poor.astype(float)
    # M5 forecast deterioration: equity-curve filter - if the strategy's own 60-day return is below its 60-day vol-adjusted floor, half size
    eq = (1 + r).cumprod(); deter = (eq / eq.shift(60) - 1) < -1.0 * rv20 * np.sqrt(60 / 252)
    M["M5 Deterioration (own 60-day return < -1 sigma): half size"] = 1 - 0.5 * deter.astype(float)
    # M7 stop & exit: 3xATR trailing stop from peak, re-enter on a new 20-day high
    a = atr(df, 20); pos = np.ones(len(c)); inpos = True; peak = c.iloc[0]
    for i in range(len(c)):
        if inpos:
            peak = max(peak, c.iloc[i])
            if a.iloc[i] == a.iloc[i] and c.iloc[i] < peak - 3 * a.iloc[i]: inpos = False
        elif c.iloc[i] >= c.iloc[max(0, i-20):i].max(): inpos, peak = True, c.iloc[i]
        pos[i] = 1.0 if inpos else 0.0
    M["M7 Exit: 3xATR trailing stop, re-enter on 20-day high"] = pd.Series(pos, index=c.index)
    # M8 event avoidance: flat on the day before and the day of scheduled events
    ev = pd.Series(0.0, index=c.index)
    for d in SCHEDULED:
        i = c.index.searchsorted(d)
        for j in (i - 1, i):
            if 0 <= j < len(c): ev.iloc[j] = 1.0
    M["M8 Event avoidance (Budget / election results)"] = 1 - ev
    M["COMBINED: M2 vol target x M7 stop"] = M["M2 Volatility targeting (14%)"] * M["M7 Exit: 3xATR trailing stop, re-enter on 20-day high"]
    M["COMBINED: M1 x M2 x M3"] = M["M1 High-risk score: cut size by up to 50%"] * M["M2 Volatility targeting (14%)"] * M["M3 Volatility-expansion alarm (CUSUM): half size 20 days"]
    res = {}
    cr = 0.06 / 252
    def run(expo):
        held = expo.shift(1).fillna(1).clip(0, 1); turn = held.diff().abs().fillna(0)
        return held * (r - 0.052 / 252) + cr - turn * 0.0007, held
    base, _ = run(pd.Series(1.0, index=c.index))
    def split(x): return dict(full=perf(x[x.index >= "2005"]), dev=perf(x[(x.index >= "2005") & (x.index < "2019")]), holdout=perf(x[x.index >= "2019"]))
    res["BASE: always long 1x"] = split(base)
    for k, expo in M.items():
        rr, held = run(expo.reindex(c.index).fillna(1)); s = split(rr)
        for part in ["full", "dev", "holdout"]:
            b = res["BASE: always long 1x"][part]
            if s[part] and b: s[part]["return_retained_pct"] = round(s[part]["CAGR"] / b["CAGR"] * 100) if b["CAGR"] > 0 else None; s[part]["DD_reduction_pct"] = round((1 - s[part]["maxDD"] / b["maxDD"]) * 100)
        s["avg_exposure"] = round(held[held.index >= "2005"].mean(), 2)
        res[k] = s
    return res
OUT["A_overlays"] = {"NIFTY futures": overlays(NIFTY, "NIFTY"), "BANK NIFTY futures": overlays(INDICES["BANK"], "BANK")}
# equal-weight stock portfolio as an index-like series
ew = pd.concat({k: v.c.pct_change() for k, v in STOCKS.items()}, axis=1).mean(axis=1).fillna(0); px = (1 + ew).cumprod()
dfp = pd.DataFrame({"c": px, "h": px, "l": px, "o": px}); OUT["A_overlays"]["48-stock equal-weight"] = overlays(dfp, "EW")

# ---- M6 adverse-move probability (Section 4 model, available 2015+): cut size when P(large adverse) is in the top 10% of its history
try:
    I = pd.read_csv(_SLR + "research/results/s4_daily_intel.csv", parse_dates=["date"])
    for a, df in [("NIFTY", NIFTY), ("BANK", INDICES["BANK"])]:
        x = I[I.asset == a].set_index("date").p_tail.reindex(df.index)
        pct = x.expanding(250).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
        r = df.c.pct_change().fillna(0); expo = (1 - 0.5 * (pct > 0.9).astype(float)).where(pct.notna(), 1.0)
        held = expo.shift(1).fillna(1); m6 = held * (r - 0.052/252) + 0.06/252 - held.diff().abs().fillna(0) * 0.0007
        b = 1.0 * (r - 0.052/252) + 0.06/252
        OUT[f"M6_adverse_move_prob_{a}_2016_26"] = dict(base=perf(b[b.index >= "2016"]), with_M6=perf(m6[m6.index >= "2016"]))
except Exception as e: OUT["M6_error"] = str(e)

# ---- B) option-trade filters on real option trades (Section 3, detailed costs)
T = pd.read_csv(_SLR + "research/results/s3_trades.csv", parse_dates=["t0", "e"]); T["key"] = T.iloc[:, 0]
T["u"] = T.key.str.split("|").str[0]; T["strategy"] = T.key.str.split("|").str[1]
VM = {u: pd.read_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv", parse_dates=["date"], index_col="date") for u in ["NIFTY", "BANKNIFTY"]}
SP = {"NIFTY": NIFTY.c, "BANKNIFTY": INDICES["BANK"].c}
def ewma_fc(u, t):
    lr = np.log(SP[u]).diff(); return ((lr ** 2).ewm(alpha=0.06).mean() ** 0.5 * np.sqrt(252)).get(t, np.nan)
T["iv30"] = [VM[u].iv30.get(t, np.nan) for u, t in zip(T.u, T.t0)]
T["vol_fc"] = [ewma_fc(u, t) for u, t in zip(T.u, T.t0)]
T["rich"] = T.iv30 - T.vol_fc
T["event_inside"] = [any((d > t) and (d <= e) for d in SCHEDULED) for t, e in zip(T.t0, T.e)]
lr_n = {u: np.log(SP[u]).diff() for u in SP}
def cusum_recent(u, t):
    lr = lr_n[u]; z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); w = z[(z.index <= t)].iloc[-60:]
    S = 0; hit = False
    for v in w:
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: hit = True; S = 0
    return hit
T["vol_alarm"] = [cusum_recent(u, t) for u, t in zip(T.u, T.t0)]
short_vol = ["Short strangle (16d)", "Short straddle (ATM)", "Iron condor (16d short / +-gap wings)", "Bull put credit spread (25d / -gap)", "Bear call credit spread (25d / +gap)", "Iron butterfly (ATM short / +-gap wings)"]
long_vol = ["Long straddle (ATM)", "Long strangle (25d)"]
rules = {
 "Sell premium only when IV30 > EWMA vol forecast + 1 pt (rich)": (short_vol, lambda d: d.rich > 0.01),
 "Sell premium only when no Budget / election result inside the trade": (short_vol, lambda d: ~d.event_inside),
 "Sell premium only when no volatility-expansion alarm in the last 60 days": (short_vol, lambda d: ~d.vol_alarm),
 "Sell premium only in uptrend": (short_vol, lambda d: d.trend == 1),
 "Sell premium: all four filters": (short_vol, lambda d: (d.rich > 0.01) & ~d.event_inside & ~d.vol_alarm & (d.trend == 1)),
 "Buy premium only when IV30 < EWMA vol forecast (cheap)": (long_vol, lambda d: d.rich < 0),
 "Buy premium only around events or after a vol alarm": (long_vol, lambda d: d.event_inside | d.vol_alarm),
}
def tstats(d):
    if len(d) == 0: return {}
    cum = d.sort_values("t0").pnl.cumsum(); dd = (cum - cum.cummax()).min()
    w, l = d[d.pnl > 0], d[d.pnl <= 0]
    return dict(trades=len(d), win=round((d.pnl > 0).mean()*100, 1), total_pts=round(d.pnl.sum()), avg_pts=round(d.pnl.mean(), 1), worst_pts=round(d.pnl.min()),
                max_dd_pts=round(dd), profit_factor=round(w.pnl.sum() / -l.pnl.sum(), 2) if len(l) and l.pnl.sum() < 0 else None,
                dev_avg=round(d[d.t0 < "2021-01-01"].pnl.mean(), 1) if (d.t0 < "2021-01-01").any() else None, holdout_avg=round(d[d.t0 >= "2021-01-01"].pnl.mean(), 1) if (d.t0 >= "2021-01-01").any() else None)
B = {}
for rule, (strats, f) in rules.items():
    for u in ["NIFTY", "BANKNIFTY"]:
        for s in strats:
            d = T[(T.u == u) & (T.strategy == s)]
            if d.empty: continue
            B[f"{u} | {s} | {rule}"] = dict(without=tstats(d), with_filter=tstats(d[f(d)]))
OUT["B_option_filters"] = B
# delta-based exit for short strangles is covered by the 2x-credit stop tested in Section 3 (stop reduces worst trade by 60-85%)
json.dump(OUT, open(_SLR + "research/results/results_risk8.json", "w"), indent=1, default=str)
for k, v in OUT["A_overlays"].items():
    print("=====", k)
    for m, s in v.items(): print(f"  {m:75}", "FULL", s.get("full"), "| HOLD", {x: s.get("holdout", {}).get(x) for x in ["CAGR", "maxDD", "Sharpe", "return_retained_pct", "DD_reduction_pct"]}, "| expo", s.get("avg_exposure"))
for k, v in OUT.items():
    if k.startswith("M6"): print(k, v)
for k, v in B.items(): print(k, "| without", {x: v["without"].get(x) for x in ["trades", "total_pts", "worst_pts", "max_dd_pts", "profit_factor"]}, "| with", {x: v["with_filter"].get(x) for x in ["trades", "total_pts", "worst_pts", "max_dd_pts", "profit_factor", "holdout_avg"]})
