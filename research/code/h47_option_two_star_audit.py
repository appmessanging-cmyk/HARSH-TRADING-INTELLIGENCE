"""H-2026-11-30-47: audit of NEW 2-star long-call candidates (stock calls up to 90 days, bought when India VIX is high) from H-44.
Pass rules fixed before running (old star rule, weaker period): A recount from the trade file matches the table within 1.5 pts;
B still 2-star when every entry costs 10% MORE than the model price; C beats the same call bought on any day by 5+ win points;
D at least 8 separate episodes; E NSE lists a ~90-day call near the strike with a live ask today. Existing strategies are not re-added."""
import os as _os, sys, json, numpy as np, pandas as pd
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
sys.path.insert(0, _SLR + "system"); import data_fo, common, m9_pattern_scanner as m9
t = pd.read_parquet("/home/user/strategy-lab/research/results/h17_long_option_trades.parquet"); t["date"] = pd.to_datetime(t.date)
O = pd.read_csv(_SLR + "research/results/h44_long_options_65.csv")
O = O[(O.und != "NIFTY") & (O.und != "BANKNIFTY") & (O.und != "TCS")].sort_values("pf", ascending=False).groupby("und").head(1)
def st(x):
    x = np.asarray(x); w = x[x > 0]; l = x[x <= 0]
    return dict(win=(x > 0).mean() * 100, rr=w.mean() / -l.mean() if len(l) and len(w) else np.inf, pf=w.sum() / -l.sum() if len(l) else np.inf, n=len(x))
two = lambda m: (m["win"] >= 80 and m["rr"] >= 3 and m["pf"] >= 3) or (m["rr"] >= 1.5 and m["pf"] >= 2)
cond_f = {"VIX>25": lambda d: d.vix > 25, "VIX>20": lambda d: d.vix > 20, "DD<=-15%": lambda d: d.nifty_dd <= -0.15, "DD<=-10%": lambda d: d.nifty_dd <= -0.10, "below 200DMA": lambda d: d.nifty_up200 == False}
K = m9.keys(); out = {}
for r in O.itertuples():
    g = t[(t.und == r.und) & (t.days == r.days) & np.isclose(t.mny, float(r.strike.strip("%")) / 100)].copy()
    s = g[cond_f[r.cond](g)]
    def weak(x, mult=1.0):
        v = ((1 + x.ret) / mult - 1) * 100; a = st(v[x.date < "2016"]); b = st(v[x.date >= "2016"]); al = st(v)
        return dict(win=min(a["win"], b["win"]), rr=al["rr"], pf=al["pf"], n=al["n"])
    rec, hard, base = weak(s), weak(s, 1.10), weak(g)
    dts = np.sort(s.date.values); ep = 1 + int((np.diff(dts).astype("timedelta64[D]").astype(int) > 90).sum())
    live = None
    try:
        ex = sorted(data_fo.live_expiries(r.und)); e = max(ex) if ex else None
        ch = data_fo.live_chain(r.und, e) if e else pd.DataFrame()
        if len(ch):
            S = float(ch.S.iloc[0]); c = ch[(ch.type == "CE") & ch.ask.notna() & (ch.ask > 0)]
            if len(c):
                q = c.iloc[(c.strike - S * 0.8).abs().argmin()]
                if abs(q.strike / S - 0.8) <= 0.05: live = dict(contract=f"{r.und} {e} {q.strike:.0f} CE", ask=float(q.ask), bid=float(q.bid) if q.bid == q.bid else None, spread_pct=float(q.spread_pct) if q.spread_pct == q.spread_pct else None)
    except Exception as e_: live = dict(error=str(e_)[:80])
    chk = dict(A_recount=abs(rec["win"] - r.wmin) <= 1.5, B_2star_10pct_worse=two(hard), C_beats_any_day=rec["win"] >= base["win"] + 5, D_8_episodes=ep >= 8, E_live_contract=bool(live and live.get("ask")))
    out[r.und] = dict(rule=f"BUY {r.und} CALL strike {r.strike} of spot, ~{r.days} days, when {r.cond}", recount=rec, table_win=r.wmin, hard=hard, any_day=base, episodes=ep, live=live, checks=chk, passed=all(chk.values()))
json.dump(out, open(_SLR + "research/results/results_h47_option_two_star_audit.json", "w"), indent=1, default=float)
for k, v in out.items(): print(("PASS " if v["passed"] else "FAIL ") + v["rule"], "| win", round(v["recount"]["win"], 1), "rr", round(v["recount"]["rr"], 2), "| 10%:", round(v["hard"]["win"], 1), round(v["hard"]["rr"], 2), round(v["hard"]["pf"], 1), "| any-day", round(v["any_day"]["win"], 1), "| ep", v["episodes"], "| live", (v["live"] or {}).get("contract"), (v["live"] or {}).get("spread_pct"), [c for c, ok in v["checks"].items() if not ok])
