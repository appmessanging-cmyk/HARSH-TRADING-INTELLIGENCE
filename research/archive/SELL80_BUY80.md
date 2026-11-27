# SELL-80 and BUY-80 (research only, not deployed) - 2026-11-28

Rule for both families: at least 80% winning trades AND average win at least 3x the average loss, in BOTH periods
(selling: 2019-22 and 2023-26, real NSE prices; buying: pre-2016 and 2016+, model-priced long-dated options).

## SELL-80 (option selling, hold to expiry, Rs 200/leg cost)
| ID | Rule | Trades | Win 19-22 / 23-26 | Avg win : avg loss |
|---|---|---|---|---|
| SELL-80 #1 | NIFTY green close -> sell PUT 3% OTM, 3 sessions before weekly expiry | 225 | 94.8 / 91.7 | 18:1 (+Rs800 / -Rs44 per lot) |
| SELL-80 #2 | Same, only when NIFTY closes >= +0.8% | 76 | 100 / 100 | no loss |
| SELL-80 #3 | NIFTY >= +0.8% close -> sell PUT 4% OTM, 3 sessions | 76 | 95.7 / 83.3 | 29:1 |
| SELL-80 #4 | VIX < 16 and green close -> sell PUT 5% OTM, 7 sessions | 130 | 91.7 / 97.9 | 4:1 to 28:1 |
| SELL-80 #5-8 | BANKNIFTY variants (weekly expiry discontinued Nov-2024) | 83-140 | 80-100 | 5:1 to 108:1 |
| SELL-80 #9 | Stock < 50-DMA but > 200-DMA -> sell PUT 12% OTM, 10 sessions before monthly expiry | 353 | 99.4 / 86.7 | 16:1+ |
| SELL-80 #10 | Stock red day and NIFTY green -> sell CALL 12% OTM, 7 sessions | 391 | 98.9 / 84.3 | 4:1+ |
| SELL-80 #11 | As #9 with PUT 10% OTM, 7 sessions | 339 | 96.6 / 81.8 | 3.2:1+ |

## BUY-80 (option buying, model-priced, entries 2009-2022, ~13 independent VIX episodes)
| ID | Rule | Entries | Win pre-2016 / 2016+ | Avg win : avg loss | Worst |
|---|---|---|---|---|---|
| BUY-80 #1 | VIX > 25 -> buy NIFTY CALL 80% strike, ~215 days | 110 | 85.9 / 88.0 | +76% : -15% = 5:1 | -40% |
| BUY-80 #2 | Same, ~190 days | 110 | 83.5 / 92.0 | 5:1 | -41% |
| BUY-80 #3 | VIX > 25 -> NIFTY CALL 90% strike, 1 year | 110 | 88.2 / 84.0 | 3.4:1 | -100% |
| BUY-80 #4 | VIX > 25 -> BANKNIFTY CALL 80% strike, ~255 days | 111 | 85.9 / 96.2 | 3.7:1 | -89% |
| BUY-80 #5 | VIX > 25 -> TCS CALL 80% strike, 90 days | 114 | 85.4 / 84.0 | 4.5:1 | -47% |

Short-term option buying (1-20 sessions, any target/stop, index and stocks): NO rule met both conditions.
Selling: small losses only because no crash followed these conditions in the sample; losses are unlimited in principle.
Sources: results_h36.json, results_h37.json, h38_long_buy_pf3.csv.
