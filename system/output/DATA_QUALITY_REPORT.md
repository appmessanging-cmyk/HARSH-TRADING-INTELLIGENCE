# Data-Quality Report — 2026-12-12 02:31 IST

Overall: **WARN** (expected last trading day 2026-12-11)

| Component | Status | Detail | What is needed |
|---|---|---|---|
| NIFTY daily candles | WARN | last 2026-12-10; expected 2026-12-11; 1 trading day(s) behind (NSE holidays count as lag) | refresh daily candles from Upstox (needs network + token) |
| NIFTY candle integrity | PASS | OHLC violations 0, duplicates 0, gaps > 6 days in last year 0 |  |
| BANKNIFTY daily candles | WARN | last 2026-12-10; expected 2026-12-11; 1 trading day(s) behind (NSE holidays count as lag) | refresh daily candles from Upstox (needs network + token) |
| BANKNIFTY candle integrity | PASS | OHLC violations 0, duplicates 0, gaps > 6 days in last year 0 |  |
| NIFTY option bhavcopy panel (IV history) | PASS | last 2026-12-10 |  |
| NIFTY live option chain | WARN | 4 expiries, 1154 quotes; IV solved 78%; two-sided bid/ask 100%; market CLOSED - post-close snapshot | re-run during market hours (9:15-15:30 IST) |
| BANKNIFTY option bhavcopy panel (IV history) | PASS | last 2026-12-10 |  |
| BANKNIFTY live option chain | WARN | 2 expiries, 906 quotes; IV solved 71%; two-sided bid/ask 86%; market CLOSED - post-close snapshot | re-run during market hours (9:15-15:30 IST) |
| Index futures (bhavcopy) | PASS | last 2026-12-10; live futures quote not pulled - forward implied from option chain | optional: Upstox market-quote for live futures |
| NIFTY intraday history (seasonality) | PASS | 1-min history 2022+ present |  |
| BANKNIFTY intraday history (seasonality) | PASS | 1-min history 2022+ present |  |
| MCX commodity contracts | FAIL | real MCX daily contract history not available (cloud access blocked); commodity work uses international proxies | download MCX bhavcopy history on a home PC or buy Upstox Plus |
| Bid/ask history for backtests | WARN | historical slippage is modelled, not observed (no historical quotes) | record live chains daily (the ledger now stores them going forward) |
| Consumed evaluation data | INFO | Jul-2024..Nov-2026 holdout and 53 sealed instruments are consumed; only the forward ledger can validate new claims |  |
| Model caches | PASS | 19 cached model files |  |
| Upstox access | PASS | token found or session proxy present |  |