# Harsh_Trading_Intelligence - System Audit (2026-12-24 16:55 IST)

**PASS 110 · WARN 3 · FAIL 6** (last completed session: 2026-12-24)

| Area | Check | Result | Detail |
|---|---|---|---|
| Data | Pipeline output written today (UTC) | ✅ PASS | 2026-12-24 11:25 |
| Data | NIFTY daily data up to last session | ✅ PASS | last 2026-12-24 vs session 2026-12-24 |
| Data | BANKNIFTY daily data up to last session | ✅ PASS | last 2026-12-24 vs session 2026-12-24 |
| Data | India VIX up to last session | ✅ PASS | 2026-12-23 |
| Data | 30 scanner stocks up to last session | ✅ PASS | all 30 current |
| Data | Forex pairs refreshed | ✅ PASS | 11 pairs, oldest 2026-12-24 |
| Strategies | Rule I1 present with trigger/today/probability | ✅ PASS | Crash buy: VIX first close >= 30 |
| Strategies | Rule I2 present with trigger/today/probability | ✅ PASS | Long-term deep ITM Nifty call (any day) |
| Strategies | Rule I3 present with trigger/today/probability | ✅ PASS | Nifty below 200-DMA: long-term deep ITM call |
| Strategies | Rule I4 present with trigger/today/probability | ✅ PASS | Deep fall + fear: 3-month call |
| Strategies | Rule I5 present with trigger/today/probability | ✅ PASS | Nifty below 200-DMA: monthly call, +20% target |
| Strategies | Rule I6 present with trigger/today/probability | ✅ PASS | BANKNIFTY monthly long straddle (Category B) |
| Strategies | Rule I7 present with trigger/today/probability | ✅ PASS | +0.80 Strategy (BUY CALL, 1:2) |
| Strategies | Rule I8 present with trigger/today/probability | ✅ PASS | +0.80 Sell-Put (SELL PUT, high win rate) |
| Strategies | Rule I9 present with trigger/today/probability | ✅ PASS | +0.80 BankNifty Sell-Put |
| Strategies | Rule I10 present with trigger/today/probability | ✅ PASS | Lost Strategy (opposite) - NIFTY weekly Sell-Put 4% OTM |
| Strategies | Rule I11 present with trigger/today/probability | ✅ PASS | Lost Strategy (opposite) - stocks Sell-Put 10% OTM |
| Strategies | Rule I12 present with trigger/today/probability | ✅ PASS | Fear Buy 3Y: VIX above 25 -> 3.4-year NIFTY call |
| Strategies | Rule I13 present with trigger/today/probability | ✅ PASS | Deep Fall 3Y: NIFTY 15% down -> 3.4-year BANKNIFTY call |
| Strategies | Rule M1 present with trigger/today/probability | ✅ PASS | Mid-trade exit warning |
| Strategies | SELL-80 #1 evaluated | ✅ PASS | WAITING - NIFTY -0.96% · VIX 12.7 (last close) · condition not met · expiry 2026-12-29 is 3 sessions |
| Strategies | SELL-80 #2 evaluated | ✅ PASS | WAITING - NIFTY -0.96% · VIX 12.7 (last close) · condition not met · expiry 2026-12-29 is 3 sessions |
| Strategies | SELL-80 #3 evaluated | ✅ PASS | WAITING - NIFTY -0.96% · VIX 12.7 (last close) · condition not met · expiry 2026-12-29 is 3 sessions |
| Strategies | SELL-80 #4 evaluated | ✅ PASS | WAITING - NIFTY -0.96% · VIX 12.7 (last close) · condition not met · next entry day ≈ 2026-12-25 |
| Strategies | SELL-80 #5 evaluated | ✅ PASS | WAITING - BANKNIFTY -0.02% · VIX 12.7 · 20-day high gap -2.8% · 20-day vol 15.7% · condition not met |
| Strategies | SELL-80 #6 evaluated | ✅ PASS | WAITING - BANKNIFTY -0.02% · VIX 12.7 · 20-day high gap -2.8% · 20-day vol 15.7% · condition not met |
| Strategies | SELL-80 #7 evaluated | ✅ PASS | WAITING - BANKNIFTY -0.02% · VIX 12.7 · 20-day high gap -2.8% · 20-day vol 15.7% · condition not met |
| Strategies | SELL-80 #8 evaluated | ✅ PASS | WAITING - BANKNIFTY -0.02% · VIX 12.7 · 20-day high gap -2.8% · 20-day vol 15.7% · condition MET · n |
| Strategies | SELL-80 #9 evaluated | ✅ PASS | WAITING - 6 stock(s) meet the condition: TCS, BHARTIARTL, ADANIPORTS, HCLTECH, TECHM, ULTRACEMCO · m |
| Strategies | SELL-80 #10 evaluated | ✅ PASS | WAITING - 0 stock(s) meet the condition: none · monthly expiry 2026-12-29 is 3 sessions away (enter  |
| Strategies | SELL-80 #11 evaluated | ✅ PASS | WAITING - 6 stock(s) meet the condition: TCS, BHARTIARTL, ADANIPORTS, HCLTECH, TECHM, ULTRACEMCO · m |
| Strategies | BUY-80 #1 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | BUY-80 #2 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | BUY-80 #3 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | BUY-80 #4 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | BUY-80 #5 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | BUY-80 #6 evaluated | ✅ PASS | WAITING - India VIX 12.7 (needs above 25) |
| Strategies | SELL-80 count = 11, BUY-80 count = 6 | ✅ PASS | 11 / 6 |
| Strategies | 95% predictions: indices (24) + 30 stocks (60) | ✅ PASS | 84 predictions |
| Strategies | Forex scanner ran | ✅ PASS | 1 signals; refreshed 11 |
| Strategies | Stock pattern scanner ran | ✅ PASS | 4 hits |
| Numbers | +0.80 Strategy card = research (47% / +8.0%) | ✅ PASS | 46.7 / 8.0 |
| Numbers | +0.80 Sell-Put card = research | ✅ PASS | 84.1 |
| Numbers | +0.80 BankNifty Sell-Put card = research | ✅ PASS | 80.1 |
| Numbers | SELL-80 #1 recomputed from trades (225 / 93.3% / +₹800 / -₹44) | ✅ PASS | n=225 win=93.3% avg win 800 avg loss -44 |
| Numbers | BUY-80 #1 recomputed (85.9% / 88.0%, 5:1) | ✅ PASS | 85.9 / 88.0, rr 5.04 |
| Numbers | Lost Strategy NIFTY card = research | ✅ PASS | 94.9 vs 94.9 |
| Live API | Upstox NIFTY option chain | ✅ PASS | 18 expiries, 370 rows for 2026-12-29 |
| Live API | +0.80 card shows a live contract with target/stop | ✅ PASS | NIFTY 2027-01-25 25300 CE |
| Live API | Upstox token location | ⚠️ WARN | no local token file - fine in the cloud (proxy), needed on the laptop |
| Dashboard | desk: all 8 tabs open exactly one section | ✅ PASS | Today->v-today, Rulebook->v-rulebook, Overview->v-overview, Options scanner->v-options, Futures scanner->v-futures, Forecasts->v-forecast, Risk->v-risk, Research & validation->v-research |
| Dashboard | desk: no script errors | ✅ PASS | [] |
| Dashboard | desk: no horizontal scroll | ✅ PASS | rgb(243, 245, 250) |
| Dashboard | nojs: all 8 tabs open exactly one section | ✅ PASS | Today->v-today, Rulebook->v-rulebook, Overview->v-overview, Options scanner->v-options, Futures scanner->v-futures, Forecasts->v-forecast, Risk->v-risk, Research & validation->v-research |
| Dashboard | nojs: no script errors | ✅ PASS | [] |
| Dashboard | nojs: no horizontal scroll | ✅ PASS | rgb(243, 245, 250) |
| Dashboard | phone: all 8 tabs open exactly one section | ✅ PASS | Today->v-today, Rulebook->v-rulebook, Overview->v-overview, Options scanner->v-options, Futures scanner->v-futures, Forecasts->v-forecast, Risk->v-risk, Research & validation->v-research |
| Dashboard | phone: no script errors | ✅ PASS | [] |
| Dashboard | phone: no horizontal scroll | ✅ PASS | rgb(243, 245, 250) |
| Dashboard | dark: all 8 tabs open exactly one section | ✅ PASS | Today->v-today, Rulebook->v-rulebook, Overview->v-overview, Options scanner->v-options, Futures scanner->v-futures, Forecasts->v-forecast, Risk->v-risk, Research & validation->v-research |
| Dashboard | dark: no script errors | ✅ PASS | [] |
| Dashboard | dark: no horizontal scroll | ✅ PASS | rgb(12, 17, 28) |
| Dashboard | Branded title Harsh_Trading_Intelligence | ✅ PASS |  |
| Dashboard | Today page shows 'RARE EVENTS' | ✅ PASS |  |
| Dashboard | Today page shows 'RANGE, NOT DIRECTION' | ✅ PASS |  |
| Dashboard | Today page shows 'FUTURES' | ✅ PASS |  |
| Dashboard | Today page shows '+0.80 Strategy' | ✅ PASS |  |
| Dashboard | Today page shows 'SELL-80' | ✅ PASS |  |
| Dashboard | Today page shows 'BUY-80' | ✅ PASS |  |
| Dashboard | Today page shows 'Lost Strategy' | ✅ PASS |  |
| Dashboard | Today page shows '95% predictions' | ✅ PASS |  |
| Dashboard | Today page shows 'Forex' | ✅ PASS |  |
| Dashboard | Today page shows 'Tested ideas that lost money' | ✅ PASS |  |
| Dashboard | Today page shows 'Today at a glance' | ✅ PASS |  |
| Truth | Truth registry covers every deployed family | ✅ PASS | all present |
| Truth | Nothing labelled APPROVED without a forward record | ✅ PASS | No strategy has a forward (after 28-Nov-2026) record yet. Every number is from history that was also used to pick the ru |
| Truth | SELL-80 #4 marked REJECTED (no better than random weeks) | ✅ PASS | 0.577 |
| Truth | SELL-80 #1 card shows the Rs 1 worse-fill win rate | ✅ PASS | 79.6% |
| Truth | SELL-80 #2 card shows the Rs 1 worse-fill win rate | ✅ PASS | 92.1% |
| Truth | SELL-80 #3 card shows the Rs 1 worse-fill win rate | ✅ PASS | 78.9% |
| Truth | SELL-80 #4 card shows the Rs 1 worse-fill win rate | ✅ PASS | 86.0% |
| Truth | Every card shows 'Never tested' list | ✅ PASS | 28 |
| Truth | Every phone-app signal carries an evidence label | ✅ PASS | 14 signals |
| Truth | Futures stop is computed from the futures price (not spot) | ✅ PASS | tabs_simple futures card |
| Security | Phone app PIN lockout after wrong tries | ✅ PASS |  |
| Security | Phone app never stores Kotak MPIN | ✅ PASS | no KV write contains mpin |
| Security | Relay requires HMAC signature + 120 s window | ✅ PASS |  |
| Security | Phone app script parses (node --check) | ✅ PASS |  |
| Round 4 | SELL-80 #1-#3 reconstructed from raw NSE file (all entries traded closes) | ✅ PASS | {'SELL-80 #1': 225, 'SELL-80 #2': 76, 'SELL-80 #3': 76} |
| Round 4 | Multiple-testing correction reported (cells searched) | ✅ PASS | 8578 |
| Round 4 | Worst open loss shown on SELL-80 #1 card | ✅ PASS | -90408 |
| Round 4 | Naked short-option rules failing the Rs 25,000 risk budget are REJECTED | ✅ PASS |  |
| Round 4 | BUY-80 real-price check used the full 2016-2026 option file | ✅ PASS | 2016-01-01 to 2026-11-27 |
| Round 4 | Every strategy on the phone has target/stop/risk-reward/max-loss shown up front | ✅ PASS | 31 strategies |
| Round 4 | Phone: Buy/Sell button only when the strategy FIRES (client) | ✅ PASS |  |
| Round 4 | Phone: server blocks orders for non-firing / mismatched strategies | ✅ PASS |  |
| Governance | Strategy ledger complete (every manifest id has a line) | ✅ PASS | {'manifests': 181, 'missing': [], 'complete': True} |
| Governance | Ledger anchor written (head hashes) | ✅ PASS | 2026-12-24 11:25:34.222489+00:00 |
| Stars | Star rating covers every strategy | ✅ PASS | {'5': 3, '4': 2, '3': 11, '2': 7, '1': 8} |
| Stars | Audited 2-star swing strategy present with its audit (SWING #1, H-46) | ✅ PASS |  |
| Stars | I13 shown as NOT TRADABLE (BANKNIFTY options listed ~10 months) | ✅ PASS |  |
| Stars | Every phone strategy carries its rating | ✅ PASS |  |
| Stars | Dashboard shows stars and sorts best first | ✅ PASS | 31 |
| Links | Link to Harsh Gangrade Finance site in app and dashboard | ✅ PASS |  |
| Paper | Paper trading state written this run | ✅ PASS | 2026-12-24 16:55 |
| Paper | Every strategy has a forward scorecard line | ✅ PASS | 32 lines (+ paper-only spread versions such as I7S) |
| Paper | Daily audit report exists for the last trading day | ✅ PASS | ['cas_probe_2026-12-24'] |
| Paper | Phone app has the Paper tab and report viewer | ✅ PASS |  |
| Reconciliation | Closing entry run used TODAY's data (every session) | ✅ PASS | 15 trading sessions checked |
| Reconciliation | Every strategy firing on the close has an entry / open trade of that expiry / valid skip | ❌ FAIL | 2026-12-11: S-AXISBANK fired on the close - no entry, no open trade of that expiry, no valid skip (a WRONG fire shows here too; the re-performance check tells which); 2026-12-15: SELL-80 #9 fired on the close - no entry, |
| Reconciliation | A closing entry run happened every trading session | ❌ FAIL | 2026-12-21: no run inside the entry window; 2026-12-22: no run inside the entry window; 2026-12-23: no run inside the entry window; 2026-12-24: no run inside the entry window |
| Calendar | Next year's NSE holiday list is loaded (common.NSE_HOLIDAYS) | ⚠️ WARN | add the 2027 NSE trading holidays from the NSE circular before 1 Jan |
| Reconciliation | Known exceptions before the 5-Dec fix (corrected in the ledger) | ⚠️ WARN | 2026-12-04: every entry-window run used data of 2026-12-03 |
| Reconciliation | Index entries were made on the official close (within 0.15%) | ✅ PASS | 7 entries tested, all match |
| Reconciliation | I10 entries only exactly 7 sessions before expiry | ❌ FAIL | 2026-12-18->2026-12-29 |
| Reconciliation | Index-rule decisions re-performed from official closes match the system | ❌ FAIL | 2026-12-23 I10: no status recorded on that day's data; 2026-12-23 SELL-80 #5: no status recorded on that day's data; 2026-12-23 SELL-80 #6: no status recorded on that day's data; 2026-12-23 SELL-80 #7: no status recorded |
| Reconciliation | Booked P&L in the app = sum of ledger exits | ❌ FAIL | ledger -37525 vs app -19744 |
| Governance | Forward ledger hash chain intact | ✅ PASS | {'audit_reports.jsonl': {'records': 18, 'chain_intact': True}, 'decisions.jsonl': {'records': 42, 'chain_intact': True}, |
| Tests | Automated test suite | ❌ FAIL | 1 failed, 69 passed, 12 warnings in 54.19s |
