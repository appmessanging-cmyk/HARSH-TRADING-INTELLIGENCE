# Validation Governance: Part 8 (SYS-2.3, from 2026-11-26)

## Data that is consumed and may not be used for selection or promotion
| Dataset | Status | Used by |
|---|---|---|
| Development ≤ 2024-06-30 | free for research | all |
| Holdout 2024-07-01 → 2026-11-26 | **CONSUMED, no longer sealed** | P5, P7, H-01, H-03, H-04 (Part 6), H-05, H-06 |
| 53 sealed instruments (`data/sealed/`) | **CONSUMED** | Validation C1–C7 (once) |

`guard.assert_forward_only(eval_start)` raises an error for any selection or promotion test whose evaluation starts before 2026-11-27.

**Results that rest on the consumed holdout and are therefore PROVISIONAL:**
- the S1 opportunity score (H-06);
- the holdout-recalibrated big-move rate shown on cards (H-05);
- the calibration status of P(tail) (H-05);
- the BANKNIFTY F7 pass (H-04 holdout);
- the BANKNIFTY long-straddle holdout record.

None of these may be called validated until the forward ledger confirms it.

## Forward ledger (`ledger/`)
- `forecasts.jsonl` holds one record per underlying per data date, written **before** any outcome exists. Each record contains:
  - model version (system label, git HEAD, SHA-256 of all system code and model files);
  - data timestamp (daily close date, chain date and time, futures data date, session status);
  - forecast timestamp (UTC);
  - price and realised vol at forecast;
  - regime flags;
  - items, each with an exact target definition, horizon and resolve-after date:
    - 20d and 5d vol with the 80% interval and the naive benchmark;
    - P(big move) raw and recalibrated, and the vol-only baseline;
    - P(tail);
    - EVT 99% VaR;
    - 20d and 5d quantile ranges;
    - touch probabilities for every level and first touch.
- `decisions.jsonl` holds the final decision and the NO-TRADE reasons, plus every candidate (accepted **and rejected**) with its legs, mid and natural entry, evidence status, model EV/POP, forward-test actions and execution assumptions (natural fill, hold to expiry, settlement at the close, realistic and flat ₹200 costs, live lot size).
- `outcomes.jsonl` holds actual outcomes appended later by `ledger.resolve()`, referencing the forecast hash. That includes shadow P&L for every candidate, rejected ones too, so NO-TRADE decisions can themselves be scored.
- **Integrity.** Every record carries `prev_hash` and its own SHA-256, and `ledger.verify()` detects any edit (tested). Records are never rewritten. A re-run on the same data date writes nothing new. The ledger files are also committed to git and published to the archive artifact, whose server-side version history gives an external timestamp.
- The genesis records (2026-11-26) carry the label "SYS-2.0" because the config label had not yet been bumped. Their code hash `98dc2e43a5e0f47f` and git HEAD `cfc72bf` identify the exact code.

## Scorecard (`system/scorecard.py`, on the dashboard)
- **Probabilities:** Brier, Brier skill vs a constant reference, log loss, mean prediction vs observed rate with a Wilson 95% CI.
- **Volatility:** MAE vs naive with a bootstrap CI, QLIKE, 80%-interval coverage.
- **Ranges:** q05/q95 coverage with CIs.
- **VaR:** exceedance count vs expected.
- **Candidates:** shadow net P&L by structure and decision, with bootstrap CIs.

## Deployment policy (`system/deployment_policy.json`)
- Promotion path: research → paper → forward-validated → live-eligible. Live trading still requires the user's explicit approval.
- Each component has a minimum forward sample and a promotion rule (for example, the straddle needs at least 12 monthly cycles with positive net P&L under both cost models).
- All promotion tests in one review are BH-corrected at q = 0.05.
- **Every component is currently paper; nothing is live-eligible.**

## Daily procedure
```
python system/run.py --live      # refresh data, forecast, decide, append to ledger, resolve matured outcomes, rebuild cards and scorecard
python -m pytest -q system/tests
git -C /home/user/strategy-lab add ledger system/output && git commit -m "ledger <date>"
```
Then republish `system/output/latest_cards.html` and the ledger files to the artifacts. A missed day is visible as a gap. It cannot be back-filled, because a later record could see the outcome.
