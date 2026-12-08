"""Whole-system audit for Harsh_Trading_Intelligence. Run after the pipeline: python system/audit_system.py
Checks data freshness, that every strategy is present and complete, that card numbers match the research files, live API access,
dashboard tabs (with and without JavaScript, desktop/phone, light/dark), ledger integrity and the test suite. Writes system/output/SYSTEM_AUDIT.md."""
import os, sys, json, glob, subprocess, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
R = common.ROOT; OUT = R + "system/output/"; rows = []
def chk(area, item, ok, detail=""): rows.append((area, item, "WARN" if isinstance(ok, str) and ok == "warn" else ("PASS" if bool(ok) else "FAIL"), str(detail)))

dec = json.load(open(sorted(glob.glob(OUT + "20*/decision.json"))[-1]))
ist = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
last_session = common.expected_session(ist)     # holiday- and CAS-aware (6-Dec-2026 audit: the old bdate_range + 15:35 rule treated 25-Dec as a session)

# 1. data freshness
chk("Data", "Pipeline output written today (UTC)", dec["run_at"][:10] == str(pd.Timestamp.now("UTC").date()), dec["run_at"][:16])
for u in ("NIFTY", "BANKNIFTY"):
    d = common.load_daily(u).index[-1]; chk("Data", f"{u} daily data up to last session", d >= last_session, f"last {d.date()} vs session {last_session.date()}")
import s2_common as S2
chk("Data", "India VIX up to last session", S2.VIX.index[-1] >= last_session - pd.Timedelta(days=3), str(S2.VIX.index[-1].date()))
stale = [f.split("/")[-1][:-4] for f in glob.glob(R + "data/stk/*.csv") if pd.read_csv(f, usecols=["t"]).t.iloc[-1] < str(last_session.date())]
import m9_pattern_scanner as m9
stale30 = [s for s in stale if s in m9.TOP30]
_early = (ist.date() == last_session.date() and ist.hour < 21) or (ist.date() > last_session.date() and (ist.hour, ist.minute) < (9, 15))   # Upstox publishes stock daily candles late (seen: not yet by 2 AM); the 3:47 PM run now builds them from minute candles
chk("Data", "30 scanner stocks up to last session", (not stale30) or ("warn" if _early else False), (f"stale: {stale30[:8]}" + (" - the last session's candle is not yet published by Upstox; the next run fetches it" if _early else "")) if stale30 else "all 30 current")
fx = [pd.read_csv(f).t.iloc[-1] for f in glob.glob(R + "data/fx/*.csv")]
chk("Data", "Forex pairs refreshed", len(fx) == 11 and min(fx) >= str((last_session - pd.Timedelta(days=4)).date()), f"{len(fx)} pairs, oldest {min(fx) if fx else None}")

# 2. every strategy present and complete
rules = {r["id"]: r for r in dec["rulebook"]["value"]["rules"]}
for rid in ["I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9", "I10", "I11", "I12", "I13", "M1"]:
    r = rules.get(rid); chk("Strategies", f"Rule {rid} present with trigger/today/probability", bool(r and r.get("trigger") and r.get("today") and r.get("probability")), (r or {}).get("name", "missing"))
s8 = dec.get("s80b80", {}).get("value", {})
for x in s8.get("sell80", []) + s8.get("buy80", []):
    chk("Strategies", f"{x['id']} evaluated", x.get("status") in ("FIRES", "WAITING", "NOT TRADABLE") and bool(x.get("today")), f"{x.get('status')} - {x.get('today', '')[:90]}")
