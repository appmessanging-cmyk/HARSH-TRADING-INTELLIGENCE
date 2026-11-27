# Evidence Categories — Part 2 (v1.1, 2026-11-26)

Generated from `research/code/build_archive.py`. Every result in the tables below is read from `research/results/*.json`. The category and reason for each finding are stored in the `category` and `category_reason` columns of `ALL_FINDINGS_REGISTER.csv`.

**Category rules applied**
- **A:** passed sealed or pre-registered out-of-sample testing, survived Bonferroni, and is consistent across instruments.
- **B:** works out of sample in walk-forward or holdout, but has only BH significance, no sealed test, few trades, or one regime.
- **C:** failed out of sample, failed after costs, or failed a pre-registered gate.
- **D:** too few independent events, proxy data only, or data-mined and never tested prospectively.

Counts: **A 5 · B 26 · C 44 · D 6** (81 findings).

## Sealed-validation candidates (C1–C7)
| Candidate | Sealed result (verified) | Category |
|---|---|---|
| C2 Volatility forecast | Better on 90.6% of 53 instruments. Error −1.22 vol pts (CI 0.91–1.63). Bonferroni significant. | **A** |
| C1 Risk overlay, as chosen (ATR2 × VT10) | DD cut 86.3%, return kept 54.9% (gate 70%). Fails the gate. | **C** as a configuration. The drawdown-reduction *concept* is A (Calmar +0.64, CI 0.55–0.74). |
| C1 alternative ATR3 × VT18 | Kept 70.9%, cut 63.7%, but chosen *after* seeing sealed results | **D**: prospective forward test only |
| C3a Big-move probability | AUC 0.573 vs 0.553 vol-only. Gain 0.0195 (CI 0.001–0.038). BH yes, Bonferroni no. | **B** |
| C3b Tail-drawdown classifier | AUC 0.606 vs 0.584 vol-only. Gain not significant (p 0.10). | **C** for incremental value. Vol/EVT tail estimate stays B. |
| C4 Direction (beat drift) | AUC 0.530; p(AUC>0.5) 0.23 | **C** |
| C5 Trend filter | Sealed full period pass; 2021–26 fail | **D/B**: component only |
| C6 Momentum | −0.019%/month excess (CI −0.67 to +0.75), p 0.53; since 2021 −0.49 | **C** |
| C7 Options | Not enough holdout trades | **D** |

## Check of the user's example claims against the original files
| Claim given | Verified value | Note |
|---|---|---|
| Vol: 91% of instruments better, −1.2 pts, corr ≈0.6 | 90.6%, −1.217 pts, corr 0.605 | Correct |
| Big move AUC 0.573 vs 0.553, BH yes / Bonferroni no | 0.5726 vs 0.5532; BH true, Bonferroni false | Correct. The gain CI lower bound is only 0.001. |
| Touch "accuracy" 0.58–0.59 | **AUC** 0.581 (stocks) / 0.594 (indices) | It is AUC, not accuracy. Never sealed-tested. First touch never tested. |
| Tail: no sealed gain over vol | p 0.10, CI includes 0 | Correct |
| Range 5–95%: 3.9% / 96.9% | q5 3.9%, q50 52.4%, q95 96.9% | Correct. Pooled walk-forward, not sealed. |
| Overlay 86% DD cut, 55% return kept | 86.3% / 54.9%; chosen setting **ATR2 × VT10** | Earlier archive text said ATR3; corrected |
| Range-bound: fewer big moves, lower vol | Big moves 22.3% vs 31.7%; next vol ×0.77 | Correct (B) |
| No-trade linked to lower subsequent returns | "No edge": 0.83% vs 1.22% average. **"High adverse risk": 1.46%, higher than average**. Big-move rate 36.9% vs 31.7%. | Partly wrong. The label marks risk, not lower returns. Verdict-driven exposure cut CAGR from 10.0% to 6.9% with no DD benefit (−37.9% vs −38.4%). Labels marked must re-validate. |

