"""Section 7: realistic, point-in-time portfolio backtest with full reporting.
Capital Rs 25 lakh. Development period 2016-01-01..2024-06-30 (all choices made here); HOLDOUT 2024-07-01..2026-11-25 (no choices).
Options: real NSE end-of-day prices; signal at close t, execution at close t+1; legs must have traded (contracts>0) at entry;
daily mark-to-market; profit target / stop checked on closes (gaps hit at the next close); expiry settles at the index close.
Costs: mode 'realistic' (brokerage Rs 35/order, STT by period, exchange, GST, stamp, bid-ask slippage x1.5) and mode 'flat200' (Rs 200 per trade).
Futures: index/stock signals from daily closes, executed next close, carry + costs; integer lots; margin ~12% of notional."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, sys, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore")
src = open(_SLR + "research/results/s3_options.py").read()
exec(src[:src.index("# ---------------- A. intelligence")].replace('import os\nFLAT', 'import os\nFLAT'))     # costs, lots, panel, helpers
PE_ = {u: {pd.Timestamp(k): g for k, g in P[u].groupby("expiry")} for u in P}
EMPTY = P["NIFTY"].iloc[:0]
def chain(u, t, e):
    g = PE_[u].get(pd.Timestamp(e)); return EMPTY if g is None else g[(g.date == t)]
MET = {u: pd.read_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv", parse_dates=["date"], index_col="date") for u in ["NIFTY", "BANKNIFTY"]}
CAP = 2_500_000; DEV_END = pd.Timestamp("2024-06-30"); HOLD = pd.Timestamp("2024-07-01")
MODE = sys.argv[1] if len(sys.argv) > 1 else "realistic"
def cost_leg(u, t, prem, dlt, sell, settle=False):
    if MODE == "flat200": return 0.0
    return leg_cost(u, t, prem, dlt, sell, settle)
def trend_state(u):
    S = SPOT[u].c; s200, s50, m12 = S.rolling(200).mean(), S.rolling(50).mean(), S / S.shift(252) - 1
    A = pd.Series(np.nan, index=S.index); A[(S > s200*1.02) & (m12 > 0)] = 1; A[(S < s200*0.98) | (m12 < 0)] = 0; A = A.ffill().fillna(0)
    F = pd.Series(np.nan, index=S.index); F[(A == 1) & (S > s50*1.01)] = 1; F[(A == 0) | (S < s50*0.99)] = 0
    return F.ffill().fillna(0), (S > s200).astype(float)
TR = {u: trend_state(u) for u in ["NIFTY", "BANKNIFTY"]}

# ---------------- option trade simulator with daily MTM (points per unit), returns daily pnl series + trade record
def leg_path(u, e, strike, typ):
    g = PE_[u].get(pd.Timestamp(e)); s = g[(g.strike == strike) & (g.type == typ)].set_index("date")
    return s.px, s.contracts
def sim_trade(u, legs, t0, e, manage):
    S = SPOT[u].c; days = S.index[(S.index >= t0) & (S.index <= e)]
    paths = [leg_path(u, ex_, r.strike, r.type)[0].reindex(days).ffill() for q, r, ex_ in legs]
    entry = sum(q * r.px for q, r, _ in legs)
    c_in = sum(cost_leg(u, t0, r.px, r.delta, q < 0) for q, r, _ in legs) + (200 / lot(u, t0) if MODE == "flat200" else 0)
    vals = pd.Series(0.0, index=days); exit_day = days[-1]; how = "expiry"
    for d in days:
        if d == days[-1] and d == pd.Timestamp(e):
            v = sum(q * (max(0, S.loc[d] - r.strike) if r.type == "CE" else max(0, r.strike - S.loc[d])) if ex_ == e else q * paths[i].loc[d]
                    for i, (q, r, ex_) in enumerate(legs))
        else:
            v = sum(q * paths[i].loc[d] for i, (q, r, ex_) in enumerate(legs))
        if v != v: v = vals[vals.index < d].iloc[-1] if (vals.index < d).any() else entry
        vals.loc[d] = v
        if manage and d != days[0] and d != days[-1] and entry < 0:
            pnl_now = v - entry
            if pnl_now >= 0.5 * (-entry) or pnl_now <= -2 * (-entry): exit_day, how = d, "managed"; break
    vals = vals.loc[:exit_day]
    c_out = 0.0
    for i, (q, r, ex_) in enumerate(legs):
        if how == "expiry" and ex_ == e:
            iv_ = max(0, S.loc[exit_day] - r.strike) if r.type == "CE" else max(0, r.strike - S.loc[exit_day])
            if iv_ > 0 and q > 0: c_out += cost_leg(u, exit_day, iv_, 1, False, settle=True)
        else:
            c_out += cost_leg(u, exit_day, paths[i].loc[exit_day], r.delta, q > 0)
    daily = vals.diff().fillna(vals.iloc[0] - entry)
    daily.iloc[0] -= c_in; daily.iloc[-1] -= c_out
    return daily, dict(t0=t0, exit=exit_day, how=how, pnl=float(daily.sum()), entry=entry)
def max_loss_pts(legs, entry, F):
    shorts = [l for l in legs if l[0] < 0]
    if not shorts: return max(entry, 1)
    calls_s = [r.strike for q, r, _ in shorts if r.type == "CE"]; puts_s = [r.strike for q, r, _ in shorts if r.type == "PE"]
    calls_l = [r.strike for q, r, _ in legs if q > 0 and r.type == "CE"]; puts_l = [r.strike for q, r, _ in legs if q > 0 and r.type == "PE"]
    naked = (calls_s and not calls_l) or (puts_s and not puts_l)
    if naked: return None
    w = max((max(calls_l) - min(calls_s)) if calls_s else 0, (max(puts_s) - min(puts_l)) if puts_s else 0)
    return max(w + entry, 1)                                     # entry < 0 is credit
def run_opt(u, legs_fn, manage, filt):
    S = SPOT[u].c; exps = [pd.Timestamp(e) for e in monthly_expiries(u)]
    daily_rs = pd.Series(0.0, index=S.index); trades = []; margin_used = pd.Series(0.0, index=S.index)
    for i in range(1, len(exps)):
        sig_days = S.index[(S.index > exps[i-1]) & (S.index < exps[i])]
        if len(sig_days) < 3: continue
        t_sig, t0, e = sig_days[0], sig_days[1], exps[i]
        if e > S.index[-1] or not filt(u, t_sig): continue
        ch = chain(u, t0, e); ch = ch[ch.contracts > 0]
        if ch.empty or ch.iv.notna().sum() < 6: continue
        legs = legs_fn(ch)
        if not legs or any(l[1] is None for l in legs): continue
        entry = sum(q * r.px for q, r, _ in legs); F = ch.F.iloc[0]; L = lot(u, t0)
        ml = max_loss_pts(legs, entry, F)
        if ml is None: margin_lot = 0.12 * F * L; n = int(0.15 * CAP // margin_lot)               # naked: margin-limited
        elif entry > 0 and not any(q < 0 for q, _, _ in legs): margin_lot = entry * L; n = int(0.02 * CAP // margin_lot)   # long premium: 2% risk
        else: margin_lot = ml * L; n = int(0.03 * CAP // margin_lot)                                # defined risk: 3% max loss
        if n < 1: continue
        d, rec = sim_trade(u, legs, t0, e, manage)
        daily_rs = daily_rs.add(d * L * n, fill_value=0); margin_used.loc[d.index] += margin_lot * n
        rec.update(lots=n, pnl_rs=rec["pnl"] * L * n, margin=margin_lot * n, regime_up=float(TR[u][1].loc[t_sig]),
                   ivr=MET[u].iv_rank.get(t_sig, np.nan)); trades.append(rec)
    return daily_rs, pd.DataFrame(trades), margin_used
ivr = lambda u, t: MET[u].iv_rank.get(t, np.nan)
FILTERS = {"none": lambda u, t: True, "uptrend": lambda u, t: TR[u][1].loc[t] == 1, "downtrend": lambda u, t: TR[u][1].loc[t] == 0,
           "IV rank >= 0.33": lambda u, t: ivr(u, t) >= 0.33, "IV rank < 0.33": lambda u, t: ivr(u, t) < 0.33,
           "uptrend & IV rank >= 0.33": lambda u, t: TR[u][1].loc[t] == 1 and ivr(u, t) >= 0.33,
           "premium cheap (IV30 < past 21d RV)": lambda u, t: MET[u].iv30.get(t, 9) < MET[u].rv_past21.get(t, 0)}
g = lambda u: 300 if u == "NIFTY" else 700
STR = {
 "Bull put spread 25d (target/stop)": (lambda u: lambda ch: [(-1, pick(ch, "PE", .25), ch.expiry.iloc[0]), (1, strike_off(ch, "PE", pick(ch, "PE", .25), -g(u)), ch.expiry.iloc[0])], True),
 "Short strangle 16d (target/stop)": (lambda u: lambda ch: [(-1, pick(ch, "CE", .16), ch.expiry.iloc[0]), (-1, pick(ch, "PE", .16), ch.expiry.iloc[0])], True),
 "Iron condor 16d (target/stop)": (lambda u: lambda ch: [(-1, pick(ch, "CE", .16), ch.expiry.iloc[0]), (1, strike_off(ch, "CE", pick(ch, "CE", .16), g(u)), ch.expiry.iloc[0]),
                                    (-1, pick(ch, "PE", .16), ch.expiry.iloc[0]), (1, strike_off(ch, "PE", pick(ch, "PE", .16), -g(u)), ch.expiry.iloc[0])], True),
 "Long ATM call": (lambda u: lambda ch: [(1, atm(ch, "CE"), ch.expiry.iloc[0])], False),
 "Long straddle ATM": (lambda u: lambda ch: [(1, atm(ch, "CE"), ch.expiry.iloc[0]), (1, atm(ch, "PE"), ch.expiry.iloc[0])], False),
}
def strike_off(ch, typ, ref, pts):
    c = ch[ch.type == typ]
    if c.empty or ref is None: return None
    return c.iloc[(c.strike - (ref.strike + pts)).abs().argsort().iloc[0]]

# ---------------- metrics
def metrics(daily_rs, trades=None, margin=None, cap=CAP, a=None, b=None):
    r = daily_rs / cap
    if a is not None: r = r[(r.index >= a) & (r.index <= b)]
    r = r[r.index >= "2016-01-01"]
    if len(r) < 50 or r.std() == 0: return {}
    e = (1 + r).cumprod(); yrs = len(r) / 252; neg = r[r < 0]
    out = dict(net_pnl_rs=round(float((r * cap).sum())), CAGR=round((e.iloc[-1] ** (1/yrs) - 1)*100, 2), Sharpe=round(r.mean()/r.std()*np.sqrt(252), 2),
               Sortino=round(r.mean()/neg.std()*np.sqrt(252), 2) if len(neg) > 5 else None, maxDD=round((e/e.cummax()-1).min()*100, 1),
               worst_day=round(r.min()*100, 2), worst_1pct_day=round(r.quantile(0.01)*100, 2))
    if trades is not None and len(trades):
        t = trades if a is None else trades[(trades.t0 >= a) & (trades.t0 <= b)]
        if len(t):
            w, l = t[t.pnl_rs > 0], t[t.pnl_rs <= 0]
            out.update(trades=len(t), win_rate=round(len(w)/len(t)*100, 1), avg_win_rs=round(w.pnl_rs.mean()) if len(w) else 0, avg_loss_rs=round(l.pnl_rs.mean()) if len(l) else 0,
                       profit_factor=round(w.pnl_rs.sum() / -l.pnl_rs.sum(), 2) if len(l) and l.pnl_rs.sum() < 0 else None, expectancy_rs=round(t.pnl_rs.mean()),
                       worst_trade_rs=round(t.pnl_rs.min()), turnover_trades_per_year=round(len(t) / max(yrs, 0.1), 1))
    if margin is not None:
        m = margin[(margin.index >= (a or "2016-01-01")) & (margin.index <= (b or "2100"))]
        out["capital_utilisation_pct"] = round(m.mean() / cap * 100, 1)
    return out

# ---------------- 1) choose each option strategy's filter on the DEVELOPMENT period only
res_opt = {}; chosen = {}; store = {}
for u in ["NIFTY", "BANKNIFTY"]:
    for sn, (fn, manage) in STR.items():
        best = None
        for fname, f in FILTERS.items():
            d, T, m = run_opt(u, fn(u), manage, f)
            if T.empty: continue
            dev = T[T.t0 <= DEV_END]
            if len(dev) < 20: continue
            sh = dev.pnl_rs.mean() / dev.pnl_rs.std() if dev.pnl_rs.std() > 0 else 0
            store[(u, sn, fname)] = (d, T, m)
            if best is None or sh > best[1]: best = (fname, sh)
        if best is None: continue
        chosen[(u, sn)] = best[0]
        for fname in ["none", best[0]]:
            d, T, m = store[(u, sn, fname)]
            res_opt[f"{u} | {sn} | filter: {fname}{' (chosen on dev)' if fname == best[0] else ''}"] = dict(
                development=metrics(d, T, m, a=pd.Timestamp("2016-01-01"), b=DEV_END), HOLDOUT=metrics(d, T, m, a=HOLD, b=pd.Timestamp("2026-12-31")))
        print(u, sn, "chosen:", best[0], round(best[1], 3), flush=True)

# ---------------- 2) futures & equity sleeves (daily returns on their own capital), carry and costs included
def fut_returns(u, mode):
    df = SPOT[u]; c = df.c; tr = pd.concat([df.h - df.l, (df.h - c.shift()).abs(), (df.l - c.shift()).abs()], axis=1).max(axis=1); atr = tr.rolling(20).mean()
    F, _ = TR[u]; pos = np.zeros(len(c)); inpos = False; peak = 0; waiting = False
    for i in range(len(c)):
        sig = F.iloc[i] == 1
        if inpos:
            peak = max(peak, c.iloc[i])
            if not sig or c.iloc[i] < peak - 3 * atr.iloc[i]: inpos = False; waiting = sig
        else:
            if not sig: waiting = False
            elif not waiting or c.iloc[i] >= c.iloc[max(0, i-20):i].max(): inpos, peak, waiting = True, c.iloc[i], False
        pos[i] = 1.0 if inpos else 0.0
    rv = np.log(c).diff().ewm(alpha=0.06).std() * np.sqrt(252)
    pos = pd.Series(pos, index=c.index) * (0.14 / rv).clip(upper=1.0) if mode == "trend" else (0.14 / rv).clip(upper=1.0)
    held = pos.shift(1).fillna(0); turn = held.diff().abs().fillna(0); dr = c.pct_change().fillna(0); dt = 1 / 252
    cost = turn * (0.0007 if MODE == "realistic" else 200 / (c * lot(u, c.index[-1])))
    return held * (dr - 0.052 * dt) + 0.06 * dt - cost, held
nf_ret, nf_held = fut_returns("NIFTY", "trend"); bn_ret, bn_held = fut_returns("BANKNIFTY", "volsize")
sys.path.insert(0, _SLR + "research/code")
from s2_common import STOCKS
Pst = pd.concat({k: v.c for k, v in STOCKS.items()}, axis=1).ffill(); RP = Pst.pct_change().fillna(0); sc = Pst.shift(21) / Pst.shift(252) - 1
on = TR["NIFTY"][0].reindex(Pst.index).ffill().fillna(0)
me = set(Pst.index[Pst.index.get_indexer(Pst.resample("ME").last().index, method="ffill")]); W = pd.DataFrame(0.0, index=Pst.index, columns=Pst.columns); pick_ = pd.Series(0.0, index=Pst.columns)
for d in Pst.index:
    if d in me:
        s_ = sc.loc[d].dropna(); pick_ = pd.Series(0.0, index=Pst.columns)
        if len(s_) >= 20: pick_[s_.nlargest(10).index] = 0.1
    W.loc[d] = pick_ * on.loc[d]
Hs = W.shift(1).fillna(0); turn = Hs.diff().abs().sum(axis=1).fillna(0); ntr = (Hs.diff().abs() > 1e-9).sum(axis=1)
mom_ret = (Hs * RP).sum(axis=1) + (1 - Hs.sum(axis=1)) * (0.06 / 252) - (turn * 0.0012 if MODE == "realistic" else ntr * 200 / (0.20 * CAP))
sleeves = {"Nifty futures: trend + 3xATR stop + vol sizing": nf_ret, "Bank Nifty futures: volatility-sized long": bn_ret, "Stock momentum top-10 (Nifty trend filter)": mom_ret}

# ---------------- 3) portfolio (weights fixed in advance): 35% Nifty futures sleeve, 20% stock momentum, 15% Bank Nifty sleeve,
#                  30% options split equally across option strategies whose DEVELOPMENT Sharpe per trade > 0 (filter chosen on dev)
opt_daily = []
for (u, sn), fname in chosen.items():
    d, T, m = store[(u, sn, fname)]; dev = T[T.t0 <= DEV_END]
    if dev.pnl_rs.mean() > 0: opt_daily.append((f"{u} {sn} [{fname}]", d))
opt_names = [n for n, _ in opt_daily]
idx = SPOT["NIFTY"].c.index; idx = idx[idx >= "2016-01-01"]
opt_ret = sum(d.reindex(idx).fillna(0) for _, d in opt_daily) / (CAP * max(1, len(opt_daily))) * len(opt_daily) if opt_daily else pd.Series(0.0, index=idx)
# option sleeves were sized on full CAP; scale to a 30% sleeve shared equally
opt_ret = (sum(d.reindex(idx).fillna(0) / CAP for _, d in opt_daily) / max(1, len(opt_daily))) if opt_daily else pd.Series(0.0, index=idx)
port = 0.35 * nf_ret.reindex(idx).fillna(0) + 0.20 * mom_ret.reindex(idx).fillna(0) + 0.15 * bn_ret.reindex(idx).fillna(0) + 0.30 * (opt_ret + 0.06 / 252)
# ---------------- 4) baselines
nr = SPOT["NIFTY"].c.pct_change().fillna(0)
base = {"Passive: Nifty index ETF buy & hold": nr, "Passive: 50% Nifty / 50% cash": 0.5 * nr + 0.5 * 0.06 / 252,
        "Directional: always-long Nifty futures 1x": nr - 0.052 / 252 + 0.06 / 252}
for nm, (u, sn, fname) in {"Volatility: unconditional Nifty short strangle (target/stop)": ("NIFTY", "Short strangle 16d (target/stop)", "none"),
                           "Volatility: unconditional Nifty long straddle": ("NIFTY", "Long straddle ATM", "none"),
                           "Directional options: unconditional Nifty long ATM call": ("NIFTY", "Long ATM call", "none")}.items():
    if (u, sn, fname) in store: base[nm] = store[(u, sn, fname)][0] / CAP
def rep(r):
    return dict(development=metrics(r * CAP, a=pd.Timestamp("2016-01-01"), b=DEV_END), HOLDOUT=metrics(r * CAP, a=HOLD, b=pd.Timestamp("2026-12-31")),
                full_2016_26=metrics(r * CAP))
OUT = {"mode": MODE, "capital_rs": CAP, "options": res_opt, "chosen_filters_on_dev": {f"{u} | {sn}": f for (u, sn), f in chosen.items()},
       "options_in_portfolio": opt_names,
       "sleeves": {k: rep(v.reindex(idx).fillna(0)) for k, v in sleeves.items()},
       "PORTFOLIO (35% Nifty fut, 20% momentum, 15% BankNifty fut, 30% options)": rep(port), "baselines": {k: rep(v.reindex(idx).fillna(0)) for k, v in base.items()}}
# regimes & stability for the portfolio
up = TR["NIFTY"][1].reindex(idx); vix = VIX.reindex(idx).ffill()
OUT["portfolio_by_regime"] = {lab: dict(days=int(m.sum()), ann_ret=round(port[m].mean()*252*100, 2), ann_vol=round(port[m].std()*np.sqrt(252)*100, 2))
    for lab, m in [("Nifty uptrend", up == 1), ("Nifty downtrend", up == 0), ("India VIX < 13", vix < 13), ("VIX 13-20", (vix >= 13) & (vix < 20)), ("VIX >= 20", vix >= 20)]}
OUT["portfolio_by_year"] = {str(y): round(((1 + g).prod() - 1)*100, 1) for y, g in port.groupby(port.index.year)}
OUT["nifty_by_year"] = {str(y): round(((1 + g).prod() - 1)*100, 1) for y, g in nr.reindex(idx).groupby(idx.year)}
json.dump(OUT, open(_SLR + f"research/results/results_s7_{MODE}.json", "w"), indent=1, default=str)
pd.DataFrame({"portfolio": port, "nifty": nr.reindex(idx)}).to_csv(_SLR + f"research/results/s7_daily_{MODE}.csv")
print(json.dumps({k: v for k, v in OUT.items() if k != "options"}, indent=1, default=str))
