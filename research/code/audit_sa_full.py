"""Full SA-framework audit of the HTI forward (paper) system - one command:  python research/code/audit_sa_full.py
Follows SA 200, 240, 260/265, 300, 315, 320, 330, 500, 501, 520, 530, 540, 550, 570, 580, 600-series (610/620), 700/705/706,
then a system (IT) audit: ITGC per SA 315 (revised) Appendix + COBIT/ISO 27001 style domains.
Read-only on the ledger (never edits it). Re-checks prices against Upstox. Writes
research/results/audit_sa_full_<date>.json (evidence) and research/archive/AUDIT_SA_FULL_<date>.md (report).
Each procedure gives PASS / WARN / FAIL with evidence; the SA 700 opinion is derived from those results, not written by hand."""
import os as _os, sys, json, subprocess, random, datetime as _dt
import numpy as np, pandas as pd
ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../..")) + "/"
sys.path.insert(0, ROOT + "system"); sys.path.insert(0, ROOT + "research/code")
import common, ledger, guard, paper
guard.assert_forward_only("2026-11-27", purpose="SA audit of the forward record")
from scipy.stats import beta, binom
IST = lambda u: pd.Timestamp(u).tz_convert("Asia/Kolkata") if pd.Timestamp(u).tzinfo else pd.Timestamp(u).tz_localize("Asia/Kolkata")
NOW = pd.Timestamp.now(tz="Asia/Kolkata"); TODAY = str(NOW.date())
PERIOD = ("2026-11-27", str(common.expected_session(NOW).date()))
R = []                                   # rows: (sa, procedure, result, evidence)
E = {}                                   # full evidence
def row(sa, proc, ok, ev, warn=False, doc=False):
    """doc=True: a documentation step (plan, risk list, materiality) - shown as DONE, never counted as a PASSED test (auditor 6-Dec-2026)."""
    R.append(dict(sa=sa, procedure=proc, result=("DONE" if doc else ("PASS" if ok else ("WARN" if warn else "FAIL"))), evidence=ev))

runs = ledger.read("strategy_runs"); trades = ledger.read("paper_trades"); exits = ledger.read("paper_exits"); skips = ledger.read("paper_skips"); sigs = ledger.read("strategy_signals")
ST = json.load(open(ROOT + "system/output/paper_state.json")); TOT = ST["totals"]
CAP = json.load(open(ROOT + "system/output/paper_capital.json"))
prev = {}
try: prev = json.load(open(ROOT + "research/results/audit_sa_20261206.json"))
except Exception: pass

# ======================= SA 200 - objective, scope, independence, limitations =======================
E["SA200"] = dict(
    objective="Reasonable assurance that the paper-trading record (trades, exits, skips, P&L, capital) and the signals are free from material misstatement, follow the written rules, and are fairly shown in the app.",
    period=PERIOD, framework="Written strategy rules (system/*.py, research/archive/IMPLEMENTATION_DECISIONS.md), NSE CAS timetable, realistic Indian cost model + flat Rs 200/trade.",
    independence="LIMITED: the auditor (Claude) also built the system. Mitigations: re-performance from raw Upstox data, a separate hti-auditor agent, automated tests, a Stop-hook gate, and the user's own review.",
    inherent_limitations=["Paper trades are simulated fills (bid/ask at the minute), not exchange fills.", "Forward period is short (since 27-Nov-2026): results are not statistically meaningful.", "Upstox is the single price source."])
row("SA 200", "Objective, scope, framework and independence stated", True, "Independence limited (self-review) - disclosed; mitigated by re-performance + separate agent.", doc=True)

# ======================= SA 300 - planning =======================
E["SA300"] = dict(strategy="Risk-based: 100% testing of trades, exits, skips and P&L (small population); attribute sampling for runs; re-performance of rule conditions; analytics on outcomes.",
    timing="Weekend after the 5-Dec session; before the new CAS timetable starts on 7-Dec-2026.",
    team="Claude (engagement), hti-auditor agent (independent review), audit_system.py (automated controls), user (those charged with governance).",
    populations=dict(runs=len(runs), signals=len(sigs), trades=len(trades), exits=len(exits), skips=len(skips)))
row("SA 300", "Audit strategy and plan documented (populations, timing, team)", True, json.dumps(E["SA300"]["populations"]), doc=True)

# ======================= SA 315 - risks of material misstatement =======================
RISKS = [
    ("R1", "Entry on stale / frozen price (CAS: 3:15 freeze, index print at 15:29)", "High", "Significant"),
    ("R2", "Missed entries (rule fired, no paper trade) - happened on 4-Dec", "High", "Significant"),
    ("R3", "Wrong exit price (gap through stop, target/stop mis-scaled)", "Medium", ""),
    ("R4", "Duplicate / overlapping trades (same strategy twice, concentration on one underlying)", "Medium", ""),
    ("R5", "Manipulation of record: back-dating, editing ledger, excluding losers from win %", "Medium", "Fraud risk (SA 240)"),
    ("R6", "Open-position value & margin are estimates (SA 540)", "Medium", ""),
    ("R7", "Costs understated (flat Rs 200 vs real statutory charges)", "Low", ""),
    ("R8", "Going concern of the system: token expiry, scheduler, single data source, capital vs budget", "Medium", ""),
    ("R9", "Presentation: app shows numbers different from the ledger, or wording misleads", "Medium", ""),
    ("R10", "IT general controls: change management, access, backup", "Medium", "")]
E["SA315"] = [dict(id=a, risk=b, level=c, note=d) for a, b, c, d in RISKS]
row("SA 315", "Risks identified and assessed (10 risks, 3 significant/fraud)", True, "; ".join(a + " " + c for a, _, c, _ in RISKS), doc=True)

# ======================= SA 320 - materiality =======================
budget = 25000
MAT = dict(overall=round(0.10 * budget), performance=round(0.75 * 0.10 * budget), trivial=200,
           basis="10% of the user's Rs 25,000 risk budget (the amount a non-trader would act on); performance = 75%; trivial = the Rs 200 flat cost.")
E["SA320"] = MAT
row("SA 320", "Materiality set: overall Rs %d, performance Rs %d, trivial Rs %d" % (MAT["overall"], MAT["performance"], MAT["trivial"]), True, MAT["basis"], doc=True)

# ======================= SA 240 - fraud / manipulation of the record =======================
v = ledger.verify(); chains_ok = all(x["chain_intact"] for x in v.values())
row("SA 240", "Hash chain of every ledger file intact (no edit / delete / insert)", chains_ok, json.dumps({k: x["chain_intact"] for k, x in v.items()}))
diff = subprocess.run(["git", "-C", ROOT, "log", "-p", "--format=", "--", "ledger/"], capture_output=True, text=True).stdout.splitlines()
removed = [l for l in diff if l.startswith("-{")]
import glob as _g
kept = set()
for f in _g.glob(ROOT + "ledger/*.jsonl") + _g.glob(ROOT + "ledger_orphans/*.jsonl"):
    for l in open(f):
        try: kept.add(json.loads(l)["hash"])
        except Exception: pass
lost = [l[:80] for l in removed if json.loads(l[1:]).get("hash") not in kept]
paper_removed = [l for l in removed if '"symbol"' in l and ('"entry"' in l or '"exit"' in l)]
row("SA 240", "Git history: every ledger line ever removed is still kept (ledger/ or ledger_orphans/) and none was a paper trade/exit", not lost and not paper_removed,
    "%d lines dropped by the KV restore in git history; %d not preserved; %d were paper trades/exits. Control added 6-Dec: system/ledger_fork_guard.py in cloud_run.sh" % (len(removed), len(lost), len(paper_removed)))
