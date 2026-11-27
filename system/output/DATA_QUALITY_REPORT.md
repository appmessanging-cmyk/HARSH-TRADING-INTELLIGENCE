# Data-Quality Report — 2026-11-28 04:13 IST

Overall: **WARN** (expected last trading day 2026-11-27)

| Component | Status | Detail | What is needed |
|---|---|---|---|
| NIFTY daily candles | PASS | last 2026-11-27; expected 2026-11-27; 0 trading day(s) behind (NSE holidays count as lag) |  |
| NIFTY candle integrity | PASS | OHLC violations 0, duplicates 0, gaps > 6 days in last year 0 |  |
| BANKNIFTY daily candles | PASS | last 2026-11-27; expected 2026-11-27; 0 trading day(s) behind (NSE holidays count as lag) |  |
| BANKNIFTY candle integrity | PASS | OHLC violations 0, duplicates 0, gaps > 6 days in last year 0 |  |
| NIFTY option bhavcopy panel (IV history) | PASS | last 2026-11-27 |  |
| NIFTY live option chain | WARN | 4 expiries, 1196 quotes; IV solved 84%; two-sided bid/ask 97%; market CLOSED - post-close snapshot | re-run during market hours (9:15-15:30 IST) |
| BANKNIFTY option bhavcopy panel (IV history) | PASS | last 2026-11-27 |  |
| BANKNIFTY live option chain | WARN | 2 expiries, 898 quotes; IV solved 74%; two-sided bid/ask 87%; market CLOSED - post-close snapshot | re-run during market hours (9:15-15:30 IST) |
| Index futures (bhavcopy) | PASS | last 2026-11-27; live futures quote not pulled - forward implied from option chain | optional: Upstox market-quote for live futures |
| NIFTY intraday history (seasonality) | PASS | 1-min history 2022+ present |  |
| BANKNIFTY intraday history (seasonality) | PASS | 1-min history 2022+ present |  |
| MCX commodity contracts | FAIL | real MCX daily contract history not available (cloud access blocked); commodity work uses international proxies | download MCX bhavcopy history on a home PC or buy Upstox Plus |
| Bid/ask history for backtests | WARN | historical slippage is modelled, not observed (no historical quotes) | record live chains daily (the ledger now stores them going forward) |
| Consumed evaluation data | INFO | Jul-2024..Nov-2026 holdout and 53 sealed instruments are consumed; only the forward ledger can validate new claims |  |
| Model caches | PASS | 11 cached model files |  |
| Upstox access | PASS | token found or session proxy present |  |