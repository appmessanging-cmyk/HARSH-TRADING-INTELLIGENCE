# Known Limitations and Outstanding Requirements (SYS-3.0)

## What the evidence does not support
1. **Direction is unpredictable** with the tested data and methods, from 1 minute to 180 sessions:
   - best AUC 0.555 at 1 minute, and negative after costs;
   - 0.51–0.54 from daily to 60 sessions;
   - C4 failed on the sealed set.
   The system never issues a validated BUY/SELL market call.
2. **Option selling failed in every form tested**:
   - unfiltered;
   - with managed exits (holdout PF 0.54);
   - with 51 regime filters (0 passed);
   - with "IV rich" gates.
   Rare large losses dominate.
3. **Model EV and POP** ranked trades backwards (H-03). They are shown only as unvalidated estimates.
4. **Labels withdrawn.** The "range-bound" and "high adverse-risk" labels were invalid on the holdout and were removed.

## What is validated
- The C2 volatility forecast: better than trailing volatility on 90.6% of 53 unseen instruments.

## What is experimental (paper only)
- The BANKNIFTY monthly long straddle on its tested entry rule.
- BANKNIFTY F7 futures (exposure halved in the high-tail regime).
- Big-move and downside probabilities: recalibrated on a consumed holdout.
- The opportunity score S1.
- The vol challengers HAR+range and HAR+VIX.
- Touch probabilities and intraday ranges, which are uncalibrated.

## Data limitations
- The Jul-2024–Nov-2026 holdout and the 53 sealed instruments are consumed. Only the forward ledger (from 2026-11-26) can validate anything new.
- No live futures quote; futures prices are the last NSE bhavcopy close.
- No historical bid/ask: backtest slippage is modelled.
- Real MCX contract history is missing; commodity research used international futures × USD/INR proxies.
- Research cost models used lot 75 for NIFTY after Nov 2024; the live lot is 65. The system reads live lot sizes.
- After 15:30 IST the option chain is a post-close snapshot and is labelled DATA STALE.

## Practical limitations
- With ₹25 lakh capital:
  - one BANKNIFTY futures lot is about ₹19 lakh notional;
  - one BANKNIFTY straddle can lose about ₹80,000, above the 2.5% budget.
  Both candidates often size to zero.
- The forward record needs **one run every trading day**. Scheduled runs inside the cloud session were blocked, so the run must be started on the user's PC.

## Outstanding requirements (one action each)
| Requirement | Who | Action |
|---|---|---|
| Daily runs for the forward ledger | User | Double-click the .bat once each trading day during market hours |
| Live option data on the home PC | User | Paste the daily Upstox token into `secrets\upstox_token.txt` |
| Promotion of any component | System | Automatic gates in `system/deployment_policy.json`; earliest reviews about 28 trading days (vol, probabilities) and 12 monthly cycles (straddle) |
| Real MCX history (optional) | User | MCX bhavcopy download on a home PC, or Upstox Plus |
| Live money | User | Only after forward gates pass **and** the user explicitly approves |