## Other corrections found during verification
1. **Option-selling filters.** No single filter works on both indices. The "IV rich" filter alone leaves Bank Nifty at −10,228. The "uptrend" filter alone gives Nifty +885 but Bank Nifty −5,001. The "no recent vol alarm" filter makes results worse. Only the all-four combination works (48–53 trades), and it was picked from 72 combinations. Moved to D.
2. **Bank Nifty short strangle with target/stop.** Positive over the full period, but in the holdout PF 0.54 (−₹1.1 lakh). Category C.
3. **P7 portfolio.** Holdout positive, but it includes the momentum sleeve (C6 failed) and dev-chosen option filters that failed in the holdout. Category B; it must be rebuilt without these.

## Investigation backlog from Part 2 (runs in the system-build phase)
| # | Topic | Tests to run | Acceptance gate |
|---|---|---|---|
| I1 | Vol model vs strong alternatives | EWMA, HAR-RV (+ intraday RV), GARCH/GJR/EGARCH, realised-range (Parkinson/Garman-Klass/Yang-Zhang), IV-blended (VIX/ATM IV), ML on RV features. Dev ≤2024-06, test after. Diebold-Mariano and QLIKE. | Beats the current C2 model on the time-holdout and is not worse on the sealed set |
| I2 | Uses of vol forecast | Expected move vs straddle price; strike choice by σ-distance; size = target risk / σ; ATR vs σ stops; expiry choice by forecast term structure; vol-regime classes | Each use backtested against a fixed-rule baseline |
| I3 | Big-move uses | Long straddle/strangle and debit-spread selection by P(big); short-vol veto; futures sizing; breakout timing. Must not imply direction. | Improvement over vol-only rule after ₹200 cost, out of sample |
| I4 | Level touch, first touch | P(touch) and P(first touch up vs down) for support/resistance, ±1σ expected-move bounds, prior highs/lows, option strikes, stop/target pairs | Calibration (Brier, reliability) on time holdout and sealed set |
| I5 | Tail risk | EVT-POT vs filtered historical simulation vs quantile regression vs Cornish-Fisher; Kupiec and Christoffersen tests across instruments | Correct breach rate on the sealed set |
| I6 | Distribution and range | Calibrated quantiles for strike, spread width, stop/target, P(touch strike), risk/reward | **Formal gate: q5 within 3–7%, q95 within 93–97%, PIT uniformity** |
| I7 | Risk frontier | Full grid of ATR × vol-target × sizing. Report return kept, MaxDD, Calmar, worst month, CVaR, capital use. Pick by a pre-declared rule on dev only. | Pre-registered selection rule; ATR3 × VT18 evaluated only by prospective forward test |
| I8 | Range-bound / no-trade labels | Re-validate on time holdout + sealed set after any model change | Label must show its claimed property out of sample; otherwise withdraw |

### Category A: Strong evidence — eligible for implementation and further validation (5)

| ID | Experiment | Result (from files) | Why this category |
|---|---|---|---|
| A01 | Base rates by horizon | Up share: 1d 53.8%, 60d 62.0%, 126d 66.8%, 252d 74.7% | Established baseline fact (drift); every model must beat it |
| P1-02 | States separate risk vs direction | Spread in P(up) 19.3 pts vs worst-5% 19.1 pts | Verified across 15 indices; design principle: risk before direction |
| P2-vol | Volatility clustering / vol targeting | corr(vol, next vol) 0.605; vol-target DD -20.5% vs -38.4% | C2 sealed PASS on 90.6% of 53 unseen instruments, err -1.22 vol pts, Bonferroni significant |
| P6-02 | M2 Volatility targeting (14%) | Nifty: return kept 82%, DD cut 51%, worst month -11.9% | Vol targeting: DD reduction confirmed inside C1 (Bonferroni); concept strong, setting to be chosen on frontier |
| P6-06 | M7 Exit: 3xATR trailing stop, re-enter on 20-day high | Nifty: return kept 103%, DD cut 60%, worst month -10.4% | ATR trailing stop: DD reduction confirmed inside C1 (Bonferroni); setting to be chosen on frontier |

### Category B: Promising — controlled experimental implementation only (26)