chk("Strategies", "SELL-80 count = 11, BUY-80 count = 6", len(s8.get("sell80", [])) == 11 and len(s8.get("buy80", [])) == 6, f"{len(s8.get('sell80', []))} / {len(s8.get('buy80', []))}")
pr = dec.get("predict95", {}).get("value", {}).get("predictions", [])
chk("Strategies", "95% predictions: indices (24) + 30 stocks (60)", len(pr) >= 80, f"{len(pr)} predictions")
chk("Strategies", "Forex scanner ran", "firing" in dec.get("forex", {}).get("value", {}), f"{len(dec['forex']['value'].get('firing', []))} signals; refreshed {dec['forex']['value'].get('refreshed')}")
chk("Strategies", "Stock pattern scanner ran", "firing" in dec["pattern_scanner"]["value"], f"{len(dec['pattern_scanner']['value']['firing'])} hits")

# 3. card numbers match research files
h27 = json.load(open(R + "research/results/results_h27_plus080.json"))
chk("Numbers", "+0.80 Strategy card = research (47% / +8.0%)", abs(rules["I7"]["prob_pct"] - h27["plus080_call"]["win_pct"]) < 0.05 and abs(rules["I7"]["avg_pct"] - h27["plus080_call"]["avg_pct"]) < 0.05, f"{rules['I7']['prob_pct']} / {rules['I7']['avg_pct']}")
chk("Numbers", "+0.80 Sell-Put card = research", abs(rules["I8"]["prob_pct"] - h27["plus080_sellput"]["profitable_pct"]) < 0.05, rules["I8"]["prob_pct"])
chk("Numbers", "+0.80 BankNifty Sell-Put card = research", abs(rules["I9"]["prob_pct"] - h27["plus080_bn_sellput_either"]["profitable_pct"]) < 0.05, rules["I9"]["prob_pct"])
T = pd.read_csv(R + "research/results/h29_otm_expiry_trades.csv", parse_dates=["entry"]); r1 = S2.NIFTY.c.pct_change()
x = T[(T.und == "NIFTY") & (T.type == "PE") & (T.sessions == 3) & (T.otm == 3)]; x = x[r1.reindex(x.entry).values > 0]; rs = x.short_pnl * 65
chk("Numbers", "SELL-80 #1 recomputed from trades (225 / 93.3% / +₹800 / -₹44)", len(x) == 225 and abs((rs > 0).mean() * 100 - 93.3) < 0.1 and abs(rs[rs > 0].mean() - 800) < 1 and abs(rs[rs <= 0].mean() + 44) < 1,
    f"n={len(x)} win={(rs > 0).mean() * 100:.1f}% avg win {rs[rs > 0].mean():.0f} avg loss {rs[rs <= 0].mean():.0f}")
b = pd.read_csv(R + "research/results/h38_long_buy_pf3.csv"); bb = b[(b.und == "NIFTY") & (b.days == 215) & (b.strike == "80%") & (b.cond == "VIX>25")].iloc[0]
chk("Numbers", "BUY-80 #1 recomputed (85.9% / 88.0%, 5:1)", abs(bb.win_pre2016 - 85.9) < 0.1 and abs(bb.win_2016on - 88.0) < 0.1 and abs(bb.rr - 5.0) < 0.06, f"{bb.win_pre2016:.1f} / {bb.win_2016on:.1f}, rr {bb.rr:.2f}")
g = pd.read_csv(R + "research/results/h29_fail95_table.csv"); gg = g[(g.und == "NIFTY") & (g.type == "PE") & (g.sessions == 7) & (g.otm == 4)].iloc[0]
chk("Numbers", "Lost Strategy NIFTY card = research", abs(rules["I10"]["prob_pct"] - gg.short_win_pct) < 0.05, f"{rules['I10']['prob_pct']} vs {gg.short_win_pct}")

# 4. live API (Upstox through the token / proxy)
try:
    import data_fo
    ex = data_fo.live_expiries("NIFTY"); ch = data_fo.live_chain("NIFTY", ex[0]) if ex else pd.DataFrame()
    chk("Live API", "Upstox NIFTY option chain", len(ch) > 50, f"{len(ex)} expiries, {len(ch)} rows for {ex[0] if ex else '-'}")
