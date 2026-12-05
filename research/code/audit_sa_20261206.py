"""Deep audit of the forward (paper) system, 27-Nov-2026 .. 5-Dec-2026, following the SA framework (SA 300 planning, SA 315 risks,
SA 320 materiality, SA 520 analytical procedures, SA 530 sampling). Read-only on the ledger; prices re-checked against Upstox.
Writes research/results/audit_sa_20261206.json (all evidence) - the report is research/archive/AUDIT_SA_2026-12-06.md."""
import os as _os, sys, json, gzip, random, urllib.parse, subprocess
import numpy as np, pandas as pd
ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../..")) + "/"
sys.path.insert(0, ROOT + "system"); sys.path.insert(0, ROOT + "research/code")
import common, ledger, guard
guard.assert_forward_only("2026-11-27", purpose="audit of the forward record")
IST = lambda u: pd.Timestamp(u).tz_convert("Asia/Kolkata")
OUT = {}
runs = ledger.read("strategy_runs"); trades = ledger.read("paper_trades"); exits = ledger.read("paper_exits"); skips = ledger.read("paper_skips"); sigs = ledger.read("strategy_signals")
OUT["populations"] = dict(strategy_runs=len(runs), strategy_signals=len(sigs), paper_trades=len(trades), paper_exits=len(exits), paper_skips=len(skips))
N = common.load_daily("NIFTY", allow_provisional=False).c; B = common.load_daily("BANKNIFTY", allow_provisional=False).c
V = pd.read_csv(common.DATA + "VIX.csv", parse_dates=["t"]).set_index("t").c
days = sorted({str(IST(m["recorded_at_utc"]).date()) for m in runs if IST(m["recorded_at_utc"]).weekday() < 5 and str(IST(m["recorded_at_utc"]).date()) >= "2026-11-27"})

# ---------- P1 SA 530 attribute sampling (test of control "each run decides on the right data")
def expected_date(t):
    d = pd.Timestamp(t.date()); ck = common.cas(t.date())["close_known"]
    if d.weekday() >= 5: return d - pd.offsets.BDay(1) if d.weekday() == 5 else d - pd.offsets.BDay(1)     # weekend: the last weekday
    return d if (t.hour, t.minute) >= ck else d - pd.offsets.BDay(1)
pop = [m for m in runs if str(IST(m["recorded_at_utc"]).date()) >= "2026-11-27"]
closing = [m for m in pop if (lambda t: t.weekday() < 5 and (t.hour, t.minute) >= common.cas(t.date())["close_known"] and t.hour < 17)(IST(m["recorded_at_utc"]))]
other = [m for m in pop if m not in closing]
rng = random.Random(530); sample = closing + rng.sample(other, min(20, len(other)))     # 100% of closing runs (key items) + random 20 others
dev = []
for m in sample:
    t = IST(m["recorded_at_utc"]); dd = str((m.get("data_snapshot") or {}).get("data_date")); ex = str(expected_date(t).date())
    if dd != ex: dev.append(dict(run=str(t)[:16], data_date=dd, expected=ex, closing=m in closing))
from scipy.stats import beta
k_key = sum(1 for x in dev if x["closing"]); k_rnd = sum(1 for x in dev if not x["closing"]); n_rnd = len(sample) - len(closing)
other_all = sum(1 for m in other if str((m.get("data_snapshot") or {}).get("data_date")) != str(expected_date(IST(m["recorded_at_utc"])).date()))
OUT["P1_sampling_runs"] = dict(population=len(pop), seed=530,
    key_items=dict(tested=len(closing), method="100% (closing runs decide entries)", deviations=k_key, actual_rate_pct=round(k_key / len(closing) * 100, 1)),
    random_sample=dict(population=len(other), tested=n_rnd, deviations=k_rnd, upper_deviation_limit_95_pct=round(float(beta.ppf(0.95, k_rnd + 1, n_rnd - k_rnd)) * 100, 1)),
    other_runs_100pct_check=dict(tested=len(other), deviations=other_all), deviations_list=dev)

# ---------- P2 re-performance of rule conditions on the official close (index rules with deterministic inputs)
def tuesdays(d0, n=10):
    d = pd.Timestamp(d0) + pd.Timedelta(days=1); out = []
    while len(out) < n:
        if d.weekday() == 1: out.append(d)
        d += pd.Timedelta(days=1)
    return out
def monthly(d0):
    T = tuesdays(d0, 12); return sorted({max(x for x in T if x.month == m.month and x.year == m.year) for m in T})
