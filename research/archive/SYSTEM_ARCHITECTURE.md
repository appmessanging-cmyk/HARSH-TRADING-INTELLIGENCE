# System Architecture: SYS-2.0 (Parts 4 and 5, 2026-11-26)

One integrated system: independent analysis modules feed one decision layer. Code is in `system/`. Run it with:

    python system/run.py --live        # live Upstox chain, refreshes daily candles + NSE bhavcopy first
    python system/run.py               # end-of-day bhavcopy only (recommendations withheld)
    python -m pytest -q system/tests   # 6 tests: guard, IV round-trip, payoff maths, NO-TRADE default, direction cannot override, evidence tags

Outputs go to `system/output/<date>/`:
- `decision.json`: every module output, each tagged with its evidence category.
- `report.md`
- `cards.html`
- `paper_log.csv`: paper entries and settlements.

| Layer | File | What it does | Evidence it rests on |
|---|---|---|---|
| Data | `common.py`, `data_fo.py` | Upstox daily candles, live chain (bid/ask, put-call-parity forward, Black-76 IV/Greeks), live lot size, NSE UDiFF bhavcopy incremental update | — |
| M1 Market | `m1_market.py` | Trend/structure (context); C2 vol forecast by horizon with 80% interval; forecast-scaled empirical range with causal calibration gate (I6); C3a big-move probability (model frozen at 2024-06) with tercile vs dev history; vol-only tail probability; EVT VaR/ES; MC touch and first-touch probabilities; CUSUM alarm; risk-description flags; base rate labelled "not a forecast" | A: vol. B: big-move, range, EVT, touch. Direction model not computed |
| M2 Options | `m2_options.py` | Term structure, IV30, IV rank/percentile, IV vs RV vs C2, per-expiry ATM straddle, market vs system expected move, Greeks, decay, 25Δ skew, OI walls/PCR/ΔOI (context), spreads/liquidity, strike table of expire-above and touch probabilities (market vs system) | B + context |
| M3 Futures | `m3_futures.py` | Basis, carry, roll window, calendar spread, OI/volume, price-OI quadrant (context), F1 state, ATR, risk-budget and vol-target lots, stop level, exit and roll rules | context; overlay D (prospective) |
| M4 Risk | `m4_risk.py` | Paper portfolio state and drawdown multiplier, per-trade and capital-at-risk budgets, uncertainty flags (calibration gate, staleness, wide intervals), vol expansion, big-move and downside summary, strategy-suitability matrix through `guard.py` | registry |
| M5 Selection | `m5_selector.py` | Candidates only from Category A/B families on their **tested rules**; liquidity and budget checks; NO TRADE by default; registered forward tests (H-02 weekly straddle, ATR3×VT18 overlay) logged separately | A/B only |
| Cards | `card.py`, `card_html.py` | Per-instrument decision card (Part 5): market condition, opportunity, the 15 questions answered, comparison of 10 structures × weekly/monthly expiries (entry range from bid/ask, max loss/profit, break-evens, costs, model POP/EV, worst 5%, capital, spread, real-price history, evidence status), futures panel, forward tests | — |

## Decision rules that cannot be bypassed
1. Directional outputs (trend state, base rate) are not inputs to option selection. A test flips them and asserts identical decisions.
2. Model EV and POP are **displayed but never used to decide**, because H-2026-11-26-03 failed. Straddles the model called EV > 0 returned +5.5% of premium; those it called EV ≤ 0 returned +40.0%. Rank correlation −0.175; Brier score worse than a constant forecast.
3. Blocked methods raise an error in `guard.py`. Unblocking requires a passed, registered hypothesis.
4. Without live bid/ask, no contract is recommended. Missing data is listed on the card.
5. Live money is not approved. Every entry is paper.

## Status on first live run (2026-11-26)
**NO TRADE on both instruments.**
- NIFTY: no Category A/B options evidence. The H-02 rule is not met (forecast move / straddle = 1.17, but the big-move probability is not in its top tercile and there is no CUSUM alarm).
- BANKNIFTY: the tested monthly entry day was 2026-11-25, which has passed. In any case, one lot's maximum loss (₹80,206) exceeds the ₹62,500 per-trade budget (2.5% of ₹25 lakh).
- Futures overlay: flat, because the F1 state is NOT UP.