except Exception as e: chk("Live API", "Upstox NIFTY option chain", False, str(e)[:120])
c7 = rules["I7"].get("contract") or {}
chk("Live API", "+0.80 card shows a live contract with target/stop", bool(c7.get("contract") and c7.get("target_price")), c7.get("contract", c7.get("error")))
chk("Live API", "Upstox token location", "warn" if not os.path.exists(R + "secrets/upstox_token.txt") and not os.environ.get("UPSTOX_ACCESS_TOKEN") else True,
    "no local token file - fine in the cloud (proxy), needed on the laptop" if not os.path.exists(R + "secrets/upstox_token.txt") else "secrets/upstox_token.txt present")

# 5. dashboard (Playwright)
js = r"""
const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const out = {};
  for (const [name, w, js, th] of [['desk', 1280, true, 'light'], ['nojs', 1280, false, 'light'], ['phone', 400, true, 'light'], ['dark', 1280, true, 'dark']]) {
    const c = await b.newContext({ viewport: { width: w, height: 900 }, javaScriptEnabled: js, colorScheme: th }); const p = await c.newPage(); const errs = []; p.on('pageerror', x => errs.push(x.message));
    await p.goto('file://' + process.argv[2]); await p.waitForTimeout(400);
    const vis = async () => p.evaluate(() => [...document.querySelectorAll('section.view')].filter(s => getComputedStyle(s).display !== 'none').map(s => s.id).join(','));
    const tabs = await p.$$eval('nav.tabs a', a => a.map(x => x.textContent)); const res = {};
    for (const t of tabs) { await p.click(`nav.tabs a:text-is("${t}")`); await p.waitForTimeout(120); res[t] = await vis(); }
    out[name] = { errs, tabs: res, overflow: await p.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), bg: await p.evaluate(() => getComputedStyle(document.body).backgroundColor) };
    await c.close(); }
  console.log(JSON.stringify(out)); await b.close(); })();
"""
open("/tmp/_audit_dash.js", "w").write(js)
try:
    o = json.loads(subprocess.run(["node", "/tmp/_audit_dash.js", OUT + "DASHBOARD.html"], capture_output=True, text=True, timeout=180).stdout)
    for k, v in o.items():
        ok = all(v["tabs"][t].count(",") == 0 and v["tabs"][t] for t in v["tabs"]) and len(v["tabs"]) == 8
        chk("Dashboard", f"{k}: all 8 tabs open exactly one section", ok, ", ".join(f"{t}->{s}" for t, s in v["tabs"].items()))
        chk("Dashboard", f"{k}: no script errors", not v["errs"], v["errs"][:2])
        chk("Dashboard", f"{k}: no horizontal scroll", not v["overflow"], v["bg"])
except Exception as e: chk("Dashboard", "Playwright check", "warn", f"skipped: {str(e)[:100]} (needs node + playwright)")
html = open(OUT + "DASHBOARD.html").read()
chk("Dashboard", "Branded title Harsh_Trading_Intelligence", "<title>Harsh_Trading_Intelligence</title>" in html, "")
for s in ["RARE EVENTS", "RANGE, NOT DIRECTION", "FUTURES", "+0.80 Strategy", "SELL-80", "BUY-80", "Lost Strategy", "95% predictions", "Forex", "Tested ideas that lost money", "Today at a glance"]:
    chk("Dashboard", f"Today page shows '{s}'", s in html, "")