rep = []
for d in days:
    D = pd.Timestamp(d)
    if D not in N.index or D not in B.index: continue
    i, j = N.index.get_loc(D), B.index.get_loc(D)
    ch = N.iloc[i] / N.iloc[i - 1] - 1; bch = B.iloc[j] / B.iloc[j - 1] - 1; vx = float(V.asof(D)); green = ch > 0; bg = bch > 0
    wk = tuesdays(D, 4); ses = {x: int(np.busday_count(D.date(), x.date())) for x in wk}
    wk_at = lambda k: any(v == k for v in ses.values())
    b = B.iloc[: j + 1]; dd20 = float(b.iloc[-1] / b.iloc[-20:].max() - 1) * 100; rv20 = float(np.log(b).diff().iloc[-20:].std() * np.sqrt(252) * 100); m50 = bool(b.iloc[-1] > b.rolling(50).mean().iloc[-1])
    mon = [x for x in monthly(D) if x > D]; mk = int(np.busday_count(D.date(), mon[0].date())) if mon else None
    expect = {"SELL-80 #1": green and wk_at(3), "SELL-80 #2": ch >= 0.008 and wk_at(3), "SELL-80 #3": ch >= 0.008 and wk_at(3), "SELL-80 #4": green and vx < 16 and wk_at(7),
              "I7": ch >= 0.008, "I8": ch >= 0.008, "I9": ch >= 0.008 or 0.01 <= bch < 0.015, "I10": wk_at(7),
              "SELL-80 #5": dd20 > -3 and bg and mk == 3, "SELL-80 #6": vx < 16 and bg and mk == 5, "SELL-80 #7": rv20 < 15 and bg and mk == 7, "SELL-80 #8": vx < 18 and m50 and mk == 5}
    cr = [m for m in runs if str(IST(m["recorded_at_utc"]).date()) == d and str((m.get("data_snapshot") or {}).get("data_date")) == d]
    got = {}
    for m in cr:
        for x in m.get("statuses") or []:
            a_, s_ = x.split("=", 1); got[a_] = s_
    for rid, e in expect.items():
        g = got.get(rid)
        rep.append(dict(day=d, rule=rid, expected="FIRES" if e else "not firing", system=g or "no close run on today's data", nifty_chg=round(ch * 100, 2), bn_chg=round(bch * 100, 2), vix=vx,
                        match=(g == "FIRES") == bool(e) if g else None, note="rule logic before the 5-Dec fix used 6-8 sessions for I10" if rid == "I10" else ""))
R2 = pd.DataFrame(rep)
OUT["P2_reperformance"] = dict(rows=len(R2), compared=int(R2.match.notna().sum()), matches=int((R2.match == True).sum()), mismatches=R2[R2.match == False].to_dict("records"),
                               no_close_run=sorted(set(R2[R2.match.isna()].day)), fires_expected=R2[R2.expected == "FIRES"][["day", "rule", "system"]].to_dict("records"))

