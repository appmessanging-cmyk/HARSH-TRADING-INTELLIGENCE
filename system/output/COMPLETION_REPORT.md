# Completion report — 2026-12-23 09:28:37

| Stage | Status | Time | Detail |
|---|---|---|---|
| backup | done | 2026-12-23 09:27:26 | {"backup": "backups/backup_20261223_092726.zip"} |
| dependencies | done | 2026-12-23 05:47:52 | {"python": "3.13.18", "curl": "/usr/bin/curl"} |
| data_validation | done | 2026-12-23 09:27:26 | {"data/NIFTY.csv": {"rows": 6707, "last": "2026-12-22", "bad_rows": 0}, "data/BANK.csv": {"rows": 6694, "last": "2026-12-22", "bad_rows": 0}, "stock_files": 49} |
| ledger_integrity_before | done | 2026-12-23 09:27:27 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 44, "chain_intact": true}, "forecasts.jsonl": {"records": 44, "chain_intact": true}, "outcomes.jsonl": {"records": 351, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| analysis | done | 2026-12-23 09:28:25 | {"live": true, "as_of": "2026-12-22", "decisions": {"NIFTY": "NO TRADE", "BANKNIFTY": "FUTURES PAPER POSITION"}, "data_quality": "WARN", "ledger": {"new_records": 0, "outcomes_resolved": 0}, "dashboard": "system/output/DASHBOARD.html", "scorecard_outcomes": 350} |
| ledger_integrity_after | done | 2026-12-23 09:28:25 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 44, "chain_intact": true}, "forecasts.jsonl": {"records": 44, "chain_intact": true}, "outcomes.jsonl": {"records": 351, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| psych_guard | done | 2026-12-23 09:28:37 | {"fear_greed": 62, "zone": "greed", "details": {"vix": 13.4, "vix_score": 60, "momentum_20d_pct": 0.46, "momentum_score": 56, "proximity_52w_score": 79, "realised_vol_20d": 13.5, "vol_score": 48}, "warnings": [{"id": "anchoring_to_peak", "trade": "SWING #1", "severity": "action_required", "title": " |
| automated_tests | failed | 2026-12-23 05:52:14 | "RuntimeError: tests failed: =========================== short test summary info ============================ | FAILED tests/test_system.py::test_config_version_matches_history - AssertionE... | 1 failed, 69 passed, 12 warnings in 42.74s" |
| paper_refresh | done | 2026-12-23 09:28:37 | null |
| deliverables_check | done | 2026-12-23 09:28:37 | {"result": "ALL 18 DELIVERABLES PRESENT"} |

## Today in plain words
- **NIFTY: NO TRADE**
- **BANKNIFTY: FUTURES PAPER POSITION**
- Data quality: **WARN** (details: system/output/DATA_QUALITY_REPORT.md)
- Live option chain used: True
- Open **system/output/DASHBOARD.html** for the full picture. Live money is not approved; everything is paper.

**Result: STOPPED at automated_tests** - fix the message above, then run again (finished stages are skipped).