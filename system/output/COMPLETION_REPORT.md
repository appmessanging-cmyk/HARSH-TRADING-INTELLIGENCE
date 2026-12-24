# Completion report — 2026-12-24 09:51:50

| Stage | Status | Time | Detail |
|---|---|---|---|
| backup | done | 2026-12-24 09:49:34 | {"backup": "backups/backup_20261224_094933.zip"} |
| dependencies | done | 2026-12-24 09:49:34 | {"python": "3.13.18", "curl": "/usr/bin/curl"} |
| data_validation | done | 2026-12-24 09:49:34 | {"data/NIFTY.csv": {"rows": 6707, "last": "2026-12-22", "bad_rows": 0}, "data/BANK.csv": {"rows": 6694, "last": "2026-12-22", "bad_rows": 0}, "stock_files": 49} |
| ledger_integrity_before | done | 2026-12-24 09:49:34 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 44, "chain_intact": true}, "forecasts.jsonl": {"records": 44, "chain_intact": true}, "outcomes.jsonl": {"records": 351, "chain_intact": true}, "paper_exits.jsonl": {"records": 25, "chain_intact": true}, "pa |
| analysis | done | 2026-12-24 09:50:42 | {"live": true, "as_of": "2026-12-23", "decisions": {"NIFTY": "NO TRADE", "BANKNIFTY": "FUTURES PAPER POSITION"}, "data_quality": "WARN", "ledger": {"new_records": 4, "outcomes_resolved": 12}, "dashboard": "system/output/DASHBOARD.html", "scorecard_outcomes": 362} |
| ledger_integrity_after | done | 2026-12-24 09:50:42 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 46, "chain_intact": true}, "forecasts.jsonl": {"records": 46, "chain_intact": true}, "outcomes.jsonl": {"records": 363, "chain_intact": true}, "paper_exits.jsonl": {"records": 25, "chain_intact": true}, "pa |
| paper_refresh | done | 2026-12-24 09:50:50 | null |
| psych_guard | done | 2026-12-24 09:50:50 | {"fear_greed": 62, "zone": "greed", "details": {"vix": 13.1, "vix_score": 65, "momentum_20d_pct": -1.14, "momentum_score": 37, "proximity_52w_score": 80, "realised_vol_20d": 11.8, "vol_score": 68}, "warnings": [{"id": "anchoring_to_peak", "trade": "SWING #1", "severity": "action_required", "title":  |
| automated_tests | failed | 2026-12-24 09:51:50 | "RuntimeError: tests failed: =========================== short test summary info ============================ | FAILED tests/test_system.py::test_config_version_matches_history - AssertionE... | 1 failed, 69 passed, 12 warnings in 59.65s" |

## Today in plain words
- **NIFTY: NO TRADE**
- **BANKNIFTY: FUTURES PAPER POSITION**
- Data quality: **WARN** (details: system/output/DATA_QUALITY_REPORT.md)
- Live option chain used: True
- Open **system/output/DASHBOARD.html** for the full picture. Live money is not approved; everything is paper.

**Result: STOPPED at automated_tests** - fix the message above, then run again (finished stages are skipped).