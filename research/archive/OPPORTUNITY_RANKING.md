# Opportunity Ranking: Part 7 (SYS-2.3)

The code is `system/m6_ranking.py`. It is shown at the top of the dashboard.

## Components shown for every candidate
- **Expected return after costs:** historical mean with CI, holdout mean, and the model EV, which is labelled unvalidated.
- **Probability of profit:** historical win rate, and the model POP, labelled uncalibrated.
- **Expected loss:** average historical loss, worst trade, and the model's worst 5%.
- **Risk/reward:** max profit ÷ max loss, and historical average win ÷ average loss.
- **Maximum drawdown contribution:** historical max DD for one lot at today's lot size, also as % of capital.
- **Liquidity quality:** leg spread %, minimum OI, and a grade.
- **IV vs expected realised vol:** IV of the legs minus the C2 forecast.
- **Probability of adverse movement:** the model's P(loss > ½ of max loss), and the underlying's P(>1.5σ drawdown), which is calibrated for NIFTY.
- **Forecast reliability:** which validated or failed inputs the structure depends on.
- **Capital requirement:** per lot, also as % of capital.
- **Strategy-specific risk:**
  - for sellers: share of profits erased by the worst 5% of trades, worst loss vs median win, loss when IV rises, gap risk, margin;
  - for buyers: theta, losses from IV contraction, small-move losses, how often the direction was right but the trade still lost.

## Score methodology (registered H-2026-11-26-06)
- **S1** is a shallow gradient-boosting score trained on development trades only, using only entry-time components. It passed the registered holdout rule: Spearman 0.065, p 0.029, top quintile +3.6 bp vs bottom −2.8 bp of notional. But:
  - it is weak, and would not survive Bonferroni over the 2 scores tested;
  - its raw scale is uncalibrated: predicted −26 to +13 bp vs realised −3 to +4 bp;
  - the holdout had already been used by earlier tests, so under the Part 8 rule it is **PROVISIONAL**.
- **S2**, which uses each structure's own past mean, **failed** (Spearman −0.09).
- **What the dashboard shows.** The individual components, plus S1 as a quintile with that quintile's holdout realised mean. There is no single combined number. Lists are sorted by evidence status first, then S1 quintile, then holdout mean; this is stated as a sort order. Ranking never creates a trade.

## Lists
1. Options to buy
2. Defined-risk options to sell
3. Futures
4. Underlyings
5. Volatility
6. NO-TRADE candidates (most clearly avoid first)

## Correction found while building Part 7
BANKNIFTY's F1 trend state is **UP**. The overlay forward test said "flat (F1 NOT UP)" when the real reason was that one lot's stop risk (₹98,841) exceeds the ₹25,000 risk budget. The message is fixed. The Part 4 summary's statement that both indices were "not up" was wrong for BANKNIFTY.
