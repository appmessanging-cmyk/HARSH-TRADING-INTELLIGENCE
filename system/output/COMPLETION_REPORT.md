# Completion report — 2026-12-21 19:54:37

| Stage | Status | Time | Detail |
|---|---|---|---|
| backup | done | 2026-12-21 19:52:42 | {"backup": "backups/backup_20261221_195242.zip"} |
| dependencies | done | 2026-12-21 19:30:38 | {"python": "3.13.18", "curl": "/usr/bin/curl"} |
| data_validation | done | 2026-12-21 19:52:43 | {"data/NIFTY.csv": {"rows": 6705, "last": "2026-12-18", "bad_rows": 0}, "data/BANK.csv": {"rows": 6692, "last": "2026-12-18", "bad_rows": 0}, "stock_files": 49} |
| ledger_integrity_before | done | 2026-12-21 19:52:43 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 40, "chain_intact": true}, "forecasts.jsonl": {"records": 40, "chain_intact": true}, "outcomes.jsonl": {"records": 307, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| analysis | done | 2026-12-21 19:53:44 | {"live": true, "as_of": "2026-12-18", "decisions": {"NIFTY": "NO TRADE", "BANKNIFTY": "NO TRADE"}, "data_quality": "WARN", "ledger": {"new_records": 0, "outcomes_resolved": 0}, "dashboard": "system/output/DASHBOARD.html", "scorecard_outcomes": 306} |
| ledger_integrity_after | done | 2026-12-21 19:53:44 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 40, "chain_intact": true}, "forecasts.jsonl": {"records": 40, "chain_intact": true}, "outcomes.jsonl": {"records": 307, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| psych_guard | done | 2026-12-21 19:53:44 | {"fear_greed": 62, "zone": "greed", "details": {"vix": 13.4, "vix_score": 59, "momentum_20d_pct": 0.84, "momentum_score": 63, "proximity_52w_score": 85, "realised_vol_20d": 15.2, "vol_score": 32}, "warnings": [{"id": "hold_too_long", "severity": "info", "title": "S-INDUSINDBK open 12 days", "detail" |
| automated_tests | failed | 2026-12-21 19:54:37 | "RuntimeError: tests failed: =========================== short test summary info ============================ | FAILED tests/test_system.py::test_config_version_matches_history - AssertionE... | 1 failed, 69 passed, 12 warnings in 51.06s" |

## Today in plain words
- **NIFTY: NO TRADE**
- **BANKNIFTY: NO TRADE**
- Data quality: **WARN** (details: system/output/DATA_QUALITY_REPORT.md)
- Live option chain used: True
- Open **system/output/DASHBOARD.html** for the full picture. Live money is not approved; everything is paper.

**Result: STOPPED at automated_tests** - fix the message above, then run again (finished stages are skipped).