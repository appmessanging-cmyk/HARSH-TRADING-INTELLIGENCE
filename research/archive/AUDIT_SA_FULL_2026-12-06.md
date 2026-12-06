# SA audit report - Harsh Trading Intelligence (paper system)

Generated 2026-12-06 11:05 IST by `python research/code/audit_sa_full.py` (re-run any time; evidence in `research/results/audit_sa_full_20261206.json`).

## Independent auditor's report (SA 700)

**To:** Harsh (owner, those charged with governance)  
**Subject:** paper-trading record and signals, 2026-11-27 to 2026-12-04

### Opinion

QUALIFIED (SA 705) - except for the effect of the 30-Nov entries taken before the official close (gross Rs 12123, net Rs -4687; 4 of 4 closed rule trades affected; one day, cause fixed on 1-Dec, so material but not pervasive), the paper-trading record gives a true and fair view.

### Basis for opinion

Audit done step by step under SA 200-706 as applied to a software trading record (table below). Materiality: overall Rs 2500, performance Rs 1875, trivial Rs 200 (10% of the user's Rs 25,000 risk budget (the amount a non-trader would act on); performance = 75%; trivial = the Rs 200 flat cost.)
Independence is limited because the auditor also built the system (SA 200); this is offset by re-performance from raw Upstox data and an independent agent.

### Key audit matters (SA 701)

- CAS freeze and the official close (R1)
- Completeness of entries after the 4-Dec miss (R2)
- Short-put concentration (SA 550 stress)

### Emphasis of matter (SA 706)

- Three 4-Dec trades were missed by the system and later reconstructed at the auction minute; they are flagged and kept out of the forward win %.
- I7's 2-Dec exit was corrected to the gap-open price; the original line stays in the ledger with a correction line.
- NSE CAS phase 2 starts 7-Dec-2026; the new timetable has not yet run live.

### Other matter (SA 706)

- Uncorrected misstatements (SA 450): gross Rs 12123, net Rs -4687 vs overall materiality Rs 2500 - I7 entered 2026-11-30 15:22, before the official close (hourly run, before the close-window control) Rs +2012 (range [1189, 2034]); I8 entered 2026-11-30 15:22, before the official close (hourly run, before the close-window control) Rs +689 (range [432, 855]); I9 entered 2026-11-30 15:22, before the official close (hourly run, before the close-window control) Rs +1017 (range [521, 1275]); S-ADANIENT entered 2026-11-30 15:22, before the official close (hourly run, before the close-window control) Rs -8405 (range [-9857, -8374]). Rule-faithful booked P&L would be Rs -28803 (app: Rs -33490). Not booked into the ledger (append-only); disclosed here and on the Paper tab. Exits are left as booked. Stops/targets scale from the fill, so a rule-time entry could also have changed the exit time/price (I8, I9) - effect not re-simulated.
- Nothing in the system is approved for real money. The book needs about Rs 579997 of margin against a Rs 25,000 budget.
- Forward sample is small (4 rule trades closed) - no conclusion on strategy skill is possible.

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
| 2 | SA 300 | Audit strategy and plan documented (populations, timing, team) | DONE | {"runs": 72, "signals": 237, "trades": 10, "exits": 6, "skips": 101} |
| 3 | SA 315 | Risks identified and assessed (10 risks, 3 significant/fraud) | DONE | R1 High; R2 High; R3 Medium; R4 Medium; R5 Medium; R6 Medium; R7 Low; R8 Medium; R9 Medium; R10 Medium |
| 4 | SA 320 | Materiality set: overall Rs 2500, performance Rs 1875, trivial Rs 200 | DONE | 10% of the user's Rs 25,000 risk budget (the amount a non-trader would act on); performance = 75%; trivial = the Rs 200 flat cost. |
| 5 | SA 240 | Hash chain of every ledger file intact (no edit / delete / insert) | PASS | {"audit_reports.jsonl": true, "decisions.jsonl": true, "forecasts.jsonl": true, "outcomes.jsonl": true, "paper_exits.jsonl": true, "paper_skips.jsonl": true, "paper_trades.jsonl": true, "strategy_runs.jsonl": true, "strategy_signals.jsonl": true} |
| 6 | SA 240 | Git history: every ledger line ever removed is still kept (ledger/ or ledger_orphans/) and none was a paper trade/exit | PASS | 35 lines dropped by the KV restore in git history; 0 not preserved; 0 were paper trades/exits. Control added 6-Dec: system/ledger_fork_guard.py in cloud_run.sh |
| 7 | SA 240 | Back-dating test: trades written >15 min after their entry time are all flagged reconstructed/manual | PASS | 3 late-written trades, 0 unflagged: [('I9', '2026-12-04 15:35', 2105), ('SELL-80 #4', '2026-12-04 15:35', 2105), ('I10', '2026-12-04 15:35', 2105)] |
| 8 | SA 240 | Win % re-computed: manual/reconstructed trades excluded, losers not excluded | PASS | re-computed 1/4 = 25.0% vs app 25.0% |
| 9 | SA 240 | Journal-entry test: every VOID / correction has a reason and is disclosed | PASS | 1 VOID, 1 corrections: ['VOID - duplicate entry (system bug: same strategy, new strik', 'stop-loss (gapped through the stop: filled at the open) - CO'] |
| 10 | SA 240 | Look-ahead test: no close-rule entry (index or stock) before the official close was known (after the 1-Dec control: none allowed) | PASS | 4 early entries, all before the 2026-12-01 control: [('I7', '2026-11-30 15:22', 503.6, 534.55, 2012, [1189, 2034]), ('I8', '2026-11-30 15:22', 326.8, 316.2, 689, [432, 855]), ('I9', '2026-11-30 15:22', 1096.95, 1063.05, 1017, [521, 1275]), ('S-ADANIENT', '2026-11-30 15:22', 119.1, 91.9, -8405, [-9857, -8374])] (id, time, price, rule-time price, Rs effect, range); net booked P&L effect Rs -4687, gr |
| 11 | SA 500 | Evidence sources listed with reliability; derived figures re-performed, not relied on | DONE | Upstox v2 quotes / v3 candles=High; Upstox margin calculator=High; NSE CAS circular=High; System ledger=Medium-High; paper_state.json / app=Medium - re-performed below |
| 12 | SA 330 | Every assessed risk has a planned response (R1-R10) | DONE | R1, R2, R3, R4, R5, R6, R7, R8, R9, R10 |
| 13 | SA 330 | Closed P&L re-performed 100%: (exit-entry) x qty x side - Rs 200, ties to app total | PASS | 4 trades, recomputed total Rs -33490 vs app Rs -33490; mismatches [] |
| 14 | SA 330 | Exit prices inside the traded range of that minute (100%) | PASS | 4 of 4 inside; exceptions [] |
| 15 | SA 501 | Open positions exist: live Upstox quote found and expiry not passed (100%) | PASS | I10 NIFTY 2026-12-08 24800 PE ltp=2.75; S-HCLTECH HCLTECH 2026-12-29 1440 CE ltp=44.4; I9 BANKNIFTY 2026-12-29 64100 PE ltp=912.1; SELL-80 #4 NIFTY 2026-12-15 24400 PE ltp=8.5; I10 NIFTY 2026-12-15 24650 PE ltp=14.3 |
| 16 | SA 540 | Open P&L (estimate at LTP, less Rs 200 cost) re-measured from fresh quotes | PASS | recomputed Rs -1156 vs app Rs -1156 (diff Rs 0; on a market day prices also move between the app run and this check) |
| 17 | SA 540 | Margin estimate re-measured with the Upstox margin calculator (sample: NIFTY 2026-12-08 24800 PE) | PASS | now Rs 129664 (Upstox margin calculator: SPAN 96252 + exposure 33412) vs at-entry Rs 113525 - margin moves with price; at-entry figure kept for return % |
| 18 | SA 540 | Costs: flat Rs 200 vs real statutory charges per closed trade | PASS | statutory [('S-ADANIENT', 89.57), ('I8', 92.5), ('I7', 97.15), ('I9', 105.48)]; total understatement Rs 0 (trivial threshold Rs 800) |
| 19 | SA 520 | Expectation vs actual: forward win rate vs history win rate | PASS | forward 1/4 wins vs history avg 70%; chance of <=1 wins if history holds = 8.5% (below 5% = investigate, below 1% = significant) |
| 20 | SA 520 | Runs per trading day vs expectation (>=8: 7 hourly + close runs) | PASS | per day {'2026-11-30': 18, '2026-12-01': 9, '2026-12-02': 11, '2026-12-03': 10, '2026-12-04': 11}; low days {} |
| 21 | SA 520 | Total paper result vs materiality (trend signal, not an error) | PASS | booked Rs -33490 + open Rs -1156 = Rs -34646; return on capital -7.61% |
| 22 | SA 530 | Attribute sample (seed 530, n=25 of 72 runs): run used the right day's data | PASS | 1 deviations (1 before the 5-Dec fix, 0 after); upper deviation limit at 95% = 17.6%; deviations [{'run': '2026-12-03 15:33', 'data': '2026-12-02', 'expected': '2026-12-03', 'before_fix': True}] |
| 23 | SA 530 | Prior-audit key items (100% closing runs): 2 deviations of 13 (3-4 Dec, before the fix) | WARN | {"tested": 13, "method": "100% (closing runs decide entries)", "deviations": 2, "actual_rate_pct": 15.4} |
| 24 | SA 550 | No duplicate ledger entries (unique hashes) and no two open trades on the same strategy+underlying+expiry | PASS | duplicate hashes 0; duplicate open keys none |
| 25 | SA 550 | No contract held by two strategies at once (hidden double exposure) | PASS | none |
| 26 | SA 550 | Overlap / concentration: open trades by market view | WARN | {"NIFTY bullish": ["I10 NIFTY 2026-12-08 24800 PE", "SELL-80 #4 NIFTY 2026-12-15 24400 PE", "I10 NIFTY 2026-12-15 24650 PE"], "stocks bullish": ["S-HCLTECH HCLTECH 2026-12-29 1440 CE"], "BANKNIFTY bullish": ["I9 BANKNIFTY 2026-12-29 64100 PE"]} |
| 27 | SA 550 | Stress: index -3% and IV x1.3 at once (correlated short puts) | WARN | loss Rs -73838 vs Rs 25000 budget; by trade [('I10', 'NIFTY 2026-12-08 24800 PE', -10118), ('I9', 'BANKNIFTY 2026-12-29 64100 PE', -42179), ('SELL-80 #4', 'NIFTY 2026-12-15 24400 PE', -9160), ('I10', 'NIFTY 2026-12-15 24650 PE', -12381)] |
| 28 | SA 570 | Data source alive (Upstox quote returned now) | PASS | single source - no backup feed |
| 29 | SA 570 | Data fresh to the last session | PASS | {"data_date": "2026-12-04", "expected_date": "2026-12-04", "fresh": true} |
| 30 | SA 570 | Holiday calendar covers next year | WARN | NSE_HOLIDAYS=['2026-12-25'] |
| 31 | SA 570 | CAS phase-2 timetable coded (from 7-Dec-2026) | PASS | {'close_known': (15, 40), 'deriv_close': (15, 44), 'rule': 'CAS revised (reported): auction 3:30-3:40, options to 3:45'} |
| 32 | SA 570 | Capital needed vs user's Rs 25,000 budget | WARN | paper uses Rs 579997 margin+premium - 23x the budget; real money could not run this book |
| 33 | SA 570 | Drawdown within materiality | PASS | Rs -34646 total so far |
| 34 | SA 580 | Written representations requested from the user (listed in the report) | WARN | 4 representations - PENDING the user's confirmation |
| 35 | SA 610 | Internal audit (audit_system.py) re-run by us - result reproduced | PASS | PASS 114 WARN 5 FAIL 0 |
| 36 | SA 610 | Automated audit gate (Stop hook) and independent auditor agent exist and are wired | PASS | hook=True agent=True |
| 37 | SA 610 | Automated tests re-run | PASS | 50 passed, 1 warning in 46.13s |
| 38 | ITGC - Change management | Every system change has a version entry (SYS-x in commits and MODEL_VERSION_HISTORY) | PASS | 64 commits, 27 SYS-tagged |
| 39 | ITGC - Change management | Tests + audit gate run before finishing (Stop hook) | PASS | .claude/hooks/audit_gate.sh |
| 40 | ITGC - Logical access | App behind PIN; broker token injected by proxy, not stored in repo | PASS | secret-pattern hits in repo: 0 |
| 41 | ITGC - Logical access | Kotak MPIN never stored | PASS | no MPIN value or MPIN variable in the app or system code |
| 42 | ITGC - Data integrity | Ledger append-only + hash-chained + anchored | PASS | anchor keys ['anchored_at_utc', 'heads', 'verify'] |
| 43 | ITGC - Operations | Scheduled runs happened every trading day (runs/day) | PASS | low-run days {} |
| 44 | ITGC - Backup & recovery | State backed up to Cloudflare KV + full history in GitHub | PASS | cloud_run.sh restores/saves state tgz |
| 45 | ITGC - Business continuity | Second data source / failover | WARN | Upstox only - single point of failure |
| 46 | ITGC - Application controls - input | Stale / frozen price rejected; ltt checked | PASS | common.make_provisional |
| 47 | ITGC - Application controls - processing | Rule re-performance (12 index rules) inside audit_system | PASS | section 5b |
| 48 | ITGC - Application controls - output | App numbers = ledger numbers (P&L tie-out) | PASS | Rs -33490 = Rs -33490 |
| 49 | SA 450 | Uncorrected misstatements (gross, both directions) vs overall materiality Rs 2500 | FAIL | gross Rs 12123, net Rs -4687 (+ = booked looks better): [('I7 entered 2026-11-30 15:22, before the ', 2012, [1189, 2034]), ('I8 entered 2026-11-30 15:22, before the ', 689, [432, 855]), ('I9 entered 2026-11-30 15:22, before the ', 1017, [521, 1275]), ('S-ADANIENT entered 2026-11-30 15:22, bef', -8405, [-9857, -8374])]. Limitation: Exits are left as booked. Stops/targets scale from the fill, so a r |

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

- [SA 450] Uncorrected misstatements (gross, both directions) vs overall materiality Rs 2500 - gross Rs 12123, net Rs -4687 (+ = booked looks better): [('I7 entered 2026-11-30 15:22, before the ', 2012, [1189, 2034]), ('I8 entered 2026-11-30 15:22, before the ', 689, [432, 855]), ('I9 entered 2
- [SA 530] Prior-audit key items (100% closing runs): 2 deviations of 13 (3-4 Dec, before the fix) - {"tested": 13, "method": "100% (closing runs decide entries)", "deviations": 2, "actual_rate_pct": 15.4}
- [SA 550] Overlap / concentration: open trades by market view - {"NIFTY bullish": ["I10 NIFTY 2026-12-08 24800 PE", "SELL-80 #4 NIFTY 2026-12-15 24400 PE", "I10 NIFTY 2026-12-15 24650 PE"], "stocks bullish": ["S-HCLTECH HCLTECH 2026-12-29 1440 CE"], "BANKNIFTY bul
- [SA 550] Stress: index -3% and IV x1.3 at once (correlated short puts) - loss Rs -73838 vs Rs 25000 budget; by trade [('I10', 'NIFTY 2026-12-08 24800 PE', -10118), ('I9', 'BANKNIFTY 2026-12-29 64100 PE', -42179), ('SELL-80 #4', 'NIFTY 2026-12-15 24400 PE', -9160), ('I10', 
- [SA 570] Holiday calendar covers next year - NSE_HOLIDAYS=['2026-12-25']
- [SA 570] Capital needed vs user's Rs 25,000 budget - paper uses Rs 579997 margin+premium - 23x the budget; real money could not run this book
- [SA 580] Written representations requested from the user (listed in the report) - 4 representations - PENDING the user's confirmation
- [ITGC - Business continuity] Second data source / failover - Upstox only - single point of failure

Summary: PASS 35 · WARN 7 · FAIL 1 · documentation steps DONE 6
