"""Verify every Part-11 deliverable exists and is non-empty."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = {1: ["research/archive/MASTER_RESEARCH_ARCHIVE.md", "research/archive/FINAL_TECHNICAL_REPORT.md"], 2: ["research/archive/POSITIVE_FINDINGS_REGISTER.csv", "research/archive/FAILED_EXPERIMENTS_REGISTER.csv", "research/archive/ALL_FINDINGS_REGISTER.csv"],
         3: ["research/archive/IMPLEMENTATION_DECISIONS.md", "research/registry/blocked_methods.json"], 4: ["system/run.py", "research/code/guard.py"], 5: ["system/m1_market.py", "system/m7_horizons.py"], 6: ["system/m2_options.py", "system/data_fo.py"],
         7: ["system/m3_futures.py"], 8: ["system/m5_selector.py", "system/m6_ranking.py"], 9: ["system/m4_risk.py"], 10: ["system/dashboard.py", "system/output/DASHBOARD.html"], 11: ["system/tests/test_system.py"],
         12: ["research/archive/COMPARISON_REPORT.md"], 13: ["system/ledger.py", "system/scorecard.py", "system/deployment_policy.json", "ledger/forecasts.jsonl"], 14: ["system/data_quality.py", "system/output/DATA_QUALITY_REPORT.md"],
         15: ["INSTALL_AND_RECOVERY.md"], 16: ["RUN_TRADING_INTELLIGENCE.bat", "system/pipeline.py", "requirements.txt"], 17: ["research/archive/FINAL_TECHNICAL_REPORT.md"], 18: ["KNOWN_LIMITATIONS_AND_REQUIREMENTS.md"]}
bad = []
for k, fs in ITEMS.items():
    for f in fs:
        p = os.path.join(ROOT, f)
        if not (os.path.exists(p) and os.path.getsize(p) > 0): bad.append(f"{k}: {f}")
print("ALL 18 DELIVERABLES PRESENT" if not bad else "MISSING: " + "; ".join(bad)); sys.exit(1 if bad else 0)