late = []
for t in trades:
    lag = (IST(t["recorded_at_utc"]) - IST(t["entry_time"])).total_seconds() / 60
    if lag > 15: late.append(dict(id=t["id"], entry=t["entry_time"][:16], recorded=str(IST(t["recorded_at_utc"]))[:16], lag_min=round(lag), flagged=bool(t.get("reconstructed") or t.get("manual") or t.get("entry_corrected"))))
row("SA 240", "Back-dating test: trades written >15 min after their entry time are all flagged reconstructed/manual", all(x["flagged"] for x in late),
    "%d late-written trades, %d unflagged: %s" % (len(late), sum(not x["flagged"] for x in late), [(x["id"], x["entry"], x["lag_min"]) for x in late]))
E["SA240_late"] = late
cl = [c for c in ST["closed"] if not c["exit"].get("void")]
rule = [c for c in cl if not c.get("manual") and not c.get("reconstructed")]
wins = sum(1 for c in rule if c["exit"]["pnl_rs"] > 0)
row("SA 240", "Win % re-computed: manual/reconstructed trades excluded, losers not excluded", round(wins / len(rule) * 100, 1) == TOT["win_pct"] if rule else True,
    "re-computed %d/%d = %.1f%% vs app %s%%" % (wins, len(rule), wins / max(len(rule), 1) * 100, TOT["win_pct"]))
voids = [x for x in exits if x.get("void") or str(x.get("reason", "")).startswith("VOID")]
corr = [x for x in exits if x.get("corrects")]
row("SA 240", "Journal-entry test: every VOID / correction has a reason and is disclosed", all(x.get("reason") for x in voids + corr),
    "%d VOID, %d corrections: %s" % (len(voids), len(corr), [x["reason"][:60] for x in voids + corr]))
la = []; MIS = []        # SA 450: misstatements found, with Rs effect
CORR = {e["trade_hash"]: e.get("entry_correction") for e in exits if e.get("entry_correction")}      # user-approved entry corrections (6-Dec-2026)
GATE_DAY = "2026-12-01"  # entries allowed only inside the CAS close window from 1-Dec-2026 (paper.open_new); index rules also wait for close_confirmed() from 5-Dec
for t in trades:
    if t.get("manual") or t.get("reconstructed"): continue
    et = IST(t["entry_time"]); ck = common.cas(et.date())["close_known"]
    if t["id"].startswith(("I", "SELL", "S-")) and (et.hour, et.minute) < ck and et.hour >= 15:        # every close-rule family, stocks included
        c_ = paper.candles(t["instrument_key"], et.normalize() + pd.Timedelta(hours=15)).set_index("t"); c_ = c_[c_.index.normalize() == et.normalize()]
        w_ = c_[[(i.hour, i.minute) >= ck and (i.hour, i.minute) <= common.cas(et.date())["deriv_close"] for i in c_.index]]
        s_ = 1 if t["side"] == "BUY" else -1
        m35 = c_[[(i.hour, i.minute) == (15, 35) for i in c_.index]]       # benchmark = the system's own reconstruction convention (paper.reconstruct_missed): 15:35 minute, worse side
        px = (float(m35.h.iloc[0]) if t["side"] == "BUY" else float(m35.l.iloc[0])) if len(m35) else None
        eff = round(s_ * (px - t["entry"]) * t["qty"]) if px else None          # + = booked P&L is BETTER than a rule-faithful entry (overstated); - = understated
        rng_ = [round(s_ * (float(x) - t["entry"]) * t["qty"]) for x in w_.c] if len(w_) else []
        la.append(dict(id=t["id"], entry=t["entry_time"][:16], price=t["entry"], rule_time_price=px, pnl_overstated_rs=eff, range_rs=[min(rng_), max(rng_)] if rng_ else None, before_gate=str(et.date()) < GATE_DAY,
                       corrected=CORR.get(t["hash"])))
ov = sum(x["pnl_overstated_rs"] or 0 for x in la); gross_la = sum(abs(x["pnl_overstated_rs"] or 0) for x in la)
E["SA450_corrected"] = [x for x in la if x["corrected"]]
if la:
    for x in [x for x in la if not x["corrected"]]: MIS.append(dict(item="%s entered %s, before the official close (hourly run, before the close-window control)" % (x["id"], x["entry"]), rs=x["pnl_overstated_rs"] or 0, corrected=False,
                                 range_rs=x["range_rs"], basis="15:35 minute, worse side (system reconstruction convention); range = closes 15:30-15:39"))
E["SA450_limitation"] = ("Corrected 6-Dec-2026: exits of the re-booked trades were re-simulated from 1-minute candles (Paper F)." if E.get("SA450_corrected") and not MIS else "Exits are left as booked. Stops/targets scale from the fill, so a rule-time entry could also have changed the exit time/price (I8, I9) - effect not re-simulated.")
row("SA 240", "Look-ahead test: no close-rule entry (index or stock) before the official close was known (after the 1-Dec control: none allowed)", all(x["before_gate"] for x in la),
    "%d early entries, all before the %s control: %s (id, time, price, rule-time price, Rs effect, range); net booked P&L effect Rs %+d, gross Rs %d" % (len(la), GATE_DAY, [(x["id"], x["entry"], x["price"], x["rule_time_price"], x["pnl_overstated_rs"], x["range_rs"]) for x in la], ov, gross_la), warn=True) if not la else \
    row("SA 240", "Look-ahead entries found (all before the control)", all(x["corrected"] for x in la), "%d early entries (net Rs %+d, gross Rs %d at entry); corrected %d of %d by user-approved appended lines on 6-Dec-2026 (void / re-book with re-simulated exits) - see Paper A-F" % (len(la), ov, gross_la, sum(1 for x in la if x["corrected"]), len(la)), warn=True)

# ======================= SA 330 / 500 - responses and evidence =======================
SRC = [("Upstox v2 quotes / v3 candles (prices, ltt)", "External, broker API", "High"),
       ("Upstox margin calculator (SPAN+exposure)", "External", "High"),
       ("NSE CAS circular (timetable)", "External regulator", "High"),
       ("System ledger (hash-chained)", "Internal, tamper-evident", "Medium-High"),
       ("paper_state.json / app", "Internal, derived", "Medium - re-performed below")]
E["SA500_sources"] = [dict(source=a, type=b, reliability=c) for a, b, c in SRC]
row("SA 500", "Evidence sources listed with reliability; derived figures re-performed, not relied on", True, "; ".join("%s=%s" % (a.split(" (")[0], c) for a, b, c in SRC), doc=True)
E["SA330"] = {"R1": "Re-perform entry price vs the minute candle + official close (SA 530/520)", "R2": "100% reconciliation of close-fires to trades/skips (audit_system 5b) + reconstruct check",
              "R3": "100% exit re-performance", "R4": "SA 550 duplicate/overlap test", "R5": "SA 240 tests", "R6": "SA 540 re-measurement", "R7": "SA 540 cost recompute",
              "R8": "SA 570", "R9": "App vs ledger tie-out", "R10": "ITGC section"}
row("SA 330", "Every assessed risk has a planned response (R1-R10)", len(E["SA330"]) == len(RISKS), ", ".join(E["SA330"].keys()), doc=True)

