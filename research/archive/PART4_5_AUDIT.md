# Audit of Parts 4 and 5 against the prompt (SYS-2.2, 2026-11-26)

Method: every requirement in the Part 4 and Part 5 prompts was checked against the code and against the actual output of a live run (`system/output/2026-11-26/decision.json`). The two spec items that ask for "calibrated" and "validated" outputs were tested with a registered hypothesis (H-2026-11-26-05) before any result was seen. Fixes are in SYS-2.2; tests went from 6 to 8, all passing.

Status key:
- ✅ met
- 🔧 gap found and fixed in this audit
- ⚠️ cannot be fully met (reason given)

## Part 4: integrated system
| Requirement | Status | Where / evidence |
|---|---|---|
| One system, independent modules, common decision layer | ✅ | `system/run.py` → M1–M4 → `m5_selector.py` |
| M1 underlying price | ✅ | `m1.price` |
| M1 trend and market structure | ✅ | `m1.trend`, `m1.structure` (context; C5 inconclusive) |
| M1 volatility | ✅ | C2 forecast 5d/20d, 80% interval, regime (A) |
| M1 expected range | ✅ ⚠️ | 5d/20d quantile bands. The calibration gate fails marginally (q95 coverage 97.2% vs 93–97% target); labelled approximate. |
| M1 probability of large move | 🔧 | The raw model **overstated** (NIFTY 44.2% predicted vs 28.2% observed on holdout). The card now shows the holdout-observed rate at the model's level and flags the raw value as uncalibrated. |
| M1 probability of touching levels | ✅ ⚠️ | Monte Carlo touch and first-touch for ±1σ, 20d/52w high/low, round levels and strikes. Uncalibrated (study I4 pending). |
| M1 downside risk | ✅ 🔧 | EVT VaR/ES; P(>1.5σ drawdown) is **calibrated** pooled and on NIFTY, not on BANK. The status is now shown per instrument. |
| M1 market conditions | 🔧 | The range-bound and adverse-risk labels were **invalid** on the holdout (the adverse flag was inverse: 7.0% vs 17.6% vol-scaled tail rate). Both withdrawn. Regime flags R1–R7 are shown as context only (Part 6). |
| M1 forecast uncertainty | ✅ | Vol s.e. and interval, calibration status, data date |
| M2 chain structure, expiry structure | ✅ | Term structure, per-expiry block |
| M2 strike-wise OI, change in OI | 🔧 | Previously only walls and the max-ΔOI strikes. Now a full strike table: CE/PE OI and ΔOI. |
| M2 IV, IV rank, IV percentile, RV vs IV | ✅ | IV30 14.47%, rank 0.16, percentile 65.6 (NIFTY, 26 Nov) |
| M2 Greeks, time decay | 🔧 | Previously ATM straddle only. Now per strike: Δ, Γ, Θ, vega; decay %/day. |
| M2 skew | ✅ | 25Δ put − call IV |
| M2 bid-ask spread, liquidity | 🔧 | Median near-ATM spread; spread % per strike added; volume, OI, modelled slippage |
| M2 expected move | ✅ | Market (straddle) vs system (C2) |
| M2 probability of touching / expiring beyond strikes | ✅ ⚠️ | Market (lognormal IV) vs system (MC). System values uncalibrated. |
| M3 basis, OI, volume, price-OI, expiry/roll, trend/vol, sizing, risk and exit | ✅ ⚠️ | All present. The futures price is the last bhavcopy close; a live futures quote is not pulled, and the live forward is implied from the chain (flagged on the card). |
| M4 uncertainty, vol expansion, large move, downside, stop, size, exposure, max loss, drawdown, suitability | ✅ 🔧 | All present; max loss as % of capital added per candidate. Drawdown risk = paper-portfolio drawdown rule plus each candidate's worst-5% outcome. |
| M5 expected value after costs decides the trade | ⚠️ deliberate deviation | EV *is* computed (realistic and flat ₹200), but H-2026-11-26-03 showed it ranks trades in the wrong direction. M5 therefore uses only the tested rules of Category A/B strategies, and EV is display-only. Following the prompt literally here would recommend trades that historically did worse. |
| Unvalidated direction cannot override risk/vol | ✅ | Test `test_direction_cannot_override_option_decision` |
| Selector may return NO TRADE | ✅ | Default; current output: NO TRADE (both) |

## Part 5: decision card
| Requirement | Status | Where / evidence |
|---|---|---|
| Card per instrument with timestamp, price, freshness | ✅ 🔧 | Freshness previously said "LIVE" after market close. It now shows LIVE / AFTER-HOURS SNAPSHOT / END-OF-DAY using the IST session (9:15–15:30), and flags a lagging daily candle and a non-live futures price. |
| Market condition: vol, expected move, large-move (calibrated), downside (calibrated), market state (validated) | 🔧 | Large-move now shows the calibrated (holdout-observed) rate. Downside shows its calibration status. No validated market-state classification exists, so the card says so instead of showing invalid labels. |
| Opportunity: decision, contract, expiry, strike, entry range | ✅ | Filled when a trade exists, with the entry range from bid/ask. Withheld without live bid/ask, and downgraded to "plan, confirm at open" after hours. |
| Why this opportunity | ✅ | Evidence status + comparison grid + answer 14 |
| Probability of profit (estimated and calibrated) | ⚠️ | Model POP is **not calibrated** (H-03: Brier worse than constant). The card gives the historical win rate of the exact rule instead and labels the model POP. |
| EV after costs, max loss, max profit, break-evens | ✅ 🔧 | In the grid for all 10 structures; added to the trade block |
| Stop, Target 1/2, exit, time exit, position size | ✅ ⚠️ | Only tested management rules are shown. The BANKNIFTY straddle rule holds to expiry, so the targets read "not tested". Inventing targets is forbidden by the prompt. |
| Validation: status, sample, OOS result, CI | ✅ | Real-price history per structure: n, mean, bootstrap CI, holdout n and mean |
| FINAL DECISION | ✅ | TRADE (PAPER) / NO TRADE / plan |
| No invented prices, contracts or stops; show missing data and withhold | ✅ | `test_no_trade_is_default_and_cards_withhold_without_live` |
| Questions 1–15 | ✅ | `answers` block on every card (plus regime and calibrated large-move lines) |
| Compare against alternatives on EV, asymmetry, tail risk, costs, liquidity, capital, not just POP | ✅ | Grid of 10 structures × weekly/monthly. The model ranking is information only. |
| Decision vocabulary BUY CALL / BUY PUT / SELL SPREAD … | ⚠️ | All are evaluated in the grid. Only evidence-backed ones can become the decision; directional and short-vol structures are blocked by failed tests (H-01, P3, Part 6). |

## Remaining limits
- Touch probabilities are uncalibrated (I4).
- The range gate fails marginally.
- There is no live futures quote.
- The holdout-based recalibration of P(big move) needs a forward check.
- Live money is not approved.
