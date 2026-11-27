# Data Gaps and Limitations (v1.0, 2026-11-26)

## Data gaps
| Gap | Impact | Workaround used | Fix needed |
|---|---|---|---|
| Real MCX daily contract history (Akamai blocks cloud access; Upstox expired contracts need Plus) | Commodity results rely on proxies | International futures × USD/INR (corr 0.93 weekly, 0.99 yearly with MCX) | User-side MCX/Kotak Neo download, or Upstox Plus |
| Expired option contracts intraday | No intraday option backtests | Daily NSE bhavcopy close prices 2016–26 | Upstox Plus / vendor tick data |
| Option bid-ask history | Slippage is modelled, not observed | Half-spread by delta bucket ×1.5, from live chains | Record live chains daily (forward) |
| Intraday 1-min data starts 2022 | Only ~2.4-year test for intraday engines | Pre-registered split at Jul 2024 | Accumulate forward |
| GOLDBEES before 2015 | Gold sleeve only from 2015 | — | — |
| Binance blocked | Crypto from TextToQuant / Yahoo weekly-daily closes | — | — |
| Corporate actions on the stock universe | Possible small errors in stock returns | Upstox adjusted candles | Verify splits/bonuses |
| Survivorship | 48-stock universe is current constituents | Sealed set of 54 extra instruments | Point-in-time index membership |
| Google Drive quota | Archive not on Drive | Artifact + Notion + project files | — |

## Methodological limitations
- **Effective sample size.** Long horizons (60–180 days) have only 24–77 independent observations per instrument, so CIs are wide.
- **Option strategies.** Full-period results on 2 underlyings and 127–404 trades. Holdout trades are 1–28 per strategy, so C7 is inconclusive.
- **Regime dependence.** 2016–26 had a long bull market. Long-vol success on Bank Nifty may depend on that regime.
- **Overlay return gate.** C1 failed its pre-registered 70%-return-retained gate at the chosen setting. Milder settings that would pass were not pre-selected, so they need a forward test.
- **Tail model.** Pooled stock and index models; per-instrument calibration was not tested.
- **Execution.** Close-to-close fills assumed for daily systems. No margin-call or liquidity modelling for stress days.
- **Costs.** STT and charges follow published rates by period. Future changes in rules (e.g. weekly expiry limits) are not modelled.
- **Hindsight warnings.** Any crash/recovery statistic labelled "hindsight" is not usable live.

## Environment limitations
- The container is ephemeral. Data (1.3 GB) lives only in the container, but every dataset can be re-fetched by the `fetch*.py`, `fo_dl.py`, `poi_dl*.py`, `fetch_intraday.py` and `fetch_sealed.py` scripts.
- Code, results and archive documents are also copied to the published artifact for persistence.
- Scheduled daily runs were blocked by the platform; daily signal generation must be started manually or from the user's machine.

## Added in SYS-2.0
- **Lot sizes.** The research cost model assumed lot 75 (NIFTY) and 30 (BANKNIFTY) after Nov 2024. Live Upstox now reports 65 (NIFTY) and 30. Per-point brokerage on 2026 research trades is therefore slightly understated; the effect is small next to slippage. The system reads live lot sizes.
- **Intraday RV (transfer T5).** Not active in the daily system, because the 1-minute feed is not refreshed daily.
- **Calibration gate.** The 20-day 5–95% bands currently fail the formal gate marginally (q5 3.4%, q95 97.2% over 145 causal checks); the bands are slightly too wide. Distribution-based outputs are labelled approximate.
- **Touch and first-touch probabilities.** These come from Monte Carlo and are uncalibrated (study I4 pending).
- **Card management fields.** Stop, target and time exit come only from tested rules; the BANKNIFTY straddle is held to expiry. Untested management rules are not invented.
