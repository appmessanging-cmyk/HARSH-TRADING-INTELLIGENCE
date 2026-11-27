# Final Technical Report: Indian Index Options & Futures Intelligence System (SYS-3.0, 2026-11-26)

## Executive summary
- **The original goal is not achievable on the tested evidence.** Predicting NSE/BSE direction with 80–90% accuracy failed at every horizon. Long-horizon "accuracy" of 55–75% equals the market's upward drift.
- **What survived rigorous testing is risk, not direction.**
  - Volatility forecasting is **validated**: better than trailing volatility on 90.6% of 53 unseen instruments.
  - Big-move ranking, downside estimation and drawdown control are useful but experimental.
- **The delivered system:**
  - analyses NIFTY and BANKNIFTY options and futures;
  - prices and compares 12 option structures and 3 futures rules on costs, tail risk, liquidity and capital;
  - answers the practical questions (what, buy/sell, which contract, when, stop, target, size, exit, when not, why);
  - returns **NO TRADE** unless Category A/B evidence on a tested rule passes live data, liquidity and budget checks.
- **On its first live day (2026-11-26) both indices are NO TRADE**, for the reasons stated on the dashboard.
- Every forecast, candidate and decision is now written to a hash-chained forward ledger **before** outcomes are known. That ledger is the only remaining clean test.

## Section-by-section record
| Section | What was done | Key result | Where |
|---|---|---|---|
| Phase A (pre-programme) | Base rates, trend rules, crypto, MCX proxies, ML direction, crash/recovery, FII | Accuracy = drift; F1 trend halves DD; FII lags price | MASTER_RESEARCH_ARCHIVE.md §4 |
| 1 Audit | Recomputed accuracy, balanced accuracy, effective N | Balanced accuracy ≈ 50%; states separate risk, not direction | P1-* rows |
| 2 Complex system | 10 statistical and ML studies | Vol, tail, touch and big move forecastable; direction not | P2-* |
| 3 Options & futures | Real NSE option panel 2016–26 (6M+ rows), futures panel | Long vol positive on BANKNIFTY; short premium negative; futures stop and vol sizing cut DD | P3-*, P3W-* |
| 4 Intelligence system | Multi-dimensional verdicts with NO-TRADE | Risk and range verdicts informative; directional verdicts withdrawn | P4-* |
| 5 Horizons | Pre-registered 1m → 180 sessions | Direction fails everywhere; magnitude AUC 0.58–0.70 | P5-* |
| 6 Profitability | ₹25L realistic portfolio | Holdout 6.25% CAGR, DD −4.8% (later superseded: contained failed sleeves) | P7-* |
| 7 Risk reduction | Overlays M1–M8, option filters | ATR stop and vol target cut DD 60–71%; M5/M8 fail | P6-01..09 |
| 8 Scientific validation | Sealed 53 instruments, nested purged CV, BH/Bonferroni, deflated Sharpe | C2 PASS, C3a PASS (BH), C1/C3b/C4/C6 FAIL, C5/C7 inconclusive | VALIDATION_EVIDENCE_REGISTER.csv |
| Final Part 1 | Permanent archive, registers, inventory | 165 findings registered | research/archive |
| Final Part 2 | A/B/C/D categories, verification of claims | A 5 · B ~25 · C ~120 · D ~10; 4 earlier claims corrected | EVIDENCE_CATEGORIES.md |
| Final Part 3 | Guardrails, blocked-method registry, reopening protocol; long call vs drift | No call edge beyond drift (H-01) | FAILURE_GUARDRAILS.md |
| Final Parts 4–5 | Integrated M1–M5 system, decision cards; EV calibration | Model EV ranks trades backwards (H-03); audit H-05 withdrew 2 labels | SYSTEM_ARCHITECTURE.md, PART4_5_AUDIT.md |
| Final Part 6 | Regime × strategy matrix (51 pairs), futures regime rules | 0/51 option pairs pass; BANKNIFTY F7 passes | STRATEGY_REGIME_MATRIX.md |
| Final Part 7 | Opportunity ranking, 11 components, 6 lists | S1 score weak and provisional; S2 failed | OPPORTUNITY_RANKING.md |
| Final Part 8 | Consumed-data rule, forward ledger, scorecard, deployment gates | Ledger genesis 2026-11-26 | VALIDATION_GOVERNANCE.md |
| Final Parts 9–11 | Vol challengers, horizons engine, data-quality gates, dashboard, pipeline, Windows launcher, packaging | HAR+range and HAR+VIX beat C2 on development data → forward challengers | COMPARISON_REPORT.md, this report |