| ID | Experiment | Result (from files) | Why this category |
|---|---|---|---|
| A02 | Variance ratio | VR 5d 1.11, 60d 1.044, 126d 1.451, 252d 2.023 | Variance ratio >1 beyond 6 months; few independent blocks |
| A04 | Faster exit (F1: 200-DMA + 12m momentum + 50-DMA exit) | 2015-26 CAGR 6.24%, DD -18.2% vs B&H 10.04% / -38.4% | F1 trend state: C5 sealed full-period pass but 2021-26 fail (inconclusive); use only inside risk overlay |
| A12 | MCX proxy vs real MCX yearly average prices | corr 0.99-1.00; same direction 90-100% of years | MCX proxy valid at yearly resolution only |
| P2-tail_dd | Large drawdown classifier (base + price-action) | AUC stocks 0.604 (15/15 yrs), indices 0.573 (13/15) | Discriminates vs base, but sealed gain over vol-only not significant (p 0.10) -> use vol/EVT, not classifier |
| P2-touch_up | Touch +1 sigma classifier (base + price-action) | AUC stocks 0.581 (15/15 yrs), indices 0.594 (15/15) | AUC 0.58-0.59, 15/15 years, but never sealed-tested; first-touch not yet evaluated |
| P2-big_move | Big move classifier (base + price-action) | AUC stocks 0.588 (15/15 yrs), indices 0.583 (14/15) | Sealed PASS but BH only, not Bonferroni; gain over vol-only just 0.0195 AUC (CI 0.001-0.038) |
| P2-pa | Incremental value of price-action features | tail AUC 0.59 -> 0.604; volume/sequence/market context add nothing or hurt | Small consistent AUC gain; part of C3a feature set |
| P2-evt | EVT tail risk (99% VaR) | Breach rate EVT 0.84% (p 0.27); hist 1.57%; normal 1.96% | Kupiec pass on Nifty only; extend to sealed set |
| P2-qr | Quantile regression return bands | 5% band coverage 4.6% vs fixed 1.2% | Calibrated on Nifty walk-forward; not sealed-tested |
| P2-surv | Trend survival / exhaustion | Uptrend end prob/20d: young 35.7%, 250-500d 7.0% | Trend persistence descriptive; no exhaustion fading |
| P2-cusum | CUSUM volatility change-point | Next-20d vol 34.3% vs 17.5% | Next vol doubles after alarm (42 events); useful as risk flag only |
| P3-vrp | Implied vs realised volatility (real option prices) | Nifty VRP +2.1 pts (72.7% of days); rises with IV rank | Real-data descriptive; IV > RV 73% of days, but straddles still underpriced actual moves on average |
| P3-otm | Far-OTM option calibration | P(ITM) 0-10% bucket: model 5.9% vs actual 3.9% | Far-OTM richness descriptive on real prices |
| P3-Bank_Nifty_long_straddle | Bank Nifty long straddle (real NSE prices) | Total 19919.0 pts, win 46.5%, worst -2455.7, years+ 7/11 (flat Rs200: 21272.0) | Positive full period (7/11 yrs) and holdout PF 4.27, but only 15 holdout trades and one regime |
| P3-Bank_Nifty_long_call | Bank Nifty long call (real NSE prices) | Total 18308.0 pts, win 39.4%, worst -1290.9, years+ 9/11 (flat Rs200: 18541.0) | Positive 9/11 yrs; holdout PF 1.40 (24 trades); directional exposure in bull market - controlled test only |
| P3-fut-logic | Futures trend + ATR stop + vol sizing | Nifty: CAGR 10.54%, DD -14.7% vs -59.6% | Full-period result; sealed setting failed return gate; frontier study required |
| P4-range | Verdict: range-bound likely | Big moves 22.3% vs 31.7%; next vol x0.77 | Range-bound label: big moves 22.3% vs 31.7%, next vol x0.77; walk-forward only, must re-validate after model change |
| P4-volexp | Verdict: volatility likely to expand | Next vol x1.17 vs x1.0 | Vol-expansion label x1.17 next vol; walk-forward only |
| P4-quant | Quantile bands + calibrated probabilities | Coverage q5/q50/q95 3.9/52.4/96.9%; P(tail) avg 12.2% vs 12.4% | Coverage 3.9/52.4/96.9% pooled 2015-26; adopt interval calibration as acceptance gate |
| P5-90s | 90-session engine | dir AUC 0.476; big move 0.6998; tail 0.6184 | Direction C (AUC 0.476); big-move 0.70 / tail 0.62 promising for risk |
| P5-180s | 180-session engine | dir AUC 0.4085; big move 0.5812; tail 0.6511 | Direction C (AUC 0.41); big-move 0.58 / tail 0.65 promising for risk |
| P6-01 | M1 High-risk score: cut size by up to 50% | Nifty: return kept 91%, DD cut 22%, worst month -15.7% | Risk-score sizing: DD -22%, keeps 91%; not sealed-tested |
| P6-03 | M3 Volatility-expansion alarm (CUSUM): half size 20 days | Nifty: return kept 107%, DD cut 13%, worst month -18.5% | CUSUM half-size: modest DD cut; not sealed-tested |
| P6-04 | M4 Avoid low-quality re-entry: half size while <50-DMA after a 10% fall | Nifty: return kept 96%, DD cut 18%, worst month -15.5% | Re-entry quality filter: modest DD cut; not sealed-tested |
| P6-09 | COMBINED: M1 x M2 x M3 | Nifty: return kept 78%, DD cut 66%, worst month -8.5% | Combined M1xM2xM3: DD -66%, keeps 78%; not sealed-tested |
| P7-portfolio | Realistic portfolio (35% Nifty fut, 20% momentum, 15% BankNifty fut, 30% options) | Holdout CAGR 6.25%, Sharpe 1.38, DD -4.8% (Nifty 2.32%, DD -15.8%) | Holdout positive, but contains momentum sleeve (C6 failed) and dev-chosen option filters that failed; must be rebuilt |

