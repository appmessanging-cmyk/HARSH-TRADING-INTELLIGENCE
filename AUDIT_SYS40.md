# SYS-4.0 — Response to the two external (ChatGPT) audits

Three rounds run on 2026-11-28. Final automatic audit: **PASS 88 · WARN 1 · FAIL 0** (the WARN = no Upstox token file on a laptop; fine in the cloud). Tests: 19 passed.
Nothing removed — only added. Original SYS-3.9 kept on branch `sys-3.9-original`.

## Labels
- **VERIFIED** — checked and correct · **FIXED** — real problem, corrected · **DISCLOSED** — real limit, cannot be fixed with our data, now shown on every card · **NEEDS DATA** — cannot be tested without new data

| # | Audit point | Result | What was done / found |
|---|---|---|---|
| 1 | Data errors / splits in history | VERIFIED | Big moves checked against real events; no split errors |
| 2 | SELL-80 uses real traded option prices? | VERIFIED | Entries are real NSE closes; ₹200/leg cost included |
| 3 | SELL-80 win % depends on bid/ask | DISCLOSED | #1: 93.3% → 86.2% (₹0.5 worse) → 79.6% (₹1) → 69.3% (₹2). #2: 100 → 96.1 → 92.1 → 85.5. #3: 90.8 → 82.9 → 78.9 → 69.7. Shown on every card |
| 4 | Is the filter better than random? | FIXED | 2000 random same-size samples. #1–#3 beat random. **#4 does not (p≈0.55) → REJECTED** |
| 5 | Tiny losses look unrealistic (tail risk) | DISCLOSED | Crash stress (worst fall since 2009): about −₹1.98 lakh/lot (#1, #2), −₹1.82 lakh (#3), −₹2.99 lakh (#4). Margin ≈ ₹2 lakh/lot |
| 6 | "Close" signal but you trade at 3:20 PM | VERIFIED + DISCLOSED | 3:20 PM reading still true at close 98.2% (green) / 97.2% (+0.8%); 3.1% / 5.4% of signals appear only after 3:20 |
| 7 | 2023-26 used to choose rules = not out-of-sample | DISCLOSED | Stated on every card. Only the forward ledger (from 28-Nov-2026) is a clean test |
| 8 | Nothing should look "approved" | FIXED | Labels APPROVED / CONDITIONAL / REJECTED / INSUFFICIENT. **0 APPROVED** |
| 9 | BUY-80 uses model prices | NEEDS DATA | 0 real traded rows for 5+ month ~80% NIFTY calls → INSUFFICIENT |
| 10 | Crash-buy I1 | NEEDS DATA | 8 episodes, model prices → INSUFFICIENT (found in round 2; card had no truth box) |
| 11 | +0.80 family with worse fills | DISCLOSED | Avg per trade with fills 1/2/4% worse: I7 +6.0/+4.0/0.0%; I8 +6.06/+4.06/+0.06%; I9 +3.24/+1.24/−2.76% |
| 12 | Stock option selling (#9–#11, I11) | DISCLOSED | Premium ≈ 0.22–0.26% of share; win with 20% worse fill 82–88%; delivery settlement |
| 13 | Futures stop computed from spot, shown vs futures price | FIXED | Stop = futures price − 2.5×ATR; risk per lot shown |
| 14 | Options tab "cheap/expensive" wording | FIXED | "IV below/above our forecast" + heuristic note |
| 15 | Risk tab labels unclear | FIXED | "1 standard deviation", "EVT", touch definitions |
| 16 | Forex 99% | NEEDS DATA | Yahoo spot data, no NSE contract/spread → INSUFFICIENT |
| 17 | Phone PIN brute force | FIXED | 5 wrong tries → 15 min lock |
| 18 | Strategy signals not recorded forward | FIXED | Every signal appended to hash-chained ledger |
| 19 | BANKNIFTY weekly rules | VERIFIED | Marked NOT TRADABLE NOW (NSE stopped BANKNIFTY weeklies) |
| 20 | Stock 1:2 plans, I5, I6 had no truth note | FIXED (round 2) | Truth boxes added; every phone signal now has an evidence label |

## Rounds
1. Implement all fixes; audit 74 PASS.
2. Re-audit: added 14 automatic checks (truth registry, labels, card numbers, signals, futures stop, PIN lock, MPIN never stored, relay HMAC, worker script parse). Found and fixed: I1 "NOT AUDITED", missing truth on I5/I6/I11/stock plans. 88 PASS.
3. Independent recompute of SELL-80 #1–#3 slippage from the trade file — matched exactly. Phone 400 px: no errors, no sideways scroll. Found and fixed: header still said SYS-3.9.

## Not tested (cannot be, with current data)
Real option bid/ask; option price at 3:20 PM vs close; margin calls in a crash; 2016-18 for SELL-80; real fills for BUY-80/I1; Forex on NSE contracts.
