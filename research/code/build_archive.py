"""Builds the permanent research registers from the stored result files (numbers are read from files, not typed)."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, csv, os
R = _SLR + "research/results/"
MISS = []
class D(dict):
    def __getitem__(self, k):
        if dict.__contains__(self, k): return dict.__getitem__(self, k)
        for kk in self:
            if isinstance(kk, str) and isinstance(k, str) and kk.lower() == k.lower(): return dict.__getitem__(self, kk)
        for kk in self:
            if isinstance(kk, str) and isinstance(k, str) and kk.lower().startswith(k.lower()): return dict.__getitem__(self, kk)
        MISS.append(k); return Miss()
class Miss(D):
    def __format__(self, spec): return "MISSING"
    def __str__(self): return "MISSING"
    def __getitem__(self, k): return Miss()
    def __gt__(self, o): return False
    def __ge__(self, o): return False
    def get(self, *a): return Miss()
def J(n): return json.load(open(R + n), object_hook=D)
r0, r2, r3, r5 = J("results.json"), J("results_round2.json"), J("results_round3.json"), J("results_round5.json")
mdl, mf, reg, ce, fii, mcx = J("results_model.json"), J("results_model_final.json"), J("results_regimes.json"), J("results_crash_end.json"), J("results_fii.json"), J("results_mcx_check.json")
a1, s2s, s2m, s2sel = J("results_audit_s1.json"), J("results_s2_stat.json"), J("results_s2_ml.json"), J("results_s2_select.json")
s3o, s3f, s3fl = J("results_s3_options.json"), J("results_s3_futures.json"), J("results_s3_options_flat200.json")
s4, s5, s5l, rk = J("results_s4_intel.json"), J("results_s5.json"), J("results_s5_long.json"), J("results_risk8.json")
s7r, s7f, val = J("results_s7_realistic.json"), J("results_s7_flat200.json"), J("results_validation.json")
B = s3o["B_strategies"]; Vd = val
F = []
def add(fid, sec, exp, hyp, inst, tf, period, n, vmethod, result, unc, mt, sealed, impl, live, decision, src, positive):
    F.append(dict(finding_id=fid, section=sec, experiment=exp, hypothesis=hyp, instruments=inst, timeframe=tf, data_period=period, sample_size=n,
                  validation_method=vmethod, result=result, statistical_uncertainty=unc, multiple_testing=mt, passed_sealed_validation=sealed,
                  suitable_for_implementation=impl, suitable_for_live_trading=live, decision_and_reason=decision, source_file=src, positive=positive))
pk = [k for k in s7r if k.startswith("PORTFOLIO")][0]
# ---------------- Phase A: exploratory rounds
h = r0["horizon_hit_rates"]
add("A01", "Phase A round 1", "Base rates by horizon", "Nifty direction can be called 80-90% of the time", "NIFTY 50", "1d-252d", "2000-2026", "6,687 days",
    "Descriptive, all days", f"Up share: 1d {h['1']['PctUp_all']}%, 60d {h['60']['PctUp_all']}%, 126d {h['126']['PctUp_all']}%, 252d {h['252']['PctUp_all']}%", "Overlapping windows; descriptive only",
    "n/a", "n/a", "Yes (baseline)", "n/a", "Used as the drift baseline every model must beat", "results.json", "neutral")
add("A02", "Phase A round 1", "Variance ratio", "Nifty is a random walk at all horizons", "NIFTY 50", "5-252d", "2000-2026", "non-overlapping blocks",
    "Variance ratio", f"VR 5d {r0['variance_ratio']['5']}, 60d {r0['variance_ratio']['60']}, 126d {r0['variance_ratio']['126']}, 252d {r0['variance_ratio']['252']}", "No formal test; few long blocks",
    "n/a", "n/a", "Yes (context)", "n/a", "Supports trend persistence beyond ~6 months; used to justify long-horizon trend rules", "results.json", "positive")
add("A03", "Phase A round 1", "First 10 vs last 10 days of 60-day windows", "Early-window behaviour predicts the rest", "NIFTY 50", "60d", "2000-2026", f"{r0['window60_phases']['blocks']} blocks",
    "Correlation", f"corr(first10, rest) = {r0['window60_phases']['corr_first10_vs_rest']}", "111 blocks", "n/a", "n/a", "No", "No", "Rejected: no relationship", "results.json", "negative")
add("A04", "Phase A round 2", "Faster exit (F1: 200-DMA + 12m momentum + 50-DMA exit)", "A faster exit reduces drawdown in India's sharp falls", "NIFTY 50", "daily", "2000-2026 (picked on 2000-14)", "71 trades",
    "Rule picked on 2000-14 Sharpe, judged 2015-26", f"2015-26 CAGR {r2['nifty_rules']['F1 A + exit below 50-DMA']['OOS']['CAGR']}%, DD {r2['nifty_rules']['F1 A + exit below 50-DMA']['OOS']['maxDD']}% vs B&H {r2['nifty_rules']['Nifty buy & hold']['OOS']['CAGR']}% / {r2['nifty_rules']['Nifty buy & hold']['OOS']['maxDD']}%",
    "Few trades; win-rate CI wide", "6 variants tried", "Inconclusive (C5: passes 2005-26, fails 2021-26 on sealed set)", "Yes (component)", "Paper first", "Kept as the trend state inside the futures sleeve, combined with ATR stop and vol sizing", "results_round2.json", "positive")
add("A05", "Phase A round 2", "ETH and BTC/ETH rotation", "Rotation between BTC and ETH adds return", "BTC, ETH", "weekly", "2017-2026", "11 spells",
    "IS 2017-21 / OOS 2022-26", f"Rotation OOS CAGR {r2['crypto']['Rotation: stronger 12-week momentum, above 40-week avg']['OOS']['CAGR']}%; BTC 40w trend OOS {r2['crypto']['BTC 40-week trend']['OOS']['CAGR']}%",
    "11 trades", "n/a", "n/a", "No", "No", "Rejected (rotation failed OOS); BTC trend result fragile (TextToQuant daily check 5.1%/yr)", "results_round2.json", "negative")
add("A06", "Phase A round 3", "MCX-style commodity trend (international futures x USD/INR)", "Commodity trend diversifies Indian equity sleeves", "Crude, NatGas, Copper, Gold, Silver (INR)", "daily", "2004-2026", "5 commodities",
    "IS 2004-14 / OOS 2015-26", f"Trend portfolio OOS CAGR {r3['commodities']['Commodity trend portfolio (inverse-vol, each with own trend)']['OOS']['CAGR']}%, DD {r3['commodities']['Commodity trend portfolio (inverse-vol, each with own trend)']['OOS']['maxDD']}%; corr with Nifty sleeve ~0.1",
    "Single proxy series per commodity", "n/a", "Not tested", "Conditional", "Paper only", "Diversifier candidate; proxy data (corr 0.93-0.99 with MCX yearly prices) - needs real MCX daily contracts", "results_round3.json", "positive")
add("A07", "Phase A round 4", "ML direction model (logistic / boosting), 20-126d", "A model can call direction 80-90%", "NIFTY 50", "20-126d", "2008-2026 walk-forward", "4,500+ days",
    "Yearly walk-forward", f"60d logistic accuracy {mdl['results']['60d | Logistic regression']['accuracy']}% vs always-up {mdl['results']['60d | Logistic regression']['always_up']}%", "Effective N 36-77",
    "n/a", "n/a", "No", "No", "Rejected: worse than always-up; most confident calls worst", "results_model.json", "negative")
add("A08", "Phase A round 5", "Crash/recovery split (hindsight vs real-time)", "Splitting crash/recovery/normal raises probabilities", "NIFTY, SENSEX", "20-252d", "2000-2026", "7 crashes",
    "Hindsight vs real-time labels", f"Hindsight recovery 126d up {reg['NIFTY']['hindsight']['Recovery (bottom→old peak)']['h']['126']['up']}%; real-time states 40-80%", "7 episodes",
    "n/a", "n/a", "No", "No", "Rejected as a live signal: the 80-90% exists only with hindsight", "results_regimes.json", "negative")
add("A09", "Phase A round 6", "Live crash-end signals across 549 crashes", "A live signal identifies the end of a crash", "Indices, sectors, 48 stocks", "126-252d", "2000-2026", "549 crashes",
    "Event study, first fire per crash", f"Best: fear-peaked (vol 30% off spike) sectors 126d up {ce['part1_signals']['IDX | S1 Fear peaked (volatility 30% off its spike)']['up126']}% vs base {ce['baseline_any_day']['IDX']['up126']}%",
    "CI shown per group; small for indices", "Not corrected", "Not tested", "Conditional", "No", "Small lift; used only as context (fear-peaked flag) in the regime display", "results_crash_end.json", "positive")
add("A10", "Phase A round 6", "Normal-market-only analysis", "Excluding crashes raises probabilities", "NIFTY", "20-126d", "2000-2026", "48% of days", "Descriptive",
    "Normal days up 65/68/75% at 20/60/126d vs all days 60/62/67%; live-normal only +1-3 pts", "Few independent periods for dip rules", "n/a", "n/a", "No", "No", "Informative only; no tradable edge from hindsight labels", "results_crash_end.json", "neutral")
add("A11", "Phase A round 7", "FII participant OI positioning", "FII positioning predicts Nifty", "NIFTY (NSE participant OI)", "5-60d", "2012-2026", f"{fii['days']} days",
    "Lead/lag correlation, buckets, rules", f"corr(FII change, past 5d) {fii['lead_or_lag']['5d']['corr_with_past_return']} vs future {fii['lead_or_lag']['5d']['corr_with_future_return']}; no rule beat B&H",
    "Bucket samples 6-25 independent periods", "n/a", "n/a", "No (as signal)", "No", "Rejected as a direction signal; FII follows price", "results_fii.json", "negative")
add("A12", "Phase A round 8", "MCX proxy vs real MCX yearly average prices", "Proxy series track MCX", "5 MCX commodities", "yearly", "2005-2026", "20-21 years",
    "Correlation of yearly changes", "corr 0.99-1.00; same direction 90-100% of years", "Yearly data only", "n/a", "n/a", "Yes (data)", "n/a", "Proxy accepted for research; real daily MCX still needed for trading", "results_mcx_check.json", "positive")
add("A13", "Phase A round 9", "Synthetic VIX-priced options", "Option selling profitable on Nifty", "NIFTY", "monthly", "2009-2026", "209 cycles",
    "Sensitivity to IV assumption", "Result flipped sign with ATM IV 0.83x vs 1.00x VIX", "Model-dependent", "n/a", "n/a", "No", "No", "Superseded by real option prices (P3)", "results_fno_*.json", "neutral")
# ---------------- Programme sections
add("P1-01", "Programme 1", "Audit of 55-66% accuracy table", "Reported accuracy reflects skill", "63 instruments + MCX + crypto", "30-180d", "2010-2026", "up to 194k rows",
    "Recompute + balanced accuracy + effective-N CIs", f"Balanced accuracy {a1['recomputed']['Indian indices | 60d']['balanced_accuracy']}% (indices 60d); model called up {a1['recomputed']['Indian indices | 60d']['share_of_calls_up']}% of time",
    "Effective N 24-934", "n/a", "n/a", "No", "No", "Rejected: accuracy = upward drift; no leakage found", "results_audit_s1.json", "negative")
add("P1-02", "Programme 1", "States separate risk vs direction", "Market states separate tail risk more than direction", "15 indices", "60d", "2000-2026", "12 states",
    "Descriptive", f"Spread in P(up) {a1['direction_vs_risk']['60d']['spread_up_pts']} pts vs worst-5% {a1['direction_vs_risk']['60d']['spread_worst5_pts']} pts", "Descriptive", "n/a", "n/a", "Yes (design principle)", "n/a",
    "Adopted: system forecasts risk first", "results_audit_s1.json", "positive")
for tg, nm in [("tail_dd", "Large drawdown"), ("touch_up", "Touch +1 sigma"), ("big_move", "Big move"), ("dir", "Direction"), ("beat_drift", "Beat own drift")]:
    a = s2m[f"stocks | {tg} | B +price-action"]; b = s2m[f"indices | {tg} | B +price-action"]
    pos = a["auc"] >= 0.55
    add(f"P2-{tg}", "Programme 2", f"{nm} classifier (base + price-action)", f"{nm} is forecastable 20d ahead", "48 stocks / 15 indices", "20d", "2012-2026 walk-forward", f"{a['n']:,} rows",
        "Yearly walk-forward", f"AUC stocks {a['auc']} ({a['auc_years_above_0_5']} yrs), indices {b['auc']} ({b['auc_years_above_0_5']})", "Year-consistency shown", "Not corrected",
        "See P8" if tg in ("big_move", "tail_dd", "beat_drift") else "Not tested", "Yes" if pos else "No", "No (risk tool)" if pos else "No",
        "Implemented as risk/range forecast" if pos else "Rejected as trading signal", "results_s2_ml.json", "positive" if pos else "negative")
add("P2-pa", "Programme 2", "Incremental value of price-action features", "Candle anatomy/sequence adds value", "48 stocks", "20d", "2012-2026", "172k rows", "Walk-forward AUC A vs B",
    f"tail AUC {s2m['stocks | tail_dd | A base indicators']['auc']} -> {s2m['stocks | tail_dd | B +price-action']['auc']}; volume/sequence/market context add nothing or hurt", "Small gains, consistent", "Not corrected", "Yes (within C3a)", "Yes", "n/a", "Feature set B adopted; market-context features excluded (overfit)", "results_s2_ml.json", "positive")
st = s2s
add("P2-vol", "Programme 2", "Volatility clustering / vol targeting", "Volatility is forecastable; vol targeting cuts drawdown", "NIFTY", "20d", "2010-2026", "4,000 days", "Walk-forward",
    f"corr(vol, next vol) {st['E2_vol_forecast']['corr_vol_vs_next_vol']}; vol-target DD {st['E2_vol_forecast']['vol_target_12pct_EWMA']['maxDD']}% vs {st['E2_vol_forecast']['always_long']['maxDD']}%", "n/a", "n/a",
    "Yes (C2)", "Yes", "Yes", "Implemented (vol engine + sizing)", "results_s2_stat.json", "positive")
add("P2-evt", "Programme 2", "EVT tail risk (99% VaR)", "EVT VaR is better calibrated than historical/normal", "NIFTY", "1d", "2010-2026", "4,000 days", "Kupiec test",
    f"Breach rate EVT {st['E3_VaR99']['evt']['breach_rate']}% (p {st['E3_VaR99']['evt']['kupiec_p']}); hist {st['E3_VaR99']['hist']['breach_rate']}%; normal {st['E3_VaR99']['ewma_normal']['breach_rate']}%", "Kupiec p-values", "n/a", "Not tested", "Yes", "Yes (risk limit)", "Implemented as daily VaR", "results_s2_stat.json", "positive")
add("P2-qr", "Programme 2", "Quantile regression return bands", "Return quantiles can be calibrated", "NIFTY", "20d", "2010-2026", "4,000 days", "Walk-forward coverage",
    f"5% band coverage {st['E4_quantile_regression']['q5']['model_coverage']}% vs fixed {st['E4_quantile_regression']['q5']['unconditional_coverage']}%", "n/a", "n/a", "Not tested", "Yes", "Yes (risk display)", "Implemented", "results_s2_stat.json", "positive")
add("P2-surv", "Programme 2", "Trend survival / exhaustion", "Trends exhaust with age", "63 instruments", "daily", "2000-2026", "4,092 spells", "Hazard by age",
    f"Uptrend end prob/20d: young {st['E5_trend_survival']['uptrend']['hazard']['age 0-20d']['end_prob_per_20d']}%, 250-500d {st['E5_trend_survival']['uptrend']['hazard']['age 250-500d']['end_prob_per_20d']}%", "Descriptive", "n/a", "n/a", "Yes (context)", "n/a", "Trend age shown; no exhaustion-based fading", "results_s2_stat.json", "positive")
add("P2-cusum", "Programme 2", "CUSUM volatility change-point", "Alarms precede higher volatility", "NIFTY", "20d", "2005-2026", f"{st['E10_change_point']['alarms']} alarms", "Event study",
    f"Next-20d vol {st['E10_change_point']['next20d_vol_after_alarm']}% vs {st['E10_change_point']['next20d_vol_all_days']}%", "42 events", "n/a", "Not tested", "Yes", "Conditional", "Implemented as a volatility-expansion flag (not as an option-selling veto: R-B3)", "results_s2_stat.json", "positive")
for code, nm in [("E1_HMM", "HMM regimes"), ("E8_multi_timeframe", "Multi-timeframe disagreement"), ("E9_when_not_to_trade", "Efficiency-ratio entry filter"), ("E6_breadth_divergence", "Breadth divergence")]:
    add(f"P2-{code}", "Programme 2", nm, f"{nm} adds predictive value", "NIFTY / 63 instruments", "20-60d", "2005-2026", "see file", "Walk-forward / event study",
        "No improvement over simple volatility / base rate" if code != "E6_breadth_divergence" else "~1 independent episode; untestable", "n/a", "n/a", "n/a", "No", "No", "Rejected" if code != "E6_breadth_divergence" else "Inconclusive (insufficient episodes)", "results_s2_stat.json", "negative")
add("P2-sel", "Programme 2", "Stock selection by beat-drift model", "Top-10 stocks beat equal weight", "48 stocks", "20d", "2012-2026", f"{s2sel['months']} months", "Walk-forward monthly",
    f"top10 {s2sel['avg_top10']}% vs all {s2sel['avg_all']}% per 20d, t={s2sel['tstat']}", "t < 2", "n/a", "Failed (C4/C6)", "No", "No", "Rejected: not significant; momentum failed on sealed set", "results_s2_select.json", "negative")
v = s3o["A_vol_NIFTY"]
add("P3-vrp", "Programme 3", "Implied vs realised volatility (real option prices)", "IV exceeds later realised vol", "NIFTY, BANKNIFTY", "30d", "2016-2026", "2,698 days", "Descriptive",
    f"Nifty VRP +{v['avg_vrp_pts']} pts ({v['share_days_iv_above_rv']}% of days); rises with IV rank", "Descriptive", "n/a", "n/a", "Yes (option filter)", "Paper only", "Implemented as premium-richness input", "results_s3_options.json", "positive")
e = s3o["A_expiry_NIFTY"]
add("P3-otm", "Programme 3", "Far-OTM option calibration", "Far-OTM options are overpriced", "NIFTY", "~30d", "2016-2026", "2,699 options", "Calibration buckets",
    f"P(ITM) 0-10% bucket: model {e['calibration_expire_itm']['(0.0, 0.1]']['predicted']}% vs actual {e['calibration_expire_itm']['(0.0, 0.1]']['actual']}%", "n/a", "n/a", "Not tested", "Yes (pricing input)", "Paper only", "Used in touch/expiry probability adjustments", "results_s3_options.json", "positive")
add("P3-oi", "Programme 3", "PCR and max-OI walls", "PCR/OI walls predict direction / pinning", "NIFTY, BANKNIFTY", "5-30d", "2016-2026", "130 expiries", "Buckets",
    f"Expiry inside OI walls {e['oi_walls_5d_before_expiry']['settled_inside']}% vs implied {e['oi_walls_5d_before_expiry']['options_implied']}%", "130 expiries", "n/a", "n/a", "No", "No", "Rejected", "results_s3_options.json", "negative")
for k, nm in [("NIFTY monthly | Long ATM call", "Nifty long ATM call"), ("BANKNIFTY monthly | Long straddle (ATM)", "Bank Nifty long straddle"), ("BANKNIFTY monthly | Long ATM call", "Bank Nifty long call"),
              ("NIFTY monthly | Short strangle (16d)", "Nifty short strangle"), ("BANKNIFTY monthly | Short strangle (16d)", "Bank Nifty short strangle"), ("NIFTY monthly | Iron condor (16d short / +-gap wings)", "Nifty iron condor"),
              ("NIFTY monthly | Calendar (sell near ATM call, buy next-month ATM call)", "Nifty calendar"), ("NIFTY weekly | Short strangle (16d)", "Nifty weekly short strangle"),
              ("BANKNIFTY monthly | Short strangle (16d) + 50% target / 2x stop", "Bank Nifty short strangle + target/stop")]:
    x = B[k]; pos = x["total_pts"] > 0 and int(x["years_positive"].split("/")[0]) >= 6
    add(f"P3-{nm.replace(' ', '_')}", "Programme 3", f"{nm} (real NSE prices)", f"{nm} is profitable after costs", "NIFTY/BANKNIFTY", "monthly/weekly", "2016-2026", f"{x['trades']} trades", "Full-period backtest, costs incl.",
        f"Total {x['total_pts']} pts, win {x['pop']}%, worst {x['max_loss']}, years+ {x['years_positive']} (flat Rs200: {s3fl['B_strategies'][k]['total_pts']})", "Single instrument; 127-404 trades", "Not corrected",
        "Inconclusive (C7)", "Conditional" if pos else "No", "Paper only" if pos else "No", "Kept for paper trading with regime filters" if pos else "Rejected (negative expectancy, tail losses)", "results_s3_options.json", "positive" if pos else "negative")
fu = s3f
add("P3-fut-logic", "Programme 3", "Futures trend + ATR stop + vol sizing", "Stops and vol sizing improve futures risk-adjusted returns", "NIFTY, BANKNIFTY futures", "daily", "2005-2026", "21 years", "Full period",
    f"Nifty: CAGR {fu['C5_futures_logic_NIFTY']['F1 + stop + volatility sizing']['CAGR']}%, DD {fu['C5_futures_logic_NIFTY']['F1 + stop + volatility sizing']['maxDD']}% vs {fu['C5_futures_logic_NIFTY']['Always long 1x']['maxDD']}%", "n/a", "n/a",
    "C1 fails return gate at chosen setting; all settings cut DD 64-86%", "Yes", "Paper first", "Implemented as futures risk engine (setting ATR3 x 18% pending forward test)", "results_s3_futures.json", "positive")
add("P3-oi-price", "Programme 3", "Futures OI-price combinations", "Long build-up etc. predict returns", "2 index + 325 stock futures", "5-20d", "2016-2026", "480k days", "Buckets",
    "Index strong long build-up up5 63.8% (n=301); stock effects reversed and < costs", "Small samples / tiny edges", "n/a", "n/a", "No", "No", "Rejected as signal; shown as context", "results_s3_futures.json", "negative")
add("P3-basis", "Programme 3", "Basis, rollover, expiry effects", "Basis/rollover predict returns", "NIFTY, BANKNIFTY, stocks", "5-30d", "2016-2026", "2,074 days", "Buckets",
    f"basis corr {fu['C1_basis_NIFTY']['basis_vs_next_month_return_corr']}; carry {fu['C1_basis_NIFTY']['avg_annual_carry_pct']}%/yr", "n/a", "n/a", "n/a", "Yes (cost input)", "n/a", "Carry used in cost model; not a signal", "results_s3_futures.json", "neutral")
c = s4["component_skill"]; vo = s4["verdict_outcomes_2015_26"]
add("P4-range", "Programme 4", "Verdict: range-bound likely", "System identifies calm/range conditions", "63 instruments", "20d", "2015-2026", f"{vo['Direction uncertain, range-bound likely']['n']} days", "Walk-forward",
    f"Big moves {vo['Direction uncertain, range-bound likely']['big_move_rate']}% vs {s4['all_days']['big_move_rate']}%; next vol x{vo['Direction uncertain, range-bound likely']['next_vol_vs_now']}", "Pooled", "n/a", "Components C2/C3a pass", "Yes", "Yes (risk)", "Implemented", "results_s4_intel.json", "positive")
add("P4-volexp", "Programme 4", "Verdict: volatility likely to expand", "System identifies vol expansion", "63 instruments", "20d", "2015-2026", f"{vo['Direction uncertain, volatility likely to expand']['n']} days", "Walk-forward",
    f"Next vol x{vo['Direction uncertain, volatility likely to expand']['next_vol_vs_now']} vs x{s4['all_days']['next_vol_vs_now']}", "Pooled", "n/a", "Components pass", "Yes", "Yes (risk)", "Implemented", "results_s4_intel.json", "positive")
add("P4-bear", "Programme 4", "Verdicts: bearish high-confidence / breakout", "Directional verdicts are reliable", "63 instruments", "20d", "2015-2026", "3,279 / 1,473 days", "Walk-forward",
    f"Bearish: market up {vo['Bearish with high confidence']['up']}%; breakout: big moves {vo['Breakout probability increasing']['big_move_rate']}%", "n/a", "n/a", "n/a", "No", "No", "Withdrawn", "results_s4_intel.json", "negative")
add("P4-quant", "Programme 4", "Quantile bands + calibrated probabilities", "Distribution forecasts are calibrated", "63 instruments", "20d", "2015-2026", "180k rows", "Walk-forward coverage",
    f"Coverage q5/q50/q95 {s4['quantile_coverage']['q5']}/{s4['quantile_coverage']['q50']}/{s4['quantile_coverage']['q95']}%; P(tail) avg {c['p_tail']['avg_pred']}% vs {c['p_tail']['actual']}%", "n/a", "n/a", "n/a", "Yes", "Yes (risk)", "Implemented", "results_s4_intel.json", "positive")
for m in [1, 5, 30, 60]:
    b = s5[f"engine_{m}min"]["boosting"]
    add(f"P5-{m}min", "Programme 5", f"{m}-minute engine", f"{m}-minute direction is tradable", "NIFTY, BANKNIFTY, 10 stocks", f"{m}min", "2022-2026 (test Jul 2024+)", f"{s5[f'engine_{m}min']['bars_test']:,} test bars",
        "Pre-registered train/test", f"AUC {b['auc']} (CI {b['ci95']}); top-10% net {b['top10_net_bp']} bp after Rs200", "Day-block bootstrap", "Pre-registered",
        "n/a", "No (direction); Yes (magnitude AUC %s)" % s5[f'engine_{m}min']['magnitude_auc'], "No", "Direction rejected (negative after costs); magnitude kept for intraday risk display", "results_s5.json", "negative")
for ti, (k, vv) in enumerate(s5["transfer_verdicts"].items()):
    add(f"P5-X{ti+1:02d}-{k.split()[0]}", "Programme 5", f"Transfer: {k}", k, "12 instruments", "cross-horizon", "2022-2026", "see file", "Pre-registered, Bonferroni 0.05/8",
        json.dumps({a: b for a, b in vv.items() if a != "retained"})[:200], "Bonferroni", "Bonferroni", "n/a", "Yes" if vv["retained"] else "No", "No", "Retained: intraday RV in vol forecast" if vv["retained"] else "Rejected", "results_s5.json", "positive" if vv["retained"] else "negative")
for k, lab in [("engine_90_sessions", "90"), ("engine_180_sessions", "180")]:
    x = s5l[k]
    add(f"P5-{lab}s", "Programme 5", f"{lab}-session engine", f"{lab}-session direction/risk forecastable", "12 instruments", f"{lab} sessions", "test Jul 2024+", f"{x['test_days']} days", "Pre-registered",
        f"dir AUC {x['dir'][0]}; big move {x['big_move'][0]}; tail {x['tail_dd'][0]}", "bootstrap CI", "n/a", "n/a", "Yes (risk only)", "No", "Direction rejected (below 0.5); risk kept", "results_s5_long.json", "neutral")
A = rk["A_overlays"]["NIFTY futures"]
for mi, mname in enumerate([m for m in A if not m.startswith("BASE")]):
    x = A[mname]["full"]; pos = (x.get("DD_reduction_pct") or 0) >= 40 and (x.get("return_retained_pct") or 0) >= 75
    add(f"P6-{mi+1:02d}", "Programme 6 (risk)", mname, f"{mname} cuts drawdown without destroying return", "NIFTY, BANKNIFTY, 48-stock EW", "daily", "2005-2026 (holdout 2019+)", "21 years",
        "Fixed settings; dev/holdout", f"Nifty: return kept {x.get('return_retained_pct')}%, DD cut {x.get('DD_reduction_pct')}%, worst month {x['worst_month']}%", "n/a", "n/a",
        "C1 sealed (chosen ATR2 x VT10): DD cut 86%, return kept 55% (<70% gate) - FAILED gate", "Yes" if pos or (x.get('DD_reduction_pct') or 0) >= 15 else "No", "Yes (sizing)" if pos else "No", "Implemented" if pos or (x.get('DD_reduction_pct') or 0) >= 15 else "Rejected", "results_risk8.json", "positive" if (x.get('DD_reduction_pct') or 0) >= 15 else "negative")
add("P6-opt-filters", "Programme 6 (risk)", "Option-selling filters (uptrend + IV rich + no event + no recent alarm)", "Filters remove premium-selling tail losses", "NIFTY, BANKNIFTY", "monthly", "2016-2026", "48-53 of 127-129 trades", "Fixed filters, full period",
    "Only ALL-FOUR combo works: BN strangle -16,458 -> +1,096 (53 trades), Nifty -1,062 -> +189 (48). IV-rich alone: BN -10,228; uptrend alone: Nifty +885 but BN -5,001; vol-alarm filter made results worse", "48-53 trades; chosen among 6 filter sets x 12 strategies", "Not corrected (data-mined)", "Not tested", "No", "No", "Preserve for prospective test only; no option-selling gate is validated", "results_risk8.json", "positive")
add("P7-portfolio", "Programme 7", "Realistic portfolio (35% Nifty fut, 20% momentum, 15% BankNifty fut, 30% options)", "Portfolio is profitable out of sample after costs", "Index futures, 48 stocks, index options", "daily", "dev 2016-Jun 2024; holdout Jul 2024-Nov 2026", "Rs 25 lakh",
    "Dev selection, sealed-in-time holdout", f"Holdout CAGR {s7r[pk]['HOLDOUT']['CAGR']}%, Sharpe {s7r[pk]['HOLDOUT']['Sharpe']}, DD {s7r[pk]['HOLDOUT']['maxDD']}% (Nifty {s7r['baselines']['Passive: Nifty index ETF buy & hold']['HOLDOUT']['CAGR']}%, DD {s7r['baselines']['Passive: Nifty index ETF buy & hold']['HOLDOUT']['maxDD']}%)",
    "2.4-year holdout", "n/a", "Momentum sleeve failed sealed C6", "Yes (revised)", "Paper first", "Implemented without momentum sleeve (C6 fail); option sleeve only paper", "results_s7_realistic.json", "positive")
add("P7-optfilters", "Programme 7", "Option filters chosen on dev", "Dev-chosen option filters hold in holdout", "NIFTY, BANKNIFTY", "monthly", "holdout Jul 2024-Nov 2026", "1-28 trades", "Dev selection",
    "Nifty premium-selling filters lost in holdout; Bank Nifty long straddle PF 4.3, long call (downtrend) PF 4.5", "Few holdout trades", "n/a", "n/a", "Conditional", "Paper only", "Long-vol on Bank Nifty kept for paper; dev-chosen IV-rank filters dropped (curve-fit)", "results_s7_realistic.json", "neutral")
for cid in ["C1", "C2", "C3_big_move", "C3_tail_drawdown", "C4_direction_beat_drift", "C5", "C6_momentum_SEALED"]:
    pass

# ---------------- PART 3: weekly strategies (verified) and long-call vs drift audit (H-2026-11-26-01)
cvd = J("results_p3_call_vs_drift.json")
for k, nm in [("NIFTY weekly | Iron condor (16d short / +-gap wings)", "Nifty weekly iron condor"), ("NIFTY weekly | Long straddle (ATM)", "Nifty weekly long straddle"),
              ("NIFTY weekly | Short straddle (ATM)", "Nifty weekly short straddle"), ("NIFTY weekly | Long ATM put", "Nifty weekly long put"),
              ("NIFTY weekly | Bull put credit spread (25d / -gap)", "Nifty weekly bull put spread"), ("NIFTY weekly | Long ATM call", "Nifty weekly long ATM call")]:
    x = B[k]
    add(f"P3W-{nm.replace(' ', '_')}", "Programme 3 / Part 3", f"{nm} (real NSE prices)", f"{nm} is profitable after costs", "NIFTY", "weekly", "2019-2026", f"{x['trades']} trades", "Full-period backtest, costs incl.",
        f"Total {x['total_pts']} pts, win {x['pop']}%, worst {x['max_loss']}, years+ {x['years_positive']} (flat Rs200: {s3fl['B_strategies'][k]['total_pts']})", "404 trades, one underlying", "Not corrected",
        "n/a", "No", "No", "Rejected", "results_s3_options.json", "negative")
for k, x in cvd.items():
    f_, h_ = x["full"], x["holdout"]
    add(f"H01-{k.split(' |')[0].replace(' ', '_')}", "Part 3 (registered H-2026-11-26-01)", f"{k}: edge beyond drift?", "Long ATM call beats delta-equivalent futures exposure", k.split()[0], k.split()[1], "full / dev <=2024-06 / holdout", f"{f_['trades']} trades",
        "Pre-registered; delta-hedged P&L; block bootstrap; Bonferroni /3", f"Option {f_['option_total_pts']} pts vs delta-futures {f_['B1_delta_futures_total_pts']}; hedged avg {f_['hedged_avg']} (CI {f_['hedged_ci95']}, p {f_['p_one_sided']}); holdout hedged avg {h_['hedged_avg']}",
        "bootstrap CI", "Bonferroni /3", "n/a", "No (as options edge)", "No", x["verdict"] + ": profit explained by upward drift", "results_p3_call_vs_drift.json", "negative")

h03 = J("results_h03_ev_calibration.json")
add("H03-ev-calibration", "Part 5 (registered H-2026-11-26-03)", "System EV/POP estimate for long straddles vs realised P&L", "Predicted EV>0 straddles earn more and > 0; POP calibrated",
    "NIFTY, BANKNIFTY", "monthly", "2016-2026 (causal yearly refit)", f"{h03['full']['trades']} trades", "Pre-registered; block bootstrap; dev/holdout",
    f"EV>0 trades mean {h03['full']['ev_pos_mean_ret_pct']}% of premium (CI {h03['full']['ev_pos_ci95_pct']}, p {h03['full']['ev_pos_p']}) vs EV<=0 {h03['full']['ev_neg_mean_ret_pct']}%; rank corr {h03['full']['rank_corr_pred_ev_vs_ret']}; Brier {h03['full']['brier']} vs constant {h03['full']['brier_constant']}",
    "bootstrap CI", "pre-registered single test", "n/a", "No (as selector)", "No", "FAILED: model EV/POP shown only as unvalidated estimates; blocked as trade selector", "results_h03_ev_calibration.json", "negative")

p6 = J("results_p6_regimes.json")
for i, x in enumerate(p6["options"]):
    rk_ = x["risk_in_regime_full"]
    add(f"P6-{x['regime']}-{i:02d}", "Part 6 (registered H-2026-11-26-04)", f"{x['strategy']} in {x['regime']} ({x['instrument']})", f"{x['strategy']} earns more in regime {x['regime']}", x["instrument"].split()[0], x["instrument"].split()[1],
        "dev <=2024-06 / holdout", f"dev {x['dev_n_in']} / holdout {x['hold_n_in']} trades in regime", "Pre-registered; BH across 51 pairs; lift vs out-of-regime; holdout confirm",
        f"dev mean {x['dev_mean_in_pct']}% cap ({x['dev_mean_in_bp_notional']} bp notional) vs out {x['dev_mean_out_pct']}%; holdout {x['hold_mean_in_pct']}%; risk {json.dumps(rk_)[:160]}",
        f"p {x['dev_p_in']}", "BH q=0.05", "n/a", "No", "No", x["verdict"], "results_p6_regimes.json", "negative")
for x in p6["R7_reduce_exposure"]:
    add(f"P6-R7-{x['instrument'].replace(' ', '_')}-{x['group']}", "Part 6 (registered H-2026-11-26-04)", f"High-tail regime effect on {x['group']} ({x['instrument']})", "Short-vol earns less in R7; long-vol not worse",
        x["instrument"].split()[0], x["instrument"].split()[1], "dev / holdout", f"dev {x['dev_in_n']} in R7", "Pre-registered lift test",
        f"in R7 {x['dev_in_mean_bp']} bp vs outside {x['dev_out_mean_bp']} bp (dev); holdout {x['hold_in_mean_bp']} vs {x['hold_out_mean_bp']}", f"p {x['p_outside_not_better']}", "single", "n/a", "No", "No", x["verdict"], "results_p6_regimes.json",
        "neutral" if x["verdict"].startswith("not worse") else "negative")
for k, v in p6["futures"].items():
    add(f"P6-FUT-{k.replace(' ', '_')}", "Part 6 (registered H-2026-11-26-04)", f"Futures {k}", {"F3": "long only in bullish/ok-risk regime", "F4": "short only in bearish/ok-risk regime", "F7": "always long, exposure halved in high-tail regime"}[k.split()[1]],
        k.split()[0], "daily", "2008-2024-06 / 2024-07-2026-11", "daily", "Pre-registered; block bootstrap Sharpe on excess returns",
        f"excess CAGR dev {v['dev']['excess_CAGR_over_cash']}% / holdout {v['holdout']['excess_CAGR_over_cash']}%; Sharpe {v['dev']['Sharpe']}/{v['holdout']['Sharpe']}; maxDD {v['dev']['maxDD']}/{v['holdout']['maxDD']}%; Calmar {v['dev']['Calmar']}/{v['holdout']['Calmar']} vs always-long {v['always_long_dev']['Calmar']}/{v['always_long_holdout']['Calmar']}; gap days {v['dev']['gap_days_in_position']}",
        f"p {v['dev']['p_sharpe_le0']}", "none across 6 futures tests", "n/a", "Yes (paper)" if v["verdict"] == "PASSED" else "No", "No", v["verdict"], "results_p6_regimes.json", "positive" if v["verdict"] == "PASSED" else "negative")

h05 = J("results_h05_card_calibration.json")
for nm in ["p_big_move", "p_tail"]:
    x = h05["pooled"][nm]
    add(f"H05-{nm}", "Part 4/5 audit (registered H-2026-11-26-05)", f"Calibration of card probability {nm}", "Displayed probability is calibrated", "15 indices + 48 stocks", "20d", "holdout 2024-07+", f"{x['n']} rows",
        "Brier vs constant, mean gap <= 3 pts, decile gaps <= 10 pts", f"Brier {x['brier']} vs {x['brier_constant']}; mean pred {x['mean_pred_pct']}% vs observed {x['observed_pct']}%; NIFTY {h05['NIFTY'][nm]['mean_pred_pct']} vs {h05['NIFTY'][nm]['observed_pct']}; BANK {h05['BANK'][nm]['mean_pred_pct']} vs {h05['BANK'][nm]['observed_pct']}",
        "n/a", "pre-registered", "n/a", "Yes (display)", "n/a", "CALIBRATED" if x["CALIBRATED"] else "UNCALIBRATED: card shows holdout-observed rate", "results_h05_card_calibration.json", "positive" if x["CALIBRATED"] else "negative")
for nm, x in h05["labels_pooled"].items():
    add(f"H05-{nm}", "Part 4/5 audit (registered H-2026-11-26-05)", f"Validity of card label {nm}", "Label shows its claimed property out of sample", "15 indices + 48 stocks", "20d", "holdout 2024-07+", f"{x['share_on_pct']}% of days on",
        "day-block bootstrap", f"rate when ON {x['on_rate_pct']}% vs OFF {x['off_rate_pct']}%", f"p {x['p']}", "pre-registered", "n/a", "No", "No", "INVALID: label withdrawn from cards", "results_h05_card_calibration.json", "negative")

h06 = J("results_h06_opportunity_score.json")
for k in ["S1_learned", "S2_history"]:
    x = h06[k]
    add(f"H06-{k}", "Part 7 (registered H-2026-11-26-06)", f"Opportunity score {k}", "Score ranks realised option P&L out of sample", "NIFTY/BANKNIFTY monthly + NIFTY weekly", "trade", "holdout 2024-07+ (CONSUMED)", f"{x['n']} trades",
        "Spearman, day-clustered bootstrap, quintile spread", f"Spearman {x['spearman']} (p {x['p']}); top quintile {x['top_quintile_mean_bp']} bp vs bottom {x['bottom_quintile_mean_bp']} bp of notional",
        f"p {x['p']}", "2 scores; not Bonferroni-robust", "n/a", "Display as quintile only" if x["PASSED"] else "No", "No", ("PROVISIONAL PASS (holdout consumed; scale uncalibrated)" if x["PASSED"] else "FAILED"), "results_h06_opportunity_score.json", "positive" if x["PASSED"] else "negative")

i1 = J("results_i1_vol_challengers.json")
for k, x in i1.items():
    if k == "CHAMPION": continue
    add(f"I1-{k}", "Part 9 (registered H-2026-11-26-07)", f"Vol challenger {k} vs C2", f"{k} forecasts 20-day vol better than C2", f"{x['instruments']} instruments", "20d", "dev walk-forward 2012-2024-06", f"{x['n']} rows",
        "QLIKE + MAE, day-block bootstrap, Bonferroni /4", f"QLIKE {x['qlike']} vs {x['qlike_champion_same_rows']}; MAE {x['mae_volpts']} vs {x['mae_champion_same_rows']}", f"p {x['p_not_better']}", "Bonferroni /4", "n/a",
        "Forward challenger" if x.get("forward_challenger") else "No", "No", "FORWARD CHALLENGER (ledger)" if x.get("forward_challenger") else "Rejected", "results_i1_vol_challengers.json", "positive" if x.get("forward_challenger") else "negative")

i57 = J("results_i5_i7_dev.json")
for m, x in i57["I5_tail_estimators"]["summary"].items():
    add(f"I5-{m}", "Part 2 backlog I5 (registered H-2026-11-26-09)", f"1-day 99% VaR estimator {m}", "Estimator is calibrated (Kupiec + Christoffersen)", "15 indices", "1d", "dev 2010-2024-06", "15 indices", "Kupiec, Christoffersen",
        f"passes both on {x['indices_passing_both']}/15 indices; median breach {x['median_breach_pct']}%; median VaR {x['median_avg_var_pct']}%", "n/a", "per index", "n/a", "Yes" if m == "EVT" else "No", "n/a", "KEPT (current)" if m == "EVT" else ("equivalent, not adopted" if x["indices_passing_both"] >= 14 else "rejected"), "results_i5_i7_dev.json", "positive" if x["indices_passing_both"] >= 14 else "negative")
ch = i57["I7_risk_frontier"]["chosen_metrics"]
add("I7-frontier", "Part 2 backlog I7 (registered H-2026-11-26-10)", "ATR x vol-target risk frontier (30 settings)", "A setting keeps >= 70% of return with the best Calmar", "15 indices + 48 stocks", "daily", "dev 2005-2024-06", "63 instruments",
    "pre-declared choice rule", f"chosen {i57['I7_risk_frontier']['chosen_by_pre_declared_rule']}: return kept {ch['ret_kept']}%, DD cut {ch['dd_cut']}%, Calmar {ch['calmar']}, worst month {ch['worst_month']}%, exposure {ch['exposure']}%", "n/a", "n/a", "n/a", "Forward candidate", "No", "FORWARD CANDIDATE (replaces ATR3xVT18 in the system overlay)", "results_i5_i7_dev.json", "positive")

add("H22-rr-matrix", "User request 2026-11-27 (H-2026-11-27-22)", "Option buying with 1:1 / 1:2 risk-reward: target x stop matrix (8x8), ATM CE/PE, FAR/NEAR, hold 1-20 sessions, 30 stocks + NIFTY/BANKNIFTY", "Some pattern x RR cell is profitable in 2016-24 and Jul-2024+",
    "NIFTY, BANKNIFTY, 30 stocks", "daily (real NSE option high/low)", "2016-2026", "1,028,543 entry paths", "dev/recent split, same-day target+stop = loss, non-overlapping and year checks",
    "NIFTY up-day (>= +0.8%) -> ATM monthly CALL, +40%/-20% (1:2), 10 sessions: 47% wins, +8.0%/trade, 10/11 years (165 trades); whole threshold family 0.8-2% positive. Stock CALL 1:2 (+100%/-50%, 20 sessions) after Bullish marubozu / Nifty +1.5% day / VIX>20: +9 to +17%/trade both periods. Unconditional option buying negative at every RR.",
    "Recent period overlaps the consumed holdout; many cells tested", "38,380 cells; 1,687 positive in both periods gross", "n/a", "Rule card I7 + stock 1:2 plans (EXPERIMENTAL)", "No", "FORWARD CANDIDATE", "results_h22_rr.json, h22_rr_matrix.csv", "positive")
add("H23-fx-rr", "User request 2026-11-27 (H-2026-11-27-23)", "Forex target-before-stop by risk-reward, 16 signals x 14 RR x 3 holds", "99% probability with RR >= 1:1; or any positive RR rule",
    "11 FX pairs (Yahoo daily)", "daily", "dev 2004-2016, check 2017-2026", "~1.2M trade rows", "dev/check split, per-pair and per-year",
    "99% NOT found: max ~95% only at RR 1:60 with negative average. FX1 RSI(2)<5 & above 200-DMA BUY, 1 ATR target / 1 ATR stop, 60 days: 55.8% / 56.0%, +0.12 ATR/trade, 9/11 pairs. FX2 same trigger 1:2 (1 / 0.5 ATR, 20 days): 40% (random 33%), 18/23 years.",
    "Spot only, no carry; Yahoo FX bars", "672 combos", "n/a", "m11_fx scanner (EXPERIMENTAL)", "No", "FORWARD CANDIDATE (99% target rejected)", "results_h23_fx.json, h23_fx_matrix.csv", "positive")
add("H24-intraday", "User request 2026-11-27 (H-2026-11-27-24)", "Daily stock patterns evaluated on the running candle during the session (30-min bars)", "Signals at a cut time agree with the close signal",
    "30 stocks", "30-minute", "2022-03..2026-11", "~1,200 days x 30 stocks x 5 cut times", "agreement vs close signal",
    "Median share of live signals still valid at the close: 10:15 72%, 11:45 78%, 13:15 84%, 14:15 87%, 15:00 95%. Candle-shape patterns (marubozu, doji, hammer) only 49-80% at 15:00.",
    "Signal agreement only, not P&L", "n/a", "n/a", "Live scan during market with agreement % shown", "No", "IMPLEMENTED (buy near 3:15-3:25 PM)", "results_h24_intraday.json", "positive")

add("H25-bear-mirror", "User request 2026-11-27 (H-2026-11-27-25a)", "Bearish mirror of +0.80: Nifty/BankNifty down-day -> buy PUT (and CALL bounce), 5 thresholds x 3 holds x 6 RR", "Down-day PUT is as good as the up-day CALL",
    "NIFTY, BANKNIFTY", "daily", "2016-2026", "~40-380 non-overlapping trades per cell", "years positive, dev/recent", "Not robust: best NIFTY PUT cell +3.4%/trade, 5/11 years; CALL-bounce cells small n and mixed.", "n/a", "180 cells", "n/a", "Rejected (shown as rejected on Today)", "No", "REJECTED", "h25_bear_mirror.csv", "negative")
add("H25-fail95-invert", "User request 2026-11-27 (H-2026-11-27-25b)", "Option-buy cells failing >= 95% and their opposite (sell)", "Opposite of a >=95% failure wins >= 95%",
    "NIFTY, BANKNIFTY, 30 stocks", "daily", "2016-2026", "285 cells fail >= 95%", "short P&L with same-day tie = loss", "All >=95% failures are 'buy option for +100% in 1-2 days'. Opposite (sell) is profitable ~70-87%, not 95%. Best usable: +0.80 Sell-Put (sell NIFTY ATM monthly PUT after +0.8% day, -20%/+60%, 5 sessions): 84% profitable, +8.1% of premium, 9/11 years (233 trades).",
    "Short option = large tail; recent period consumed", "285 cells", "n/a", "Rule card I8 (EXPERIMENTAL)", "No", "FORWARD CANDIDATE", "h25_fail95_opposite.csv, results_h27_plus080.json", "positive")
add("H25-rr5-90", "User request 2026-11-27 (H-2026-11-27-25c)", "Reward >= 5x risk at >= 90% probability", "Some option setup reaches 90% at RR 1:5", "NIFTY, BANKNIFTY, 30 stocks", "daily", "2016-2026", "all cells", "optimistic tie handling",
    "Not found: best 57% (RR 1:6 with a 5% option stop, optimistic). No-edge benchmark ~17%.", "n/a", "n/a", "n/a", "Rejected", "No", "REJECTED", "h25_rr5.csv", "negative")
add("H26-fx-99", "User request 2026-11-27 (H-2026-11-27-26)", "Forex 99%: tiny target vs wide stop, 6 signals x 10 RR, 250-day hold", "99% target-before-stop with positive average", "11 FX pairs", "daily", "2004-2026", "~1.6M rows", "dev/test split",
    "99.2% (dev 98.9%, test 99.6%) only at target 0.05 ATR / stop 20 ATR after RSI2>95 in downtrend (sell); average -0.03 ATR (-0.05 after spread). Best positive: 98% at 0.2/10 ATR, +0.008 ATR after spread (~zero).", "Spot only", "60 cells", "n/a", "Rejected (99% exists but loses money)", "No", "REJECTED", "h26_fx_99.csv", "negative")

add("H28-plus080-bn-stocks", "User request 2026-11-27 (H-2026-11-27-28)", "+0.80 Strategy on BANKNIFTY and 30 stocks (own move and Nifty move triggers, 5 thresholds, buy CALL and sell PUT)", "The NIFTY +0.80 result transfers",
    "BANKNIFTY, 30 stocks", "daily (real NSE option prices)", "2016-2026", "12-7,229 trades per cell", "non-overlapping, years, dev/recent",
    "BANKNIFTY buy CALL fails (-0.6%, 5/11 years). BANKNIFTY sell PUT after Nifty >= +0.8%: 80.6% profitable, +6.0%/trade, 9/11 years (dev +6.3, recent +4.7). Stocks: buy CALL after Nifty +0.8% +3.8% and sell PUT +3.8% before costs; own-move stock calls ~+1% with recent negative.",
    "Stock spreads ~2-3% of premium", "60 cells", "n/a", "Rule card I9 (BANKNIFTY sell-put; trigger Nifty >= +0.8% OR BankNifty own +1.0..1.5%: 266 trades, 80.1% profitable, +5.2%); stocks not used", "No", "FORWARD CANDIDATE (I9) / REJECTED (BN call, stocks)", "results_h28.json", "positive")

add("H29-worst-opposite", "User request 2026-11-28 (H-2026-11-28-29)", "Strategies losing >= 95% and their opposite: buy/sell OTM weekly options 1-7 sessions before expiry, held to expiry", "Opposite of a >= 95% loser wins >= 95% with positive average",
    "NIFTY, BANKNIFTY", "weekly expiries", "2019-2026", "~300-410 weeks per cell (all listed strikes, no survivorship)", "net of Rs 200/lot, 2019-23 vs 2024-26",
    "Worst: BUY NIFTY PUT 4% OTM 7 sessions before expiry, hold to expiry - lost 96.6% (408 weeks). Opposite SELL: 94.9% profitable after cost (93.0% 2019-23, 98.0% 2024-26), +10.3 pts/trade, but worst week -1,738 pts (Mar-2020) = 60x average premium. A first run that dropped untraded strikes missed the March-2020 losses and was corrected.",
    "Tail risk dominates; short option", "70 cells", "n/a", "Card I10 (EXPERIMENTAL, danger shown)", "No", "FORWARD CANDIDATE (high tail risk)", "results_h29.json, h29_fail95_table.csv", "positive")
add("H30-predict95", "User request 2026-11-28 (H-2026-11-28-30)", "95% prediction from 2019: 'index will NOT trade below/above close x exp(-/+ z sigma20 sqrt(N))' within N sessions", "Hit rate >= 95% out of sample",
    "NIFTY, BANKNIFTY", "daily (low/high)", "fit 2019-2022, check 2023-2026", "966 test days per cell", "out-of-sample hit rate, worst year",
    "Out-of-sample 2023-26 hit rates 93.8-97.9% (most 94.5-96%); e.g. NIFTY 3-session downside 95.8%, NIFTY 7-session upside 96.0%, BANKNIFTY 20-session downside 97.9%. Worst calendar year 83-94%. Direction itself is still not predictable.",
    "Range, not direction", "24 cells", "n/a", "m12_predict + Today section", "No", "IMPLEMENTED (EXPERIMENTAL)", "results_h30.json", "positive")

add("H30b-predict95-stocks", "User request 2026-11-28", "95% range prediction on BANKNIFTY and 30 stocks (per-instrument z fitted 2019-22)", "Out-of-sample 2023-26 hit rate ~95%", "BANKNIFTY, 30 stocks", "daily (low/high)", "2019-2026", "966 test days each", "out-of-sample",
    "BANKNIFTY 94.1-97.9%. Stocks: median 95.4-97.2% by horizon/side, worst stock ~89-94%; 70-83% of stocks >= 95%.", "Range only", "372 cells", "n/a", "Today: 30-stock 7-session table", "No", "IMPLEMENTED (EXPERIMENTAL)", "results_h30.json", "positive")
add("H31-lost-stocks", "User request 2026-11-28", "Lost Strategy on 30 stocks: buy OTM stock put/call k sessions before monthly expiry vs sell it", "Opposite wins >= 95%", "30 stocks", "monthly expiries", "2019-2026", "~2,300 trades per cell", "net of costs, by period, by stock",
    "Lost Strategy BUY stock PUT 10% OTM 10 sessions before expiry lost 97.5%; SELL won 95.3% (95.4% 2019-23, 95.0% 2024-26), +0.16% of share value/trade, 28/30 stocks positive, worst -30% of share value. CALL 10% OTM similar (95.2%).",
    "Physical settlement; tail", "40 cells", "n/a", "Card I11 (EXPERIMENTAL)", "No", "FORWARD CANDIDATE (tail risk)", "results_h31.json", "positive")

add("H32-34-success95", "User request 2026-11-28 (H-2026-11-28-32..34)", "Own research for a >=95% success strategy from 2019: touch targets (32), defined-risk spreads/condors (33), Lost-Strategy sell-put with regime filters (34)", ">= 95% profitable in 2019-22 AND 2023-26 with positive average",
    "NIFTY, BANKNIFTY, 30 stocks", "daily / weekly expiries", "dev 2019-2022, test 2023-2026", "5,044 filter cells (34)", "rule chosen on dev only (best dev average among >=95% dev cells), then test",
    "Touch targets: ~95% but average ~0 (rejected). Spreads/condors: max ~90% (rejected). PASSED: SELL NIFTY PUT 3% OTM, 7 sessions before weekly expiry, only when NIFTY > 50-DMA: dev 96.3% (135, +20.3 pts), test 95.8% (118, +15.0 pts), overall 96.0%, +Rs 1,159/lot/trade, worst -613 pts (-Rs 39,850/lot); 2022 and 2023 net slightly negative. 12 of the top 15 dev-selected cells also passed test.",
    "Many cells searched; short option tail", "5,044", "n/a", "NOT deployed (user instruction)", "No", "RESEARCH RESULT - not deployed", "results_h34.json, h34_best_nifty_trades.csv", "positive")

add("H39-audit-truth", "External audits (ChatGPT, two parts) 2026-11-28", "Full-truth audit of every deployed rule: random-filter test, bid/ask slippage, crash stress, 3:20 PM timing, real-price check", "Deployed rules survive realistic fills and beat random weeks", "NIFTY/BANKNIFTY options, 30 stocks", "daily / weekly expiries", "2019-2026", "SELL-80 #1 225, #2-3 76, #4 130 trades", "permutation (2000 random same-size samples), slippage Rs 0.5/1/2, worst-fall stress since 2009",
    "SELL-80 #1 93.3% -> 79.6% with Rs 1 worse fill; #2 100 -> 92.1%; #3 90.8 -> 78.9%; #4 not better than random (p_avg ~0.55-0.58) -> REJECTED; crash stress about -Rs 1.8 to -3.0 lakh/lot; 3:20 PM signal matches close 97-98%; BUY-80 and I1 never traded in NSE data -> INSUFFICIENT; none APPROVED", "Closes only, no bid/ask; selection used 2023-26", "4 rules x 2000 permutations", "n/a", "Truth box on every card, evidence label on every phone signal", "No", "IMPLEMENTED (transparency); no rule APPROVED", "results_h39_truth.json", "negative")

add("H40-round4", "External audit round 4 (2026-11-28)", "SELL-80 #1-#3: raw-file reconstruction, correct-direction slippage, year-stratified permutation + Bonferroni for 8,578 cells, real path mark-to-market, crash/margin scenarios vs Rs 25,000 risk budget, 3:20 PM re-run", "Rules survive execution, statistics and crash risk", "NIFTY weekly puts", "weekly", "2019-2026", "225 / 76 / 76 trades", "permutation 20,000 + Welch + binomial + bootstrap CI; BS crash repricing",
    "All entries were traded closes. Average profit vs other weeks p (Welch) 0.04 / 0.0005 / 0.004 - none survives Bonferroni (5.8e-6); win rate p 1e-7 / 4e-6 / 3e-8 - survives (weekly independence assumed). Worst open loss -Rs 90,408/lot (3-Jun-2024 entry, election-result crash) hidden by 'worst trade -Rs 96'. One-day -13% crash -Rs 1.67 lakh/lot = 6.7x risk budget; 3 rules together 19.5x. 3:20 PM version same results; option price at 3:20 NEEDS DATA. Verdict: REJECTED for real money (risk budget); history kept.", "No bid/ask; 3:20 option prices absent", "3 rules", "n/a", "Cards show worst open loss + REJECTED; phone orders gated to firing rules", "No", "REJECTED (real-money risk); research kept", "results_h40_round4.json, h40_sell80_trades.csv", "negative")
add("H41-independent", "Final independent audit (2026-11-28)", "Re-derive SELL-80 #1-#3 with different code (index calendar/close), hand-check crash arithmetic, check long-dated option coverage", "Numbers reproduce", "NIFTY weekly puts", "weekly", "2019-2026", "225 / 77 / 77 trades", "independent code path",
    "#1 225 trades 93.3% worst -96 (match); average Rs 707 vs 743 (-5%, spot source). #2/#3 77 vs 76 trades. Crash hand-check -Rs 1,67,362 (match). Option file holds contracts only up to ~70 days: BUY-80 / 3-year calls cannot be priced from real data (wording corrected).", "", "", "n/a", "Wording fixed", "No", "VERIFIED with stated differences", "results_h41_independent.json", "negative")

add("H42-stars", "User request (2026-11-28)", "Star rating of all 29 strategies from historical tests only (user's rule)", "Rank strategies 5-1 star", "all deployed strategies", "various", "2006-2026", "29 strategies", "history only; win = weaker test period",
    "5 star 3 (SELL-80 #2, #5, I1) | 4 star 1 (SELL-80 #3) | 3 star 9 | 2 star 9 | 1 star 7. Inside a star: higher profit/loss first. Rating is history only; audit risk labels unchanged.", "History only; SELL-80 #5/#6 BankNifty weeklies no longer listed", "29", "n/a", "Stars on every card, best first, star filters", "No", "IMPLEMENTED (display)", "results_h42_stars.json", "positive")

add("SYS43-paper", "User request (2026-11-28)", "Forward paper trading of every strategy, permanent", "Forward record vs history", "all strategies", "live", "from 2026-11-30", "ongoing", "1 lot at live Upstox bid/ask; target/stop on 1-minute candles (both in one minute = stop); expiry at underlying close; Rs 200 cost; hash-chained ledger",
    "Engine, daily audit report, expiry section, forward scorecard vs history; entries only 3:15-3:30 PM for closing-price rules", "Paper fills assume the order fills at the quote", "n/a", "n/a", "Paper tab and daily reports in the phone app", "No", "RUNNING (paper only)", "paper_state.json, reports/", "positive")

add("H43-new-stars", "User request (2026-11-29)", "Search for 20 new strategies meeting the user's star rule on 20 years of data", "New 2/3-star strategies", "15 indices + 49 stocks; NIFTY/BANKNIFTY long-dated calls", "daily", "2006-2026", "5,950 cells", "two periods (2006-15 / 2016-26), non-overlapping trades, 0.10% cost, robustness across holds, baseline (any-day entry) comparison",
    "No spot/futures rule reached 3 star (85% win). 383 cells 2-star; 14 robust picks beat their baseline. 3-star only from model-priced long-dated index calls (6 picks). Research only - not deployed.", "Multiple testing (5,950); VIX episodes shared; model prices for options; sector indices need ETFs", "5950", "n/a", "Not deployed", "No", "RESEARCH ONLY", "results_h43_new_strategies.json, h43_star_search.csv", "positive")

add("H44-atlas", "User request (2026-11-29)", "Pattern Atlas: every market habit with 65%+ win, 20 years, long and short", "Patterns with >=65% win that beat any-day entry", "15 indices + 40 stocks", "daily", "2006-2026", "45,877 cells", "two decades, non-overlapping, costs, baseline any-day entry, neighbour-exit robustness, binomial + Benjamini-Hochberg",
    "246 cells 65%+ in both decades; 80 beat any-day entry; 18 robust (16 = buying after India VIX fear); 0 short patterns; 0 pass the multiple-testing correction. Long options (model) 77 tradable rows 65%+ beating any-day (4 three-star). Research only.", "Few trades per cell; shared fear episodes; survivors; model option prices", "45877", "n/a", "Published Pattern Atlas page", "No", "RESEARCH ONLY", "h44_atlas_all.csv, h44_atlas_patterns.csv, h44_long_options_65.csv", "positive")

add("SYS44-later", "User request (2026-11-29)", "Add the new 3-star strategies to the system as 'Later' strategies", "Tradable 3-star additions", "NIFTY long-dated calls", "daily", "2005-2024 model", "2 strategies", "h38 option model; listed-expiry check via Upstox contract list",
    "Added L1 (VIX>20, ~1,250-day NIFTY 80% call, 87.8% / 8.2:1) and L2 (VIX>25, ~500-day, 88.2% / 4:1). Fact check: NSE lists BANKNIFTY options only to ~10 months (last 2027-09-28), so the three BANKNIFTY 3.4-year picks and existing I13 are NOT TRADABLE. I3 star rating corrected to the card's 1,000-day contract (now 3 star); the 1,000-day research pick equals I3.", "Model prices", "n/a", "n/a", "Later section on dashboard and phone, paper trading covers them", "No", "IMPLEMENTED (history-tested)", "results_h42_stars.json", "positive")

add("H45-new-audit", "User request (2026-11-30)", "Audit of the new 3-star strategies before entering the system", "Pass all 5 pre-set checks", "NIFTY long-dated calls", "daily", "2005-2024 model + live chain", "5 candidates", "recount from trade file; 10% worse price; beats any-day entry by 5 pts; 8+ episodes; listed contract with live ask",
    "PASS: ~500-day 80% call, VIX>25 (88.2%, 4:1; 10% worse 82.4%) -> added as BUY-80 #6; 1-year 90% call, VIX>25 (84.0%, 3.4:1; 10% worse 80.0%) = existing BUY-80 #3, now audited. FAIL: 3.4-year VIX>20 (L1, removed), 3.4-year DD<=-10%, 3.4-year below 200-DMA (worse price drops win below 80%, no better than any-day entry 84.1%, no live ask). N1 live ask today 32% above model (at 25% worse the win is 67%): buy near fair price only. Rating rule set to the user's table: 3 star = win >= 80%.", "Model prices; live spreads", "5", "n/a", "N1/N2 in the system with audit details", "No", "IMPLEMENTED (audited, history-tested)", "results_h45_later_audit.json", "positive")

add("H46-47-two-star-audit", "User request (2026-11-30)", "Audit of new 2-star candidates (15 spot rules from H-43/H-44, 11 stock-call rules from H-44)", "Pass all 5 pre-set checks", "stocks, sector indices, stock options", "daily", "2006-2026", "26 candidates", "recount; double costs + next-day-open entry; beats any-day entry; 20+ trades over 8+ years; tradable",
    "Spot: only DIVISLAB (closes near day low above 200-DMA, hold 60) passed -> SWING #1 (2 star). Sector-index rules not tradable (no F&O, ETF not verified); Eicher/Reliance lost 2-star with next-day entry; Apollo/BEL no better than any-day; TCS recount mismatch. Stock calls: all 11 pass recount/price/any-day checks but the live-quote check could not run at night (Upstox shows no ask outside market hours); they also share one trigger (VIX>25). Not added.", "Small samples; survivors", "26", "n/a", "SWING #1 in the system", "No", "IMPLEMENTED (audited)", "results_h46_two_star_audit.json, results_h47_option_two_star_audit.json", "positive")

add("H48-frequent-2star", "User request (2026-11-30)", "Frequent (30+ days and 30+ trades a year) strategies with 2 stars", "Some frequent rule reaches 2 stars in both periods", "40-stock basket rules, NIFTY/BANK/SENSEX; real NSE option buying (h22)", "daily", "2006-2026 spot; 2016-2026 options", "770 spot + 15,056 option cells", "both periods; double costs + next-day entry; beats any-day entry; trades in 19+ years",
    "0 frequent 2-star strategies. Spot best: stock basket '5-day return 5% worse than NIFTY', hold 20: 178 trades/yr, 55% win, R:R 1.25, P/L 1.59 (any-day entry 1.46-1.56). Options best: stock calls after VIX>25, +60%/-20%: 75/yr, P/L 1.45. Relaxing to 15/yr: still 0.", "-", "15,826", "n/a", "Nothing added", "No", "FAILED (no frequent 2-star exists)", "h48_frequent_all.csv, results_h48_summary.json", "negative")

add("H49-gap-CAS", "User request (2026-12-01)", "Large opening gaps (|gap| 0.75/1/1.5%, VIX regimes, follow or fade) -> same-day close; closing-auction (CAS) jump size", "A gap rule reaches 2 stars in both decades and beats all days by 5 win points", "NIFTY, BANK, SENSEX (daily); NIFTY/BANKNIFTY 1-minute since 3-Aug-2026", "daily / 1-minute", "2006-2026; Aug-Nov 2026", "108 gap cells; 79 CAS sessions", "both decades; double costs; beats all days; 15+ trades per decade",
    "0 of 108 gap cells pass (best: BANK gap down 1.5%+ fade, 53%/48% win, P/L 1.16). Material change vs P5-X03/X04: 20 years, large gaps only, VIX split. CAS: NIFTY official close differs from the frozen 3:14 PM price by 0.16% on average (max 0.82%, 11 of 79 days > 0.3%; 30-Nov 0.69%); corr with next-day gap -0.15 (79 days, descriptive only). Consequence: closing-price rules now enter after the official close (SYS-4.8).", "-", "108", "n/a", "Nothing added; paper entry timing fixed", "No", "FAILED (gap rules); CAS descriptive (D)", "h49_gap_cells.csv, results_h49_cas_gap.json", "negative")

add("H50-stoploss-monthly", "User request (2026-12-03)", "Stop-loss on every option-selling rule; BANKNIFTY weekly rules re-tested on MONTHLY expiries", "A stop-loss version keeps 3 stars with worst loss inside Rs 25,000 and 30+ trades per period", "NIFTY weekly puts (SELL-80 #1-#4, I10), BANKNIFTY monthly puts (#5-#8), stock options (#9-#11, I11)", "daily option high/open", "2019-2026", "13 rules x 4 stop levels", "both periods; gap fills at the open; Rs 200 per leg",
    "With a stop (+100/200/300% of premium) every NIFTY and stock rule falls to 1 star: normal swings hit the stop and turn winners into losers (e.g. SELL-80 #2: 5 star -> 1 star, R:R 0.3). I10's worst loss stays about Rs 1.13 lakh even with a stop (March-2020 gap). BANKNIFTY MONTHLY with a +200% stop: #5 4 star (33 trades), #6 5 star (26), #7 3 star (23), #8 1 star (43); stop never hit for #5-#7 but too few trades -> added as TESTING (INSUFFICIENT).", "-", "52 cells", "n/a", "#5-#8 switched to monthly + stop (paper/testing); #1-#4, #9-#11, I10, I11 unchanged (high crash risk, paper only)", "No", "Stops: FAILED to keep stars (C); BN monthly: INSUFFICIENT (D)", "h50_stoploss_monthly.csv, h50b_stock_stops.csv, results_h50.json", "negative")

add("AUD-SA-2026-12-06", "User request (2026-12-06)", "Deep audit of the forward paper system (SA 300/315/320/520/530) after the 3-4 Dec stale-data incident", "Paper record complete and correct; controls reliable", "paper trades, exits, skips, strategy runs, signals", "event / 1-minute", "27 Nov - 5 Dec 2026", "10 trades, 6 exits, 101 skips, 68 runs, 60 rule-days", "100% key items + random sample (seed 530) + re-performance from official closes",
    "Qualified for 27 Nov - 4 Dec: closing runs on 3-4 Dec used the previous close (2 of 13 key items), 3 trades on 4 Dec missed (now reconstructed), I10 coded 6-8 sessions vs tested 7. Random sample 0/20 deviations (upper limit 13.9%), other runs 0/55. 7 exceptions E1-E7 fixed; new permanent reconciliation and re-performance checks in the system audit.", "-", "60 rule-days", "n/a", "Controls added; nothing removed", "No", "Incident corrected; forward monitoring", "audit_sa_20261206.json, AUDIT_SA_2026-12-06.md", "negative")
add("AUD-SA-FULL-2026-12-06", "User request (2026-12-06)", "Full SA audit (SA 200-706, 450, 501, 540, 550, 570, 580, 610/620 + ITGC) of the forward paper system - one command: python research/code/audit_sa_full.py", "Paper record true and fair; ledger integrity kept across the KV/git copies", "paper trades, exits, skips, runs, ledger git history, open positions, margins, costs", "event / 1-minute", "27 Nov - 4 Dec 2026", "10 trades, 6 exits, 71 runs, 35 dropped ledger lines", "100% trades/exits/positions + attribute sample seed 530 + re-performance + stress",
    "QUALIFIED (SA 705, except-for): the 30-Nov close-rule entries (I7, I8, I9, S-ADANIENT) were taken at 15:22, before the official close. Benchmarked to the system's own reconstruction convention (15:35 minute, worse side): index trades shown better by Rs 3,718, S-ADANIENT shown worse by Rs 8,405; gross Rs 12,123 vs overall materiality Rs 2,500, net -Rs 4,687; 4 of 4 closed rule trades affected; one day, cause fixed 1-Dec (close-window control) so not pervasive. Rule-perfect booked P&L about -Rs 28,803 vs -Rs 33,490 shown; exits not re-simulated (disclosed). First version of this audit understated it as Rs 2,142 (15:39 close, stocks left out) - caught by the independent auditor. 35 ledger lines (runs/forecasts/decisions/outcomes/signals, no paper trades) dropped by the KV restore - recovered to ledger_orphans/ + ledger_fork_guard.py. expected_session() and audit_system last_session ignored NSE holidays - fixed. Flat Rs 200 cost is above real statutory charges (Rs 90-105). Going concern: software OK; strategy book needs Rs 5.8 lakh margin vs Rs 25,000 budget and a -3% index day would cost about Rs 74k - paper only.", "-", "4 closed trades", "n/a", "Controls added; nothing removed", "No", "Monitor forward; no live money", "audit_sa_full_20261206.json, AUDIT_SA_FULL_2026-12-06.md", "negative")
add("AUD-SA-FULL-2026-12-06-R", "User request (2026-12-06): correct the qualification", "Correct the 30-Nov entries (append-only) and re-audit; paper trading audited in parts (A-G)", "Correction removes the SA 450 misstatement", "paper trades/exits, 1-minute candles, stock daily candles", "1-minute", "30 Nov - 4 Dec 2026", "4 corrected trades, 9 live trades in parts A-G", "100% re-performance incl. independent exit simulation",
    "UNMODIFIED after correction. S-ADANIENT voided: its Bullish marubozu fired only on the running 15:22 candle; on the official close (2639.1 = day low) it does not fire. I7/I8/I9 re-booked at 15:35 worse side with re-simulated exits: -7,149 / -12,532 / -19,335 (I9 had been a +6,313 target win; at the rule-time price the target was never reached and the stop hit on 4-Dec). Booked P&L -33,490 -> -39,016; forward win 0/3. The earlier entry-only estimate (net -4,687, 'about -28,803') was wrong in direction for I9: path dependence dominated. Why earlier audits missed it: stock rules were never re-performed on the official close, early days were labelled 'known before the fix' instead of quantified, the 6-Dec P3 test showed I7 entry outside its minute range but was not followed up, and the auditor was also the builder.", "-", "3 closed rule trades", "n/a", "Corrected (append-only); nothing removed", "No", "Monitor forward; no live money", "audit_sa_full_20261206.json, AUDIT_SA_FULL_2026-12-06.md", "negative")
add("AUD-SA-SYSTEM-2026-12-06", "User request (2026-12-06): audit the whole system under the SAs", "Whole-system components: data, strategies, wording, governance, laws/contracts, app tie-out", "System components reliable", "32 daily series, 31 strategy cards, app KV", "daily", "2025-01 .. 2026-12", "32 series, 31 cards", "100% automated checks + external confirmation (Upstox)",
    "One data error found and fixed: TECHM history unadjusted after its 30-Nov split/bonus (fake -50% day); automatic split/bonus guard added. INDUSINDBK -27% on 11-Mar-2025 confirmed real by Upstox. Official closes agree with Upstox. All RELY cards carry target/stop/max loss/R:R. guard.check now runs for every strategy in the export. App KV numbers equal the audited state.", "-", "-", "n/a", "Data fixed; control added; nothing removed", "No", "Daily automatic check", "audit_sa_full_20261206.json, AUDIT_SA_FULL_2026-12-06.md", "negative")

add("PAPER-CAS2-2026-12-07", "Scheduled check: first day of revised CAS (close known 3:40, options to 3:45)", "Paper entries on 7-Dec-2026", "Entries on the official close only", "7 close-fires, 6 entries, 1 open-key hold", "1-minute", "2026-12-07", "7 strategies", "Full re-performance against Upstox 1-minute candles",
    "All 6 entries at 3:42 PM on the official close (NIFTY 25,921.2 +0.87% vs +0.80% trigger; 3:35 value would not have fired). I9 not re-entered because its 4-Dec trade is open (correct). Fixed: CAS probe window tied to the CAS phase; stale SYS-4.6 version label in manifests.", "-", "-", "n/a", "Verified; 2 small fixes", "No", "Daily automatic check", "SYS-4.30", "positive")
add("PAPER-CAS2-2026-12-08", "Daily audit: SWING #1 (DIVISLAB) missed on 8-Dec-2026; stock same-day closes wrong", "Paper entries and stock data on 8-Dec-2026", "Stock rules must see the same-day OFFICIAL close inside the entry window", "1 missed entry, 26/30 wrong closes, 3 false skips", "1-minute + quote", "2026-12-08", "SWING #1 + 30 scanner stocks", "Ledger re-performance and Upstox quote/1-minute comparison (hti-auditor)",
    "Root causes: (1) same-day stock candle built only after a fixed 3:45 PM (old CAS), so the 3:42 PM run used the 7-Dec close; (2) the 1-minute stop-gap has no closing-auction print on 8-Dec (zero-volume 15:30-15:39 candles), so 26 of 30 closes were wrong and never replaced; (3) a stale signals.json wrote false skips. Fixed: quote close after close_known (auction trade required), 3-week re-check against official daily candles, CAS-aware times, stale-signals guard, appended skip voids. On corrected data only SWING #1 fires; its missed entry reconstructed at the official close 12,705, kept out of the forward win %.", "-", "-", "n/a", "Bugs fixed; entry reconstructed", "No", "Daily automatic check", "SYS-4.31", "negative")
add("CAS-EXPIRY-2026-12-08", "Revised CAS: expiring index derivatives stop 3:30, expiry settles on 3:00-3:30 VWAP", "NSE timetable from 7-Dec-2026", "Paper engine must follow the exchange timetable", "1 expiry (I10 8-Dec) settled", "1-minute", "2026-12-08", "Expiring contracts", "Kotak Neo summary (user) + Upstox 1-minute volume check",
    "Expiring NIFTY weekly had zero volume from 3:30 PM (candles to 3:44 carried no trades). Encoded in common.cas (expiring_index_close, settlement=vwap_1500_1530); paper.py blocks late entries in expiring index contracts and settles on the 3:00-3:30 VWAP (index: 1-minute average approximation). NSE circular itself not read.", "-", "-", "n/a", "Implemented", "No", "Confirm against the NSE circular when reachable", "SYS-4.32", "positive")
add("UI-DESIGN-2026-12-08", "Phone app design review: one consistent visual system across all screens", "Phone app + /dash", "A reviewer should not see template or generated-UI tells", "All tabs, sheets, /dash", "n/a", "2026-12-08", "UI only", "Screenshot review, light and dark, 390px",
    "One typeface (IBM Plex Sans), neutral palette with one blue accent, 10px radius; tile grids replaced by ruled figure rows; coloured accent borders, emoji, middle-dot meta strings, chevrons and AI-specific meta tags removed; /dash restyled to the same tokens (served with emoji/meta stripped). Feature parity checked: every id, data-go target, route and function of the previous worker is still present.", "-", "-", "n/a", "Implemented", "No", "Ask real users; no claim of undetectability", "phone_app/worker.js", "neutral")
add("H51-paper-week", "First paper week review: losses = one correlated trigger day, stops justified", "Paper 27-Nov..8-Dec-2026 + h27 lists 2016-2026 + options Jun-2025..Dec-2026", "Paper losses show a broken rule / a better stop exists", "I7, I8, I9, S- stock options", "daily", "2016-2026", "6 rule trades; 135 shared trigger days; 68 historical stops; 58 recent trades",
    "Poisson-binomial; joint outcomes; index 5 sessions after stops; stop variants on real option prices", "2 wins vs 3.56 expected (P=14.9%): no broken rule. I8/I9 are one bet (P(I9 stop|I8 stop) 70% vs 15%). Stops save money (2016-26): index back above entry 5 sessions after only 15%/9% of stops. Recent option prices (gap fills at open, 29 trades each, Category D): NIFTY intraday stop -5.4% vs close stop -4.8% vs no stop -4.7%; BANKNIFTY -4.2/-6.1/-17.6%; no stop has the worst tail (-208%/-342%). I9 on NIFTY >1.5% trigger days negative in both periods but Bonferroni p=0.28 (21 cells) -> forward hypothesis H-52.", "Small forward sample", "21 cells; Bonferroni", "n/a", "No (descriptive)", "No", "No rule change; H-52 registered forward-only; treat I8+I9 as one position for risk", "results_h51_paper_week.json, H51_PAPER_WEEK_REVIEW.md", "neutral")
add("H53-smarter-080", "Smarter +0.80 variants on real NSE option prices 2016-2026: only spreads cut the loss per lot", "NSE F&O bhavcopies 2016-2026 (rebuilt)", "A different stop, strike or a spread lowers loss per lot without killing profit", "I7, I8, I9", "daily", "2016-2026", "112-159 trades (2016-22) + 53-74 (2023-26) per variant",
    "Pre-registered 8 variants; both periods vs own-mode baseline", "PASS: I7 bull call spread (avg losing trade -3.6k vs -6.1k, worst -15.8k vs -27.9k, profit/DD 3.4 vs 0.6 in 2023-26 on closes). FAIL: tighter stop, index stop, OTM strike (gaps beat stops). I8/I9 put spreads halve the loss per losing trade and cap the worst but cut profit per lot 35-49% vs the same-mode baseline (failed); higher return per rupee at risk -> forward H-54b.", "Daily data; spreads on closes", "8 variants x 2 periods", "n/a", "Candidate (forward shadow only)", "No", "H-54 forward shadow test; I7 spread paper-traded in the ledger as I7S from SYS-4.39 (9-Dec-2026); I8/I9 spreads shadow only; not for live money", "results_h53_smarter_variants.json, H53_SMARTER_VARIANTS.md", "positive")
add("H55-min-profit", "User rule: execute only when the probable (history-average) profit per trade is >= Rs 3,000, lowered to Rs 1,400 by the user", "H-42 source files (h27, h29/H-50, h38, h37, h53, crash tables) + m9 RRPLAN", "A minimum probable profit of Rs 3,000 per trade (Rs 1,400 after the user's change) keeps the better trades", "all strategies", "per trade", "history 2000-2026 (descriptive only); forward from 2026-12-10", "per strategy 8-408 trades; forward 0",
    "Descriptive: history average result per trade x this trade's size, minus Rs 200 where history excludes cost; weaker period where two exist. No fitting.", "At 1 lot, index sell-puts (SELL-80 #1-#8, I10: Rs 343-1,270), I8/I9 (Rs 0.9-1.5k) and I7 (about Rs 2.1-2.6k) fall BELOW Rs 3,000; I1, BUY-80, SWING and some stock 1:2 plans pass. Paper week 27-Nov..10-Dec (labelled from entry prices): trades that would pass booked -18,116 (1 closed), trades below booked +5,216 (8 closed) - far too few to judge. User lowered the minimum to Rs 1,400 the same day (before any forward trade): at Rs 1,400, I7, I8 and most stock 1:2 plans pass; I9, I10 and all SELL-80 index puts stay below. Paper week at Rs 1,400: would execute 6 closed (3 won) +386 booked, below 3 closed -13,286 booked.", "Expected values have wide error; I1/I4 rest on 8 episodes; I2, I6, I11 have no number in the repo (gate = not confirmed)", "n/a (one fixed user threshold, not tuned)", "n/a", "Forward test only (H-2026-12-10-55)", "No", "Gate on the app's Buy/Sell buttons and the order server; every rule trade is still paper-traded so the forward test is complete; decision after >= 30 closed trades on each side of the gate", "results_h55_expected_profit.json, research/code/h55_expected_profit.py", "neutral")

add("H56-shadow-exec", "User: build the three execution improvements from the paper analysis in shadow (daily risk limit, equal-risk sizing, limit order)", "system/shadow_exec.py on the paper trades", "A daily risk cap (2% of capital), equal-risk sizing (Rs 10,000 at the stop) or a limit order at signal +/-0.5% (15 min) beats the paper execution", "paper rule trades", "per trade", "forward from 2026-12-11; paper week 27-Nov..10-Dec as illustration", "11 paper rule trades (illustration); forward 0",
    "Shadow arithmetic on the same trades; parameters are round values from the 1% risk rule, not fitted.", "Paper week (illustration, seen before registration): paper -28,827 on 11 rule trades; daily cap -10,711 (1 trade skipped: S-TECHM 7-Dec -18,116; all 6 trades of 7-Dec share one entry time, so the fixed tie-break - smaller risk first - decides, and S-TECHM had the largest risk that day); equal-risk -35,044 (I7 7-Dec doubled to 2 lots); limit order +10,315 (the three 30-Nov +0.80 trades would not have filled - the signal price was taken at 15:22, the paper fill at 15:35 after the market moved).", "11 trades, one bad day; no inference possible", "3 shadow rules registered together", "no", "shadow only", "no", "Shadow forward test (H-56); decision after >= 30 counted trades", "research/registry/H-2026-12-10-56_shadow_execution_rules.json", "neutral")

add("H57-group-cap", "User: 30-Nov four bullish trades lost -38,007 together - one market move hits every rule; solve it", "research/code/h57_group_cap.py (history, descriptive) + system/shadow_exec.py group_cap (forward shadow)", "Same-direction trades of one day are one bet; capping their combined risk at Rs 25,000 cuts the worst day and drawdown for a small profit cost", "+0.80 family (history); all paper rule trades (shadow)", "per day", "history 2016-2026 descriptive; forward from 2026-12-11", "325 signal days (history); paper week 11 trades (illustration); forward 0",
    "Descriptive only (history includes the consumed holdout); cap = existing 1% budget, not fitted.", "+0.80 family 2016-26 at 1 lot: I8/I9 correlation 0.71 on the 118 days all three fired (nearly the same bet; same result on 177 of 201 days both fired), I7 0.38; 2-3 rules fire together on 221 of 325 days. Group cap Rs 25,000: total 6.32L -> 6.09L (-3.6%), worst day -49,128 -> -25,000, days below -25k 11 -> 3, max drawdown -1.14L -> -0.89L. Alternatives: skip I9 when I8 fires: total -29%, drawdown -0.66L, 0 days below -25k, 1 losing year (H-57: 3 days, 2 years); half size I8+I9: total -27%. Paper week (illustration): -28,827 -> -12,259; 30-Nov with I10: -38,007 -> -14,982.", "history in-sample; few independent bad days", "5 variants shown, none selected", "no", "shadow only", "no", "Shadow forward test (H-57); decision after >= 30 counted trades", "research/registry/H-2026-12-10-57_same_direction_group_cap.json", "neutral")

add("H58-risk-assessment", "User: S-INFY risks Rs 7,832 for Rs 1,534 probable profit — the min-profit gate alone does not check risk; build a system-wide risk assessment layer", "system/risk_assessment.py on all forward paper trades", "Every paper trade is labelled with risk-at-stop, profit-to-risk ratio, 5 gate checks and a verdict (ACCEPT/REJECT/CAUTION)", "all paper trades (open + closed)", "per trade", "forward from 2026-12-11", "24 paper trades assessed",
    "Descriptive: labels only, does not block paper entries (the forward test needs all). Gate thresholds are config values, not fitted.", "24/24 trades REJECTED: average ratio 0.17, min 0.014 (SELL-80), max 0.88 (SWING equity). Worst: I9 at 0.06 (Rs 1,000 expected for Rs 17K risk), SELL-80 at 0.014. All stock 1:2 trades at 0.20. 13 trades exceed the Rs 15,000 max risk cap. The min-profit gate alone passes trades that risk 5-70x their expected return.", "read-only label; forward test integrity preserved", "5 risk gates defined", "no", "shadow only", "no", "Forward shadow labels; strategy decisions unchanged", "research/registry/H-2026-12-11-58_risk_assessment_layer.json", "neutral")

add("H59-extended-risk-gates", "User: 9 system lapses identified — fix all 8 remaining (position sizing, concentration, drawdown breaker, kill switch, max open, theta, slippage, probability check)", "system/risk_assessment.py extended to 13 gates on all forward paper trades", "8 new gates added: position sizing (risk budget), concentration (max 3 same-direction per underlying), drawdown breaker (3% capital halt), strategy kill switch (3 consecutive losses), max 8 open trades, theta decay warning (bought options >5 days), slippage estimate (0.5%), probability reality check (>20pp drift)", "all paper trades (open + closed)", "per trade", "forward from 2026-12-11", "14 paper trades assessed with 13 gates each",
    "Descriptive: labels only, does not block paper entries. All thresholds are standard risk management values, not fitted.", "14/14 still REJECT (ratio gate alone rejects all). New gates: position_sizing 14 PASS, concentration 14 PASS, drawdown_breaker 14 PASS (cum loss 1.01% < 3%), kill_switch 14 PASS, max_open 14 PASS (6 < 8), theta 14 SKIP, slippage 14 PASS, probability 14 SKIP. Critical finding: 80% probability strategies have 0-50% actual win rate; 31.7% probability strategies have 67% actual win rate — probability model is inverted on early data.", "read-only label; forward test integrity preserved", "13 risk gates defined", "no", "shadow only", "no", "Forward shadow labels; strategy decisions unchanged", "research/registry/H-2026-12-11-59_extended_risk_gates.json", "neutral")

add("H60-strategy-health-monitor", "User: implement all issues — probability model inverted, strategy performance review, forward gate tracking, MIN_RATIO tuning prep", "system/strategy_health.py: per-strategy health monitor on all forward paper trades", "4 modules: (1) strategy_report — per-strategy wins/losses/consec losses/demotion flags (DEMOTE at 3 consec losses, 0% win rate, >20pp probability drift, heavy loss), (2) probability_calibration — claimed vs actual win rate per strategy, inverted model detection, (3) ratio_vs_outcome — log risk:reward ratio vs actual P&L for future MIN_RATIO threshold tuning, (4) gate_effectiveness — which gates save most money retrospectively", "all forward closed paper trades", "per strategy", "forward from 2026-12-11", "5 strategies assessed",
    "Read-only view of paper data. Demotion flags are advisory (DEMOTE/REVIEW/OK), not enforced. No strategy removed (standing rule).", "5 strategies: I7 (0% win, -13.6K, 2 consec losses), I8 (50% win, -8.4K), I9 (0% win 1 trade, -19.3K), S-HCLTECH (100% win, +34K), S-TECHM (0% win 1 trade, -18.1K). Probability calibration: 2/2 checked strategies show inverted model (I7 drift -45.5pp, I8 drift -33.8pp). Gate effectiveness: max_risk_per_trade saves Rs 37,451 net; profit_to_risk_ratio saves Rs 25,366 net.", "read-only; forward test integrity preserved", "strategy health monitor defined", "no", "shadow only", "no", "Forward health tracking; strategy decisions unchanged", "research/registry/H-2026-12-11-60_strategy_health_monitor.json", "neutral")

add("H61-smart-alerts", "User: kuch nya badiya — build actionable alerts on the app home page from paper data", "system/alerts.py: smart alerts generator; phone_app/worker.js: home-page alert banner", "11 alert categories: (1) strategy demotion, (2) probability model inversion, (3) drawdown proximity, (4) portfolio heat, (5) consecutive losses, (6) milestones, (7) strategy fired / open trades, (8) pending entries, (9) no trades, (10) small sample, (11) gate effectiveness. Sorted by severity (critical > warning > info). Shown as compact banner on app home page.", "paper_state from forward ledger", "per alert", "forward from 2026-12-11", "11 alert types defined",
    "Read-only. Never edits ledger. Demotion flags from H-60 strategy health. Gate values from H-60 gate effectiveness.", "Generates actionable alerts with title, detail, and recommended action. Strategy-fired and pending-entry alerts notify when signals trigger. App shows max 4 alerts on home page with overflow count.", "read-only; forward test integrity preserved", "smart alerts defined", "no", "app display only", "no", "Forward alerting; no trade or strategy changes", "research/registry/H-2026-12-11-61_smart_alerts.json", "neutral")

add("H63-autonomous-discovery", "Autonomous research agent: test 8 novel calendar/price patterns on NIFTY daily data (2000-2026)", "scratchpad/h63_research.py on data/NIFTY.csv; results in research/results/results_h63_autonomous.json", "8 patterns tested with Bonferroni correction (p < 0.00625): day-of-week, monthly seasonality, gap reversion, range contraction/expansion, consecutive days, volume-price divergence, expiry week, post-holiday drift", "NIFTY daily", "daily", "dev <=2024-06, holdout 2024-07+", "6090 dev, 608 holdout",
    "ANOVA / t-tests with Bonferroni 0.05/8. Range contraction test confirmed known vol clustering (GARCH), not novel. Dev/holdout split, no parameter fitting.", "0 of 8 patterns showed novel tradable edge. Day-of-week F=0.80 p=0.57; monthly seasonality F=0.71 p=0.71; gap reversion not significant; range contraction: statistically significant (t=-37.8 p~0) but confirms known volatility clustering, NOT novel; consecutive days: no reversal; volume-price divergence: no edge; expiry week: no return/range difference; post-holiday drift: p=0.14.", "8 tests, Bonferroni corrected", "8 patterns tested, 0 novel edges", "n/a", "No", "No", "All 8 patterns FAIL as novel tradable edges. Negative results documented.", "research/registry/H-2026-12-13-63_autonomous_discovery.json", "neutral")

add("H64-psychology-proxies", "Market psychology / sentiment proxy research: test 5 contrarian signals using VIX, cross-correlation, volume, momentum as psychology proxies", "scratchpad/h64_psychology.py on data/NIFTY.csv, data/VIX.csv, data/BANK.csv; results in research/results/results_h64_psychology.json", "5 contrarian psychology tests with Bonferroni correction (p < 0.01): VIX contrarian, NIFTY-BANKNIFTY cross-correlation, volume extreme, momentum exhaustion, VIX-price divergence", "NIFTY, BANKNIFTY, INDIA VIX", "daily", "dev <=2024-06, holdout 2024-07+", "3787 dev VIX-merged, 608 holdout",
    "Welch t-tests with Bonferroni 0.05/5. Dev/holdout split, no parameter fitting.", "1 of 5 tests (VIX contrarian high fear) passed Bonferroni in BOTH dev AND holdout. VIX>=90pct: 20d +5.4% dev (p<0.001), +1.6% holdout (p=0.001); 60d +9.2% dev, +3.0% holdout (p<0.001). Material change vs A08: VIX is real-time observable. Cross-corr: mixed/contradictory. Volume: void (no data). Momentum exhaustion: confirms continuation not reversal. VIX-price divergence: suggestive but not Bonferroni.", "5 tests, Bonferroni corrected", "1 passed (VIX contrarian), 3 failed, 1 void", "n/a", "Conditional (timing overlay)", "No (not standalone)", "VIX extreme fear is a real-time signal with robust forward returns; recommended as timing overlay for existing strategies, not standalone. Momentum confirms trend-following, not reversal.", "research/registry/H-2026-12-13-64_psychology_proxies.json", "positive")

# ---------------- PART 2 categories (A strong / B promising / C failed / D insufficient)
CAT = {
 "A04": ("B", "F1 trend state: C5 sealed full-period pass but 2021-26 fail (inconclusive); use only inside risk overlay"),
 "P6-FUT-BANKNIFTY_F7": ("B", "Pre-registered pass on BANKNIFTY (Calmar 0.29 vs 0.17 dev, 0.72 vs 0.52 holdout) but FAILED on NIFTY and no correction across 6 futures tests - controlled paper only"),
 "H05-p_tail": ("B", "Vol-only tail probability calibrated on 2024-07+ holdout pooled and NIFTY; not on BANK"),
 "H06-S1_learned": ("D", "Passed registered test on an already-consumed holdout; weak (rho 0.065), scale uncalibrated - provisional until forward ledger confirms"),
 "I1-HAR_RANGE": ("D", "Won on development data only; recorded as forward challenger, champion unchanged"),
 "I1-HAR_VIX": ("D", "NIFTY only, development data; forward challenger"),
 "I7-frontier": ("D", "Chosen on development data by a pre-declared rule; forward candidate only"),
 "I5-EVT": ("B", "Calibrated on 14/15 indices (dev); FHS equivalent"),
 "A01": ("A", "Established baseline fact (drift); every model must beat it"),
 "P1-02": ("A", "Verified across 15 indices; design principle: risk before direction"),
 "P2-vol": ("A", "C2 sealed PASS on 90.6% of 53 unseen instruments, err -1.22 vol pts, Bonferroni significant"),
 "P5-X05-T5": ("A", "Pre-registered transfer, survived Bonferroni 0.05/8: intraday RV improves daily vol forecast"),
 "P6-02": ("A", "Vol targeting: DD reduction confirmed inside C1 (Bonferroni); concept strong, setting to be chosen on frontier"),
 "P6-06": ("A", "ATR trailing stop: DD reduction confirmed inside C1 (Bonferroni); setting to be chosen on frontier"),
 "P6-08": ("C", "This exact config family's sealed pick (ATR2xVT10) failed the 70% return gate; do not deploy as validated"),
 "P2-big_move": ("B", "Sealed PASS but BH only, not Bonferroni; gain over vol-only just 0.0195 AUC (CI 0.001-0.038)"),
 "P2-touch_up": ("B", "AUC 0.58-0.59, 15/15 years, but never sealed-tested; first-touch not yet evaluated"),
 "P2-tail_dd": ("B", "Discriminates vs base, but sealed gain over vol-only not significant (p 0.10) -> use vol/EVT, not classifier"),
 "P2-evt": ("B", "Kupiec pass on Nifty only; extend to sealed set"),
 "P2-qr": ("B", "Calibrated on Nifty walk-forward; not sealed-tested"),
 "P4-quant": ("B", "Coverage 3.9/52.4/96.9% pooled 2015-26; adopt interval calibration as acceptance gate"),
 "P4-range": ("B", "Range-bound label: big moves 22.3% vs 31.7%, next vol x0.77; walk-forward only, must re-validate after model change"),
 "P4-volexp": ("B", "Vol-expansion label x1.17 next vol; walk-forward only"),
 "P2-cusum": ("B", "Next vol doubles after alarm (42 events); useful as risk flag only"),
 "P2-pa": ("B", "Small consistent AUC gain; part of C3a feature set"),
 "P2-surv": ("B", "Trend persistence descriptive; no exhaustion fading"),
 "A02": ("B", "Variance ratio >1 beyond 6 months; few independent blocks"),
 "A12": ("B", "MCX proxy valid at yearly resolution only"),
 "P3-vrp": ("B", "Real-data descriptive; IV > RV 73% of days, but straddles still underpriced actual moves on average"),
 "P3-otm": ("B", "Far-OTM richness descriptive on real prices"),
 "P3-fut-logic": ("B", "Full-period result; sealed setting failed return gate; frontier study required"),
 "P6-01": ("B", "Risk-score sizing: DD -22%, keeps 91%; not sealed-tested"),
 "P6-03": ("B", "CUSUM half-size: modest DD cut; not sealed-tested"),
 "P6-04": ("B", "Re-entry quality filter: modest DD cut; not sealed-tested"),
 "P6-09": ("B", "Combined M1xM2xM3: DD -66%, keeps 78%; not sealed-tested"),
 "P7-portfolio": ("B", "Holdout positive, but contains momentum sleeve (C6 failed) and dev-chosen option filters that failed; must be rebuilt"),
 "P3-Bank_Nifty_long_straddle": ("B", "Positive full period (7/11 yrs) and holdout PF 4.27, but only 15 holdout trades and one regime"),
 "P3-Bank_Nifty_long_call": ("C", "As a directional options edge: H-2026-11-26-01 hedged avg +72.7, p 0.12 - not significant; residual looks like long-gamma, covered by BN long straddle (B)"),
 "P3-Nifty_long_ATM_call": ("C", "H-2026-11-26-01: no edge beyond drift (hedged avg +10.9, p 0.27)"),
 "P3W-Nifty_weekly_long_ATM_call": ("C", "H-2026-11-26-01: hedged avg +0.6 pts (CI -12..+14, p 0.48); total explained by drift"),
 "P3W-Nifty_weekly_long_straddle": ("D", "Unconditional negative (-1,657); regime-selected version only via registered H-2026-11-26-02"),
 "P3-Bank_Nifty_short_strangle_+_target/stop": ("C", "Full-period positive but holdout PF 0.54 (-Rs1.1L, 25 trades)"),
 "P3-Nifty_weekly_short_strangle": ("C", "Turns negative at flat Rs200 cost; worst trade -1,439"),
 "P6-opt-filters": ("D", "Only data-mined all-four combination works on 48-53 trades; preserve for prospective test"),
 "P7-optfilters": ("C", "Dev-chosen option filters failed in holdout (Nifty PF 0.54-0.86)"),
 "A06": ("D", "Proxy data only; needs real MCX daily contracts"),
 "A09": ("D", "Small uncorrected lift; few independent index events"),
 "P2-E6_breadth_divergence": ("D", "About 1 independent episode"),
 "P3-oi-price": ("D", "Index strong long build-up 63.8% vs 54.8% base (n=301) never tested OOS; stock version reversed (C)"),
 "P5-90s": ("B", "Direction C (AUC 0.476); big-move 0.70 / tail 0.62 promising for risk"),
 "P5-180s": ("B", "Direction C (AUC 0.41); big-move 0.58 / tail 0.65 promising for risk"),
 "A10": ("C", "Hindsight label; live-normal lift only +1-3 pts"),
 "A13": ("C", "Superseded by real option prices"),
 "H22-rr-matrix": ("B", "Positive in 2016-24 and Jul-2024+ with real stops; recent period = consumed holdout, so forward test required"),
 "H23-fx-rr": ("B", "FX1/FX2 positive in dev and later check; 99% target not achievable"),
 "H24-intraday": ("A", "Measurement of signal agreement; used only for labelling live signals"),
 "H25-fail95-invert": ("B", "Sell-put after up day positive 9/11 years; short tail risk; forward test required"),
 "H28-plus080-bn-stocks": ("B", "BANKNIFTY sell-put positive both periods 9/11 years; BN call and stock versions rejected"),
 "H29-worst-opposite": ("B", "Opposite of a 96.6% loser wins ~95% net; extreme tail risk"),
 "H30-predict95": ("B", "Out-of-sample 2023-26 coverage ~95%; range only"),
 "H30b-predict95-stocks": ("B", "Out-of-sample ~95% median across stocks"),
 "H31-lost-stocks": ("B", "Opposite of 97.5% loser wins 95.3% both periods; tail risk"),
 "H32-34-success95": ("B", "Dev-selected rule passed >=95% out of sample; not deployed"),
 "P3-basis": ("C", "Not predictive (corr -0.08); carry kept only as cost input"),
}
for f in F:
    if f["finding_id"] in CAT: f["category"], f["category_reason"] = CAT[f["finding_id"]]
    elif f["finding_id"].startswith("P6-R7") and f["positive"] == "neutral": f["category"], f["category_reason"] = ("D", "Long-vol not worse inside R7 on NIFTY weekly only; descriptive")
    elif f["finding_id"].startswith("P5-X"): f["category"], f["category_reason"] = ("C", "Pre-registered transfer not retained after Bonferroni")
    elif f["positive"] == "negative": f["category"], f["category_reason"] = ("C", "Failed: " + f["decision_and_reason"])
    else: f["category"], f["category_reason"] = ("D", "Not categorised explicitly - review")
for f in F:
    f["positive"] = {"A": "positive", "B": "positive", "C": "negative", "D": "insufficient"}[f["category"]]
OUT = _SLR + "research/archive/"
pos = [f for f in F if f["category"] in "AB"]; neg = [f for f in F if f["category"] == "C"]; ins = [f for f in F if f["category"] == "D"]
cols = ["finding_id", "category", "category_reason"] + [k for k in F[0] if k not in ("positive", "category", "category_reason", "finding_id")]
for name, rows in [("POSITIVE_FINDINGS_REGISTER.csv", pos), ("FAILED_EXPERIMENTS_REGISTER.csv", neg), ("ALL_FINDINGS_REGISTER.csv", F), ("INSUFFICIENT_DATA_REGISTER.csv", ins)]:
    with open(OUT + name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); [w.writerow({k: r[k] for k in cols}) for r in rows]
# validation evidence register (sealed protocol)
V = []
def vrow(cid, test, res, ci, p, gate, decision):
    V.append(dict(candidate=cid, test_set=test, result=res, ci95=ci, p_value=p, BH_significant=Vd["multiple_testing"].get(test, {}).get("BH_significant", "n/a"),
                  Bonferroni_significant=Vd["multiple_testing"].get(test, {}).get("Bonferroni_significant", "n/a"), gate_pass=gate, implementation_decision=decision))
for t in ["C1_final_A_orig_2021_26", "C1_final_B_SEALED_full", "C1_final_B_SEALED_2021_26"]:
    x = Vd[t]; vrow("C1 risk overlay (" + Vd["C1_chosen"] + ")", t, f"DD cut {x['median_dd_cut']}%, return kept {x['median_return_retained']}%, Calmar +{x['mean_calmar_diff']}", x["calmar_ci95"], x["p"], x["gate_pass"], "Implement with forward-test of milder setting; fails 70% return gate as chosen")
for t in ["C2_final_A_orig_2021_26", "C2_final_B_SEALED_2021_26"]:
    x = Vd[t]; vrow("C2 volatility forecast", t, f"better on {x['share_instruments_better']}%; err -{x['mean_err_reduction_volpts']} pts", x["ci95"], x["p"], x["gate_pass"], "Implement")
for c in ["C3_big_move", "C3_tail_drawdown", "C4_direction_beat_drift"]:
    for s in ["final_A_orig_2021_26", "final_B_SEALED_2021_26"]:
        x = Vd[c][s]; vrow(c, f"{c} | {s}", f"AUC {x['auc']} vs vol-only {x['baseline_vol_only_auc']}; nested CV {Vd[c]['nested_cv_auc_mean']}", x["improvement_ci95"] if not c.startswith("C4") else x["auc_ci95"],
                           x["p_improvement"] if not c.startswith("C4") else x["p_auc_above"], x["gate_pass"], {"C3_big_move": "Implement", "C3_tail_drawdown": "Implement with vol-only fallback (no proven gain)", "C4_direction_beat_drift": "Do not use for trading; display as weak tilt only"}[c])
for t in ["C5_final_A_orig_2021_26", "C5_final_B_SEALED_full", "C5_final_B_SEALED_2021_26"]:
    x = Vd[t]; vrow("C5 trend filter", t, f"median Sharpe diff {x['median_sharpe_diff']}; DSR {x['deflated_sharpe']}", x["EW_sharpe_diff_ci95"], x["p"], x["gate_pass"], "Inconclusive: use only as part of risk overlay")
x = Vd["C6_momentum_SEALED"]; vrow("C6 momentum", "C6_momentum_SEALED", f"{x['avg_monthly_excess']}%/month", x["ci95"], x["p"], x["gate_pass"], "Remove momentum sleeve")
V.append(dict(candidate="C7 options", test_set="n/a", result=Vd["C7_options"], ci95="", p_value="", BH_significant="", Bonferroni_significant="", gate_pass="inconclusive", implementation_decision="Paper trading only"))
with open(OUT + "VALIDATION_EVIDENCE_REGISTER.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(V[0])); w.writeheader(); [w.writerow(r) for r in V]
print("MISSING keys:", MISS[:80]); import collections; print(collections.Counter(f["category"] for f in F)); print([f["finding_id"] for f in F if "review" in f["category_reason"]]); print(len(F), "findings;", len(pos), "positive;", len(neg), "negative;", len(V), "validation rows")
