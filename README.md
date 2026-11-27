
## Harsh_Trading_Intelligence - quick start (SYS-3.8)
1. Extract the zip to `D:\` (folder `D:\Harsh_Trading_Intelligence`).
2. Double-click **Harsh_Trading_Intelligence.bat** once a day after 3:35 PM: installs everything the first time, asks for the Upstox token, runs all strategies, tests, and opens the dashboard.
3. During market hours double-click **LIVE_EVERY_20_MIN.bat**: re-checks every strategy on live Upstox prices every 20 minutes; the open dashboard reloads itself.
4. Audit: `python system/audit_system.py` writes `system/output/SYSTEM_AUDIT.md`.
API: only Upstox is used (token saved locally in `secrets/upstox_token.txt`, never uploaded). Kotak Neo is not needed.

# Trading Intelligence: NIFTY & BANKNIFTY options and futures (SYS-3.1)

**Unzip, then double-click `RUN_TRADING_INTELLIGENCE.bat`** (Windows 10/11; it installs Python itself if needed and asks for the day’s Upstox token), or run `./run_trading_intelligence.sh` (Linux/macOS).

The run then:
1. Backs up the project.
2. Checks Python and the packages.
3. Refreshes market data and runs the data-quality gates.
4. Runs the analysis engines.
5. Appends today's forecasts to the tamper-evident forward ledger.
6. Runs the automated tests.
7. Opens two files:
   - **`system/output/DASHBOARD.html`**, the main screen;
   - **`system/output/COMPLETION_REPORT.md`**, a plain-language summary.

**What the system is:** a risk-first analysis system. It forecasts volatility (validated), the size of moves, and downside risk. It compares every option and futures structure on expected return, costs, tail risk, liquidity and capital. It says **NO TRADE** whenever no evidence-backed opportunity exists.

**What it is not:** a direction predictor. No model in 4+ years of testing predicted up or down reliably at any horizon. Live money is not approved; everything is paper until the forward ledger proves otherwise.

| Need | File |
|---|---|
| Install, token, recovery, rollback | `INSTALL_AND_RECOVERY.md` |
| Full technical report, Sections 1–11 | `research/archive/FINAL_TECHNICAL_REPORT.md` |
| Limitations and outstanding requirements | `KNOWN_LIMITATIONS_AND_REQUIREMENTS.md` |
| Research archive and registers | `research/archive/` |
| Baseline vs candidate comparisons | `research/archive/COMPARISON_REPORT.md` |
| Data-quality report (each run) | `system/output/DATA_QUALITY_REPORT.md` |
| Forward ledger | `ledger/` (never edit) |
