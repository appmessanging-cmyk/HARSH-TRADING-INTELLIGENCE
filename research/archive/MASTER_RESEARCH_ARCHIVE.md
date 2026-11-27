# Master Research Archive — Indian Market Analysis Research (v1.0, 2026-11-26)

> **Rule for every future session:** read this file, `IMPLEMENTATION_DECISIONS.md` and `DATA_GAPS_AND_LIMITATIONS.md` before changing any code or running new experiments. Do not repeat a failed experiment listed in `FAILED_EXPERIMENTS_REGISTER.csv` unless the data, method or hypothesis is materially different, and state what changed.

## 1. What the programme asked
The original question: can NSE/BSE direction be predicted with 80–90% accuracy, for horizons from 5 minutes up to 180 days, across stocks, index futures/options, MCX and crypto?
- The work then followed a programme of sections:
  1. Audit.
  2. The market as a complex system.
  3. Options and futures.
  4. Intelligence system.
  5. Multi-horizon engines.
  6. Profitability.
  7. Risk reduction.
  8. Scientific validation.
- Costs were modelled two ways: a realistic Indian cost model (₹35/order, STT by period, exchange charges, GST, stamp duty, slippage) and the user's flat ₹200 per trade.

## 2. One-paragraph answer
**80–90% directional accuracy was not achieved at any horizon on honest data.**
- Directional skill is at most AUC 0.50–0.555. The best result was 1-minute bars at 0.555, and that is negative after costs.
- Reported "accuracy" of 55–75% at long horizons equals the market's upward drift (the base rate), not skill.
- What does work, and passed sealed validation:
  - (a) Volatility forecasting (C2).
  - (b) Big-move / range forecasting (C3a, AUC ≈0.57–0.70).
  - (c) Risk overlays (trailing ATR stop plus volatility targeting) that cut drawdown by 60–86%. The return cost depends on the setting.
- The useful system is therefore a **risk/regime/volatility analysis system that allows NO-TRADE**, not a direction predictor.

## 3. Where everything lives
| Item | Path |
|---|---|
| All data (1.3 GB) | `data/` (daily indices, 49 stocks, 54 sealed instruments, option panels 2016–26, F&O bhavcopies, participant OI, 1-min intraday 2022–26, commodity/crypto proxies) |
| Code (34 scripts + builder) | `research/code/` |
| Raw results (48 files) | `research/results/` |
| Pre-registration and validation protocol | `research/reports/s5_preregistration.json`, `research/reports/validation_protocol.json` |
| Full HTML report v20 | `research/reports/research_report_v20.html`; published at https://claude.ai/artifact/JFj1WcqXLYZfo2McFnYenp |
| Registers (generated from results by `research/code/build_archive.py`) | `research/archive/*.csv` |
| File inventory with hashes | `research/archive/FILE_INVENTORY.csv` |
| Paper-trading log | Notion page 4232b091aa1781478574d98a509545fa |

Regenerate the registers with: `python research/code/build_archive.py`. Every number in the registers is read from `research/results/*.json`; none are typed by hand.

## 4. Chronology of experiments
| Phase | Script(s) | Result file | Key outcome |
|---|---|---|---|
| A1 base rates, variance ratio | engine.py | results.json | Up share 53.8% (1d) to 74.7% (252d). VR >1 beyond 6 months. |
| A2 faster exits, crypto | engine2.py | results_round2.json | F1 (50-DMA exit): Nifty 2015–26 6.24% CAGR / −18.2% DD vs B&H 10.04% / −38.4%. BTC/ETH rotation failed OOS. |
| A3 commodity trend (MCX proxy) | engine3.py | results_round3.json, results_mcx_check.json | Trend portfolio OOS 9.7% / −29.1%. Proxy tracks MCX yearly (corr 0.99+). |
| A4 ML direction | direction_model.py, model_final.py | results_model*.json | Worse than always-up. |
| A5 regimes / crash split | regimes.py | results_regimes.json | 81–90% only with hindsight; 40–80% live. |
| A6 crash-end signals | crash_end.py | results_crash_end.json | "Fear peaked": small lift (+9 pts on sectors). |
| A7 FII positioning | fii_test.py | results_fii.json | FII follows price; no predictive value. |
| A8 synthetic options | fno.py | results_fno_*.json | Sign depends on IV assumption; superseded. |
| P1 audit | audit_s1.py | results_audit_s1.json | Accuracy equals drift; no leakage. States separate risk better than direction. |
| P2 complex system | s2_*.py | results_s2_*.json | Direction AUC 0.51–0.53. Tail/touch/big-move AUC 0.57–0.60 (consistent 13–15 of 15 years). Vol forecasting, EVT VaR and CUSUM work. HMM, breadth and multi-timeframe add nothing. |
| P3 options & futures (real NSE prices) | s3_panel.py, s3_options.py, s3_futures.py | results_s3_*.json, s3_trades*.csv | Long vol (Bank Nifty straddle, long calls) positive. Short premium negative with tail losses. Futures F1 + 3×ATR + vol sizing gives Sharpe ≈1.15. |
| P4 intelligence system | market_intel.py | results_s4_intel.json, s4_daily_intel.csv | Risk, range and vol verdicts work. Bearish and breakout verdicts withdrawn. |
| P5 horizons (pre-registered) | s5_horizons.py, s5_long.py | results_s5*.json | Every direction engine fails after costs. Magnitude works at all horizons. Only transfer T5 (intraday RV → daily vol) retained. |
| P6 risk reduction | risk8.py | results_risk8.json | ATR stop (M7) and vol target (M2) work. M5 and M8 do not. |
| P7 profitability | backtest7.py | results_s7_*.json, s7_daily_*.csv | Portfolio holdout (Jul 2024–Nov 2026): 6.25% CAGR, Sharpe 1.38, DD −4.8%, vs Nifty 2.32% / −15.8%. |
| P8 sealed validation | validate.py | results_validation.json | C2 and C3a PASS. C1 fails the return gate as chosen. C3b, C4 and C6 FAIL. C5 and C7 inconclusive. |