# 5b. SYS-4.0 audit items (ChatGPT audits): full truth on every card and signal
try:
    TR = json.load(open(R + "research/results/results_h39_truth.json"))
    need = ["SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #4", "SELL-80 #9", "SELL-80 #10", "SELL-80 #11", "I1", "I5", "I6", "I7", "I8", "I9", "I11", "BUY-80", "FOREX", "LOST-NIFTY", "STOCK-1:2"]
    chk("Truth", "Truth registry covers every deployed family", all(k in TR for k in need), [k for k in need if k not in TR] or "all present")
    chk("Truth", "Nothing labelled APPROVED without a forward record", not any(isinstance(v, dict) and v.get("status") == "APPROVED" for v in TR.values()), TR.get("meta", {}).get("why_none_approved", "")[:120])
    chk("Truth", "SELL-80 #4 marked REJECTED (no better than random weeks)", TR["SELL-80 #4"]["status"] == "REJECTED", TR["SELL-80 #4"]["random_filter_p_avg"])
    for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #4"):
        sl = TR[k]["slippage"]["1.0"]["win_pct"]; chk("Truth", f"{k} card shows the Rs 1 worse-fill win rate", f"{sl}%" in html, f"{sl}%")
    chk("Truth", "Every card shows 'Never tested' list", html.count("Never tested") >= 10, html.count("Never tested"))
    sig = json.load(open(OUT + "signals.json"))["signals"]
    chk("Truth", "Every phone-app signal carries an evidence label", all(s_.get("evidence") not in (None, "NOT AUDITED") for s_ in sig), [s_["id"] for s_ in sig if s_.get("evidence") in (None, "NOT AUDITED")] or f"{len(sig)} signals")
except Exception as e_: chk("Truth", "Truth registry", False, str(e_)[:150])

chk("Truth", "Futures stop is computed from the futures price (not spot)", 'br["near_price"] - tv["stop_distance_pts"]' in open(R + "system/tabs_simple.py").read(), "tabs_simple futures card")
w = open(R + "phone_app/worker.js").read()
chk("Security", "Phone app PIN lockout after wrong tries", "pin_fails" in w, "")
import re as _re
chk("Security", "Phone app never stores Kotak MPIN", not any("mpin" in ln.lower() for ln in w.splitlines() if _re.search(r"KV\.put|\.put\(", ln)), "no KV write contains mpin")
chk("Security", "Relay requires HMAC signature + 120 s window", "compare_digest" in open(R + "relay/relay.py").read() and "> 120" in open(R + "relay/relay.py").read(), "")
nc = subprocess.run(["node", "--check", R + "phone_app/worker.js"], capture_output=True, text=True)
chk("Security", "Phone app script parses (node --check)", nc.returncode == 0, nc.stderr[:150])

# 5c. Audit round 4 (SYS-4.1)
try:
    R40 = json.load(open(R + "research/results/results_h40_round4.json"))
    chk("Round 4", "SELL-80 #1-#3 reconstructed from raw NSE file (all entries traded closes)", all(list(R40[k]["A"]["price_type_counts"].keys()) == ["traded close (official close of a traded contract)"] for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3")), {k: R40[k]["A"]["trades"] for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3")})
    chk("Round 4", "Multiple-testing correction reported (cells searched)", R40["meta"]["cells_searched_when_rules_were_found"] > 1000, R40["meta"]["cells_searched_when_rules_were_found"])
    chk("Round 4", "Worst open loss shown on SELL-80 #1 card", f'{-R40["SELL-80 #1"]["B"]["worst_intraday_loss_rs"]:,}' in html, R40["SELL-80 #1"]["B"]["worst_intraday_loss_rs"])
    TR4 = json.load(open(R + "research/results/results_h39_truth.json"))
    chk("Round 4", "Naked short-option rules failing the Rs 25,000 risk budget are REJECTED", all(TR4[k]["status"] == "REJECTED" for k in ("SELL-80 #1", "SELL-80 #2", "SELL-80 #3", "SELL-80 #9", "SELL-80 #10", "SELL-80 #11", "I11", "LOST-NIFTY")), "")
    chk("Round 4", "BUY-80 real-price check used the full 2016-2026 option file", TR4["BUY-80"].get("option_data_range", "").startswith("2016"), TR4["BUY-80"].get("option_data_range"))