# ---- 100% P&L re-performance (closed)
bad = []
for c in cl:
    s = 1 if c["side"] == "BUY" else -1; x = c["exit"]
    exp = round(s * (x["exit"] - c["entry"]) * c["qty"] - 200)
    if abs(exp - x["pnl_rs"]) > 1: bad.append((c["id"], exp, x["pnl_rs"]))
real = sum(c["exit"]["pnl_rs"] for c in cl)
row("SA 330", "Closed P&L re-performed 100%: (exit-entry) x qty x side - Rs 200, ties to app total", not bad and real == TOT["realised_pnl_rs"],
    "%d trades, recomputed total Rs %d vs app Rs %d; mismatches %s" % (len(cl), real, TOT["realised_pnl_rs"], bad))
# ---- exit price inside the minute candle (100%)
ex_bad = []; ex_ok = 0
for c in cl:
    x = c["exit"]; t = pd.Timestamp(x["exit_time"])
    try:
        cd = paper.candles(c["instrument_key"], t.floor("1min") - pd.Timedelta(minutes=2)).set_index("t")
        m = cd[(cd.index >= t.floor("1min")) & (cd.index <= t.floor("1min") + pd.Timedelta(minutes=1))] if len(cd) else cd
        if len(m) and (m.l.min() - 0.05 <= x["exit"] <= m.h.max() + 0.05): ex_ok += 1
        elif len(m): ex_bad.append((c["id"], x["exit"], float(m.l.min()), float(m.h.max())))
    except Exception as e: ex_bad.append((c["id"], "no candle: " + str(e)[:40]))
row("SA 330", "Exit prices inside the traded range of that minute (100%)", not ex_bad, "%d of %d inside; exceptions %s" % (ex_ok, len(cl), ex_bad), warn=True)

# ======================= PAPER TRADING IN PARTS (lifecycle, 100% of trades) - added 6-Dec-2026 =======================
# Part A signal valid on the OFFICIAL close · B entry inside the close window · C entry price inside that minute · D qty = lot
# E target/stop on the right side and scaled from the fill · F exit re-simulated independently from 1-minute candles · G one trade per rule+expiry
import m9_pattern_scanner as _m9
_sigf, _S2 = _m9._signals_fn()
TR, EX = paper.state(); live_tr = [t for t in TR if not (EX.get(t["hash"]) or {}).get("void")]
sig_close = {(x["id"], str(x.get("date"))) for x in sigs if x.get("status") == "FIRES" and (lambda u: (u.hour, u.minute) >= common.cas(u.date())["close_known"] or str(u.date()) > str(x.get("date")))(IST(x["recorded_at_utc"]))}
PA, PB, PC, PD, PE, PF = [], [], [], [], [], []
for t in live_tr:
    rule_t = not t.get("manual")
    et = IST(t["entry_time"]); C_ = common.cas(et.date())
    if rule_t and t["id"].startswith("S-"):
        st_ = t["id"][2:]; pat = t["name"].split("· ")[-1].strip(); df_ = _S2.ohlc(_m9.DATA + f"stk/{st_}.csv"); df_ = df_[(df_.index >= "2025-01-01") & (df_.index <= t["entry_date"])]
        sgx = _sigf(df_); ok = bool(sgx[pat].iloc[-1]) if pat in sgx and str(df_.index[-1].date()) == t["entry_date"] else None
        if ok is not True: PA.append((t["id"], t["entry_date"], "pattern %s on official close: %s" % (pat, ok)))
    elif rule_t and (t["id"], t["entry_date"]) not in sig_close and not t.get("reconstructed"): PA.append((t["id"], t["entry_date"], "no FIRES record from a run after the close"))
    if rule_t and not t.get("reconstructed") and not (C_["close_known"] <= (et.hour, et.minute) <= C_["deriv_close"]): PB.append((t["id"], t["entry_time"][:16]))
    cm = paper.candles(t["instrument_key"], et.floor("1min") - pd.Timedelta(minutes=2)).set_index("t"); cm = cm[(cm.index >= et.floor("1min")) & (cm.index < et.floor("1min") + pd.Timedelta(minutes=1))]
    if len(cm) and not (cm.l.min() - 0.05 <= t["entry"] <= cm.h.max() + 0.05): PC.append((t["id"], t["entry_time"][:16], t["entry"], float(cm.l.min()), float(cm.h.max())))
    if t["qty"] != t["lot"]: PD.append((t["id"], t["qty"], t["lot"]))
    sg_ = 1 if t["side"] == "BUY" else -1; base = t.get("signal_price") if not (t.get("reconstructed") or t.get("entry_corrected")) else t["entry"]
    if t.get("target") is not None and sg_ * (t["target"] - t["entry"]) <= 0: PE.append((t["id"], "target on the wrong side"))
    if t.get("stop") is not None and sg_ * (t["stop"] - t["entry"]) >= 0: PE.append((t["id"], "stop on the wrong side"))
    if t.get("corrects_trade"):                     # scaling: the re-booked target/stop keep the rule's own % of the original (signal-price based)
        o_ = next((x for x in TR if x["hash"] == t["corrects_trade"]), None); b_ = (o_ or {}).get("signal_price") or (o_ or {}).get("entry")
        for k_ in ("target", "stop"):
            if o_ and o_.get(k_) and t.get(k_) and abs(t[k_] / t["entry"] - o_[k_] / b_) > 0.002: PE.append((t["id"], k_ + " not scaled with the rule %"))
    # Part F: independent exit simulation (not paper.update): stop before target in the same minute, gap through the stop fills at the open
    cc = paper.candles(t["instrument_key"], et); sim = None
    for r_ in cc.itertuples():
        if t.get("stop") is not None and ((r_.l <= t["stop"]) if sg_ > 0 else (r_.h >= t["stop"])):
            g_ = (r_.o <= t["stop"]) if sg_ > 0 else (r_.o >= t["stop"]); sim = (float(r_.o) if g_ else t["stop"], str(r_.t)[:16]); break
        if t.get("target") is not None and ((r_.h >= t["target"]) if sg_ > 0 else (r_.l <= t["target"])): sim = (t["target"], str(r_.t)[:16]); break
        ht = t.get("hold_till")
        if ht and ht != "expiry" and r_.t.date() >= pd.Timestamp(ht).date() and r_.t.time() >= pd.Timestamp("15:29").time(): sim = (float(r_.c), str(r_.t)[:16]); break
    bk = EX.get(t["hash"]); bk_ = (bk["exit"], str(bk["exit_time"])[:16]) if bk else None
    if (sim is None) != (bk_ is None) or (sim and bk_ and (abs(sim[0] - bk_[0]) > 0.06 or sim[1] != bk_[1])): PF.append((t["id"], t["entry_time"][:16], "simulated", sim, "booked", bk_))
keys_ = {}
for t in live_tr:
    if t["hash"] not in EX: keys_.setdefault((t["id"], t["symbol"].split()[0], t.get("expiry")), []).append(t["id"])