### Category C: Failed or unsupported — do not deploy (44)

| ID | Experiment | Result (from files) | Why this category |
|---|---|---|---|
| A03 | First 10 vs last 10 days of 60-day windows | corr(first10, rest) = -0.017 | Failed: Rejected: no relationship |
| A05 | ETH and BTC/ETH rotation | Rotation OOS CAGR 1.22%; BTC 40w trend OOS 25.97% | Failed: Rejected (rotation failed OOS); BTC trend result fragile (TextToQuant daily check 5.1%/yr) |
| A07 | ML direction model (logistic / boosting), 20-126d | 60d logistic accuracy 55.4% vs always-up 63.3% | Failed: Rejected: worse than always-up; most confident calls worst |
| A08 | Crash/recovery split (hindsight vs real-time) | Hindsight recovery 126d up 81.3%; real-time states 40-80% | Failed: Rejected as a live signal: the 80-90% exists only with hindsight |
| A10 | Normal-market-only analysis | Normal days up 65/68/75% at 20/60/126d vs all days 60/62/67%; live-normal only +1-3 pts | Hindsight label; live-normal lift only +1-3 pts |
| A11 | FII participant OI positioning | corr(FII change, past 5d) 0.417 vs future -0.013; no rule beat B&H | Failed: Rejected as a direction signal; FII follows price |
| A13 | Synthetic VIX-priced options | Result flipped sign with ATM IV 0.83x vs 1.00x VIX | Superseded by real option prices |
| P1-01 | Audit of 55-66% accuracy table | Balanced accuracy 50.2% (indices 60d); model called up 89.7% of time | Failed: Rejected: accuracy = upward drift; no leakage found |
| P2-dir | Direction classifier (base + price-action) | AUC stocks 0.507 (14/15 yrs), indices 0.528 (11/15) | Failed: Rejected as trading signal |
| P2-beat_drift | Beat own drift classifier (base + price-action) | AUC stocks 0.533 (15/15 yrs), indices 0.525 (12/15) | Failed: Rejected as trading signal |
| P2-E1_HMM | HMM regimes | No improvement over simple volatility / base rate | Failed: Rejected |
| P2-E8_multi_timeframe | Multi-timeframe disagreement | No improvement over simple volatility / base rate | Failed: Rejected |
| P2-E9_when_not_to_trade | Efficiency-ratio entry filter | No improvement over simple volatility / base rate | Failed: Rejected |
| P2-sel | Stock selection by beat-drift model | top10 1.57% vs all 1.44% per 20d, t=1.57 | Failed: Rejected: not significant; momentum failed on sealed set |
| P3-oi | PCR and max-OI walls | Expiry inside OI walls 60.8% vs implied 63.3% | Failed: Rejected |
| P3-Nifty_short_strangle | Nifty short strangle (real NSE prices) | Total -1062.0 pts, win 76.7%, worst -2111.6, years+ 5/11 (flat Rs200: -1215.0) | Failed: Rejected (negative expectancy, tail losses) |
| P3-Bank_Nifty_short_strangle | Bank Nifty short strangle (real NSE prices) | Total -16458.0 pts, win 74.8%, worst -8345.5, years+ 4/11 (flat Rs200: -16616.0) | Failed: Rejected (negative expectancy, tail losses) |
| P3-Nifty_iron_condor | Nifty iron condor (real NSE prices) | Total -965.0 pts, win 75.2%, worst -336.7, years+ 5/11 (flat Rs200: -859.0) | Failed: Rejected (negative expectancy, tail losses) |
| P3-Nifty_calendar | Nifty calendar (real NSE prices) | Total -3389.0 pts, win 35.4%, worst -308.7, years+ 3/11 (flat Rs200: -2855.0) | Failed: Rejected (negative expectancy, tail losses) |
| P3-Nifty_weekly_short_strangle | Nifty weekly short strangle (real NSE prices) | Total 306.0 pts, win 75.5%, worst -1438.8, years+ 6/8 (flat Rs200: -301.0) | Turns negative at flat Rs200 cost; worst trade -1,439 |
| P3-Bank_Nifty_short_strangle_+_target/stop | Bank Nifty short strangle + target/stop (real NSE prices) | Total 2259.0 pts, win 81.9%, worst -1347.7, years+ 6/11 (flat Rs200: 2785.0) | Full-period positive but holdout PF 0.54 (-Rs1.1L, 25 trades) |
| P3-basis | Basis, rollover, expiry effects | basis corr -0.082; carry 4.7%/yr | Not predictive (corr -0.08); carry kept only as cost input |
| P4-bear | Verdicts: bearish high-confidence / breakout | Bearish: market up 58.3%; breakout: big moves 24.2% | Failed: Withdrawn |
| P5-1min | 1-minute engine | AUC 0.5549 (CI [0.5529, 0.5566]); top-10% net -2.15 bp after Rs200 | Failed: Direction rejected (negative after costs); magnitude kept for intraday risk display |
| P5-5min | 5-minute engine | AUC 0.5331 (CI [0.5311, 0.5355]); top-10% net -1.74 bp after Rs200 | Failed: Direction rejected (negative after costs); magnitude kept for intraday risk display |
| P5-30min | 30-minute engine | AUC 0.5151 (CI [0.5101, 0.5202]); top-10% net -0.93 bp after Rs200 | Failed: Direction rejected (negative after costs); magnitude kept for intraday risk display |
| P5-60min | 60-minute engine | AUC 0.5244 (CI [0.5178, 0.5307]); top-10% net -0.71 bp after Rs200 | Failed: Direction rejected (negative after costs); magnitude kept for intraday risk display |
| P5-X01-T3 | Transfer: T3 last-30-min -> next day (close-to-close) | {"train_coef": -0.0667, "test_coef": -0.2551, "test_p": 0.00872} | Pre-registered transfer not retained after Bonferroni |
| P5-X02-T3 | Transfer: T3 last-30-min -> next day (open-to-close) | {"train_coef": 0.0758, "test_coef": 0.0416, "test_p": 0.54472} | Pre-registered transfer not retained after Bonferroni |
| P5-X03-T4 | Transfer: T4 gap -> first 30 min | {"train_coef": -0.1263, "test_coef": -0.103, "test_p": 0.00868} | Pre-registered transfer not retained after Bonferroni |
| P5-X04-T4 | Transfer: T4 gap -> rest of day | {"train_coef": 0.0194, "test_coef": 0.0013, "test_p": 0.96983} | Pre-registered transfer not retained after Bonferroni |
| P5-X05-T6 | Transfer: T6 close location -> next 30 sessions | {"train_coef": -0.0037, "test_coef": -0.0013, "test_p": 0.65765} | Pre-registered transfer not retained after Bonferroni |
| P5-X06-T6 | Transfer: T6 last hour -> next 30 sessions | {"train_coef": -0.028, "test_coef": -0.6644, "test_p": 0.15386} | Pre-registered transfer not retained after Bonferroni |
| P5-X07-T7 | Transfer: T7 first 30 min -> last 30 min | {"train_coef": -0.0228, "test_coef": -0.0089, "test_p": 0.31157} | Pre-registered transfer not retained after Bonferroni |
| P5-X08-T5 | Transfer: T5 intraday RV -> 20-session vol | {"p": 0.0} | Pre-registered transfer not retained after Bonferroni |
| P5-X09-T8 | Transfer: T8 intraday RV -> 20-session tail | {"p": 0.13} | Pre-registered transfer not retained after Bonferroni |
| P5-X10-T1 | Transfer: T1 daily trend -> 5-min direction | {"auc_without": 0.5331, "auc_with": 0.5332} | Pre-registered transfer not retained after Bonferroni |
| P5-X11-T1 | Transfer: T1 daily trend -> 30-min direction | {"auc_without": 0.5151, "auc_with": 0.5167} | Pre-registered transfer not retained after Bonferroni |
| P5-X12-T2 | Transfer: T2 1-min predictability higher on high-vol days | {"low": [0.5525, [0.5502, 0.5543]], "high": [0.5538, [0.5516, 0.5557]]} | Pre-registered transfer not retained after Bonferroni |
| P5-X13-T2 | Transfer: T2 5-min predictability higher on high-vol days | {"low": [0.534, [0.5308, 0.5386]], "high": [0.5319, [0.5286, 0.5348]]} | Pre-registered transfer not retained after Bonferroni |
| P6-05 | M5 Deterioration (own 60-day return < -1 sigma): half size | Nifty: return kept 87%, DD cut -6%, worst month -21.7% | Failed: Rejected |
| P6-07 | M8 Event avoidance (Budget / election results) | Nifty: return kept 91%, DD cut 0%, worst month -26.4% | Failed: Rejected |
| P6-08 | COMBINED: M2 vol target x M7 stop | Nifty: return kept 85%, DD cut 71%, worst month -5.0% | This exact config family's sealed pick (ATR2xVT10) failed the 70% return gate; do not deploy as validated |
| P7-optfilters | Option filters chosen on dev | Nifty premium-selling filters lost in holdout; Bank Nifty long straddle PF 4.3, long call (downtrend) PF 4.5 | Dev-chosen option filters failed in holdout (Nifty PF 0.54-0.86) |

