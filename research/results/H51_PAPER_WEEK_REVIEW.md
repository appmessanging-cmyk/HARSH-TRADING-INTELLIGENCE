# H-51: first paper-trading review (27-Nov to 8-Dec-2026)

Rule trades closed: 6 (2 won). Booked: -Rs 29,500 (all closed trades incl. manual/reconstructed).
Script: `research/code/h51_paper_week_review.py`; numbers: `results_h51_paper_week.json`.

| Question | Answer | Evidence |
|---|---|---|
| Did a rule break? | No evidence. 2 wins vs 3.56 expected; P(2 or fewer) = 14.9%. | Poisson-binomial on backtest win rates |
| Why were the losses large? | 3 of the 4 losers (I7, I8, I9) came from ONE trigger day (30-Nov, NIFTY +2.12% after -1.07%) and are the same bullish bet. | P(I9 stop given I8 stop) 70% vs 15%; corr 0.58; all three lose together on 11.9% of trigger days |
| Remove or widen the stop on sell-puts? | No. History says the stop mostly saves money. | After a stop, NIFTY was back above entry 5 sessions later only 15% (I8) / 9% (I9); still down >2% in 55% / 74%. Jun-25..Dec-26 option prices: intraday +60% stop avg -1.4% (NIFTY) / -4.0% (BANKNIFTY) vs no stop -4.7% / -17.6%, worst -208% / -342%. Agrees with H-50. |
| Stop on the close instead of intraday? | Worse in the recent data (-4.8% / -6.1%). | Part D (Category D, small sample) |
| Running all three +0.80 rules together | More rupees, not better risk: profit/max-drawdown 4.37 (all three) vs 4.76 (I8 alone), 2.90 (I9 alone). Worst trigger day -Rs 49,128 with all three. | Part B, 135 shared trigger days |
| A pattern in the losers | I9 on trigger days with NIFTY > +1.5%: avg -Rs 792 (2016-22, n=48) and -Rs 706 (2023-26, n=16) vs about +Rs 1,600 otherwise. I8 and I7 show no such effect. | p = 0.013 one-sided, ~0.20 after multiple-testing correction: NOT significant. Regime selection is a blocked method -> registered as forward hypothesis H-52, no rule change. |
| Stock options (S-TECHM -18,116) | Normal loss for a 31.7%-win, 1:2 plan; the stop filled at the stop price (no gap). The size of one loss comes from the lot (600 shares). | paper ledger |

What changes now: nothing in the validated rules (governance). Added: H-52 forward test (I9 big-trigger split) and the
risk note that I8 + I9 are one position. Suggested for any future live use: fixed rupee risk per trigger day across
I7/I8/I9, and per-trade rupee risk instead of 1 lot of any size.
