# Full Audit: Every Request From the Start of the Conversation (SYS-3.1, 2026-11-26)

Status key:
- ✅ done
- 🔧 gap found in this audit, fixed now (SYS-3.1)
- ⏳ cannot be finished yet (it needs future data or an external input; the reason is given)

## A. Original goal and early instructions
| Request | Status | Evidence / where |
|---|---|---|
| 80–90% direction accuracy, 5 min → 60 days, later 30/60/90/120/180 days | ✅ answered: **not achievable** | Best direction AUC 0.555 (1-min, negative after costs). 0.41–0.54 from daily to 180 sessions. Long-horizon "accuracy" equals drift. P1-01, P5-*, C4. |
| Stocks, index futures and options, MCX, crypto | ✅ researched | Stocks: P2 and C6 momentum failed. Index F&O: P3. MCX: proxy trend A06 (real data ⏳). Crypto: A05 rejected. |
| Costs ₹35/order, then flat ₹200 | ✅ | Both cost models used throughout. The dashboard shows both. |
| Long horizons only, skip short ones (temporary instruction) | ✅ | Phase A and Section 5 long |
| Crash vs recovery split, live crash-end signal, ignore big crashes | ✅ | A08–A10, crash_end.py: 80–90% only with hindsight |
| FII flows via NSE | ✅ | A11: FII follows price; context only |
| Fully automatic; short Hinglish answers | ✅ | — |
| Upstox and Kotak data access | ✅ Upstox used; Kotak not needed | MCX blocked from the cloud (⏳ needs a home PC) |

## B. Programme Sections 1–8
| Section | Status | Where |
|---|---|---|
| 1 Challenge results | ✅ | audit_s1.py, P1-* |
| 2 Complex system | ✅ | s2_*.py, P2-* |
| 3 Options and futures with real data | ✅ | s3_*.py, P3-*, P3W-* |
| 4 Intelligence with NO-TRADE | ✅ | market_intel.py → system M1–M5 |
| 5 Horizons 1/5/30/60 min, daily, 30/60/90/180 sessions with transfer tests | ✅ 🔧 | Research complete. **Gap:** the dashboard forecast tab stopped at 60 sessions. 90/120/180 sessions are now added (EXPERIMENTAL). |
| 6/7 Realistic profitability | ✅ | backtest7.py (later superseded) |
| Risk reduction | ✅ | risk8.py |
| 8 Scientific validation | ✅ | validate.py: sealed set C1–C7 |

## C. Final command, Parts 1–11
| Part | Status | Where |
|---|---|---|
| 1 Preserve research | ✅ | research/archive + registers + inventory |
| 2 A/B/C/D categories + example claims verified | ✅ | EVIDENCE_CATEGORIES.md |
| 2 Investigation backlog I1–I8 | 🔧 / ⏳ | Status by item:<br>• I1 vol challengers ✅ (H-07)<br>• I2 uses of the vol forecast ✅ (expected move, strikes, sizing, stops, expiry, regime on the cards)<br>• I3 big-move uses ✅ (Part 6 R1/R6: failed)<br>• **I4 first-touch calibration ⏳** (needs forward data; the ledger records touch forecasts)<br>• **I5 tail estimators 🔧** (EVT vs filtered historical vs normal vs Cornish-Fisher, development data; added now)<br>• I6 calibration gate ✅<br>• **I7 risk frontier 🔧** (full ATR × vol-target grid on development data with a pre-declared choice rule; added now)<br>• I8 label re-validation ✅ (H-05) |
| 3 Failure guardrails | ✅ | FAILURE_GUARDRAILS.md, guard.py, H-01 |
| 4 Integrated system | ✅ | system/m1–m5 |
| 5 Decision card, 15 questions | ✅ | cards and dashboard; audit in PART4_5_AUDIT.md |
| 6 Regime-aware strategy evidence | ✅ | H-04, STRATEGY_REGIME_MATRIX.md |
| 7 Opportunity ranking | ✅ | m6_ranking.py, H-06 |
| 8 Validation governs deployment | ✅ | ledger, scorecard, deployment policy, consumed-data guard |
| 9 Automated development and testing | ✅ | pipeline, 16 tests, failure → fix → retest loop |
| 10 Dashboard (6 tabs, labels, plain language) | ✅ | DASHBOARD.html |
| 11 18 deliverables + one-click Windows | ✅ | DELIVERABLES_CHECKLIST.md, check_deliverables.py |
| Buy/Sell board; the "10 questions" | ✅ | Overview tab |
| "Modules + decision layer, not one score"; big-move-but-NO-TRADE example | ✅ 🔧 | Decision trace per index (every module's view, used or not, and why). Scenario test added. IV-richness veto registered as forward test H-08 (it failed on history). |
| Laptop/phone one-click | ✅ 🔧 | The .bat now installs Python automatically (winget) and asks for the token in the window. Phone: open the dashboard link; computation needs a PC or the cloud. |

## D. Items that stay open (cannot be finished today)
| Item | Why | What finishes it |
|---|---|---|
| Forward validation of every experimental component | Needs future outcomes | Daily runs; first scores in about 28 trading days |
| I4 first-touch calibration | Holdout consumed; needs forward outcomes | Ledger touch items resolve automatically |
| Real MCX contract history | Blocked from the cloud | Home-PC download or Upstox Plus |
| Live stock F&O in the system | Research showed no stock edge (C6, P3-oi-price); the live system covers indices only | Would need a new registered hypothesis first |
| Live money | Not approved by any gate | Forward gates + the user's explicit approval |

## E. Results of the fixes made in this audit (SYS-3.1)
- **90/120/180-session forecasts.** Added to the Forecasts tab (EXPERIMENTAL; direction "no forecast"). NIFTY today: 180-session 90% band 21,697 – 36,151.
- **I5 tail estimators (H-09, development data).**
  - EVT passes Kupiec and Christoffersen on 14/15 indices (median breach 1.06%).
  - Filtered historical simulation: 14/15, equivalent.
  - Cornish-Fisher: 8/15.
  - EWMA-normal: 0/15 (breach 1.97%).
  - Decision: **keep EVT**.
- **I7 risk frontier (H-10, development data, 30 settings × 63 instruments).** The pre-declared rule (≥ 70% return kept, best Calmar) chose **ATR 2.5 × vol target 18%**: return kept 71%, DD cut 66%, Calmar 0.54, worst month −7.9%, average exposure 37%.
  - The system overlay now uses it as a forward candidate.
  - It replaces ATR3×VT18, which had been chosen after seeing the sealed result.
- **Decision trace and scenario test.** "Big move likely, direction uncertain, IV expensive, EV negative, short strangle tail unacceptable" → **NO TRADE**, with each module's view shown (`test_user_scenario_big_move_expensive_iv_gives_no_trade`).
- **The IV-richness veto (H-08)** stays display-only: on history it hurt (cheap-IV-only BANKNIFTY straddles went from +19,919 to −2,548 pts). It is being tested forward.
- **One-click on a laptop.** The .bat installs Python by itself (winget) if it is missing, installs packages once, asks for the day's Upstox token in the same window, runs everything and opens the dashboard.
- **Phone.** The published dashboard link opens on a phone (view only). The daily computation needs the laptop.

**Tests: 16/16 pass. Pipeline: COMPLETED. Deliverables check: all 18 present.**
