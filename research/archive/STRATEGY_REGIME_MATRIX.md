# Strategy × Regime Matrix: Part 6 (SYS-2.1, 2026-11-26)

Registered test: `research/registry/H-2026-11-26-04_regime_strategy_matrix.json`. It was written before any regime statistic was computed; declared deviations only make passing harder.
- Code: `research/code/p6_regimes.py`
- Results: `research/results/results_p6_regimes.json`
- Data: real NSE option prices, realistic costs plus a flat ₹200 check. NIFTY and BANKNIFTY monthly 2016–2026; NIFTY weekly 2019–2026 (404 trades per strategy, regenerated with unchanged rules).
- Split: development ≤ 2024-06, holdout ≥ 2024-07.

## Regime definitions (causal, computed at entry)
| Regime | Definition | Share of days 2016+ (NIFTY / BANKNIFTY) |
|---|---|---|
| R1 High expected move, cheap IV | C2 forecast percentile ≥ 0.60 and IV30 < forecast | 26.9% / 14.6% |
| R2 Low expected move, rich IV | forecast percentile ≤ 0.40 and IV30 > forecast + 2 pts | 3.8% / 8.3% |
| R3 Bullish, acceptable risk | > 200-DMA × 1.02, 12m > 0, > 50-DMA, not R7 | 39.0% / 37.8% |
| R4 Bearish, acceptable risk | < 200-DMA × 0.98, 12m < 0, < 50-DMA, not R7 | 3.3% / 3.4% |
| R5 Range-bound | forecast percentile ≤ 0.50 and 20d efficiency ratio ≤ 0.30 | 31.8% / 40.7% |
| R6 Uncertain direction, rising vol | neither trend and (rv5/rv20 ≥ 1.2 or CUSUM alarm) | 16.7% / 17.0% |
| R7 High tail risk | rv20 in own top quintile or CUSUM alarm | 32.0% / 31.1% |
| R8 Poor liquidity | Cannot be tested (no bid/ask history). Enforced live by the spread gate. | — |

## Results
**Options: 0 of 51 regime × strategy pairs passed.** All failed in the development period: none was significant after Benjamini–Hochberg with a positive lift. Every row is in `FAILED_EXPERIMENTS_REGISTER.csv` (P6-R*).

| Hypothesis | What happened (development, in regime) |
|---|---|
| R1 → long straddle / strangle / debit spreads | NIFTY monthly straddle −17.8% of premium (vs +11.2% outside). Weekly straddle −9.2%. BANKNIFTY strangle +94.5% on 14 trades, but holdout −80.4%. Debit spreads ≈ 0. |
| R2 → defined-risk credit spreads, condor, butterfly | Only 3–7 monthly trades. Weekly: all negative (−2% to −14%). |
| R3 → bull call spread, long call | Bull call spread ≈ 0. Long call positive in dev (+20.7% NIFTY), but not better than outside the regime, and holdout −72% NIFTY monthly. |
| R4 → bear put spread, long put | 2–3 trades (regime is rare): untestable, fails the n ≥ 10 rule. |
| R5 → iron condor, iron butterfly, long butterfly | Negative on all three instruments (iron condor −7% to −12%). |
| R6 → long straddle / strangle | NIFTY weekly straddle +17.8% (p 0.11, not significant); holdout −5.2%. |
| R7 → sellers earn less | **Rejected.** Short-vol did *better* inside R7 on NIFTY monthly (+10.4 bp vs −21.0 bp) and BANKNIFTY monthly. |

## Risk evidence the user asked for
**Option buyers: theta, IV crush, "right but still lost"**
- Long straddles in R1 lost 58–75% of premium on average whenever the move was below ½σ. Theta dominates.
- 43–64% of losing straddles also had falling IV.
- Long calls in R3 were *directionally right but still lost* in 19% (NIFTY monthly), 28% (BANKNIFTY) and **43% (NIFTY weekly)** of the trades where the index rose.
- Bull call spreads cap that problem: worst trade about −11% of capital vs about −100% for naked calls.

**Option sellers: rare large losses, IV expansion, margin**
- Iron condors in R5: the worst loss equalled 5–7.5 median wins.
- The worst 5% of trades erased 20% (NIFTY), 51% (BANKNIFTY) and 45% (NIFTY weekly) of all profits.
- Trades where IV rose more than 3 pts averaged −11% to −15% of capital.
- Naked short structures need about 12% of notional as margin.

**Futures: leverage, gaps, stops, sizing**
| Test | Excess CAGR over cash (dev / holdout) | Max DD (dev / holdout) | Calmar vs always-long (dev / holdout) | Verdict |
|---|---|---|---|---|
| F3 long only in R3, vol-sized, 3×ATR stop: NIFTY | +3.05% / −3.01% | −8.7% / −4.7% | 1.08 vs 0.16 / 0.63 vs 0.25 | FAILED (holdout return) |
| F3: BANKNIFTY | +3.59% / −0.21% | −8.6% / −9.3% | 1.17 vs 0.17 / 0.64 vs 0.52 | FAILED (holdout return) |
| F4 short only in R4: both | negative / negative | — | — | FAILED |
| F7 always long, exposure halved in R7: NIFTY | +4.79% / −4.93% | −43.9% / −17.2% | 0.26 vs 0.16 / 0.05 vs 0.25 | FAILED |
| **F7: BANKNIFTY** | **+5.53% / +3.37%** | −41.9% / −13.5% | **0.29 vs 0.17 / 0.72 vs 0.52** | **PASSED → Category B (paper)** |

Notes:
- F3 cut drawdown sharply in both periods (DD −5% to −9% vs −40%+ always-long) but did not earn more than cash in the holdout.
- Overnight gap days (> 2σ) while in a position: 10–33 in development. Stops do not protect against gaps.
- F7 at 1× capital: one BANKNIFTY lot is about ₹19 lakh notional against ₹25 lakh capital. When R7 halves the exposure, that rounds to zero lots.

## What changed in the system (SYS-2.1)
- Today's regime flags R1–R7 and the full evidence table for the active regimes appear on every card. The regime is **risk context only**; guard key `regime_conditional_option_selection` is blocked.
- New controlled candidate: BANKNIFTY F7 (paper). Today R7 is on, so exposure halves to below one lot: **no position**.
- F3/F4 futures regime rules are blocked.
- NO TRADE remains the decision for options on both indices.
