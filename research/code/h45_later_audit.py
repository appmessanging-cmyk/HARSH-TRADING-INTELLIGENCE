"""H-2026-11-30-45: audit of the 'Later' strategies before they enter the system (user request). Pass rules, fixed before running:
 A. independent recount from the trade-level option model file (h17) matches the summary table (h38) within 1.5 win points;
 B. still 3-star on the user's table rule (win >= 80% in the weaker period, R:R >= 3, profit/loss >= 3) when every entry costs 10% MORE than the model price;
 C. beats buying the same call on any day by at least 5 win points (weaker period);
 D. at least 8 separate episodes (entries more than 60 sessions apart start a new episode);
 E. NSE lists a contract today near the required expiry and strike with a live ask (Upstox option chain).
Writes research/results/results_h45_later_audit.json."""
import os as _os, sys, json, numpy as np, pandas as pd
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
sys.path.insert(0, _SLR + "research/code"); sys.path.insert(0, _SLR + "system")
LAB = "/home/user/strategy-lab/research/results/"
t = pd.read_parquet(LAB + "h17_long_option_trades.parquet"); t["date"] = pd.to_datetime(t.date); t = t[(t.und == "NIFTY") & (t.type == "CALL")]
C = pd.read_csv(_SLR + "research/results/h38_long_buy_pf3.csv")
CAND = {"L1": (1250, 0.8, "VIX>20", lambda d: d.vix > 20), "L2": (500, 0.8, "VIX>25", lambda d: d.vix > 25), "L3": (365, 0.9, "VIX>25", lambda d: d.vix > 25),
        "L4": (1250, 0.8, "DD<=-10%", lambda d: d.nifty_dd <= -0.10), "L5": (1250, 0.8, "below 200DMA", lambda d: d.nifty_up200 == False)}
def st(x):
    x = np.asarray(x); w = x[x > 0]; l = x[x <= 0]
    return dict(n=len(x), win=float((x > 0).mean() * 100), rr=float(w.mean() / -l.mean()) if len(l) else float("inf"), pf=float(w.sum() / -l.sum()) if len(l) else float("inf"))
def weak(x):
    a, b = st(x[x.date < "2016"].r), st(x[x.date >= "2016"].r); al = st(x.r)
    return dict(win=min(a["win"], b["win"]), rr=al["rr"], pf=al["pf"], n=al["n"], win_pre2016=a["win"], win_2016on=b["win"])
import m10_rulebook, common
out = {}
for k, (d, m, cond, f) in CAND.items():
    g = t[(t.days == d) & (np.isclose(t.mny, m))].copy(); g["r"] = g.ret * 100
    s = g[f(g)]; base = weak(g); rule = weak(s)
    ref = C[(C.und == "NIFTY") & (C.days == d) & (C.strike == f"{int(m * 100)}%") & (C.cond == cond)].iloc[0]
    s10 = s.copy(); s10["r"] = ((1 + s.ret) / 1.10 - 1) * 100; r10 = weak(s10)
    dts = s.date.sort_values().values; ep = 1 + int((np.diff(dts).astype("timedelta64[D]").astype(int) > 90).sum()) if len(dts) else 0
    live = m10_rulebook._contract("NIFTY", d, m, True, 0.17, (6, 12) if d >= 1000 else None)
    A_ = abs(rule["win"] - min(ref.win_pre2016, ref.win_2016on)) <= 1.5
    B_ = r10["win"] >= 80 and r10["rr"] >= 3 and r10["pf"] >= 3
    C_ = rule["win"] >= base["win"] + 5
    D_ = ep >= 8
    E_ = isinstance(live, dict) and not live.get("error") and live.get("ask")
    out[k] = dict(rule=f"BUY NIFTY CALL strike {int(m*100)}% of spot, ~{d} days, when {cond}", recount=rule, table_win=round(float(min(ref.win_pre2016, ref.win_2016on)), 1),
                  price_10pct_worse=r10, any_day=base, episodes=ep, worst_pct=round(float(s.r.min()), 1), live_contract=live,
                  checks=dict(A_recount_matches=bool(A_), B_3star_at_10pct_worse_price=bool(B_), C_beats_any_day=bool(C_), D_8plus_episodes=bool(D_), E_listed_contract_with_ask=bool(E_)),
                  passed=bool(A_ and B_ and C_ and D_ and E_))
json.dump(out, open(_SLR + "research/results/results_h45_later_audit.json", "w"), indent=1, default=str)
for k, v in out.items():
    print(k, v["rule"], "| win", round(v["recount"]["win"], 1), "(table", v["table_win"], ") rr", round(v["recount"]["rr"], 1), "pf", round(v["recount"]["pf"], 1), "| 10% worse:", round(v["price_10pct_worse"]["win"], 1), round(v["price_10pct_worse"]["rr"], 1), round(v["price_10pct_worse"]["pf"], 1),
          "| any-day", round(v["any_day"]["win"], 1), "| episodes", v["episodes"], "| live", (v["live_contract"] or {}).get("contract"), (v["live_contract"] or {}).get("ask"), (v["live_contract"] or {}).get("spread_pct"), "|", "PASS" if v["passed"] else "FAIL", v["checks"])
