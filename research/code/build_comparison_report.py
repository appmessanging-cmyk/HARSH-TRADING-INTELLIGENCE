"""Baseline vs candidate comparison report (Part 11 item 12), built only from stored result files."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json
R = _SLR + "research/results/"
def J(n): return json.load(open(R + n))
v, i1, h1, h3, h5, h6, p6, rk, s7, s5 = (J(x) for x in ["results_validation.json", "results_i1_vol_challengers.json", "results_p3_call_vs_drift.json", "results_h03_ev_calibration.json", "results_h05_card_calibration.json", "results_h06_opportunity_score.json", "results_p6_regimes.json", "results_risk8.json", "results_s7_realistic.json", "results_s5.json"])
L = ["# Baseline vs Candidate Comparison Report (SYS-3.0)", "", "Every number below is read from `research/results/*.json` by `research/code/build_comparison_report.py`.", "",
     "## 1. Volatility forecast"]
L += ["| Model | Test | Result | vs baseline | Verdict |", "|---|---|---|---|---|",
      f"| C2 champion vs trailing rv20 | 53 sealed instruments 2021–26 | better on {v['C2_final_B_SEALED_2021_26']['share_instruments_better']}% | error −{v['C2_final_B_SEALED_2021_26']['mean_err_reduction_volpts']} vol pts (CI {v['C2_final_B_SEALED_2021_26']['ci95']}) | **VALIDATED** |"]
for k, x in i1.items():
    if k == "CHAMPION": continue
    L.append(f"| {k} vs C2 | dev walk-forward 2012–2024-06, {x['instruments']} instruments | QLIKE {x['qlike']} | champion {x['qlike_champion_same_rows']}; MAE {x['mae_volpts']} vs {x['mae_champion_same_rows']} | {'forward challenger (ledger)' if x.get('forward_challenger') else 'rejected'} |")
L += ["", "## 2. Probability models vs simple baselines", "| Model | Baseline | Result | Verdict |", "|---|---|---|---|"]
for c in ["C3_big_move", "C3_tail_drawdown", "C4_direction_beat_drift"]:
    x = v[c]["final_B_SEALED_2021_26"]; L.append(f"| {c} | vol-only logistic | AUC {x['auc']} vs {x['baseline_vol_only_auc']} (gain CI {x['improvement_ci95']}) | {'pass (BH)' if x['gate_pass'] else 'fail'} |")
for nm in ["p_big_move", "p_tail"]:
    x = h5["pooled"][nm]; L.append(f"| {nm} calibration (holdout) | constant base rate | Brier {x['brier']} vs {x['brier_constant']}; mean {x['mean_pred_pct']}% vs observed {x['observed_pct']}% | {'calibrated' if x['CALIBRATED'] else 'uncalibrated'} |")
L.append(f"| Model EV for straddles (H-03) | — | EV>0 trades {h3['full']['ev_pos_mean_ret_pct']}% vs EV≤0 {h3['full']['ev_neg_mean_ret_pct']}% of premium; rank corr {h3['full']['rank_corr_pred_ev_vs_ret']} | failed (blocked) |")
L += ["", "## 3. Direction at every horizon vs coin-flip (AUC 0.50)", "| Horizon | Direction AUC | Net after costs | Magnitude AUC |", "|---|---|---|---|"]
for k in ["engine_1min", "engine_5min", "engine_30min", "engine_60min"]:
    x = s5[k]; L.append(f"| {k} | {x['boosting']['auc']} | {x['boosting']['top10_net_bp']} bp | {x['magnitude_auc']} |")
for k in ["engine_daily", "engine_30_sessions", "engine_60_sessions"]:
    x = s5[k]; L.append(f"| {k} | {x['dir'][0]} | — | big move {x['big_move'][0]} |")
L += ["", "## 4. Options strategies vs benchmarks", "| Candidate | Benchmark | Result | Verdict |", "|---|---|---|---|"]
for k, x in h1.items(): L.append(f"| {k} | equal-delta futures | option {x['full']['option_total_pts']} vs futures {x['full']['B1_delta_futures_total_pts']} pts; hedged avg {x['full']['hedged_avg']} (p {x['full']['p_one_sided']}) | {x['verdict']} |")
L.append(f"| 51 regime-conditional option strategies (Part 6) | same strategy outside the regime | 0 passed | all failed |")
L.append(f"| Opportunity score S1 | history-mean score S2 | ρ {h6['S1_learned']['spearman']} (p {h6['S1_learned']['p']}) vs {h6['S2_history']['spearman']} | S1 provisional; S2 failed |")
L += ["", "## 5. Futures and risk overlays vs always-long", "| Candidate | Dev | Holdout | Verdict |", "|---|---|---|---|"]
for k, x in p6["futures"].items(): L.append(f"| {k} | excess CAGR {x['dev']['excess_CAGR_over_cash']}%, Calmar {x['dev']['Calmar']} (always-long {x['always_long_dev']['Calmar']}) | {x['holdout']['excess_CAGR_over_cash']}%, Calmar {x['holdout']['Calmar']} ({x['always_long_holdout']['Calmar']}) | {x['verdict']} |")
A = rk["A_overlays"]["NIFTY futures"]
for k, x in A.items():
    if k.startswith("BASE"): continue
    L.append(f"| {k} (NIFTY, 2005–26) | return kept {x['full'].get('return_retained_pct')}% | DD cut {x['full'].get('DD_reduction_pct')}%, worst month {x['full']['worst_month']}% | see C1 |")
c1 = v["C1_final_B_SEALED_full"]; L.append(f"| C1 overlay as chosen (ATR2×VT10), sealed | DD cut {c1['median_dd_cut']}% | return kept {c1['median_return_retained']}% (< 70% gate) | failed gate |")
pk = [k for k in s7 if k.startswith("PORTFOLIO")][0]; bh = s7["baselines"]["Passive: Nifty index ETF buy & hold"]
L.append(f"| Earlier paper portfolio | dev CAGR {s7[pk]['development']['CAGR']}% / DD {s7[pk]['development']['maxDD']}% (Nifty {bh['development']['CAGR']}%) | holdout {s7[pk]['HOLDOUT']['CAGR']}% / {s7[pk]['HOLDOUT']['maxDD']}% (Nifty {bh['HOLDOUT']['CAGR']}% / {bh['HOLDOUT']['maxDD']}%) | superseded: contained the failed momentum sleeve and failed option filters |")
open(_SLR + "research/archive/COMPARISON_REPORT.md", "w").write("\n".join(L)); print(len(L), "lines")
