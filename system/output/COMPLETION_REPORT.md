# Completion report — 2026-12-22 05:51:32

| Stage | Status | Time | Detail |
|---|---|---|---|
| backup | done | 2026-12-22 05:49:15 | {"backup": "backups/backup_20261222_054915.zip"} |
| dependencies | done | 2026-12-22 05:49:15 | {"python": "3.13.18", "curl": "/usr/bin/curl"} |
| data_validation | done | 2026-12-22 05:49:19 | {"data/NIFTY.csv": {"rows": 6705, "last": "2026-12-18", "bad_rows": 0}, "data/BANK.csv": {"rows": 6692, "last": "2026-12-18", "bad_rows": 0}, "stock_files": 49} |
| ledger_integrity_before | done | 2026-12-22 05:49:19 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 40, "chain_intact": true}, "forecasts.jsonl": {"records": 40, "chain_intact": true}, "outcomes.jsonl": {"records": 307, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| analysis | done | 2026-12-22 05:50:47 | {"live": true, "as_of": "2026-12-21", "decisions": {"NIFTY": "NO TRADE", "BANKNIFTY": "NO TRADE"}, "data_quality": "WARN", "ledger": {"new_records": 4, "outcomes_resolved": 6}, "dashboard": "system/output/DASHBOARD.html", "scorecard_outcomes": 312} |
| ledger_integrity_after | done | 2026-12-22 05:50:48 | {"audit_reports.jsonl": {"records": 12, "chain_intact": true}, "decisions.jsonl": {"records": 42, "chain_intact": true}, "forecasts.jsonl": {"records": 42, "chain_intact": true}, "outcomes.jsonl": {"records": 313, "chain_intact": true}, "paper_exits.jsonl": {"records": 24, "chain_intact": true}, "pa |
| psych_guard | done | 2026-12-22 05:50:48 | {"fear_greed": 55, "zone": "neutral", "details": {"vix": 13.6, "vix_score": 54, "momentum_20d_pct": -0.92, "momentum_score": 39, "proximity_52w_score": 81, "realised_vol_20d": 14.8, "vol_score": 36}, "warnings": [{"id": "hold_too_long", "severity": "info", "title": "S-INDUSINDBK open 12 days", "deta |
| automated_tests | failed | 2026-12-22 05:51:32 | "RuntimeError: tests failed: =========================== short test summary info ============================ | FAILED tests/test_system.py::test_config_version_matches_history - AssertionE... | 1 failed, 69 passed, 12 warnings in 43.27s" |

## Today in plain words
- **NIFTY: NO TRADE**
- **BANKNIFTY: NO TRADE**
- Data quality: **WARN** (details: system/output/DATA_QUALITY_REPORT.md)
- Live option chain used: True
- Open **system/output/DASHBOARD.html** for the full picture. Live money is not approved; everything is paper.

**Result: STOPPED at automated_tests** - fix the message above, then run again (finished stages are skipped).