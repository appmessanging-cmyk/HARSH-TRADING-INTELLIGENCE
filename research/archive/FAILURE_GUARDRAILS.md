# Failure Guardrails — Part 3 (v1.2, 2026-11-26)

Failed results show where **not** to spend development time. The analysis system enforces them through `research/registry/blocked_methods.json` and `research/code/guard.py`, which raises an error if a blocked method is used.

## Warnings, checked against the original files
| Finding | Verified outcome (source) | Implementation decision |
|---|---|---|
| Direction forecasting | AUC 0.51–0.555 at every horizon; negative after costs at 1–60 min; C4 sealed AUC 0.530 (p 0.23) | Never the primary engine; shown only as a weak tilt with its AUC |
| Bullish / bearish confidence labels | "Bearish high-confidence": market up 58.3% afterwards. "Bullish": 59.2% vs 56.3% base. *Correction:* these failed the walk-forward evaluation (P4), not a separate sealed test; the direction family failed sealed C4. | Removed |
| Breakout-increasing label | Big-move rate 24.2% vs 31.7% base, the opposite of the claim | Removed |
| No-trade label used for return timing | Exposure from verdicts: CAGR 6.93% vs 10.04%, same DD | Risk flag only |
| HMM regime model | No gain over plain volatility (P2-E1) | Blocked unless new evidence |
| Market-context feature combinations | Feature set E overfit; set B frozen | No new features without a registered hypothesis and nested CV |
| Stock momentum | t = 1.57; sealed −0.019%/month, p 0.53 | Blocked |
| Trend filter | Sealed full period pass; 2021–26 fail | Experimental, only inside the overlay |
| ATR / vol risk overlay | DD −86%, return kept 55% < 70% gate (ATR2 × VT10) | Redesign through the frontier study (I7); ATR3 × VT18 prospective only |
| Weekly short strangle | 404 trades, win 75.5%, +306 pts realistic / −301 at flat ₹200, worst −1,439 | Blocked; win rate is not a reason |
| Weekly iron condor | −4,854 pts, 1/8 years positive | Blocked |
| Weekly long straddle | −1,657 pts, 3/8 years | Reopen only via H-2026-11-26-02 (regime selection, registered) |
| Weekly short straddle | −1,069 pts, 3/8 years | Blocked |
| Weekly long put | −4,308 pts, 2/8 years | Blocked unconditionally |
| Weekly bull put credit spread | Win 81.7%, −864 pts (−1,372 at flat ₹200) | Win rate rejected as a selection criterion |

## Weekly ATM call: does it beat the underlying? (registered test H-2026-11-26-01)
The test was registered before any number was computed. Benchmark: a delta-equivalent futures position over the same window. Edge test: the option's P&L minus entry delta × underlying move, with a block bootstrap and a Bonferroni correction over 3 strategies.

| Strategy | Option total | Delta-futures total | Hedged average per trade (95% CI, p) | Holdout hedged average | Verdict |
|---|---|---|---|---|---|
| NIFTY weekly ATM call (404) | +2,650 | +1,759 | +0.6 (−12.2 to +14.3, p 0.48) | +9.4 | **No edge beyond drift** |
| NIFTY monthly ATM call (129) | +4,281 | +2,675 | +10.9 (−24.2 to +47.1, p 0.27) | +61.3 | **No edge beyond drift** |
| BANKNIFTY monthly ATM call (127) | +18,308 | +8,613 | +72.7 (−40.6 to +201.5, p 0.12) | +208.6 | **No edge beyond drift** (not significant) |

Reading:
- In the development period, Nifty delta-futures *beat* the weekly call (3,983 vs 3,516 points).
- The small positive hedged residual on Bank Nifty looks like a long-gamma (big-move) payoff. That is already covered by the Bank Nifty long straddle (Category B), not by a directional call edge.
- All three call results are moved to Category C as "options edge".

## Reopening protocol (mandatory)
1. Write a new file `research/registry/H-<date>-<n>.json` **before** computing anything. It must contain the hypothesis, null, data, split, statistic, pass rule, `reopens` (the blocked key) and the line "no changes allowed".
2. The evaluation must be independent:
   - either forward data after the registration date, or instruments never used in development, tuning or the earlier failed test;
   - re-scoring the same period with a new target, window, universe or rule is **not** independent.
3. Multiple-testing correction across all hypotheses tested in that round.
4. Only `status: "passed ..."` unblocks the method in `guard.py`. A failed result is added to `FAILED_EXPERIMENTS_REGISTER.csv`, and the method stays blocked.
5. Silent resurrection is forbidden: changing the target, period, sample or validation rule of a failed method without a registry entry.

## Registry status
| ID | Subject | Status |
|---|---|---|
| H-2026-11-26-01 | Long ATM call vs drift | Evaluated: no edge (all 3) |
| H-2026-11-26-02 | Weekly long straddle with regime selection | Registered; forward evaluation from 2026-11-27 |
