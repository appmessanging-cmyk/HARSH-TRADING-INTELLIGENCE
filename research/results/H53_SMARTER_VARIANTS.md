# H-53: smarter versions of the +0.80 rules (real NSE option prices 2016-2026)

Pre-registered in `research/registry/H-2026-12-08-53_plus080_smarter_variants.json` before computing. Data: NSE F&O bhavcopies
2016-01..2025-05 (rebuilt, 2,350 days, 1 missing) + 2025-06..2026-12. Script `research/code/h53_smarter_variants.py`; trades
`h53_variant_trades.csv`; numbers `results_h53_smarter_variants.json`. Lots NIFTY 65 / BANKNIFTY 30, Rs 200 per leg.
Baseline check: I8 intraday baseline 2016-22 win 83.6% matches the H-27 list (83.3%).

| Rule | Variant | Result | Why |
|---|---|---|---|
| I7 buy call | **C1 bull call spread** (sell a call 3% above) | **PASS** | Both periods vs naked (closes): avg losing trade -3,563 vs -6,078 (2016-22), -5,982 vs -8,605 (2023-26); worst -15.7k vs -17.4k / -15.8k vs -27.9k; profit/DD 2.33 vs 0.68 / 3.43 vs 0.42. Against the intraday-touch baseline (how paper exits) 2023-26 profit/DD is 3.43 vs 4.33. |
| I7 | C2 wider +60/-30 | fail | bigger losses |
| I8/I9 sell put | S1 bull put spread (hedge 3%/4% below) | fail (profit rule) | Cuts the average losing trade about in half (I8 -4,239 vs -8,995; I9 -7,144 vs -14,113 in 2016-22) and the worst trade (I8 -11.9k vs -32.6k), but average Rs per lot falls 45-55%. Per rupee at risk it earns about 3.0% per trade (max loss ~Rs 21k I8 / ~29.5k I9 per lot) vs about 1.3-1.9% per trade for the naked put on a 10%-of-notional margin estimate -> new forward hypothesis H-54b (not pre-registered here). |
| I8/I9 | S2 sell 2-2.5% OTM | fail | less profit, worst loss not reliably smaller |
| I8/I9 | S3 stop on the index close | fail | worst trade not smaller (gaps) |
| I8/I9 | S5 tighter stop +40% | fail | worst trade not smaller; profit lower |

What this teaches: a tighter or different STOP cannot reduce the worst losses - they come from gaps that jump over any stop
(agrees with H-50 and H-51). Only a bought hedge (a spread) caps the loss per lot. For the call buyer the spread is better on
every check; for the put seller it trades about half the profit per lot for half the loss and a capped worst case.

30-Nov-2026 (the losing paper day, n=1, illustration only): I8 naked -15,077 (intraday) vs hedged -3,208; I9 naked -25,558 vs hedged +1,138 (closes).

Next: H-54 shadow test on the forward data (no change to the paper engine or the ledger). Nothing is approved for live money.