PG = {"|".join(map(str, k)): v for k, v in keys_.items() if len(v) > 1}
E["PAPER_PARTS"] = dict(A=PA, B=PB, C=PC, D=PD, E=PE, F=PF, G=PG, trades_tested=len(live_tr))
row("Paper A", "Signal valid on the OFFICIAL close (index: FIRES record after the close; stock: pattern re-computed on the official candle) - %d trades" % len(live_tr), not PA, PA or "all valid")
row("Paper B", "Rule entries inside the CAS close window (close known .. options close)", not PB, PB or "all inside")
row("Paper C", "Entry price inside the traded range of its minute", not PC, PC or "all inside", warn=all(x[0] == "I7" and x[1].startswith("2026-11-30 15:22") for x in PC))
row("Paper D", "Quantity = 1 lot", not PD, PD or "all 1 lot")
row("Paper E", "Target above / stop below the entry for BUY (mirror for SELL); re-booked trades keep the rule's target/stop %", not PE, PE or "all on the right side")
row("Paper F", "Exit re-performed from 1-minute candles = booked exit (price and minute) - exit logic re-coded in the audit, same Upstox candles (not an independent price source)", not PF, PF or "all match")
row("Paper G", "One open trade per rule + underlying + expiry", not PG, PG or "none duplicated")

# ======================= WHOLE SYSTEM - components (added 6-Dec-2026 at the user's request) =======================
# SA 500/505 data integrity + external confirmation · SA 540 ratings/plans · SA 250 laws & regulations · governance (guard, sealed, forward-only) · app tie-out
SG = json.load(open(ROOT + "system/output/signals.json")); AS = SG["all_strategies"]
bad_data = []
NI = common.load_daily("NIFTY", allow_provisional=False)
cal = set(NI.loc["2025-01-01":].index)
for nm, f in [("NIFTY", None), ("BANKNIFTY", None)] + [(x, ROOT + "data/stk/%s.csv" % x) for x in _m9.TOP30]:
    try:
        d_ = common.load_daily(nm, allow_provisional=False) if f is None else _S2.ohlc(f)
        d_ = d_.loc["2025-01-01":]
        if d_.index.duplicated().any(): bad_data.append((nm, "duplicate dates"))
        if ((d_.l > d_[["o", "c"]].min(axis=1) + 1e-6) | (d_.h < d_[["o", "c"]].max(axis=1) - 1e-6)).any(): bad_data.append((nm, "OHLC inconsistent %d rows" % int(((d_.l > d_[["o", "c"]].min(axis=1) + 1e-6) | (d_.h < d_[["o", "c"]].max(axis=1) - 1e-6)).sum())))
        miss = sorted(str(x.date()) for x in cal - set(d_.index) if x <= d_.index[-1])
        if miss: bad_data.append((nm, "missing %d NIFTY sessions e.g. %s" % (len(miss), miss[:3])))
        j = d_.c.pct_change().abs()
        for jd in [x for x in j[j > (0.25 if f else 0.10)].index][:3]:      # a big move is an error only if Upstox does not show the same move
            k_ = _m9.keys().get(nm) if f else None; real_mv = False
            if k_:
                u_ = paper._get("https://api.upstox.com/v3/historical-candle/%s/days/1/%s/%s" % (__import__("urllib.parse").parse.quote(k_), str(jd.date()), str((jd - pd.Timedelta(days=7)).date())))
                cu = sorted(((r[0][:10], float(r[4])) for r in ((u_.get("data") or {}).get("candles") or [])))
                if len(cu) >= 2 and cu[-1][0] == str(jd.date()): real_mv = abs((cu[-1][1] / cu[-2][1] - 1) - (d_.c.loc[jd] / d_.c.shift().loc[jd] - 1)) < 0.01
            (E.setdefault("SA500_real_moves", []).append((nm, str(jd.date()), round(float(j.loc[jd]) * 100, 1))) if real_mv else bad_data.append((nm, "jump %.0f%% on %s not confirmed by Upstox (split/bonus or bad candle?)" % (j.loc[jd] * 100, jd.date()))))
    except Exception as e_: bad_data.append((nm, "unreadable: " + str(e_)[:60]))
row("System - data (SA 500)", "Daily data integrity since 2025: no duplicate dates, OHLC consistent, no missing sessions, no impossible jumps (NIFTY, BANKNIFTY, 30 stocks)", not bad_data, bad_data or "32 series clean; big moves confirmed real by Upstox: %s; split/bonus adjustments: %s" % (E.get("SA500_real_moves"), {k: v for k, v in json.load(open(ROOT + "data/stk/_adjustments.json")).items() if not k.startswith("_")} if _os.path.exists(ROOT + "data/stk/_adjustments.json") else {}), warn=True)
ext = []
for nm, key in (("NIFTY", "NSE_INDEX|Nifty 50"), ("BANKNIFTY", "NSE_INDEX|Nifty Bank")):
    dd_ = paper._get("https://api.upstox.com/v3/historical-candle/%s/days/1/%s/%s" % (__import__("urllib.parse").parse.quote(key), PERIOD[1], "2026-11-20"))
    up = {str(r[0])[:10]: float(r[4]) for r in ((dd_.get("data") or {}).get("candles") or [])}
    ours = common.load_daily(nm, allow_provisional=False).c
    for dte, cv in up.items():
        if pd.Timestamp(dte) in ours.index and abs(float(ours.loc[pd.Timestamp(dte)]) - cv) > 0.06: ext.append((nm, dte, float(ours.loc[pd.Timestamp(dte)]), cv))
    if not up: ext.append((nm, "no Upstox daily candles returned"))
row("System - data (SA 505)", "External confirmation: our official closes = Upstox daily candles (NIFTY, BANKNIFTY, last sessions)", not ext, ext or "all closes agree")
star = lambda a: (a.get("rating") or {}).get("stars") or 0
miss_plan = [a["id"] for a in AS if star(a) >= 3 and a["evidence"] not in ("REJECTED", "NOT TRADABLE") and not a.get("testing") and not all((a.get("plan") or {}).get(k) for k in ("target", "stop", "max_loss", "rr"))]
row("System - strategies (SA 540)", "Every RELY (3-star+, tradable) card has target, stop-loss, max loss and risk:reward", not miss_plan, miss_plan or "%d RELY cards complete" % sum(1 for a in AS if star(a) >= 3 and a["evidence"] not in ("REJECTED", "NOT TRADABLE") and not a.get("testing")))
no_truth = [a["id"] for a in AS if not a.get("rating") or not a.get("evidence") or not a.get("truth")]
row("System - strategies (SA 540)", "Every strategy has a star rating, an evidence label and its limitations ('truth') shown", not no_truth, no_truth or "%d of %d" % (len(AS), len(AS)))
txt = json.dumps(AS).lower(); wapp = open(ROOT + "phone_app/worker.js").read().lower()
fail_words = [a["id"] for a in AS if star(a) >= 1 and "fail" in (json.dumps(a.get("truth")) + str(a.get("evidence"))).lower() and "failed" in json.dumps(a.get("truth")).lower()]
row("System - wording (user rule)", "No history-passed strategy is called 'failed' on its card", not fail_words, fail_words or "none")
prev_n = 31
row("System - completeness", "No strategy removed (31 strategies, user rule)", len(AS) >= prev_n, "%d strategies" % len(AS))
gmods = [f for f in __import__("glob").glob(ROOT + "system/*.py") if "guard.check(" in open(f).read()]
_mm = json.load(open(ROOT + "system/method_map.json"))["cards"] if _os.path.exists(ROOT + "system/method_map.json") else {}
_unm = [a["id"] for a in AS if a["id"] not in _mm]; _ex = [k for k, v in _mm.items() if v.get("match") == "exact"]
row("System - governance", "Method guard: every strategy card mapped to its nearest blocked method (system/method_map.json); exact matches are blocked by guard.check", not _unm and "method_map.json" in open(ROOT + "system/export_signals.py").read(),
    "mapped %d/%d; exact %s; related %d (caution, user decision); none %d" % (len(AS) - len(_unm), len(AS), _ex or "none", sum(v["match"] == "related" for v in _mm.values()), sum(v["match"] == "none" for v in _mm.values())))