except Exception as e_: chk("Round 4", "Round 4 results", False, str(e_)[:150])
sg = json.load(open(OUT + "signals.json"))
chk("Round 4", "Every strategy on the phone has target/stop/risk-reward/max-loss shown up front", all(a.get("plan") and (a["plan"].get("target") or a["plan"].get("stop")) for a in sg["all_strategies"] if a["status"] != "NOT TRADABLE" and a["id"] not in ("I6",)),
    [a["id"] for a in sg["all_strategies"] if not (a.get("plan") and (a["plan"].get("target") or a["plan"].get("stop")))][:10] or f'{len(sg["all_strategies"])} strategies')
chk("Round 4", "Phone: Buy/Sell button only when the strategy FIRES (client)", 'on=a.status==="FIRES"' in w and 'if(s.status!=="FIRES"){alert2' in w, "")
chk("Round 4", "Phone: server blocks orders for non-firing / mismatched strategies", 'ok.status !== "FIRES"' in w and "does not belong to that strategy" in w, "")
try:
    import ledger as _L
    vc = _L.verify_completeness(); chk("Governance", "Strategy ledger complete (every manifest id has a line)", vc["complete"] and vc["manifests"] > 0, vc)
    an = json.load(open(OUT + "LEDGER_ANCHOR.json")); chk("Governance", "Ledger anchor written (head hashes)", bool(an.get("heads")), an.get("anchored_at_utc"))
except Exception as e_: chk("Governance", "Ledger completeness/anchor", False, str(e_)[:150])

try:
    ST = json.load(open(R + "research/results/results_h42_stars.json"))
    chk("Stars", "Star rating covers every strategy", set(ST["strategies"]) >= {a["id"] for a in sg["all_strategies"]}, ST["counts"])
    chk("Stars", "Audited 2-star swing strategy present with its audit (SWING #1, H-46)", any(a["id"] == "SWING #1" for a in sg["all_strategies"]) and json.load(open(R + "research/results/results_h46_two_star_audit.json"))["DIVISLAB | closed near day low (IBS<0.1) & above 200DMA | hold 60"]["passed"], "")
    chk("Stars", "I13 shown as NOT TRADABLE (BANKNIFTY options listed ~10 months)", next(a for a in sg["all_strategies"] if a["id"] == "I13")["status"] == "NOT TRADABLE", "")
    chk("Stars", "Every phone strategy carries its rating", all(a.get("rating") for a in sg["all_strategies"]), "")
    chk("Stars", "Dashboard shows stars and sorts best first", html.count('class="stars"') >= 20, html.count('class="stars"'))
except Exception as e_: chk("Stars", "Star rating", False, str(e_)[:150])
chk("Links", "Link to Harsh Gangrade Finance site in app and dashboard", "harshgangradefinance.harshgangrade100.workers.dev" in w and "harshgangradefinance.harshgangrade100.workers.dev" in html, "")

try:
    PS = json.load(open(OUT + "paper_state.json"))
    chk("Paper", "Paper trading state written this run", PS.get("updated", "")[:10] == str(ist.date()), PS.get("updated"))
    chk("Paper", "Every strategy has a forward scorecard line", {a["id"] for a in sg["all_strategies"]} <= set(PS.get("scorecard", {})), "%d lines (+ paper-only spread versions such as I7S)" % len(PS.get("scorecard", {})))
    chk("Paper", "Daily audit report exists for the last trading day", os.path.exists(OUT + f"reports/{common.expected_session(ist).date()}.json"), PS.get("reports", [])[-1:] )   # no report on weekends / NSE holidays (6-Dec-2026)
    chk("Paper", "Phone app has the Paper tab and report viewer", 'data-t="paper"' in w and "/api/report" in w, "")
except Exception as e_: chk("Paper", "Paper trading", False, str(e_)[:150])

