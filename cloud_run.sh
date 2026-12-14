#!/usr/bin/env bash
# Harsh_Trading_Intelligence - cloud run (used by the scheduled task). Runs every strategy on live Upstox data, writes
# system/output/DASHBOARD.html, uploads phone-app signals, and saves the updated data + ledger to Cloudflare KV ("state")
# so the next run continues from it even when the run cannot push to GitHub.
set -e
cd "$(dirname "$0")"
CF="https://api.cloudflare.com/client/v4/accounts/da89c71e100fe04ce5634b3cf6d7c363/storage/kv/namespaces/555df17f9da04ca3b47587c045e25516/values"

# 1. pick a Python >= 3.12 that has the packages (fresh cloud machines differ)
PY=""
for c in python3.13 /usr/bin/python3 python3.12 /usr/local/bin/python3 python3; do
  command -v "$c" >/dev/null 2>&1 || continue
  "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 2>/dev/null || continue
  if "$c" -c "import pandas, numpy, scipy, statsmodels, sklearn, pyarrow" 2>/dev/null; then PY="$c"; break; fi
  [ -z "$FALLBACK" ] && FALLBACK="$c"
done
if [ -z "$PY" ]; then
  PY="${FALLBACK:?no Python 3.12+ found}"
  "$PY" -m pip install -q -r requirements.txt || "$PY" -m pip install -q pandas numpy scipy statsmodels scikit-learn pyarrow pytest tzdata
fi
echo "python: $PY ($("$PY" -V 2>&1))"

# 2. restore the newest saved state (data + ledger) if it is newer than the repo copy
if curl -s -f "$CF/state" -o /tmp/hti_state.tgz && [ -s /tmp/hti_state.tgz ]; then
  "$PY" system/ledger_fork_guard.py save || true
  tar xzf /tmp/hti_state.tgz && echo "state restored from KV"
  "$PY" system/ledger_fork_guard.py check || true     # keeps any repo-only ledger line (SA 240, 6-Dec-2026)
fi

# 3. run
"$PY" -c "
import sys, pandas as pd; sys.path.insert(0, 'system')
now = pd.Timestamp.now(tz='UTC').tz_convert('Asia/Kolkata')
import run
import common
final = (now.hour, now.minute) >= common.cas(now.date())['close_known']    # CAS-aware (phase 2 from 7-Dec-2026: 15:40)
run.main(live=True, refresh=True, record=final)
print('run done', now)
"
"$PY" system/paper.py || echo "paper trading step failed"
"$PY" system/audit_system.py > /dev/null 2>&1 || true; sed -n 3p system/output/SYSTEM_AUDIT.md

# 4. phone-app signals + saved state to Cloudflare KV (credential injected by the cloud proxy)
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/signals.json "$CF/signals" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('phone app signals uploaded:',d.get('success'))" || true
curl -s -X PUT -H "Content-Type: text/html" --data-binary @system/output/DASHBOARD.html "$CF/dashboard" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('phone app dashboard uploaded:',d.get('success'))" || true
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/paper_state.json "$CF/paper" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('paper trades uploaded:',d.get('success'))" || true
[ -f system/output/psych_guard.json ] && curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/psych_guard.json "$CF/psych_guard" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('psych guard uploaded:',d.get('success'))" || true
for f in $(ls -t system/output/reports/*.json 2>/dev/null | head -3); do d=$(basename "$f" .json)
  curl -s -X PUT -H "Content-Type: application/json" --data-binary @"$f" "$CF/report_$d" > /dev/null || true; done
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/LEDGER_ANCHOR.json "$CF/ledger_anchor" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('ledger anchor uploaded:',d.get('success'))" || true
tar czf /tmp/hti_state.tgz data/*.csv data/stk data/fx data/fo ledger ledger_orphans system/output/reports system/output/paper_capital.json system/output/shadow_spreads.json system/output/shadow_exec.json 2>/dev/null || true
curl -s -X PUT -H "Content-Type: application/octet-stream" --data-binary @/tmp/hti_state.tgz "$CF/state" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('state saved:',d.get('success'))" || true
