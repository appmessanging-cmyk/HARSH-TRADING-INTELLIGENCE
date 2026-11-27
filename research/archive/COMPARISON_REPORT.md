# Baseline vs Candidate Comparison Report (SYS-3.0)

Every number below is read from `research/results/*.json` by `research/code/build_comparison_report.py`.

## 1. Volatility forecast
| Model | Test | Result | vs baseline | Verdict |
|---|---|---|---|---|
| C2 champion vs trailing rv20 | 53 sealed instruments 2021–26 | better on 90.6% | error −1.217 vol pts (CI [0.906, 1.626]) | **VALIDATED** |
| NAIVE vs C2 | dev walk-forward 2012–2024-06, 63 instruments | QLIKE 0.3837 | champion 0.2626; MAE 8.354 vs 7.395 | rejected |
| EWMA vs C2 | dev walk-forward 2012–2024-06, 63 instruments | QLIKE 0.3036 | champion 0.2626; MAE 7.713 vs 7.395 | rejected |
| HAR_RANGE vs C2 | dev walk-forward 2012–2024-06, 63 instruments | QLIKE 0.2549 | champion 0.2626; MAE 6.964 vs 7.395 | forward challenger (ledger) |
| GARCH_T vs C2 | dev walk-forward 2012–2024-06, 25 instruments | QLIKE 0.2904 | champion 0.2887; MAE 8.993 vs 7.304 | rejected |
| HAR_VIX vs C2 | dev walk-forward 2012–2024-06, 1 instruments | QLIKE 0.2637 | champion 0.3246; MAE 3.58 vs 5.638 | forward challenger (ledger) |

## 2. Probability models vs simple baselines
| Model | Baseline | Result | Verdict |
|---|---|---|---|
| C3_big_move | vol-only logistic | AUC 0.5726 vs 0.5532 (gain CI [0.001, 0.0377]) | pass (BH) |
| C3_tail_drawdown | vol-only logistic | AUC 0.6058 vs 0.5838 (gain CI [-0.0122, 0.0552]) | fail |
| C4_direction_beat_drift | vol-only logistic | AUC 0.5297 vs 0.4852 (gain CI [0.0065, 0.0831]) | fail |
| p_big_move calibration (holdout) | constant base rate | Brier 0.2111 vs 0.2123; mean 35.9% vs observed 30.6% | uncalibrated |
| p_tail calibration (holdout) | constant base rate | Brier 0.123 vs 0.1237; mean 14.0% vs observed 14.5% | calibrated |
| Model EV for straddles (H-03) | — | EV>0 trades 5.5% vs EV≤0 40.0% of premium; rank corr -0.175 | failed (blocked) |

## 3. Direction at every horizon vs coin-flip (AUC 0.50)
| Horizon | Direction AUC | Net after costs | Magnitude AUC |
|---|---|---|---|
| engine_1min | 0.5549 | -2.15 bp | 0.6795 |
| engine_5min | 0.5331 | -1.74 bp | 0.6649 |
| engine_30min | 0.5151 | -0.93 bp | 0.6388 |
| engine_60min | 0.5244 | -0.71 bp | 0.6475 |
| engine_daily | 0.5142 | — | big move 0.6134 |
| engine_30_sessions | 0.5017 | — | big move 0.6148 |
| engine_60_sessions | 0.538 | — | big move 0.6634 |

## 4. Options strategies vs benchmarks
| Candidate | Benchmark | Result | Verdict |
|---|---|---|---|
| NIFTY weekly | Long ATM call | equal-delta futures | option 2650.0 vs futures 1759.0 pts; hedged avg 0.6 (p 0.4824) | NO EDGE BEYOND DRIFT |
| NIFTY monthly | Long ATM call | equal-delta futures | option 4281.0 vs futures 2675.0 pts; hedged avg 10.9 (p 0.2692) | NO EDGE BEYOND DRIFT |
| BANKNIFTY monthly | Long ATM call | equal-delta futures | option 18308.0 vs futures 8613.0 pts; hedged avg 72.7 (p 0.1174) | NO EDGE BEYOND DRIFT |
| 51 regime-conditional option strategies (Part 6) | same strategy outside the regime | 0 passed | all failed |
| Opportunity score S1 | history-mean score S2 | ρ 0.065 (p 0.029) vs -0.0885 | S1 provisional; S2 failed |

## 5. Futures and risk overlays vs always-long
| Candidate | Dev | Holdout | Verdict |
|---|---|---|---|
| NIFTY F3 | excess CAGR 3.05%, Calmar 1.08 (always-long 0.16) | -3.01%, Calmar 0.63 (0.25) | FAILED |
| NIFTY F4 | excess CAGR -0.2%, Calmar 1.19 (always-long 0.16) | -1.89%, Calmar 0.61 (0.25) | FAILED |
| NIFTY F7 | excess CAGR 4.79%, Calmar 0.26 (always-long 0.16) | -4.93%, Calmar 0.05 (0.25) | FAILED |
| BANKNIFTY F3 | excess CAGR 3.59%, Calmar 1.17 (always-long 0.17) | -0.21%, Calmar 0.64 (0.52) | FAILED |
| BANKNIFTY F4 | excess CAGR -0.46%, Calmar 0.93 (always-long 0.17) | -1.22%, Calmar 1.16 (0.52) | FAILED |
| BANKNIFTY F7 | excess CAGR 5.53%, Calmar 0.29 (always-long 0.17) | 3.37%, Calmar 0.72 (0.52) | PASSED |
| M1 High-risk score: cut size by up to 50% (NIFTY, 2005–26) | return kept 91% | DD cut 22%, worst month -15.7% | see C1 |
| M2 Volatility targeting (14%) (NIFTY, 2005–26) | return kept 82% | DD cut 51%, worst month -11.9% | see C1 |
| M3 Volatility-expansion alarm (CUSUM): half size 20 days (NIFTY, 2005–26) | return kept 107% | DD cut 13%, worst month -18.5% | see C1 |
| M4 Avoid low-quality re-entry: half size while <50-DMA after a 10% fall (NIFTY, 2005–26) | return kept 96% | DD cut 18%, worst month -15.5% | see C1 |
| M5 Deterioration (own 60-day return < -1 sigma): half size (NIFTY, 2005–26) | return kept 87% | DD cut -6%, worst month -21.7% | see C1 |
| M7 Exit: 3xATR trailing stop, re-enter on 20-day high (NIFTY, 2005–26) | return kept 103% | DD cut 60%, worst month -10.4% | see C1 |
| M8 Event avoidance (Budget / election results) (NIFTY, 2005–26) | return kept 91% | DD cut 0%, worst month -26.4% | see C1 |
| COMBINED: M2 vol target x M7 stop (NIFTY, 2005–26) | return kept 85% | DD cut 71%, worst month -5.0% | see C1 |
| COMBINED: M1 x M2 x M3 (NIFTY, 2005–26) | return kept 78% | DD cut 66%, worst month -8.5% | see C1 |
| C1 overlay as chosen (ATR2×VT10), sealed | DD cut 86.3% | return kept 54.9% (< 70% gate) | failed gate |
| Earlier paper portfolio | dev CAGR 10.44% / DD -7.4% (Nifty 14.17%) | holdout 6.25% / -4.8% (Nifty 2.32% / -15.8%) | superseded: contained the failed momentum sleeve and failed option filters |