# 5b. RECONCILIATION (substantive, added 5-Dec-2026 after the stale-data incident: the old checks tested that code ran, not that the
#     right trades happened). Days before FIX_DAY are reported as known, corrected exceptions; from FIX_DAY on any exception FAILS.
try:
    import ledger as _L
    FIX_DAY = "2026-12-07"
    _ist = lambda u: pd.Timestamp(u).tz_convert("Asia/Kolkata")
    runs = _L.read("strategy_runs"); trades = _L.read("paper_trades"); exits_ = {e["trade_hash"]: e for e in _L.read("paper_exits")}
    skips = _L.read("paper_skips"); bad_sk = {x.get("corrects") for x in skips if x.get("corrects")}
    # every trading day from the forward start to the last session whose close should be in (NSE holidays skipped) - not only days with a run
    _last = common.expected_session(); days = [str(x.date()) for x in pd.bdate_range("2026-11-27", _last) if common.is_trading_day(x)][-15:]
    sigl = _L.read("strategy_signals")
    def _expiry_of(i, d):      # the contract the rule fired with that day (signal ledger) -> its expiry
        for r_ in sigl:
            if r_.get("id") == i and r_.get("date") == d and r_.get("status") == "FIRES" and r_.get("contracts"):
                q_ = str(r_["contracts"][0].get("symbol", "")).split()
                if len(q_) > 1: return q_[1]
        return None
    LATE = ("after options stopped", "after 3:30", "could not be traded after the close")
    stale, missing, cover, known = [], [], [], []
    for d in days:
        ck = common.cas(d)["close_known"]; dc = common.cas(d)["deriv_close"]
        cr = [m for m in runs if str(_ist(m["recorded_at_utc"]).date()) == d and (lambda t: ck <= (t.hour, t.minute) <= (dc[0], dc[1] + 1))(_ist(m["recorded_at_utc"]))]
        if not cr: (cover if d >= FIX_DAY else known).append(f"{d}: no run inside the entry window"); continue
        if not any(str((m.get("data_snapshot") or {}).get("data_date")) == d for m in cr):      # any run in the window on today's data (a retry counts)
            (stale if d >= FIX_DAY else known).append(f"{d}: every entry-window run used data of {(cr[0].get('data_snapshot') or {}).get('data_date')}")
        fires = {x.split("=")[0] for m in runs if str(_ist(m["recorded_at_utc"]).date()) == d and str((m.get("data_snapshot") or {}).get("data_date")) == d
                 and (lambda t: (t.hour, t.minute) >= ck)(_ist(m["recorded_at_utc"])) for x in (m.get("statuses") or []) if x.endswith("=FIRES")}
        for i in sorted(fires):
            ex_ = _expiry_of(i, d)
            entered = any(t["id"] == i and t.get("entry_date") == d for t in trades)
            open_before = ex_ is not None and any(t["id"] == i and t.get("expiry") == ex_ and t.get("entry_date", "") < d and (t["hash"] not in exits_ or str(exits_[t["hash"]].get("exit_time", ""))[:10] >= d) for t in trades)
            skipped = any(x["id"] == i and x["date"] == d and x["hash"] not in bad_sk and not x.get("corrects") and not any(w in x.get("reason", "") for w in LATE) for x in skips)
            if not (entered or open_before or skipped): (missing if d >= FIX_DAY else known).append(f"{d}: {i} fired on the close - no entry, no open trade of that expiry, no valid skip (a WRONG fire shows here too; the re-performance check tells which)")
    chk("Reconciliation", "Closing entry run used TODAY's data (every session)", not stale, "; ".join(stale[-5:]) or f"{len(days)} trading sessions checked")
    chk("Reconciliation", "Every strategy firing on the close has an entry / open trade of that expiry / valid skip", not missing, "; ".join(missing[-6:]) or "complete")
    chk("Reconciliation", "A closing entry run happened every trading session", not cover, "; ".join(cover[-5:]) or "complete")
    _ny = str(pd.Timestamp.now().year + 1)
    chk("Calendar", "Next year's NSE holiday list is loaded (common.NSE_HOLIDAYS)", any(h.startswith(_ny) for h in common.NSE_HOLIDAYS) or ("warn" if pd.Timestamp.now().month == 12 else True),
        f"add the {_ny} NSE trading holidays from the NSE circular before 1 Jan" if not any(h.startswith(_ny) for h in common.NSE_HOLIDAYS) else "loaded")
    chk("Reconciliation", "Known exceptions before the 5-Dec fix (corrected in the ledger)", "warn" if known else True, "; ".join(known[-6:]) or "none")
    dev, n_dev = [], 0
    for t in trades:
        u = str(t.get("symbol", "")).split()[0]
        if t.get("underlying_at_entry") and not t.get("manual") and u in ("NIFTY", "BANKNIFTY"):
            n_dev += 1; D_ = common.load_daily(u, allow_provisional=False); d0 = pd.Timestamp(t["entry_date"])
            if d0 in D_.index and abs(t["underlying_at_entry"] / D_.c.loc[d0] - 1) > 0.0015: dev.append(f"{t['id']} {t['entry_date']}: {t['underlying_at_entry']} vs close {D_.c.loc[d0]}")
    chk("Reconciliation", "Index entries were made on the official close (within 0.15%)", (not dev) if n_dev else "warn", "; ".join(dev[-5:]) or (f"{n_dev} entries tested, all match" if n_dev else "0 entries testable yet (no non-manual index entry with a recorded underlying)"))
    i10 = [t for t in trades if t["id"] == "I10" and not t.get("manual") and t.get("expiry")]
    w7 = [f"{t['entry_date']}->{t['expiry']}" for t in i10 if int(np.busday_count(t["entry_date"], t["expiry"], holidays=sorted(common.NSE_HOLIDAYS))) != 7]
    chk("Reconciliation", "I10 entries only exactly 7 sessions before expiry", (not w7) if i10 else "warn", "; ".join(w7) or (f"{len(i10)} tested" if i10 else "0 rule-made I10 entries yet"))
    # re-performance (SA 520/530 style): recompute deterministic index-rule conditions from the official closes and compare with the
    # status the system recorded in the closing runs on that day's data (I10, SELL-80 #1-#8, I7/I8/I9). NSE holidays are ignored.
    N_ = common.load_daily("NIFTY", allow_provisional=False).c; B_ = common.load_daily("BANKNIFTY", allow_provisional=False).c
    V_ = pd.read_csv(common.DATA + "VIX.csv", parse_dates=["t"]).set_index("t").c
    def _tue(d0, n):
        d = pd.Timestamp(d0) + pd.Timedelta(days=1); o = []
        while len(o) < n:
            if d.weekday() == 1: o.append(d)
            d += pd.Timedelta(days=1)
        return o
    rp_bad, rp_known, rp_n = [], [], 0
    for d in days:
        D0 = pd.Timestamp(d)
        if D0 not in N_.index or D0 not in B_.index: continue
        i, j = N_.index.get_loc(D0), B_.index.get_loc(D0); ch = N_.iloc[i] / N_.iloc[i - 1] - 1; bch = B_.iloc[j] / B_.iloc[j - 1] - 1; vx = float(V_.asof(D0))
        EXN = [x for x in common.option_expiries("NIFTY") if x > D0][:4] or _tue(D0, 4)
        ses = [int(np.busday_count(D0.date(), x.date(), holidays=sorted(common.NSE_HOLIDAYS))) for x in EXN]; b = B_.iloc[: j + 1]
        dd20 = float(b.iloc[-1] / b.iloc[-20:].max() - 1) * 100; rv20 = float(np.log(b).diff().iloc[-20:].std() * np.sqrt(252) * 100); m50 = bool(b.iloc[-1] > b.rolling(50).mean().iloc[-1])
        EXB = [x for x in common.option_expiries("BANKNIFTY") if x > D0] or _tue(D0, 12)
        mon = sorted({max(x for x in EXB if x.month == m.month and x.year == m.year) for m in EXB}); mk = int(np.busday_count(D0.date(), mon[0].date(), holidays=sorted(common.NSE_HOLIDAYS))) if mon else None
        exp = {"SELL-80 #1": ch > 0 and 3 in ses, "SELL-80 #2": ch >= 0.008 and 3 in ses, "SELL-80 #3": ch >= 0.008 and 3 in ses, "SELL-80 #4": ch > 0 and vx < 16 and 7 in ses,
               "I7": ch >= 0.008, "I8": ch >= 0.008, "I9": ch >= 0.008 or 0.01 <= bch < 0.015, "I10": 7 in ses,
               "SELL-80 #5": dd20 > -3 and bch > 0 and mk == 3, "SELL-80 #6": vx < 16 and bch > 0 and mk == 5, "SELL-80 #7": rv20 < 15 and bch > 0 and mk == 7, "SELL-80 #8": vx < 18 and m50 and mk == 5}
        got = {}
        for m in runs:
            if str(_ist(m["recorded_at_utc"]).date()) == d and str((m.get("data_snapshot") or {}).get("data_date")) == d:
                for x in m.get("statuses") or []: a_, s_ = x.split("=", 1); got[a_] = s_
        for rid, e in exp.items():
            if rid not in got: (rp_bad if d >= FIX_DAY else rp_known).append(f"{d} {rid}: no status recorded on that day's data"); continue
            rp_n += 1
            if (got[rid] == "FIRES") != bool(e): (rp_bad if d >= FIX_DAY else rp_known).append(f"{d} {rid}: system {got[rid]}, recomputed {'FIRES' if e else 'not firing'}")
    chk("Reconciliation", "Index-rule decisions re-performed from official closes match the system", not rp_bad, "; ".join(rp_bad[-5:]) or (lambda mk_, ms_: f"{rp_n - mk_} of {rp_n} compared rule-days match; known before the fix: {mk_} mismatches, {ms_} rule-days without a run on that day's data")(sum(1 for x in rp_known if "recomputed" in x), sum(1 for x in rp_known if "no status" in x)))
    ps = json.load(open(OUT + "paper_state.json")); tot = sum(int(e.get("pnl_rs", 0)) for h, e in exits_.items() if not e.get("void"))
    chk("Reconciliation", "Booked P&L in the app = sum of ledger exits", tot == ps["totals"]["realised_pnl_rs"], f"ledger {tot} vs app {ps['totals']['realised_pnl_rs']}")