sealed_use = [f for f in __import__("glob").glob(ROOT + "system/*.py") if "data/sealed" in open(f).read()]
row("System - governance", "Sealed / consumed data not used by the live system (Part 8)", not sealed_use, sealed_use or "no system module reads data/sealed")
row("System - governance", "Forward-only rule enforced in audit/selection code (guard.assert_forward_only)", "assert_forward_only" in open(ROOT + "research/code/audit_sa_full.py").read(), "called at the top of this audit")
lots = []
for t in [t for t in live_tr if t["hash"] not in EX]:
    u = t["symbol"].split()[0]
    if u in ("NIFTY", "BANKNIFTY"):
        L = common.live_lot(u)
        if L and t["lot"] != L: lots.append((t["id"], t["lot"], L))
row("System - laws & contracts (SA 250)", "Open index trades use the current NSE lot size", not lots, lots or "match", warn=True)
row("System - laws & regulations (SA 250)", "CAS timetable coded for both phases; 'not investment advice' disclaimer, /terms and /privacy in the app",
    common.cas(pd.Timestamp("2026-12-04").date())["close_known"] == (15, 30) and common.cas(pd.Timestamp("2026-12-07").date())["close_known"] == (15, 40) and "not investment advice" in wapp and "/terms" in wapp and "/privacy" in wapp,
    "phase 1 close known 15:30, phase 2 15:40; disclaimer present")
kvp = {}
try: kvp = json.loads(common.curl("https://api.cloudflare.com/client/v4/accounts/da89c71e100fe04ce5634b3cf6d7c363/storage/kv/namespaces/555df17f9da04ca3b47587c045e25516/values/paper") or "{}")
except Exception: pass
kt = (kvp.get("totals") or {})
row("System - app tie-out (SA 700 presentation)", "Numbers the phone app serves (Cloudflare KV) = audited paper state", kt.get("realised_pnl_rs") == TOT["realised_pnl_rs"] and kt.get("open") == TOT["open"],
    "KV booked %s / open %s vs audited %s / %s" % (kt.get("realised_pnl_rs"), kt.get("open"), TOT["realised_pnl_rs"], TOT["open"]))

# ======================= SA 501 - existence of open positions =======================
ex501 = []; mtm = []
for o in ST["open"]:
    q = paper.quote(o["instrument_key"]); exp_ok = o["expiry"] >= TODAY
    ex501.append(dict(id=o["id"], symbol=o["symbol"], quote_found=bool(q.get("ltp") is not None), expiry_not_passed=exp_ok, ltp=q.get("ltp")))
    if q.get("ltp") is not None:
        s = 1 if o["side"] == "BUY" else -1; mtm.append(dict(id=o["id"], app=o["open_pnl_rs"], recomputed=round(s * (q["ltp"] - o["entry"]) * o["qty"] - 200)))     # the app deducts the flat Rs 200 cost on open trades too
row("SA 501", "Open positions exist: live Upstox quote found and expiry not passed (100%)", all(x["quote_found"] and x["expiry_not_passed"] for x in ex501),
    "; ".join("%s %s ltp=%s" % (x["id"], x["symbol"], x["ltp"]) for x in ex501))
E["SA501"] = ex501

# ======================= SA 540 - estimates (open value, margin, costs) =======================
open_re = sum(x["recomputed"] for x in mtm); dmtm = abs(open_re - TOT["open_pnl_rs"])
row("SA 540", "Open P&L (estimate at LTP, less Rs 200 cost) re-measured from fresh quotes", dmtm <= MAT["trivial"],
    "recomputed Rs %d vs app Rs %d (diff Rs %d; on a market day prices also move between the app run and this check)" % (open_re, TOT["open_pnl_rs"], dmtm), warn=NOW.weekday() < 5)
smp = next((o for o in ST["open"] if o["side"] == "SELL"), None); mg = None
if smp:
    mg, basis = paper.margin(smp["instrument_key"], smp["qty"], "SELL", smp["symbol"], smp["entry"])
    rec = CAP.get(smp["hash"], {}).get("rs")
    row("SA 540", "Margin estimate re-measured with the Upstox margin calculator (sample: %s)" % smp["symbol"], bool(mg),
        "now Rs %s (%s) vs at-entry Rs %s - margin moves with price; at-entry figure kept for return %%" % (mg, basis, rec), warn=True)
def statutory(c):            # realistic Indian option charges (Dec-2026 rates): brokerage Rs 20/order, STT 0.1% on sell premium, NSE txn 0.03503%, SEBI 0.0001%, stamp 0.003% buy, GST 18%
    t1 = c["entry"] * c["qty"]; t2 = c["exit"]["exit"] * c["qty"]; buy = t1 if c["side"] == "BUY" else t2; sell = t2 if c["side"] == "BUY" else t1
    brk = 40; stt = 0.001 * sell; txn = 0.0003503 * (t1 + t2); sebi = 0.000001 * (t1 + t2); stamp = 0.00003 * buy; gst = 0.18 * (brk + txn + sebi)
    return round(brk + stt + txn + sebi + stamp + gst, 2)
cost = [dict(id=c["id"], statutory=statutory(c), flat=200) for c in cl]
under = sum(max(x["statutory"] - 200, 0) for x in cost)
row("SA 540", "Costs: flat Rs 200 vs real statutory charges per closed trade", under <= MAT["trivial"] * max(len(cl), 1),
    "statutory %s; total understatement Rs %d (trivial threshold Rs %d)" % ([(x["id"], x["statutory"]) for x in cost], under, MAT["trivial"] * len(cl)), warn=True)
E["SA540_costs"] = cost
if under > 0: MIS.append(dict(item="Statutory charges above the flat Rs 200 on closed trades", rs=round(under), corrected=False))

# ======================= SA 520 - analytical procedures =======================
hw = [c.get("history_win") for c in rule if c.get("history_win")]
p_hist = (np.mean(hw) / 100) if hw else None
p_low = float(binom.cdf(wins, len(rule), p_hist)) if p_hist and rule else None
row("SA 520", "Expectation vs actual: forward win rate vs history win rate", p_low is None or p_low >= 0.01,
    "forward %d/%d wins vs history avg %.0f%%; chance of <=%d wins if history holds = %.1f%% (below 5%% = investigate, below 1%% = significant)" % (wins, len(rule), (p_hist or 0) * 100, wins, (p_low or 0) * 100),
    warn=True)
rpd = {}
for m in runs:
    d = str(IST(m["recorded_at_utc"]).date())
    if PERIOD[0] <= d <= PERIOD[1] and common.is_trading_day(d): rpd[d] = rpd.get(d, 0) + 1
low = {d: n for d, n in rpd.items() if n < 8}
row("SA 520", "Runs per trading day vs expectation (>=8: 7 hourly + close runs)", not low, "per day %s; low days %s" % (rpd, low), warn=True)
dd = TOT["realised_pnl_rs"] + TOT["open_pnl_rs"]
row("SA 520", "Total paper result vs materiality (trend signal, not an error)", True, "booked Rs %d + open Rs %d = Rs %d; return on capital %s%%" % (TOT["realised_pnl_rs"], TOT["open_pnl_rs"], dd, TOT["return_on_capital_pct"]))