### Category D: Insufficient data — preserve for future research (6)

| ID | Experiment | Result (from files) | Why this category |
|---|---|---|---|
| A06 | MCX-style commodity trend (international futures x USD/INR) | Trend portfolio OOS CAGR 9.7%, DD -29.1%; corr with Nifty sleeve ~0.1 | Proxy data only; needs real MCX daily contracts |
| A09 | Live crash-end signals across 549 crashes | Best: fear-peaked (vol 30% off spike) sectors 126d up 70.2% vs base 60.8% | Small uncorrected lift; few independent index events |
| P2-E6_breadth_divergence | Breadth divergence | ~1 independent episode; untestable | About 1 independent episode |
| P3-Nifty_long_ATM_call | Nifty long ATM call (real NSE prices) | Total 4281.0 pts, win 40.3%, worst -442.3, years+ 8/11 (flat Rs200: 4195.0) | Positive full period but holdout PF 0.94; mostly bull-market drift |
| P3-oi-price | Futures OI-price combinations | Index strong long build-up up5 63.8% (n=301); stock effects reversed and < costs | Index strong long build-up 63.8% vs 54.8% base (n=301) never tested OOS; stock version reversed (C) |
| P6-opt-filters | Option-selling filters (uptrend + IV rich + no event + no recent alarm) | Only ALL-FOUR combo works: BN strangle -16,458 -> +1,096 (53 trades), Nifty -1,062 -> +189 (48). IV-rich alone: BN -10,228; uptrend alone: Nifty +885 but BN -5,001; vol-alarm filter made results worse | Only data-mined all-four combination works on 48-53 trades; preserve for prospective test |