## Architecture
```
data (Upstox daily/intraday/chain, NSE bhavcopy) ──► data_quality gates
      │
      ├─► M1 market     (C2 vol [A], ranges, big-move [B], EVT/tail, touch MC, regimes, challengers)
      ├─► M2 options    (chain, OI/ΔOI, IV/rank, Greeks, skew, liquidity, expected move, strike probabilities)
      ├─► M3 futures    (basis, carry, OI/volume, trend, ATR stop, sizing, exits)
      ├─► M7 horizons   (1M/5M/30M/60M intraday, daily, 5/20/30/60 sessions; magnitude only)
      ▼
   M4 risk (budgets, drawdown rule, warnings, suitability via guard.py)
      ▼
   M5 selector (tested rules only, NO TRADE default) ──► cards (12 structures × expiries, 15 questions)
      ▼                                                 ──► M6 ranking (components; S1 quintile)
   ledger (forecasts/decisions/outcomes, hash chain) ──► scorecard ──► deployment gates
      ▼
   dashboard (6 tabs) · DATA_QUALITY_REPORT · COMPLETION_REPORT
```
- **Code:** `system/` (17 modules) and `research/code/` (≈50 research scripts).
- **Tests:** `system/tests/test_system.py`, 15 tests:
  - guard;
  - IV round-trip;
  - payoff maths;
  - NO-TRADE default;
  - direction cannot override;
  - evidence tags;
  - withdrawn labels;
  - strike table;
  - ranking components;
  - ledger tamper detection and resolver;
  - consumed-data guard;
  - dashboard label honesty;
  - no direction forecasts;
  - data-quality gates;
  - provisional flags.

## Governance rules enforced in code
1. `guard.check()` blocks 25 failed methods. Only a passed, registered hypothesis evaluated on new data can unblock one.
2. `guard.assert_forward_only()` rejects any selection or promotion test that touches the consumed holdout or the sealed set.
3. Direction and trend outputs are not inputs to option selection (tested).
4. Model EV/POP are never decision inputs (H-03).
5. No live bid/ask means no contract recommendation; after-hours data becomes a "plan, confirm at open".
6. Ledger records are append-only and hash-chained; outcomes are resolved only from official candles.
7. Tests never overwrite real outputs (`SL_TEST_MODE`).

## Registered hypotheses
| ID | Subject | Status |
|---|---|---|
| H-2026-11-26-01 | Long ATM call vs drift | Failed: no edge beyond drift |
| H-2026-11-26-02 | Weekly straddle with regime selection | Forward test |
| H-2026-11-26-03 | EV/POP calibration | Failed |
| H-2026-11-26-04 | Regime × strategy matrix | 0/51 options pass; BANKNIFTY F7 passes |
| H-2026-11-26-05 | Card probability calibration and labels | P(big) uncalibrated; P(tail) partly calibrated; 2 labels invalid |
| H-2026-11-26-06 | Opportunity score | S1 provisional; S2 failed |
| H-2026-11-26-07 | Vol challengers | HAR+range and HAR+VIX → forward challengers |
| H-2026-11-26-08 | IV-richness veto for long straddles | Forward test (failed on history; display-only) |
| H-2026-11-26-09 | Tail estimators | Keep EVT (14/15 indices calibrated) |
| H-2026-11-26-10 | Risk frontier | ATR2.5×VT18 chosen → forward candidate overlay |

## Corrections made during the programme (on record)
- Option selling losses were wrongly blamed on costs.
- Naked-short capital bug.
- Momentum flat-cost bug.
- M6 percentile bug.
- C1's chosen setting was ATR2×VT10, not ATR3.
- No option filter works singly.
- The BANKNIFTY strangle with stop failed in the holdout.
- The no-trade label did not lower returns.
- The P6 futures Sharpe included the cash yield.
- The credit-spread capital floor was 1 point.
- BANKNIFTY's trend state was misreported as "not up".
- "LIVE" was shown after the market close.
- The genesis ledger label read SYS-2.0.
- Two VaR outcomes were resolved on a provisional close; a note was appended to the ledger.

## Status and next steps
- Run daily. The first forward scores appear after about 28 trading days.
- Promotion is automatic only to "forward-validated". Live trading needs the user's explicit approval.
- Details are in `KNOWN_LIMITATIONS_AND_REQUIREMENTS.md`.