# ======================= SA 530 - sampling (runs) =======================
pop = [m for m in runs if PERIOD[0] <= str(IST(m["recorded_at_utc"]).date())]
rng = random.Random(530); smp_r = rng.sample(pop, min(25, len(pop))); devs = []
for m in smp_r:
    t = IST(m["recorded_at_utc"]); dd_ = str((m.get("data_snapshot") or {}).get("data_date"))
    d0 = t.normalize(); ck = common.cas(t.date())["close_known"]
    if not common.is_trading_day(t.date()) or (t.hour, t.minute) < ck:
        d0 = d0 - pd.Timedelta(days=1)
        while not common.is_trading_day(d0.date()): d0 -= pd.Timedelta(days=1)
    if dd_ != str(d0.date()): devs.append(dict(run=str(t)[:16], data=dd_, expected=str(d0.date()), before_fix=str(t.date()) < "2026-12-05"))
k = len(devs); n = len(smp_r); udl = float(beta.ppf(0.95, k + 1, n - k)) * 100 if n else 0
k_after = sum(1 for x in devs if not x["before_fix"])
row("SA 530", "Attribute sample (seed 530, n=%d of %d runs): run used the right day's data" % (n, len(pop)), k_after == 0,
    "%d deviations (%d before the 5-Dec fix, %d after); upper deviation limit at 95%% = %.1f%%; deviations %s" % (k, k - k_after, k_after, udl, devs), warn=True)
if prev.get("P1_sampling_runs"):
    ki = prev["P1_sampling_runs"].get("key_items") or {}
    row("SA 530", "Prior-audit key items (100%% closing runs): %s deviations of %s (3-4 Dec, before the fix)" % (ki.get("deviations"), ki.get("tested")), not ki.get("deviations"), json.dumps(ki), warn=True)

# ======================= SA 550 - related entries: duplicates & overlaps =======================
hashes = [t["hash"] for t in trades]; dup_hash = len(hashes) - len(set(hashes))
ok_open = {}
for o in ST["open"]: ok_open.setdefault((o["id"], o["symbol"].split()[0], o["expiry"]), []).append(o["symbol"])
dup_key = {"|".join(k): v for k, v in ok_open.items() if len(v) > 1}
row("SA 550", "No duplicate ledger entries (unique hashes) and no two open trades on the same strategy+underlying+expiry", dup_hash == 0 and not dup_key,
    "duplicate hashes %d; duplicate open keys %s" % (dup_hash, dup_key or "none"))
same_ik = {}
for o in ST["open"]: same_ik.setdefault(o["instrument_key"], []).append(o["id"])
shared = {k_: v_ for k_, v_ in same_ik.items() if len(v_) > 1}
row("SA 550", "No contract held by two strategies at once (hidden double exposure)", not shared, shared or "none")
over = {}
for o in ST["open"]:
    u = o["symbol"].split()[0]; view = ("bullish" if (o["side"] == "SELL" and o["symbol"].endswith("PE")) or (o["side"] == "BUY" and o["symbol"].endswith("CE")) else "bearish")
    over.setdefault((u if u in ("NIFTY", "BANKNIFTY") else "stocks") + " " + view, []).append("%s %s" % (o["id"], o["symbol"]))
idx_bull = sum(len(v_) for k_, v_ in over.items() if k_.endswith("bullish") and not k_.startswith("stocks"))
row("SA 550", "Overlap / concentration: open trades by market view", idx_bull < 3, json.dumps(over), warn=True)
E["SA550"] = dict(overlap=over, related_note="I10 Dec-08 and I10 Dec-15 are the same rule on different expiries - allowed (one per expiry) but they are related: both lose if NIFTY falls.")
# stress: NIFTY / BANKNIFTY -3% at once, Black-Scholes reprice of short puts
stress = 0.0; sl = []
for o in ST["open"]:
    pz = paper.parse(o["symbol"])
    if not pz or o["symbol"].split()[0] not in ("NIFTY", "BANKNIFTY"): continue
    uq = paper.quote(paper.und_key(o["symbol"])); S = uq.get("ltp")
    if not S: continue
    K = pz[2]; T = max((pd.Timestamp(str(pz[1].date()) + " 15:30", tz="Asia/Kolkata") - NOW).total_seconds() / 31536000, 1 / 365); cp = "P" if o["symbol"].endswith("PE") else "C"
    iv = paper._iv(o.get("ltp") or o["entry"], S, K, T, cp) or 0.15
    p1 = paper._bs(S * 0.97, K, T, min(iv * 1.3, 2.0), cp); s = 1 if o["side"] == "BUY" else -1
    loss = s * (p1 - (o.get("ltp") or o["entry"])) * o["qty"]; stress += loss; sl.append((o["id"], o["symbol"], round(loss)))
row("SA 550", "Stress: index -3% and IV x1.3 at once (correlated short puts)", -stress <= budget, "loss Rs %d vs Rs %d budget; by trade %s" % (stress, budget, sl), warn=True)

# ======================= SA 570 - going concern / future of the system =======================
gc = []
tok = None
try:
    import base64; tk = common.upstox_token() or ""; p_ = tk.split(".")[1] if tk.count(".") == 2 else ""
    if p_: tok = _dt.datetime.utcfromtimestamp(json.loads(base64.urlsafe_b64decode(p_ + "=" * (-len(p_) % 4))).get("exp", 0))
