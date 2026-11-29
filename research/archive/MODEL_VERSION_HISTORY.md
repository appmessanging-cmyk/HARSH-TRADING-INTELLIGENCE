# Model Version History

| Version | Date (session) | Change | Result file(s) | Status |
|---|---|---|---|---|
| v1 | Phase A1 | Base rates, variance ratio, first trend rules | results.json | Baseline |
| v2 | Phase A2 | F1–F6 faster exits; ETH and BTC/ETH rotation | results_round2.json | F1 kept; rotation rejected |
| v3 | Phase A3 | MCX-proxy commodity trend; bundle 40/25/35 | results_round3.json | Diversifier, proxy only |
| v4 | Phase A4 | ML direction model, Market Weather | results_model*.json | Rejected |
| v5 | Phase A5–6 | Regime split, crash-end signals, normal-only analysis | results_regimes.json, results_crash_end.json | Context only |
| v6 | Phase A7–9 | FII positioning; synthetic options; MCX yearly check | results_fii.json, results_fno_*.json, results_mcx_check.json | Rejected / data check |
| v7 | Section 1 | Audit of accuracy claims | results_audit_s1.json | Accuracy = drift |
| v8 | Section 2 | Statistical (E1–E10) and ML targets (feature sets A–E) | results_s2_*.json | Set B chosen; set E overfit |
| v9 | Section 3 | Real NSE option/futures panel 2016–26 | results_s3_*.json, s3_trades.csv | Long vol +; short premium − |
| v10 | Section 3 flat cost | Flat ₹200 rerun | results_s3_options_flat200.json | Cost not the cause of losses |
| v11 | Section 4 | Multi-dimensional intelligence + NO-TRADE verdicts | results_s4_intel.json | Bearish/breakout withdrawn |
| v12 | Section 5 | Pre-registered horizon engines 1m–60 sessions, transfers | results_s5.json | Direction fails; T5 retained |
| v13 | Section 5 long | 90/180-session engines | results_s5_long.json | Risk only |
| v14 | Section 7 | Realistic ₹25L portfolio, dev/holdout | results_s7_realistic.json, results_s7_flat200.json | Holdout 6.25% CAGR, DD −4.8% |
| v15 | Risk section | Overlays M1–M8, option filters | results_risk8.json | M7/M2 kept; M5/M6/M8 rejected |
| v16 | Validation | Sealed 53-instrument validation C1–C7 | results_validation.json | C2, C3a pass |
| v20 | Report | Published report v20 | research_report_v20.html | — |
| **SYS-1.0** | 2026-11-26 | Permanent archive + registers (this document set) | research/archive/* | Baseline for system build |

## Rules for future versions
- Increase the version on any change to model logic, features, thresholds or cost model.
- Record the reason, the result file and whether sealed evidence changed.
- Never retrain on, or tune to, the sealed set. Treat the period after 2026-11-26 as the new forward test.

| SYS-1.1 | 2026-11-26 | Part 2: A/B/C/D categories for all 81 findings + C1–C7; verified user example claims; corrected C1 chosen setting (ATR2×VT10), option-filter claim, BN strangle+stop holdout failure, no-trade return claim | research/archive/EVIDENCE_CATEGORIES.md | A5 · B26 · C44 · D6 |
| SYS-1.2 | 2026-11-26 | Part 3: failure guardrails, blocked-method registry + guard.py, reopening protocol; H-2026-11-26-01 (long call vs drift: no edge, 3/3); H-02 registered | FAILURE_GUARDRAILS.md, results_p3_call_vs_drift.json | A5 · B25 · C54 · D6 (90 findings) |
| SYS-2.0 | 2026-11-26 | Parts 4–5: integrated system (M1–M5 + decision cards), live Upstox chain, bhavcopy updater, guard-enforced selection, paper log, 6 tests; H-2026-11-26-03 (EV/POP calibration) FAILED → model EV blocked as selector | SYSTEM_ARCHITECTURE.md, system/, results_h03_ev_calibration.json | first live run: NO TRADE both |
| SYS-2.1 | 2026-11-26 | Part 6: regime × strategy validation (H-2026-11-26-04): options 0/51 pass, R7 seller hypothesis rejected, BANKNIFTY F7 futures passes (B); regime flags + evidence matrix on cards; F7 paper candidate; regime option selection blocked | STRATEGY_REGIME_MATRIX.md, results_p6_regimes.json | still NO TRADE (options); F7 0 lots (R7 on) |
| SYS-2.2 | 2026-11-26 | Part 4/5 audit: H-2026-11-26-05 (P(big) uncalibrated → holdout-observed rate shown; P(tail) calibrated pooled/NIFTY; range & adverse labels invalid → withdrawn); IST session-aware freshness; strike-wise OI/ΔOI/Greeks/spreads; trade block completed; 8 tests | PART4_5_AUDIT.md, results_h05_card_calibration.json | NO TRADE both |
| SYS-2.3 | 2026-11-26 | Part 7: opportunity ranking (11 components, 6 lists; S1 score provisional, shown as quintile; S2 failed). Part 8: holdout + sealed set declared consumed (guard.assert_forward_only), hash-chained forward ledger (forecasts/decisions/outcomes incl. rejected-candidate shadow P&L), scorecard with proper scoring rules, deployment policy; 11 tests; BANKNIFTY overlay message corrected | OPPORTUNITY_RANKING.md, VALIDATION_GOVERNANCE.md, ledger/ | ledger genesis 2026-11-26 |
| SYS-3.0 | 2026-11-26 | Parts 9–11: portable paths, Upstox token on PC, vol challengers (H-07), horizons engine (1M–60 sessions), provisional daily bar, data-quality gates, 6-tab dashboard with Buy/Sell board and 10 questions, resumable pipeline + Windows .bat, tiny model caches, 15 tests, comparison report, final report, packaging | FINAL_TECHNICAL_REPORT.md, DELIVERABLES_CHECKLIST.md | NO TRADE both; ledger 4 forecasts |
| SYS-3.1 | 2026-11-26 | Full-conversation audit: 90/120/180-session forecasts; I5 tail estimators (keep EVT); I7 risk frontier → overlay ATR2.5×VT18 (forward candidate); decision trace + user scenario test; IV veto registered forward (H-08); one-click .bat auto-installs Python and asks for token; 16 tests | FULL_CONVERSATION_AUDIT.md, results_i5_i7_dev.json | NO TRADE both |
| SYS-3.2 | 2026-11-27 | H-22 option RR matrix (1:1/1:2) -> I7 Nifty up-day call and stock 1:2 plans; H-23 forex RR (99% not found; FX1/FX2 rules, m11_fx); H-24 live running-candle scan with agreement %; Today tab (simple cards); CSS-only tabs | results_h22_rr.json, results_h23_fx.json, results_h24_intraday.json | EXPERIMENTAL |
| SYS-3.3 | 2026-11-27 | +0.80 Strategy named (I7) with live contract, target/stop prices, hold date, yearly record and trade list; +0.80 Sell-Put (I8, opposite of 96%-failing trade); bearish mirror, 90% at 1:5 and FX 99% tested and rejected | results_h25.json, results_h26_fx_99.json, results_h27_plus080.json | EXPERIMENTAL |
| SYS-3.4 | 2026-11-27 | +0.80 tested on BANKNIFTY and 30 stocks: BANKNIFTY sell-put added (I9); BANKNIFTY call and stock versions rejected | results_h28.json | EXPERIMENTAL |
| SYS-3.5 | 2026-11-27 | BankNifty Sell-Put: own-move trigger added (Nifty >= +0.8% OR BankNifty +1.0..1.5%; skip BankNifty >= 1.5%); full details & probability panel on all +0.80 cards | results_h27_plus080.json | EXPERIMENTAL |
| SYS-3.6 | 2026-11-28 | Worst strategy (>=95% loss) and its opposite (I10, NIFTY weekly sell-put 4% OTM); 95% range prediction from 2019 (m12_predict) on Today | results_h29.json, results_h30.json | EXPERIMENTAL |
| SYS-3.7 | 2026-11-28 | 'Lost Strategy' naming; Lost Strategy opposite on stocks (I11); 95% prediction for BANKNIFTY and 30 stocks | results_h30.json, results_h31.json | EXPERIMENTAL |
| research | 2026-11-28 | H-32..34 own 95% search: NIFTY sell-put 3% OTM 7 sessions when > 50-DMA passed 96.3% / 95.8% (not deployed) | results_h34.json | RESEARCH ONLY |
| research | 2026-11-28 | Named families: SELL-80 (11 option-selling rules) and BUY-80 (5 long-dated call-buying rules); research only | research/archive/SELL80_BUY80.md | RESEARCH ONLY |
| SYS-3.8 | 2026-11-28 | Harsh_Trading_Intelligence: SELL-80 (11) and BUY-80 (5) deployed (m13); colourful Today page with summary; India VIX refresh bug fixed (stale since 23-Nov); Upstox same-day date-range bug fixed; weekend quote handling; 20-minute live mode; whole-system audit (audit_system.py) | system/output/SYSTEM_AUDIT.md | EXPERIMENTAL |
| SYS-3.9 | 2026-11-28 | RARE EVENTS section (I1-I4 + new I12 Fear Buy 3Y 95.5% 13:1, I13 Deep Fall 3Y 93.8% 18.5:1); I5/I6 moved to Other NIFTY setups; Forecast tab fan charts; Futures tab trend charts | h38_long_buy_pf3.csv | EXPERIMENTAL |
| SYS-4.0 | 2026-11-28 | Audit response (two external audits): full-truth box on every card (fill-price sensitivity, random-filter test, crash stress, 3:20 PM timing, never-tested list); evidence labels APPROVED/CONDITIONAL/REJECTED/INSUFFICIENT (none APPROVED); SELL-80 #4 REJECTED; futures stop now from futures price; options/risk wording fixed; phone PIN lockout; strategy signals logged to forward ledger; 14 new audit checks | results_h39_truth.json, system/output/SYSTEM_AUDIT.md | EXPERIMENTAL |
| SYS-4.1 | 2026-11-28 | Audit round 4 + final independent audit: SELL-80 #1-#3 REJECTED for real money (crash = 6.7x the Rs 25,000 risk budget; worst open loss Rs 90,408 in Jun-2024; edge not significant after 8,578-cell correction); naked stock puts/calls and Lost NIFTY REJECTED (risk budget); BUY-80 wording corrected (long-dated options not in our data); phone orders only for firing strategies (client + server); target/stop/RR/max-loss on every card; ledger records all strategies with run manifests, completeness check, anchor and outcomes; 'experimental' shown as HISTORY-TESTED; S23 layout; welcome screen | results_h40_round4.json, results_h41_independent.json, AUDIT_R4_FINAL.md | HISTORY-TESTED |
| SYS-4.2 | 2026-11-28 | Star rating (user's rule, history only): 5 star 3 / 4 star 1 / 3 star 9 / 2 star 9 / 1 star 7; best first inside every section (phone + dashboard); star filter chips; link to Harsh Gangrade Finance site; mobile visual restyle | results_h42_stars.json | HISTORY-TESTED |
| SYS-4.3 | 2026-11-28 | Forward paper trading (permanent): every firing strategy, 1 lot at live bid/ask, entries 3:15-3:30 PM for closing-price rules, target/stop on 1-minute candles, expiry settlement, Rs 200 cost; daily audit report (hash in ledger) with expiry section and forward-vs-history scorecard; Paper tab + report viewer in the phone app; hourly run moved to :20 (9:20-15:20) | paper_state.json, reports/ | PAPER ONLY |
| research | 2026-11-29 | H-43: 20 new candidate strategies for the star rule (6 three-star model-priced long-dated index calls, 14 two-star index/stock swing rules beating their baseline); research only | results_h43_new_strategies.json | RESEARCH ONLY |
| research | 2026-11-29 | H-44 Pattern Atlas: 45,877 tests; 246 with 65%+ both decades, 80 beat any-day entry, 18 robust (16 fear-buying), 0 shorts, 0 significant after correction | h44_atlas_*.csv, PATTERN_ATLAS.html | RESEARCH ONLY |