## 5. Summary of surviving evidence (to be implemented)
| ID | Component | Evidence | Status |
|---|---|---|---|
| C2 | EWMA/HAR volatility forecast (+ intraday RV, T5) | Sealed PASS: better on most of 53 unseen instruments | IMPLEMENT |
| C3a | Big-move probability (feature set B) | Sealed PASS: AUC 0.573 vs 0.553; BH only (Category B) | Controlled implementation |
| C1 | Risk overlay: ATR trailing stop × vol target (sealed pick ATR2×VT10) | DD cut 86% sealed; return kept 55% (gate 70%): FAILED gate | Concept kept; failed config NOT deployed; frontier study (I7); ATR3×VT18 prospective only |
| EVT VaR, quantile bands, CUSUM flag | P2 | Kupiec pass; coverage ≈ nominal | IMPLEMENT (risk display/limits) |
| Option context (VRP, IV rank, far-OTM richness, trend gate) | P3/P6 | Descriptive and full-period only | IMPLEMENT as context; trades paper-only |
| Long-vol on Bank Nifty | P3/P7 | Positive full period and holdout, but few trades | PAPER ONLY (C7 inconclusive) |

## 6. Summary of rejected evidence (must not be used as signals)
- Direction models at every horizon (C4 fail).
- Stock momentum / selection (C6 fail).
- Tail-model improvement over vol-only (C3b fail).
- FII flows. PCR / OI walls. Basis and rollover.
- HMM regimes, breadth divergence, multi-timeframe disagreement.
- Bearish and breakout verdicts.
- Short strangles and iron condors without filters. Calendars and diagonals.
- BTC/ETH rotation.
- Hindsight crash/recovery labels as live signals.
- Deterioration (M5) and event-avoidance (M8) overlays.

## 7. Integrity statements
- Every model-selection step used data up to 2024-06 (P5/P7) or out-of-universe sealed instruments (P8). The sealed results were computed once; the NaN fix in `validate.py` was made before any sealed number was displayed.
- Multiple testing:
  - Benjamini–Hochberg and Bonferroni in P8.
  - Bonferroni 0.05/8 in P5 transfers.
  - Deflated Sharpe for the trend filter.
- Known corrections to earlier claims:
  - "Option selling loses because of costs" was wrong; it loses with flat ₹200 too.
  - The naked-short capital bug was fixed.
  - The momentum flat-cost bug was fixed.
  - The M6 percentile bug was fixed.

## 8. Version
- v1.0, 2026-11-26: first permanent archive, built from result files of runs v1–v20. See `MODEL_VERSION_HISTORY.md`.

## 9. Final command, Parts 1–11 (SYS-1.0 → SYS-3.0, 2026-11-26)
| Part | Document |
|---|---|
| 1 Preserve research | this file, registers, FILE_INVENTORY.csv |
| 2 Evidence categories | EVIDENCE_CATEGORIES.md |
| 3 Failure guardrails | FAILURE_GUARDRAILS.md, ../registry/ |
| 4–5 System and decision cards | SYSTEM_ARCHITECTURE.md, PART4_5_AUDIT.md |
| 6 Regime-aware selection | STRATEGY_REGIME_MATRIX.md |
| 7 Opportunity ranking | OPPORTUNITY_RANKING.md |
| 8 Validation governance | VALIDATION_GOVERNANCE.md |
| 9–11 Automation, dashboard, delivery | FINAL_TECHNICAL_REPORT.md, COMPARISON_REPORT.md, ../../DELIVERABLES_CHECKLIST.md |