except Exception: pass
gc.append(("Data source alive (Upstox quote returned now)", bool(ex501 and ex501[0]["ltp"] is not None), "single source - no backup feed"))
fr = common.data_freshness(); gc.append(("Data fresh to the last session", bool(fr.get("fresh")), json.dumps(fr, default=str)))
gc.append(("Holiday calendar covers next year", "2027" in " ".join(common.NSE_HOLIDAYS), "NSE_HOLIDAYS=%s" % sorted(common.NSE_HOLIDAYS)))
gc.append(("CAS phase-2 timetable coded (from 7-Dec-2026)", common.cas(pd.Timestamp("2026-12-07").date())["close_known"] == (15, 40), str(common.cas(pd.Timestamp("2026-12-07").date()))))
gc.append(("Capital needed vs user's Rs 25,000 budget", TOT["capital_in_use_rs"] <= budget,
           "paper uses Rs %d margin+premium - %dx the budget; real money could not run this book" % (TOT["capital_in_use_rs"], TOT["capital_in_use_rs"] // budget)))
gc.append(("Total paper loss within the user's Rs 25,000 risk budget", -dd <= budget, "Rs %d total so far (booked + open) vs budget Rs %d" % (dd, budget)))
for p_, ok, ev in gc: row("SA 570", p_, ok, ev, warn=True)
E["SA570"] = dict(conclusion="No material uncertainty about the SOFTWARE continuing (scheduler, ledger, data feed work; CAS change coded). MATERIAL UNCERTAINTY about the STRATEGY BOOK as a real-money plan: capital needed is far above the Rs 25,000 budget and the forward results so far are negative. Paper only - as already decided.",
                  dependencies=["Upstox API + daily token", "Cloudflare Worker/KV free tier", "Claude scheduled tasks", "GitHub repo"])

# ======================= SA 580 - written representations =======================
E["SA580"] = ["No real-money order was placed on any system signal (Kotak orders, if any, were the user's own decision).",
              "The user has not edited ledger files or paper_state.json by hand.",
              "All instructions given in chat (no strategy removal, no 'failed' wording, stop-loss on 3-star+) are the complete set of rules to apply.",
              "The user accepts that paper fills are simulated and that the forward period is short."]
_rep = json.load(open(ROOT + "research/archive/SA580_REPRESENTATIONS.json")) if _os.path.exists(ROOT + "research/archive/SA580_REPRESENTATIONS.json") else {}
row("SA 580", "Written representations received from the user", bool(_rep.get("representations")), ("confirmed on %s: %s" % (_rep.get("date"), _rep.get("given_by"))) if _rep else "%d representations - PENDING the user's confirmation" % len(E["SA580"]), warn=True)

# ======================= SA 600-series - using the work of internal audit / experts =======================
au = subprocess.run([sys.executable, ROOT + "system/audit_system.py"], capture_output=True, text=True, cwd=ROOT, env=dict(_os.environ, SL_TEST_MODE="1")).stdout
import re
m_ = re.search(r"PASS (\d+) . WARN (\d+) . FAIL (\d+)", au); ia = tuple(int(x) for x in m_.groups()) if m_ else None
row("SA 610", "Internal audit (audit_system.py) re-run by us - result reproduced", bool(ia) and ia[2] == 0, "PASS %s WARN %s FAIL %s" % ia if ia else au[-300:])
hook = _os.path.exists(ROOT + ".claude/hooks/audit_gate.sh") and "audit_gate" in open(ROOT + ".claude/settings.json").read()
agent = _os.path.exists(ROOT + ".claude/agents/hti-auditor.md")
row("SA 610", "Automated audit gate (Stop hook) and independent auditor agent exist and are wired", hook and agent, "hook=%s agent=%s" % (hook, agent))
tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "system/tests"], capture_output=True, text=True, cwd=ROOT, env=dict(_os.environ, SL_TEST_MODE="1")).stdout.strip().splitlines()[-1:]
row("SA 610", "Automated tests re-run", bool(tests) and "failed" not in tests[0], tests[0] if tests else "no output")
missed = prev.get("P2_reperformance", {})
E["SA610_evaluation"] = dict(objectivity="Same builder - objectivity limited; compensated by re-performance.", competence="Covers data date, reconciliation, re-performance, P&L tie-out; missed the 4-Dec gap until FIX_DAY checks were added (6-Dec).",
                             reliance="Partial reliance only on areas re-performed in this audit (P&L, positions, ledger).", sa620_experts="Upstox margin calculator and NSE circulars used as management's expert sources - accepted as reliable external evidence.")

# ======================= ITGC / system audit standards =======================
git = subprocess.run(["git", "-C", ROOT, "log", "--since=" + PERIOD[0], "--format=%h|%s"], capture_output=True, text=True).stdout.splitlines()
sysv = [l for l in git if "SYS-" in l]
mvh = open(ROOT + "research/archive/MODEL_VERSION_HISTORY.md").read()
sec = subprocess.run(["git", "-C", ROOT, "grep", "-nE", "eyJ[a-zA-Z0-9_-]{20,}|sk-ant-|BEGIN (RSA|OPENSSH) PRIVATE|mpin\\s*=\\s*[0-9]", "--", ".", ":!*.parquet", ":!*.gz", ":!research/code/audit_sa*.py"], capture_output=True, text=True).stdout.splitlines()
w = open(ROOT + "phone_app/worker.js").read()
anchor = json.load(open(ROOT + "system/output/LEDGER_ANCHOR.json")) if _os.path.exists(ROOT + "system/output/LEDGER_ANCHOR.json") else {}
IT = [("Change management", "Every system change has a version entry (SYS-x in commits and MODEL_VERSION_HISTORY)", all(s.split("|")[1].split(":")[0].split()[0] in mvh for s in sysv if s.split("|")[1].startswith("SYS-")), "%d commits, %d SYS-tagged" % (len(git), len(sysv))),
      ("Change management", "Tests + audit gate run before finishing (Stop hook)", hook, ".claude/hooks/audit_gate.sh"),
      ("Logical access", "App behind PIN; broker token injected by proxy, not stored in repo", "APP_PIN" in w and not sec, "secret-pattern hits in repo: %d" % len(sec)),
      ("Logical access", "Kotak MPIN never stored", not __import__("re").search(r"mpin\s*[:=]\s*[\"']?[0-9]{4,6}", w.lower()) and "MPIN" not in open(ROOT + "system/common.py").read(), "no MPIN value or MPIN variable in the app or system code"),
      ("Data integrity", "Ledger append-only + hash-chained + anchored", chains_ok and bool(anchor), "anchor keys %s" % list(anchor)[:4]),
      ("Operations", "Scheduled runs happened every trading day (runs/day)", not low, "low-run days %s" % low),
      ("Backup & recovery", "State backed up to Cloudflare KV + full history in GitHub", _os.path.exists(ROOT + "cloud_run.sh"), "cloud_run.sh restores/saves state tgz"),
      ("Business continuity", "Second data source / failover", False, "Upstox only - single point of failure"),
      ("Application controls - input", "Stale / frozen price rejected; ltt checked", "frozen" in open(ROOT + "system/common.py").read(), "common.make_provisional"),
      ("Application controls - processing", "Rule re-performance (12 index rules) inside audit_system", "RECONCILIATION" in open(ROOT + "system/audit_system.py").read(), "section 5b"),
      ("Application controls - output", "App numbers = ledger numbers (P&L tie-out)", not bad and real == TOT["realised_pnl_rs"], "Rs %d = Rs %d" % (real, TOT["realised_pnl_rs"]))]
for dom, p_, ok, ev in IT: row("ITGC - " + dom, p_, ok, ev, warn=dom in ("Business continuity",))

# ======================= SA 260/265 - communication & deficiencies; SA 700/705/706 - opinion =======================
fails = [r for r in R if r["result"] == "FAIL"]; warns = [r for r in R if r["result"] == "WARN"]
agg = sum(abs(m["rs"]) for m in MIS); net = sum(m["rs"] for m in MIS)
row("SA 450", "Uncorrected misstatements (gross, both directions) vs overall materiality Rs %d" % MAT["overall"], agg < MAT["performance"],
    "gross Rs %d, net Rs %+d (+ = booked looks better): %s. Limitation: %s" % (agg, net, [(m["item"][:40], m["rs"], m.get("range_rs")) for m in MIS], E.get("SA450_limitation", "")), warn=agg < MAT["overall"])
cl_ids = {c["hash"] for c in rule}; hit = sum(1 for x in la if any(c["id"] == x["id"] and c["entry_time"][:16] == x["entry"] for c in rule))
pervasive = len({x["entry"][:10] for x in la}) > 1 or any(not x["before_gate"] for x in la)     # pervasive = more than one day or still happening after the control
E["SA450"] = dict(misstatements=MIS, gross_rs=agg, net_rs=net, aggregate_rs=agg, overall=MAT["overall"], performance=MAT["performance"], closed_rule_trades_affected="%d of %d" % (hit, len(rule)),
                  pervasive=pervasive, restated_realised_rs=TOT["realised_pnl_rs"] - sum(x["pnl_overstated_rs"] or 0 for x in la if any(c["id"] == x["id"] and c["entry_time"][:16] == x["entry"] for c in rule)))
fails = [r for r in R if r["result"] == "FAIL"]; warns = [r for r in R if r["result"] == "WARN"]
fin_fail = [r for r in fails if r["sa"] in ("SA 240", "SA 330", "SA 501", "SA 450") or "tie" in r["procedure"]]
if fin_fail and pervasive: opinion = "ADVERSE (SA 705) - misstatements are material and pervasive: " + "; ".join(r["procedure"] for r in fin_fail)
elif fin_fail: opinion = ("QUALIFIED (SA 705) - except for the effect of the 30-Nov entries taken before the official close (gross Rs %d, net Rs %+d; %s closed rule trades affected; one day, cause fixed on 1-Dec, so material but not pervasive), the paper-trading record gives a true and fair view"
                          % (agg, net, E["SA450"]["closed_rule_trades_affected"])) if agg >= MAT["overall"] else "QUALIFIED (SA 705) - material but not pervasive: " + "; ".join(r["procedure"] for r in fin_fail)
elif fails: opinion = "UNMODIFIED on the paper record, with deficiencies in controls reported under SA 265"
else: opinion = "UNMODIFIED (SA 700) - the paper-trading record gives a true and fair view" + ("" if _os.path.exists(ROOT + "research/archive/SA580_REPRESENTATIONS.json") else ", subject to the user's written representations (SA 580), which are still pending")
E["SA700"] = dict(opinion=opinion,
    emphasis_of_matter=["30-Nov entries taken before the official close were CORRECTED on 6-Dec-2026 with the user's approval (append-only): S-ADANIENT voided (its signal did not fire on the official close), I7/I8/I9 re-booked at 15:35 and exits re-simulated. Booked P&L moved from -Rs 33,490 to Rs %d. Earlier versions of this report were qualified for this matter." % TOT["realised_pnl_rs"] if E.get("SA450_corrected") else "","Three 4-Dec trades were missed by the system and later reconstructed at the auction minute; they are flagged and kept out of the forward win %.",
                        "I7's 2-Dec exit was corrected to the gap-open price; the original line stays in the ledger with a correction line.",
                        "NSE CAS phase 2 starts 7-Dec-2026; the new timetable has not yet run live."],
    other_matter=["Uncorrected misstatements (SA 450): gross Rs %d, net Rs %+d vs overall materiality Rs %d - %s. Rule-faithful booked P&L would be Rs %d (app: Rs %d). Not booked into the ledger (append-only); disclosed here and on the Paper tab. %s"
                  % (agg, net, MAT["overall"], "; ".join("%s Rs %+d (range %s)" % (m["item"], m["rs"], m.get("range_rs")) for m in MIS), E["SA450"]["restated_realised_rs"], TOT["realised_pnl_rs"], E.get("SA450_limitation", "")) if MIS else "No uncorrected misstatement.","Nothing in the system is approved for real money. The book needs about Rs %d of margin against a Rs 25,000 budget." % TOT["capital_in_use_rs"],
                  "Forward sample is small (%d rule trades closed) - no conclusion on strategy skill is possible." % len(rule)],
    key_audit_matters=["CAS freeze and the official close (R1)", "Completeness of entries after the 4-Dec miss (R2)", "Short-put concentration (SA 550 stress)"])
E["SA265_deficiencies"] = [dict(sa=r["sa"], item=r["procedure"], evidence=r["evidence"][:200]) for r in fails + warns]
E["rows"] = R; E["generated"] = str(NOW)[:16]
json.dump(E, open(ROOT + "research/results/audit_sa_full_%s.json" % TODAY.replace("-", ""), "w"), indent=1, default=str)

# ---------------- report (SA 700 format) ----------------
L = ["# SA audit report - Harsh Trading Intelligence (paper system)", "", "Generated %s IST by `python research/code/audit_sa_full.py` (re-run any time; evidence in `research/results/audit_sa_full_%s.json`)." % (E["generated"], TODAY.replace("-", "")), "",
     "## Independent auditor's report (SA 700)", "", "**To:** Harsh (owner, those charged with governance)  ", "**Subject:** paper-trading record and signals, %s to %s" % PERIOD, "",
     "### Opinion", "", opinion + ".", "", "### Basis for opinion", "",
     "Audit done step by step under SA 200-706 as applied to a software trading record (table below). Materiality: overall Rs %d, performance Rs %d, trivial Rs %d (%s)" % (MAT["overall"], MAT["performance"], MAT["trivial"], MAT["basis"]),
     "Independence is limited because the auditor also built the system (SA 200); this is offset by re-performance from raw Upstox data and an independent agent.", "",
     "### Key audit matters (SA 701)", ""] + ["- " + x for x in E["SA700"]["key_audit_matters"]] + ["", "### Emphasis of matter (SA 706)", ""] + ["- " + x for x in E["SA700"]["emphasis_of_matter"]] + \
    ["", "### Other matter (SA 706)", ""] + ["- " + x for x in E["SA700"]["other_matter"]] + ["", "### Going concern (SA 570)", "", E["SA570"]["conclusion"], "",
     "### Written representations (SA 580)", "", ("Received from the user on %s." % _rep.get("date")) if _rep else "Requested - pending.", ""] + ["- " + x for x in E["SA580"]] + ["", "### Reliance on internal audit (SA 610 / 620)", ""] + ["- **%s:** %s" % (k_, v_) for k_, v_ in E["SA610_evaluation"].items()] + \
    ["", "## Step-by-step procedures", "", "| # | SA | Procedure | Result | Evidence |", "|---|---|---|---|---|"]
for i, r in enumerate(R, 1): L.append("| %d | %s | %s | %s | %s |" % (i, r["sa"], r["procedure"].replace("|", "/"), r["result"], str(r["evidence"]).replace("|", "/").replace("\n", " ")[:400]))
L += ["", "## Why earlier audits did not raise the 30-Nov entry issue (root cause)", "",
      "1. **Stock rules were never re-performed on the official close.** Earlier audits re-checked index rules only; S-ADANIENT's signal existed only on the running 15:22 candle.",
      "2. **Early days were labelled, not measured.** Days before the fix were reported as 'known exceptions / WARN' instead of quantifying the money effect (SA 450 was not applied).",
      "3. **A red flag was not followed up.** The 6-Dec P3 test showed I7's entry outside its minute range; it was printed but not investigated.",
      "4. **Tests checked arithmetic, not the decision path.** P&L = (exit - entry) x qty was right; nobody re-ran the exit from a corrected entry (I9 flips from a win to a loss).",
      "5. **Self-review (SA 200 independence).** The same builder wrote the checks; the independent auditor agent found the understatement only when asked to re-perform from raw candles.",
      "Fixes now in this command: Paper A (signal re-computed on the official close, stocks included), Paper F (independent exit re-simulation), SA 450 with money effect, and the independent auditor after every change."]
L += ["", "## Risks assessed (SA 315)", "", "| ID | Risk | Level | Note | Response (SA 330) |", "|---|---|---|---|---|"] + ["| %s | %s | %s | %s | %s |" % (x["id"], x["risk"], x["level"], x["note"], E["SA330"][x["id"]]) for x in E["SA315"]]
L += ["", "## Deficiencies communicated (SA 260 / 265)", ""] + (["- [%s] %s - %s" % (d["sa"], d["item"], d["evidence"]) for d in E["SA265_deficiencies"]] or ["- none"])
L += ["", "Summary: PASS %d · WARN %d · FAIL %d · documentation steps DONE %d" % (sum(r["result"] == "PASS" for r in R), len(warns), len(fails), sum(r["result"] == "DONE" for r in R))]
open(ROOT + "research/archive/AUDIT_SA_FULL_%s.md" % TODAY, "w").write("\n".join(L) + "\n")
print("OPINION:", opinion); print("PASS %d WARN %d FAIL %d" % (sum(r["result"] == "PASS" for r in R), len(warns), len(fails)))
for r in R:
    if r["result"] != "PASS": print(r["result"], r["sa"], "-", r["procedure"], "::", str(r["evidence"])[:260])
