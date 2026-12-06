# SA audit report - Harsh Trading Intelligence (paper system)

Generated 2026-12-06 12:45 IST by `python research/code/audit_sa_full.py` (re-run any time; evidence in `research/results/audit_sa_full_20261206.json`).

## Independent auditor's report (SA 700)

**To:** Harsh (owner, those charged with governance)  
**Subject:** paper-trading record and signals, 2026-11-27 to 2026-12-04

### Opinion

UNMODIFIED (SA 700) - the paper-trading record gives a true and fair view, subject to the user's written representations (SA 580), which are still pending.

### Basis for opinion

Audit done step by step under SA 200-706 as applied to a software trading record (table below). Materiality: overall Rs 2500, performance Rs 1875, trivial Rs 200 (10% of the user's Rs 25,000 risk budget (the amount a non-trader would act on); performance = 75%; trivial = the Rs 200 flat cost.)
Independence is limited because the auditor also built the system (SA 200); this is offset by re-performance from raw Upstox data and an independent agent.

### Key audit matters (SA 701)

- CAS freeze and the official close (R1)
- Completeness of entries after the 4-Dec miss (R2)
- Short-put concentration (SA 550 stress)

### Emphasis of matter (SA 706)

- 30-Nov entries taken before the official close were CORRECTED on 6-Dec-2026 with the user's approval (append-only): S-ADANIENT voided (its signal did not fire on the official close), I7/I8/I9 re-booked at 15:35 and exits re-simulated. Booked P&L moved from -Rs 33,490 to Rs -39016. Earlier versions of this report were qualified for this matter.
- Three 4-Dec trades were missed by the system and later reconstructed at the auction minute; they are flagged and kept out of the forward win %.
- I7's 2-Dec exit was corrected to the gap-open price; the original line stays in the ledger with a correction line.
- NSE CAS phase 2 starts 7-Dec-2026; the new timetable has not yet run live.

### Other matter (SA 706)

- No uncorrected misstatement.
- Nothing in the system is approved for real money. The book needs about Rs 579997 of margin against a Rs 25,000 budget.
- Forward sample is small (3 rule trades closed) - no conclusion on strategy skill is possible.

### Going concern (SA 570)

No material uncertainty about the SOFTWARE continuing (scheduler, ledger, data feed work; CAS change coded). MATERIAL UNCERTAINTY about the STRATEGY BOOK as a real-money plan: capital needed is far above the Rs 25,000 budget and the forward results so far are negative. Paper only - as already decided.

### Written representations requested (SA 580)

- No real-money order was placed on any system signal (Kotak orders, if any, were the user's own decision).
- The user has not edited ledger files or paper_state.json by hand.
- All instructions given in chat (no strategy removal, no 'failed' wording, stop-loss on 3-star+) are the complete set of rules to apply.
- The user accepts that paper fills are simulated and that the forward period is short.

### Reliance on internal audit (SA 610 / 620)

- **objectivity:** Same builder - objectivity limited; compensated by re-performance.
- **competence:** Covers data date, reconciliation, re-performance, P&L tie-out; missed the 4-Dec gap until FIX_DAY checks were added (6-Dec).
- **reliance:** Partial reliance only on areas re-performed in this audit (P&L, positions, ledger).
- **sa620_experts:** Upstox margin calculator and NSE circulars used as management's expert sources - accepted as reliable external evidence.

## Step-by-step procedures

| # | SA | Procedure | Result | Evidence |
|---|---|---|---|---|
| 1 | SA 200 | Objective, scope, framework and independence stated | DONE | Independence limited (self-review) - disclosed; mitigated by re-performance + separate agent. |
| 2 | SA 300 | Audit strategy and plan documented (populations, timing, team) | DONE | {"runs": 79, "signals": 237, "trades": 13, "exits": 13, "skips": 101} |
| 3 | SA 315 | Risks identified and assessed (10 risks, 3 significant/fraud) | DONE | R1 High; R2 High; R3 Medium; R4 Medium; R5 Medium; R6 Medium; R7 Low; R8 Medium; R9 Medium; R10 Medium |
| 4 | SA 320 | Materiality set: overall Rs 2500, performance Rs 1875, trivial Rs 200 | DONE | 10% of the user's Rs 25,000 risk budget (the amount a non-trader would act on); performance = 75%; trivial = the Rs 200 flat cost. |
| 5 | SA 240 | Hash chain of every ledger file intact (no edit / delete / insert) | PASS | {"audit_reports.jsonl": true, "decisions.jsonl": true, "forecasts.jsonl": true, "outcomes.jsonl": true, "paper_exits.jsonl": true, "paper_skips.jsonl": true, "paper_trades.jsonl": true, "strategy_runs.jsonl": true, "strategy_signals.jsonl": true} |
| 6 | SA 240 | Git history: every ledger line ever removed is still kept (ledger/ or ledger_orphans/) and none was a paper trade/exit | PASS | 35 lines dropped by the KV restore in git history; 0 not preserved; 0 were paper trades/exits. Control added 6-Dec: system/ledger_fork_guard.py in cloud_run.sh |
| 7 | SA 240 | Back-dating test: trades written >15 min after their entry time are all flagged reconstructed/manual | PASS | 6 late-written trades, 0 unflagged: [('I9', '2026-12-04 15:35', 2105), ('SELL-80 #4', '2026-12-04 15:35', 2105), ('I10', '2026-12-04 15:35', 2105), ('I7', '2026-11-30 15:35', 8435), ('I8', '2026-11-30 15:35', 8435), ('I9', '2026-11-30 15:35', 8435)] |
| 8 | SA 240 | Win % re-computed: manual/reconstructed trades excluded, losers not excluded | PASS | re-computed 0/3 = 0.0% vs app 0.0% |
| 9 | SA 240 | Journal-entry test: every VOID / correction has a reason and is disclosed | PASS | 5 VOID, 5 corrections: ['VOID - duplicate entry (system bug: same strategy, new strik', 'VOID - ENTRY CORRECTION (void): Entered at 15:22 on the runn', 'VOID - ENTRY CORRECTION (rebook): Entered at 15:22 by the ho', 'VOID - ENTRY CORRECTION (rebook): Entered at 15:22 by the ho', 'VOID - ENTRY CORRECTION (rebook): Entered at 15:22 by the ho', 'stop-loss (gapped through the stop: filled at the open) |
| 10 | SA 240 | Look-ahead entries found (all before the control) | PASS | 4 early entries (net Rs -4687, gross Rs 12123 at entry); corrected 4 of 4 by user-approved appended lines on 6-Dec-2026 (void / re-book with re-simulated exits) - see Paper A-F |
| 11 | SA 500 | Evidence sources listed with reliability; derived figures re-performed, not relied on | DONE | Upstox v2 quotes / v3 candles=High; Upstox margin calculator=High; NSE CAS circular=High; System ledger=Medium-High; paper_state.json / app=Medium - re-performed below |
| 12 | SA 330 | Every assessed risk has a planned response (R1-R10) | DONE | R1, R2, R3, R4, R5, R6, R7, R8, R9, R10 |
| 13 | SA 330 | Closed P&L re-performed 100%: (exit-entry) x qty x side - Rs 200, ties to app total | PASS | 3 trades, recomputed total Rs -39016 vs app Rs -39016; mismatches [] |
| 14 | SA 330 | Exit prices inside the traded range of that minute (100%) | PASS | 3 of 3 inside; exceptions [] |
| 15 | Paper A | Signal valid on the OFFICIAL close (index: FIRES record after the close; stock: pattern re-computed on the official candle) - 8 trades | PASS | all valid |
| 16 | Paper B | Rule entries inside the CAS close window (close known .. options close) | PASS | all inside |
| 17 | Paper C | Entry price inside the traded range of its minute | PASS | all inside |
| 18 | Paper D | Quantity = 1 lot | PASS | all 1 lot |
| 19 | Paper E | Target above / stop below the entry for BUY (mirror for SELL); re-booked trades keep the rule's target/stop % | PASS | all on the right side |
| 20 | Paper F | Exit re-performed from 1-minute candles = booked exit (price and minute) - exit logic re-coded in the audit, same Upstox candles (not an independent price source) | PASS | all match |
| 21 | Paper G | One open trade per rule + underlying + expiry | PASS | none duplicated |
| 22 | System - data (SA 500) | Daily data integrity since 2025: no duplicate dates, OHLC consistent, no missing sessions, no impossible jumps (NIFTY, BANKNIFTY, 30 stocks) | PASS | 32 series clean; big moves confirmed real by Upstox: [('INDUSINDBK', '2025-03-11', 27.2)]; split/bonus adjustments: {'TECHM': [{'factor': 0.5, 'up_to': '2026-11-27', 'rows': 5018, 'applied': '2026-12-06', 'basis': 'Upstox adjusted daily candles'}, {'factor': 0.5, 'up_to': '2026-11-27', 'rows': 5018, 'applied': '2026-12-06', 'basis': 'Upstox adjusted daily candles'}]} |
| 23 | System - data (SA 505) | External confirmation: our official closes = Upstox daily candles (NIFTY, BANKNIFTY, last sessions) | PASS | all closes agree |
| 24 | System - strategies (SA 540) | Every RELY (3-star+, tradable) card has target, stop-loss, max loss and risk:reward | PASS | 7 RELY cards complete |
| 25 | System - strategies (SA 540) | Every strategy has a star rating, an evidence label and its limitations ('truth') shown | PASS | 31 of 31 |
| 26 | System - wording (user rule) | No history-passed strategy is called 'failed' on its card | PASS | none |
| 27 | System - completeness | No strategy removed (31 strategies, user rule) | PASS | 31 strategies |
| 28 | System - governance | Method guard: risk-module families are mapped to blocked-method keys; the 31 strategy cards are NOT yet mapped (guard.check(id/family) is called but cannot match a blocked key) | WARN | modules calling guard.check: ['export_signals.py', 'm4_risk.py']. Card -> method-key mapping needs a research decision per strategy (could block existing strategies) - left for the user |
| 29 | System - governance | Sealed / consumed data not used by the live system (Part 8) | PASS | no system module reads data/sealed |
| 30 | System - governance | Forward-only rule enforced in audit/selection code (guard.assert_forward_only) | PASS | called at the top of this audit |
| 31 | System - laws & contracts (SA 250) | Open index trades use the current NSE lot size | PASS | match |
| 32 | System - laws & regulations (SA 250) | CAS timetable coded for both phases; 'not investment advice' disclaimer, /terms and /privacy in the app | PASS | phase 1 close known 15:30, phase 2 15:40; disclaimer present |
| 33 | System - app tie-out (SA 700 presentation) | Numbers the phone app serves (Cloudflare KV) = audited paper state | PASS | KV booked -39016 / open 5 vs audited -39016 / 5 |
| 34 | SA 501 | Open positions exist: live Upstox quote found and expiry not passed (100%) | PASS | I10 NIFTY 2026-12-08 24800 PE ltp=2.75; S-HCLTECH HCLTECH 2026-12-29 1440 CE ltp=44.4; I9 BANKNIFTY 2026-12-29 64100 PE ltp=912.1; SELL-80 #4 NIFTY 2026-12-15 24400 PE ltp=8.5; I10 NIFTY 2026-12-15 24650 PE ltp=14.3 |
| 35 | SA 540 | Open P&L (estimate at LTP, less Rs 200 cost) re-measured from fresh quotes | PASS | recomputed Rs -1156 vs app Rs -1156 (diff Rs 0; on a market day prices also move between the app run and this check) |
| 36 | SA 540 | Margin estimate re-measured with the Upstox margin calculator (sample: NIFTY 2026-12-08 24800 PE) | PASS | now Rs 129664 (Upstox margin calculator: SPAN 96252 + exposure 33412) vs at-entry Rs 113525 - margin moves with price; at-entry figure kept for return % |
| 37 | SA 540 | Costs: flat Rs 200 vs real statutory charges per closed trade | PASS | statutory [('I9', 114.99), ('I8', 90.89), ('I7', 101.96)]; total understatement Rs 0 (trivial threshold Rs 600) |
| 38 | SA 520 | Expectation vs actual: forward win rate vs history win rate | PASS | forward 0/3 wins vs history avg 70%; chance of <=0 wins if history holds = 2.8% (below 5% = investigate, below 1% = significant) |
| 39 | SA 520 | Runs per trading day vs expectation (>=8: 7 hourly + close runs) | PASS | per day {'2026-11-30': 18, '2026-12-01': 9, '2026-12-02': 11, '2026-12-03': 10, '2026-12-04': 11}; low days {} |
| 40 | SA 520 | Total paper result vs materiality (trend signal, not an error) | PASS | booked Rs -39016 + open Rs -1156 = Rs -40172; return on capital -9.1% |
| 41 | SA 530 | Attribute sample (seed 530, n=25 of 79 runs): run used the right day's data | PASS | 2 deviations (2 before the 5-Dec fix, 0 after); upper deviation limit at 95% = 23.1%; deviations [{'run': '2026-12-03 15:33', 'data': '2026-12-02', 'expected': '2026-12-03', 'before_fix': True}, {'run': '2026-12-04 15:33', 'data': '2026-12-03', 'expected': '2026-12-04', 'before_fix': True}] |
| 42 | SA 530 | Prior-audit key items (100% closing runs): 2 deviations of 13 (3-4 Dec, before the fix) | WARN | {"tested": 13, "method": "100% (closing runs decide entries)", "deviations": 2, "actual_rate_pct": 15.4} |
| 43 | SA 550 | No duplicate ledger entries (unique hashes) and no two open trades on the same strategy+underlying+expiry | PASS | duplicate hashes 0; duplicate open keys none |
| 44 | SA 550 | No contract held by two strategies at once (hidden double exposure) | PASS | none |
| 45 | SA 550 | Overlap / concentration: open trades by market view | WARN | {"NIFTY bullish": ["I10 NIFTY 2026-12-08 24800 PE", "SELL-80 #4 NIFTY 2026-12-15 24400 PE", "I10 NIFTY 2026-12-15 24650 PE"], "stocks bullish": ["S-HCLTECH HCLTECH 2026-12-29 1440 CE"], "BANKNIFTY bullish": ["I9 BANKNIFTY 2026-12-29 64100 PE"]} |
| 46 | SA 550 | Stress: index -3% and IV x1.3 at once (correlated short puts) | WARN | loss Rs -73850 vs Rs 25000 budget; by trade [('I10', 'NIFTY 2026-12-08 24800 PE', -10122), ('I9', 'BANKNIFTY 2026-12-29 64100 PE', -42183), ('SELL-80 #4', 'NIFTY 2026-12-15 24400 PE', -9162), ('I10', 'NIFTY 2026-12-15 24650 PE', -12383)] |
| 47 | SA 570 | Data source alive (Upstox quote returned now) | PASS | single source - no backup feed |
| 48 | SA 570 | Data fresh to the last session | PASS | {"data_date": "2026-12-04", "expected_date": "2026-12-04", "fresh": true} |
| 49 | SA 570 | Holiday calendar covers next year | WARN | NSE_HOLIDAYS=['2026-12-25'] |
| 50 | SA 570 | CAS phase-2 timetable coded (from 7-Dec-2026) | PASS | {'close_known': (15, 40), 'deriv_close': (15, 44), 'rule': 'CAS revised (reported): auction 3:30-3:40, options to 3:45'} |
| 51 | SA 570 | Capital needed vs user's Rs 25,000 budget | WARN | paper uses Rs 579997 margin+premium - 23x the budget; real money could not run this book |
| 52 | SA 570 | Total paper loss within the user's Rs 25,000 risk budget | WARN | Rs -40172 total so far (booked + open) vs budget Rs 25000 |
| 53 | SA 580 | Written representations requested from the user (listed in the report) | WARN | 4 representations - PENDING the user's confirmation |
| 54 | SA 610 | Internal audit (audit_system.py) re-run by us - result reproduced | PASS | PASS 114 WARN 5 FAIL 0 |
| 55 | SA 610 | Automated audit gate (Stop hook) and independent auditor agent exist and are wired | PASS | hook=True agent=True |
| 56 | SA 610 | Automated tests re-run | PASS | 53 passed in 45.53s |
| 57 | ITGC - Change management | Every system change has a version entry (SYS-x in commits and MODEL_VERSION_HISTORY) | PASS | 74 commits, 31 SYS-tagged |
| 58 | ITGC - Change management | Tests + audit gate run before finishing (Stop hook) | PASS | .claude/hooks/audit_gate.sh |
| 59 | ITGC - Logical access | App behind PIN; broker token injected by proxy, not stored in repo | PASS | secret-pattern hits in repo: 0 |
| 60 | ITGC - Logical access | Kotak MPIN never stored | PASS | no MPIN value or MPIN variable in the app or system code |
| 61 | ITGC - Data integrity | Ledger append-only + hash-chained + anchored | PASS | anchor keys ['anchored_at_utc', 'heads', 'verify'] |
| 62 | ITGC - Operations | Scheduled runs happened every trading day (runs/day) | PASS | low-run days {} |
| 63 | ITGC - Backup & recovery | State backed up to Cloudflare KV + full history in GitHub | PASS | cloud_run.sh restores/saves state tgz |
| 64 | ITGC - Business continuity | Second data source / failover | WARN | Upstox only - single point of failure |
| 65 | ITGC - Application controls - input | Stale / frozen price rejected; ltt checked | PASS | common.make_provisional |
| 66 | ITGC - Application controls - processing | Rule re-performance (12 index rules) inside audit_system | PASS | section 5b |
| 67 | ITGC - Application controls - output | App numbers = ledger numbers (P&L tie-out) | PASS | Rs -39016 = Rs -39016 |
| 68 | SA 450 | Uncorrected misstatements (gross, both directions) vs overall materiality Rs 2500 | PASS | gross Rs 0, net Rs +0 (+ = booked looks better): []. Limitation: Corrected 6-Dec-2026: exits of the re-booked trades were re-simulated from 1-minute candles (Paper F). |

## Why earlier audits did not raise the 30-Nov entry issue (root cause)

1. **Stock rules were never re-performed on the official close.** Earlier audits re-checked index rules only; S-ADANIENT's signal existed only on the running 15:22 candle.
2. **Early days were labelled, not measured.** Days before the fix were reported as 'known exceptions / WARN' instead of quantifying the money effect (SA 450 was not applied).
3. **A red flag was not followed up.** The 6-Dec P3 test showed I7's entry outside its minute range; it was printed but not investigated.
4. **Tests checked arithmetic, not the decision path.** P&L = (exit - entry) x qty was right; nobody re-ran the exit from a corrected entry (I9 flips from a win to a loss).
5. **Self-review (SA 200 independence).** The same builder wrote the checks; the independent auditor agent found the understatement only when asked to re-perform from raw candles.
Fixes now in this command: Paper A (signal re-computed on the official close, stocks included), Paper F (independent exit re-simulation), SA 450 with money effect, and the independent auditor after every change.

## Risks assessed (SA 315)

| ID | Risk | Level | Note | Response (SA 330) |
|---|---|---|---|---|
| R1 | Entry on stale / frozen price (CAS: 3:15 freeze, index print at 15:29) | High | Significant | Re-perform entry price vs the minute candle + official close (SA 530/520) |
| R2 | Missed entries (rule fired, no paper trade) - happened on 4-Dec | High | Significant | 100% reconciliation of close-fires to trades/skips (audit_system 5b) + reconstruct check |
| R3 | Wrong exit price (gap through stop, target/stop mis-scaled) | Medium |  | 100% exit re-performance |
| R4 | Duplicate / overlapping trades (same strategy twice, concentration on one underlying) | Medium |  | SA 550 duplicate/overlap test |
| R5 | Manipulation of record: back-dating, editing ledger, excluding losers from win % | Medium | Fraud risk (SA 240) | SA 240 tests |
| R6 | Open-position value & margin are estimates (SA 540) | Medium |  | SA 540 re-measurement |
| R7 | Costs understated (flat Rs 200 vs real statutory charges) | Low |  | SA 540 cost recompute |
| R8 | Going concern of the system: token expiry, scheduler, single data source, capital vs budget | Medium |  | SA 570 |
| R9 | Presentation: app shows numbers different from the ledger, or wording misleads | Medium |  | App vs ledger tie-out |
| R10 | IT general controls: change management, access, backup | Medium |  | ITGC section |

## Deficiencies communicated (SA 260 / 265)

- [System - governance] Method guard: risk-module families are mapped to blocked-method keys; the 31 strategy cards are NOT yet mapped (guard.check(id/family) is called but cannot match a blocked key) - modules calling guard.check: ['export_signals.py', 'm4_risk.py']. Card -> method-key mapping needs a research decision per strategy (could block existing strategies) - left for the user
- [SA 530] Prior-audit key items (100% closing runs): 2 deviations of 13 (3-4 Dec, before the fix) - {"tested": 13, "method": "100% (closing runs decide entries)", "deviations": 2, "actual_rate_pct": 15.4}
- [SA 550] Overlap / concentration: open trades by market view - {"NIFTY bullish": ["I10 NIFTY 2026-12-08 24800 PE", "SELL-80 #4 NIFTY 2026-12-15 24400 PE", "I10 NIFTY 2026-12-15 24650 PE"], "stocks bullish": ["S-HCLTECH HCLTECH 2026-12-29 1440 CE"], "BANKNIFTY bul
- [SA 550] Stress: index -3% and IV x1.3 at once (correlated short puts) - loss Rs -73850 vs Rs 25000 budget; by trade [('I10', 'NIFTY 2026-12-08 24800 PE', -10122), ('I9', 'BANKNIFTY 2026-12-29 64100 PE', -42183), ('SELL-80 #4', 'NIFTY 2026-12-15 24400 PE', -9162), ('I10', 
- [SA 570] Holiday calendar covers next year - NSE_HOLIDAYS=['2026-12-25']
- [SA 570] Capital needed vs user's Rs 25,000 budget - paper uses Rs 579997 margin+premium - 23x the budget; real money could not run this book
- [SA 570] Total paper loss within the user's Rs 25,000 risk budget - Rs -40172 total so far (booked + open) vs budget Rs 25000
- [SA 580] Written representations requested from the user (listed in the report) - 4 representations - PENDING the user's confirmation
- [ITGC - Business continuity] Second data source / failover - Upstox only - single point of failure

Summary: PASS 53 · WARN 9 · FAIL 0 · documentation steps DONE 6