# ---------- P3 100% of trades: entry price inside the minute's range, qty = lot, side-correct target/stop, exit arithmetic
def mins(key, day):
    r = (json.loads(common.curl(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key, safe='')}/minutes/1/{day}/{day}") or "{}").get("data") or {}).get("candles") or []
    D_ = pd.DataFrame([x[:5] for x in r], columns=["t", "o", "h", "l", "c"]);
    if len(D_): D_["t"] = pd.to_datetime(D_.t).dt.tz_convert("Asia/Kolkata")
    return D_
lots = {"NIFTY": 65, "BANKNIFTY": 30}
P3 = []; ex_by = {}
for e in exits: ex_by[e["trade_hash"]] = e
for t in trades:
    et = pd.Timestamp(t["entry_time"]); M = mins(t["instrument_key"], str(et.date())); mm = M[M.t == et.floor("min")] if len(M) else M
    inside = bool(len(mm) and float(mm.l.iloc[0]) - 0.05 <= t["entry"] <= float(mm.h.iloc[0]) + 0.05)
    u = t["symbol"].split()[0]; lot_ok = t["qty"] == lots.get(u, t["qty"])
    side_ok = True
    if t.get("target") is not None and t.get("stop") is not None:
        side_ok = (t["target"] > t["entry"] > t["stop"]) if t["side"] == "BUY" else (t["target"] < t["entry"] < t["stop"])
    e = ex_by.get(t["hash"]); pnl_ok = None
    if e and not e.get("void"):
        sg = 1 if t["side"] == "BUY" else -1; pnl_ok = abs(round((e["exit"] - t["entry"]) * sg * t["qty"] - 200) - e["pnl_rs"]) <= 1
    P3.append(dict(id=t["id"], symbol=t["symbol"], entry_time=str(et)[:16], entry=t["entry"], minute_low=float(mm.l.iloc[0]) if len(mm) else None, minute_high=float(mm.h.iloc[0]) if len(mm) else None,
                   price_inside_minute=inside, qty=t["qty"], lot_ok=lot_ok, target_stop_side_ok=side_ok, exit=(e or {}).get("exit"), pnl_rs=(e or {}).get("pnl_rs"), pnl_arithmetic_ok=pnl_ok,
                   manual=bool(t.get("manual")), reconstructed=bool(t.get("reconstructed"))))
OUT["P3_trades_100pct"] = P3

# ---------- P4 SA 520 analytical procedures
hist = N.loc["2016-01-01":"2026-11-26"]; r = hist.pct_change().dropna()
exp_up08 = float((r >= 0.008).mean()); fwd = N.loc["2026-11-27":].pct_change().dropna() if len(N.loc["2026-11-26":]) > 1 else pd.Series(dtype=float)
i10_days = [x for x in R2[(R2.rule == "I10")].to_dict("records") if x["system"] == "FIRES"]
runs_per_day = {d: sum(1 for m in runs if str(IST(m["recorded_at_utc"]).date()) == d) for d in days}
snap = [dict(run=str(IST(m["recorded_at_utc"]))[:16], nifty=(m.get("data_snapshot") or {}).get("nifty"), data_date=(m.get("data_snapshot") or {}).get("data_date")) for m in runs
        if str(IST(m["recorded_at_utc"]).date()) >= "2026-11-27" and (lambda t: (t.hour, t.minute) >= (15, 30) and t.hour < 17)(IST(m["recorded_at_utc"]))]
prov = []
for x in snap:
    d_ = pd.Timestamp(str(x["data_date"])) if x["data_date"] else None
    if d_ is not None and d_ in N.index and x["nifty"]: prov.append(dict(x, official=float(N.loc[d_]), diff_pct=round((x["nifty"] / float(N.loc[d_]) - 1) * 100, 3)))
OUT["P4_analytics"] = dict(
    expected_plus080_days_pct=round(exp_up08 * 100, 1), observed_plus080_days=int((fwd >= 0.008).sum()), forward_sessions=int(len(fwd)),
    i10_expected_fires_per_week=1, i10_system_fire_days=[x["day"] for x in i10_days],
    runs_per_day=runs_per_day, expected_runs_per_day="11 (7 hourly + 3:31 + 3:41 + EOD + nightly)",
    closing_snapshot_vs_official=prov)

# ---------- P5 100% of skips: chain consistency
corr_of = {x["hash"]: x.get("corrects") for x in skips if x.get("corrects")}          # correction line -> original skip
corr = set(corr_of.values()); rein = {x.get("reinstates") for x in skips if x.get("reinstates")}    # reinstate line -> correction line
undone = {corr_of[h] for h in rein if h in corr_of}                                           # originals whose correction was reinstated
live = [x for x in skips if not x.get("corrects") and not x.get("reinstates") and (x["hash"] not in corr or x["hash"] in undone)]
OUT["P5_skips_100pct"] = dict(total=len(skips), corrections=len(corr), reinstatements=len(rein), live_valid_skips=len(live),
                              live_by_day={d: sum(1 for x in live if x["date"] == d) for d in sorted({x["date"] for x in live})})

# ---------- P6 walkthroughs
def trace(i, d):
    t = next((x for x in trades if x["id"] == i and x["entry_date"] == d), None)
    if not t: return None
    e = ex_by.get(t["hash"]); sig = [s for s in sigs if s["id"] == i and str(IST(s["recorded_at_utc"]).date()) == d]
    return dict(signal_records=[dict(at=str(IST(s["recorded_at_utc"]))[:16], status=s.get("status")) for s in sig], entry=dict(time=t["entry_time"][:16], price=t["entry"], basis=t.get("entry_basis"), target=t.get("target"), stop=t.get("stop")),
                exit=dict(time=str(e["exit_time"])[:16], price=e["exit"], reason=e["reason"], pnl=e["pnl_rs"]) if e else "open", ledger_hash=t["hash"][:12])
OUT["P6_walkthroughs"] = {"I9 30-Nov": trace("I9", "2026-11-30"), "S-HCLTECH 4-Dec": trace("S-HCLTECH", "2026-12-04"), "I7 30-Nov": trace("I7", "2026-11-30")}

# ---------- P7 IT general controls
v = ledger.verify(); git = subprocess.run(["git", "-C", ROOT, "log", "--since=2026-11-27", "--oneline"], capture_output=True, text=True).stdout.splitlines()
sec = subprocess.run(["git", "-C", ROOT, "grep", "-nE", "eyJ[a-zA-Z0-9_-]{20,}|sk-ant-|BEGIN (RSA|OPENSSH) PRIVATE", "--", ".", ":!*.parquet", ":!*.gz"], capture_output=True, text=True).stdout.splitlines()
OUT["P7_itgc"] = dict(ledger_chains_intact=all(x["chain_intact"] for x in v.values()), commits_in_period=len(git), possible_secrets_in_repo=len(sec))
json.dump(OUT, open(ROOT + "research/results/audit_sa_20261206.json", "w"), indent=1, default=str)
print(json.dumps({k: (v if k in ("populations", "P1_sampling_runs", "P5_skips_100pct", "P7_itgc") else "...") for k, v in OUT.items()}, indent=1, default=str)[:3000])
print("P2 mismatches:", OUT["P2_reperformance"]["mismatches"]); print("P2 no close run:", OUT["P2_reperformance"]["no_close_run"])
print("P3:", [(x["id"], x["entry_time"], x["price_inside_minute"], x["lot_ok"], x["target_stop_side_ok"], x["pnl_arithmetic_ok"]) for x in P3])
print("P4:", {k: v for k, v in OUT["P4_analytics"].items() if k != "closing_snapshot_vs_official"}); print([x for x in OUT["P4_analytics"]["closing_snapshot_vs_official"] if abs(x["diff_pct"]) > 0.05])
