# Install and Recovery (Windows first)

## One-time setup (about 10 minutes)
1. **Install Python 3.12 or 3.13** from https://www.python.org/downloads/. On the first installer screen, tick **"Add python.exe to PATH"**.
2. **Unzip** the package to a folder without spaces if possible, for example `C:\TradingIntelligence`.
3. **(For live option prices) add your Upstox access token.**
   - Create the file `secrets\upstox_token.txt` and paste the token on one line.
   - Upstox tokens expire daily, so paste a fresh one each morning before running.
   - Without a token the system still runs, but on end-of-day data only, and recommendations are withheld.
4. **Double-click `RUN_TRADING_INTELLIGENCE.bat`.** The first run creates a private Python environment (`.venv`) and installs packages, which takes about 5 minutes.

## Daily use
- Double-click `RUN_TRADING_INTELLIGENCE.bat` **once during market hours** (best 10:00–15:00 IST). The dashboard opens automatically.
- Run it every trading day. The forward ledger can only be built from days that were actually recorded; a missed day can never be filled in later.
- After about 28 trading days the first 20-session forecasts resolve, and the "Forward paper results" panel starts scoring the system.

## Options
| Command | Effect |
|---|---|
| `RUN_TRADING_INTELLIGENCE.bat --eod` | Force an end-of-day run (no live chain) |
| `RUN_TRADING_INTELLIGENCE.bat --fresh` | Redo every stage, even ones already completed today |
| `RUN_TRADING_INTELLIGENCE.bat --no-tests` | Skip the automated test stage |

## Resuming
Each stage is recorded in `system/output/pipeline_state.json`. If a run stops, run it again: completed stages are skipped and the report shows where it stopped and why.

## Backups and rollback
- **Automatic backups.** Every run writes `backups/backup_<time>.zip` containing the code, archive, registry and ledger. The last 10 are kept. To roll back, unzip the chosen backup over the project folder. **Never roll back the `ledger` folder**: it is append-only, and its newer records are evidence.
- **Git (if installed).** `git log` shows every version. `git checkout pre-part9-SYS-2.3 -- system` restores the system code from before the final build.
- **Lost data folder.** The runtime data pack is inside the package. The full research data (1.3 GB) can be rebuilt with the scripts in `research/code`:
  - `fetch*.py`, `fetch_intraday.py`, `fetch_sealed.py`: Upstox and Yahoo;
  - `fo_dl.py`: NSE F&O bhavcopies 2016+;
  - `poi_dl*.py`: NSE participant OI;
  - then `s3_panel.py` rebuilds the option panels.
- **Model caches.** The files in `system/cache` rebuild automatically if they are missing or incompatible. The opportunity-score file is the exception: rebuild it with `python research/code/h06_opportunity_score.py`.

## Troubleshooting
| Message | Fix |
|---|---|
| "Python is not installed" | Install Python with "Add to PATH" ticked |
| "missing Python packages" | Run the .bat again with internet on |
| Data quality "live option chain FAIL" | Token missing or expired: paste a fresh token into `secrets\upstox_token.txt` |
| "LEDGER TAMPERING DETECTED" | A ledger file was edited. Restore `ledger/` from the newest backup that verifies; do not delete it. |
| "tests failed" | Open `system/output/COMPLETION_REPORT.md`. The dashboard is still produced, but treat it as unverified. |
