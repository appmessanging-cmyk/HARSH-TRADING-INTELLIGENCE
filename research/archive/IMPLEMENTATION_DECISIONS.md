# Implementation Decisions (v1.0, 2026-11-26)

Every decision cites a finding ID from the registers. Decision states:
- **IMPLEMENT**: used in production logic.
- **CONTEXT**: displayed, never changes a position by itself.
- **PAPER**: only in the paper-trade log.
- **REJECT**: never used.

## Design principle
The system forecasts **risk, range and volatility first** (P1-02, P2, P4). It outputs a direction view only as a weak tilt, labelled with its measured AUC. **NO-TRADE is a valid and frequent output.**

## Engine decisions
| Engine / component | Decision | Findings | Reason |
|---|---|---|---|
| Volatility forecast (EWMA + HAR, intraday RV add-on) | IMPLEMENT | P2-vol, P5-X (T5), C2 | Passed sealed validation |
| Big-move probability (20d), feature set B | CONTROLLED (Category B) | P2-big_move, C3a | Sealed pass BH only; gain over vol-only 0.0195 AUC; never implies direction |
| Touch probability | CONTROLLED (Category B) | P2-touch_up | AUC 0.58–0.59, not sealed-tested; first-touch study I4 pending |
| Tail-drawdown probability | IMPLEMENT with vol-only fallback | P2-tail_dd, C3b | Works, but no sealed gain over vol-only, so show the simpler model |
| EVT 99% VaR, quantile bands | IMPLEMENT (limits/display) | P2-evt, P2-qr, P4-quant | Kupiec pass; calibrated coverage |
| CUSUM vol-expansion flag | CONTEXT | P2-cusum | Doubles next vol; using it as an option-selling veto failed (R-B3) |
| Futures trend state (F1: 200-DMA ±2%, 12m momentum, 50-DMA exit) | IMPLEMENT inside the risk overlay only | A04, C5 | Inconclusive on sealed 2021–26; not used alone |
| ATR trailing stop × vol target | IMPLEMENT concept; setting from frontier study I7 | P6-02, P6-06, C1 | Sealed pick ATR2×VT10 failed 70% return gate and is NOT deployed; ATR3×VT18 chosen after sealed result → prospective test only |
| Directional prediction (any horizon) | REJECT as signal; display AUC only | P2-dir, P5-*, C4 | AUC ≤0.555, negative after costs |
| Stock selection / momentum sleeve | REJECT | P2-sel, C6 | Failed sealed set; removed from portfolio |
| Option premium selling | PAPER only; no validated gate (only data-mined all-four combo worked) | P3 short strangle, P6-opt-filters, P7-optfilters | Unfiltered negative; filters chosen on dev failed in holdout for Nifty |
| Bank Nifty long straddle (tested rule: enter day after monthly expiry, hold to expiry) | PAPER via system M5 | ; long call → C (H-01) | P3, P7-optfilters | Positive full period and holdout, but few trades (C7 inconclusive) |
| Iron condor, calendar, diagonal | REJECT | P3 | Negative in most years |
| FII, PCR, OI walls, basis, rollover | CONTEXT only | A11, P3-oi, P3-basis, P3-oi-price | No predictive value |
| HMM, breadth divergence, multi-timeframe | REJECT | P2-E* | No gain |
| Bearish / breakout verdicts | REJECT | P4-bear | Wrong more often than right |
| Crash-end "fear peaked" | CONTEXT | A09 | Small lift, uncorrected |
| Commodity trend (MCX proxy) | PAPER | A06, A12 | Proxy data only; needs real MCX contract data |
| Crypto | REJECT for now | A05 | Rotation failed; plain trend fragile |

## Portfolio decision (P7 revised)
- Allowed sleeves: index futures (Nifty, Bank Nifty) with the risk overlay. Options context and paper trades.
- The momentum sleeve is removed (C6).
- Capital, costs and slippage settings: as in `backtest7.py`. Flat ₹200 per order is the conservative cost check.

## Live-trading status
**Nothing is approved for live money yet.** Before any live trading, these must pass:
1. At least 3 months of forward paper trading with logged signals.
2. Forward test of the ATR3×VT18 overlay.
3. Real option fills compared with the modelled slippage.

## SYS-2.0 additions
- Model EV / POP from the forecast distribution: **display only** (H-2026-11-26-03 failed; guard key `model_ev_or_pop_as_trade_selector`).
- Debit spreads: shown on cards for comparison as "untested"; not offered until study I3 tests them.
- Per-options-trade max-loss budget: 2.5% of capital (config). Futures risk per trade: 1% at the stop.

## SYS-3.0 additions
- Vol challengers HAR+range and HAR+VIX: recorded in the ledger only (forward); the C2 champion is unchanged.
- Intraday 1M/5M/30M/60M: magnitude ranges only (EXPERIMENTAL); direction is never forecast.
- Data-quality gates control the labels (DATA STALE / INSUFFICIENT DATA) and withhold contract recommendations.
- Dashboard labels: VALIDATED is reserved for Category A (the C2 volatility model) and for data checks.
