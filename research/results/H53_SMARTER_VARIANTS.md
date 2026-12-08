# H-53: smarter versions of the +0.80 rules (real NSE option prices 2016-2026)

Pre-registered in `research/registry/H-2026-12-08-53_plus080_smarter_variants.json` before computing. Data: NSE F&O bhavcopies
2016-01..2025-05 (rebuilt, 2,350 days, 1 missing) + 2025-06..2026-12. Script `research/code/h53_smarter_variants.py`; trades
`h53_variant_trades.csv`; numbers `results_h53_smarter_variants.json`. Lots NIFTY 65 / BANKNIFTY 30, Rs 200 per leg.
Expiry = nearest expiry >= 20 days away (weekly series included, as in H-27 and the rulebook).
Baseline check: on the 231 dates shared with H-27, premiums and win/loss agree 100%; H-27's 2016-22 win rate is 83.75% (160 trades).
Disclosure: after the first run the script was changed to require the whole holding window in the data and to drop the
20-day trigger cutoff (so recent trigger days count). The pre-registered version (commit eb6b6df) gives the same verdicts.

Each variant is compared with the baseline in the SAME mode (closes-only vs closes-only; intraday vs intraday).

| Rule | Variant | Result | Numbers (2016-22 / 2023-26) |
|---|---|---|---|
| I7 buy call | **C1 bull call spread** (sell a call 3% above) | **PASS** | vs naked on closes: avg losing trade -3,563 vs -6,078 / -5,982 vs -8,605; worst -15.7k vs -17.4k / -15.8k vs -27.9k; profit/DD 2.33 vs 0.68 / 3.43 vs 0.57. Note: the naked call exited intraday (how paper trades) has profit/DD 4.12 in 2023-26, above the spread's 3.43. |
| I7 | C2 wider +60/-30 | fail | bigger losses |
| I8/I9 sell put | S1 bull put spread (hedge 3%/4% below) | fail | vs naked on closes: avg losing trade I8 -4,239 vs -9,922, I9 -7,144 vs -15,906 (2016-22); worst I8 -11.9k vs -32.6k. But average Rs per lot falls 35-49% (vs closes baseline; 50-53% vs intraday), and profit/DD is also lower for I8 in 2016-22 and I9 in 2023-26. |
| I8/I9 | S2 sell 2-2.5% OTM | fail | less profit, worst loss not reliably smaller |
| I8/I9 | S3 stop on the index close | fail | worst trade not smaller (gaps) |
| I8/I9 | S5 tighter stop +40% | fail | worst trade not smaller; profit lower |

Return per rupee at risk (JSON `return_per_rupee_at_risk`; naked margin ASSUMED 10% of notional): spread 3.0% (I8) / 3.05% (I9)
per trade over 2016-26 vs naked 1.26% / 1.82%; but in 2023-26 only 1.77% vs 0.55% (I8) and 1.07% vs 1.04% (I9). This view
was added after seeing the results -> forward hypothesis H-54b only.

What this teaches: a tighter or different STOP does not reduce the worst losses - they come from gaps that jump over any stop
(agrees with H-50 and H-51). Only a bought hedge (a spread) caps the loss per lot, and for the put seller it costs a large
part of the profit.

30-Nov-2026 (one day, illustration only): on closes the naked put lost -830 (I8) and made +5,259 (I9); the hedged versions
did -3,208 and +1,138, i.e. the hedge was WORSE that day. On the intraday rule the naked puts were stopped (-15,077 / -25,558).

Next: H-54 shadow test on forward data from 9-Dec-2026 (no change to the paper engine or the ledger). Nothing is approved for live money.
