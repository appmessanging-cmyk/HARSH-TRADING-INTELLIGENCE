#!/usr/bin/env bash
# Harsh_Trading_Intelligence - cloud run (used by the scheduled task). Runs every strategy on live Upstox data and writes system/output/DASHBOARD.html.
set -e
cd "$(dirname "$0")"
python3 -c "import pandas, numpy, scipy, statsmodels, sklearn, pyarrow" 2>/dev/null || pip install -q -r requirements.txt || pip install -q pandas numpy scipy statsmodels scikit-learn pyarrow pytest tzdata
python3 -c "
import sys, pandas as pd; sys.path.insert(0, 'system')
now = pd.Timestamp.now(tz='UTC').tz_convert('Asia/Kolkata')
import run
final = (now.hour, now.minute) >= (15, 35)
run.main(live=True, refresh=True, record=final)
print('run done', now)
"
python3 system/audit_system.py > /dev/null 2>&1 || true; sed -n 3p system/output/SYSTEM_AUDIT.md