except Exception as e_: chk("Reconciliation", "Reconciliation checks ran", False, str(e_)[:160])

# 6. ledger + tests
try:
    import ledger; v = ledger.verify(); chk("Governance", "Forward ledger hash chain intact", bool(v.get("ok", v) if isinstance(v, dict) else v), str(v)[:120])
except Exception as e: chk("Governance", "Forward ledger hash chain intact", False, str(e)[:120])
t = subprocess.run([sys.executable, "-m", "pytest", "-q", R + "system/tests"], capture_output=True, text=True, env=dict(os.environ, SL_TEST_MODE="1"))
chk("Tests", "Automated test suite", t.returncode == 0, t.stdout.strip().splitlines()[-1] if t.stdout.strip() else t.stderr[-200:])

D = pd.DataFrame(rows, columns=["Area", "Check", "Result", "Detail"])
n = D.Result.value_counts().to_dict()
md = [f"# Harsh_Trading_Intelligence - System Audit ({ist:%Y-%m-%d %H:%M} IST)", "", f"**PASS {n.get('PASS', 0)} · WARN {n.get('WARN', 0)} · FAIL {n.get('FAIL', 0)}** (last completed session: {last_session.date()})", "",
      "| Area | Check | Result | Detail |", "|---|---|---|---|"] + [f"| {a} | {c} | {'✅' if r == 'PASS' else '⚠️' if r == 'WARN' else '❌'} {r} | {d.replace('|', '/')[:220]} |" for a, c, r, d in rows]
open(OUT + "SYSTEM_AUDIT.md", "w").write("\n".join(md) + "\n")
print("\n".join(md[:3])); print(D[D.Result != "PASS"].to_string(index=False) if (D.Result != "PASS").any() else "all checks passed")
