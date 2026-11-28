# Harsh_Trading_Intelligence — Audit Round 4 + Final Independent Audit (SYS-4.1)

Date: 28-Nov-2026. Starting point preserved: branch `sys-3.9-original` (SYS-3.9) and branch `sys-4.0-snapshot` (commit 482ca13, SYS-4.0). Nothing removed — cards, research and history are kept; only labels, disclosures and controls were added.

**Opinion (true and fair view).** The software, data handling and disclosures now present a fair view of what the history shows. They do **not** show that any strategy is safe or proven for real money. **No strategy is approved.** The naked option-selling rules (SELL-80 #1–#3, #9–#11, the Lost Strategy on NIFTY and on stocks) are **REJECTED for real money**: one realistic crash would lose 6–8 times the ₹25,000 per-trade risk budget. Their history is kept and shown.

Final automatic audit: **PASS 98 · WARN 1 · FAIL 0** (the WARN = no Upstox token file on a laptop; in the cloud the token sits in the proxy). Unit tests: **22 passed**. Coverage matrix: `system/output/TEST_COVERAGE_MATRIX.md` (99 checks, 22 tests, and what each one does and does NOT prove).

---

## 1. Errors found in my own earlier work (corrected)

| # | Error | Effect | Fix |
|---|---|---|---|
| E1 | **Buy/Sell button shown when the condition was NOT met** (e.g. Crash buy while VIX 16.6 < 30) | Could order outside the rule | Button only when the card says SIGNAL NOW; otherwise "🔒 Waits for condition". The server also refuses an order for a non-firing strategy, or for a contract/side that is not that strategy's |
| E2 | "Worst trade −₹96" on SELL-80 hid a **₹90,408 open loss** (3-Jun-2024 entry, election-result crash on 4-Jun; the put went from ₹97 to ₹878 at the close, ₹1,488 at the day's high) | Risk understated ~900× | Card now shows "Worst loss while the trade was open" |
| E3 | BUY-80 check ran on a trimmed file (Jun-2025+) while claiming "2016–2026" | Wrong evidence statement | Re-ran on the full 2016–2026 file. Our option data only holds contracts up to ~70 days to expiry, so long-dated calls are **not in the data at all**. Wording corrected everywhere |
| E4 | The forward ledger recorded only 8 strategies, repeated every run, with no data snapshot, no manifest and no outcomes | Missing signals undetectable | All 29 strategies recorded, with dedupe by date + status + label, a run manifest, a completeness check, a head-hash anchor (uploaded and committed) and expiry outcomes |
| E5 | Popup "Close" button called the browser's `document.close()` | Popup could not be closed | ✕, Cancel and the phone Back button all work |
| E6 | "Experimental" used for history-tested rules | Wording | Shown as HISTORY-TESTED (apply at your own risk) |
| E7 | An audit check that could never fail (`or True`) | False assurance | Removed |
| E8 | First claim "edge not significant" was half true | Misstatement | Win rate IS significant after correction; average profit is NOT (see A3) |

## 2. Workstream A — SELL-80 #1–#3 reconstruction (h40, h41)

**A1 Prices.** Every entry (225 + 76 + 76) is the **official close of a contract that traded that day**, checked row by row against the raw NSE file. None is a settlement price or a model price. Exit = hold to expiry, cash-settled at the final settlement. There is no exit order, so there is no exit bid/ask; ₹200 cost per trade.

**A2 Results per lot (net of ₹200)**

| Rule | Trades | Win | Avg | Median | Profit factor | Max drawdown | Total 2019–26 |
|---|---|---|---|---|---|---|---|
| #1 green day, 3% put | 225 | 93.3% | ₹743 | ₹310 | 257 | −₹114 | ₹1,67,286 |
| #2 +0.8% day, 3% put | 76 | 100% | ₹1,271 | ₹564 | — | ₹0 | ₹96,561 |
| #3 +0.8% day, 4% put | 76 | 90.8% | ₹785 | ₹273 | 243 | −₹57 | ₹59,680 |

All 8 years were positive for all three. Slippage is applied on the sell side at entry only, which is the correct direction (you receive less):

| Rule | ₹0.5 worse | ₹1 worse | ₹2 worse |
|---|---|---|---|
| #1 | 86.2% / ₹711 | 79.6% / ₹678 | 69.3% / ₹613 |
| #2 | 96.1% / ₹1,238 | 92.1% / ₹1,206 | 85.5% / ₹1,141 |
| #3 | 82.9% / ₹753 | 78.9% / ₹720 | 69.7% / ₹655 |

**A3 Statistics.**
- **Null hypothesis:** the filter has no information.
- **Comparison:** the same number of trades per calendar year, drawn from all weeks of the same structure. This keeps the year/regime mix. 20,000 draws, plus a Welch test, a binomial test and a bootstrap 95% CI.
- **Multiple testing:** the rules were found in a search of **8,578 cells**, so Bonferroni needs p < 0.0000058.

| Rule | Extra ₹/trade vs other weeks (95% CI) | Win rate p | Avg profit p (Welch) | Survives correction |
|---|---|---|---|---|
| #1 | ₹782 (16 to 1,792) | 1.1e-7 | 0.042 | win rate yes · profit **no** |
| #2 | ₹1,079 (477 to 1,797) | 4.3e-6 | 0.0005 | win rate yes · profit **no** |
| #3 | ₹695 (237 to 1,260) | 2.9e-8 | 0.004 | win rate yes · profit **no** |

Caveats: weekly trades are not fully independent; #2 is a subset of #1 (same contract on 76 days).

**A4 Independent re-derivation (h41).** Different code was used: the NIFTY index calendar and index close instead of the option file's spot column.
- #1: 225 trades, 93.3%, worst −₹96 — **match**. Average ₹707 vs ₹743 (−5%).
- #2/#3: 77 trades vs 76 (one boundary week).
- These differences come from the spot source. They are stated, not hidden.

## 3. Workstream B — crash and margin survival

**Real path, from NSE daily prices.** The worst open loss on any trade:
- #1/#2: −₹50,739 at the close and −₹90,408 at the day's high.
- #3: −₹39,731 at the close and −₹79,277 at the day's high.
- In each rule, 1 trade went beyond the ₹25,000 risk budget while open.

**Scenarios at today's spot.** Black-Scholes repricing of 1 lot of the #1 contract:

| Scenario | Loss / lot | × risk budget | Cash needed (loss + post-crash margin, estimate) |
|---|---|---|---|
| Gap −5%, IV 30% | −₹37,983 | 1.5× | ₹2.35 lakh |
| Gap −8%, IV 45% | −₹85,331 | 3.4× | ₹3.24 lakh |
| One-day −13% (like 23-Mar-2020), IV 70% | −₹1,67,362 | 6.7× | ₹4.80 lakh |
| Worst 3-session fall since 2009 (−14.9%) | −₹1,98,253 | 7.9× | ₹5.39 lakh |

The −13% figure was also checked by hand: same answer.

**Correlation.** On 76 days all three rules enter together, and #1 and #2 sell the same contract. One lot each in a −13% crash = **−₹4.87 lakh = 19.5× the budget**.

**Verdict.** RISK CHECK **FAIL** for every naked short option, so they are **REJECTED for real money**.

Defined-risk version, for information only and not deployed:
- 3%/4% put spread: loses money (22% wins, −₹102/trade).
- 3%/5% spread: +₹62/trade, profit factor 1.38, max loss ₹23k. Weak.

## 4. Workstream C — 3:20 PM

The rule was re-run on the 3:20 PM NIFTY reading (1-minute data, 2022–26):
- #1: 140 trades, 93.6%, ₹705 (close-based: 92.9%, ₹703).
- 3 entries at 3:20 that the close would have rejected; 3 signals missed because they appeared after 3:20.
- #2 and #3 gave the same results either way.

**The option's own price at 3:20 PM: NEEDS DATA.** We have only index intraday data, so the entry still uses the option's closing price.

## 5. Workstream D — forward ledger

**What is now in place:**
- Every strategy is recorded each run, including waiting, blocked and not-tradable ones.
- Each record carries: run id, data date, status, label, reason, plan (target / stop / risk : reward / max loss), contract, model version (git head + code hash) and data-snapshot hash.
- There is one manifest per run listing every id = status, and `verify_completeness()` flags any missing line (tested by deleting a line).
- Head hashes are written to `LEDGER_ANCHOR.json`, uploaded to Cloudflare and committed to GitHub.
- Expiry outcomes are recorded for firing index-option signals.

**What it proves:** later editing of a recorded line is detectable, and so is a missing strategy line.

**What it does not prove:** that the input data were true, or anything about profit. The ledger is days old.

## 6. Workstream E

These stay blocked:
- **BUY-80 and the 3-year calls:** INSUFFICIENT — long-dated options are not in our data.
- **Crash buy (I1):** INSUFFICIENT — only 8 episodes, model prices.
- **Forex:** INSUFFICIENT — Yahoo spot data, no NSE contract.

## 7. Strategy decision table (SYS-4.1)

| Strategy | Real money | Why |
|---|---|---|
| SELL-80 #1, #2, #3 (NIFTY naked puts) | **REJECTED** | Crash = 6.7–7.9× risk budget; open loss ₹90k in Jun-2024; profit edge not significant after the search correction |
| SELL-80 #4 | **REJECTED** | No better than random weeks |
| SELL-80 #5–#8 (BANKNIFTY weekly) | NOT TRADABLE | NSE stopped BANKNIFTY weeklies |
| SELL-80 #9–#11, Lost Strategy stocks (I11) | **REJECTED** | Naked stock options; one lot can lose lakhs |
| Lost Strategy NIFTY (I10) | **REJECTED** | History worst −₹1.1 lakh/lot = 4.5× budget |
| +0.80 Strategy call (I7) | HISTORY-TESTED (conditional) | Defined risk (−20% stop); 47% win at 1:2; 2024–26 seen during the build |
| +0.80 sell-put (I8), BankNifty sell-put (I9) | HISTORY-TESTED (conditional) | Stop at +60% of premium, but a gap can jump the stop |
| I5, I6, stock 1:2 plans | HISTORY-TESTED (conditional) | See each card |
| BUY-80 #1–#5, I1–I4, I12, I13 | INSUFFICIENT | Model prices only |
| Forex | INSUFFICIENT | No tradable NSE contract data |

## 8. Unresolved issues, ranked by money at risk

1. Short-option crash risk. The fix is defined-risk structures, but none has passed yet.
2. No historical bid/ask. Every win rate assumes the closing price; ₹1 worse fill costs 8–14 win-points.
3. No intraday option prices, so the 3:20 PM entry price is untested.
4. The forward record is days old. No strategy can be approved before it has enough completed trades.
5. Long-dated option prices are absent, so BUY-80 and the rare events cannot be validated.
6. Direct orders need a static-IP server (VPS) under the SEBI rule. The relay is built and tested only against a fake broker.

## 9. Phone app changes

- Buy/Sell appears only for firing strategies, and the server enforces this too.
- Target, stop-loss, risk : reward, max loss, hold, worst result and worst open loss are shown on every card, with no tap needed.
- All 29 strategies are listed, with filters.
- Compact layout tested at Samsung S23 width (360 px) and with a 15% larger font: no sideways scroll, no script errors.
- 0.5-second welcome screen. Home = the colourful dashboard; Trade = cards and order popup.

## 10. Reproduce

```
bash cloud_run.sh                      # data refresh, pipeline, audit (system/output/SYSTEM_AUDIT.md)
python research/code/h40_round4.py     # workstreams A-C
python research/code/h41_independent_check.py
python research/code/h39_audit_truth.py
python -m pytest -q system/tests
python system/coverage_matrix.py
```

Files changed in this round:
- `research/code/h39_audit_truth.py`, `h40_round4.py` (new), `h41_independent_check.py` (new), `build_archive.py`
- `system/ledger.py`, `run.py`, `export_signals.py`, `simple_view.py`, `dashboard.py`, `tabs_simple.py`, `m10_rulebook.py`, `m8_crash_watch.py`, `audit_system.py`, `coverage_matrix.py` (new), `tests/test_system.py`, `config.json`
- `phone_app/worker.js`, `cloud_run.sh`, `research/archive/MODEL_VERSION_HISTORY.md`

Evidence files:
- `results_h40_round4.json`, `h40_sell80_trades.csv`, `results_h41_independent.json`, `results_h39_truth.json`
- `system/output/SYSTEM_AUDIT.md`, `TEST_COVERAGE_MATRIX.md`, `LEDGER_ANCHOR.json`
