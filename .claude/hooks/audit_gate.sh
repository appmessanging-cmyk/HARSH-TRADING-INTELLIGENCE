#!/usr/bin/env bash
# Stop hook (HTI auditor gate). When the code changed since the last audited state, run the system audit
# (which also runs the test suite). A FAIL outside the "Data" category blocks finishing (exit 2) and the
# reason goes back to Claude to fix. Data-freshness FAILs (Upstox publishing late) never block.
# Files the audit rewrites are restored if they were clean before, so the audit leaves no diff behind.
set -u
# User disabled automatic audit gate (saves tokens) — run audits manually when needed
exit 0
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; cd "$ROOT" || exit 0
IN="$(cat || true)"
ACTIVE=$(printf '%s' "$IN" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("stop_hook_active",False))' 2>/dev/null || echo False)
STATE=".claude/.audit_state"
FP=$( { git rev-parse HEAD; git diff HEAD -- system phone_app research/code cloud_run.sh; } 2>/dev/null | sha256sum | cut -c1-16 )
[ -f "$STATE" ] && [ "$(cat "$STATE")" = "$FP" ] && exit 0
BEFORE=$(git status --porcelain | cut -c4-)
OUT=$(timeout 280 python3 system/audit_system.py 2>&1); RC=$?
for f in $(git status --porcelain | awk '$1=="M"{print $2}'); do
  printf '%s\n' "$BEFORE" | grep -qxF "$f" || git checkout -q -- "$f"
done
FAILS=$(printf '%s\n' "$OUT" | grep -E "FAIL" | grep -vE "^\*\*PASS" | grep -vE "^\s*(Data|Reconciliation)\b" || true)
if [ -n "$FAILS" ] || [ $RC -ne 0 ]; then
  if [ "$ACTIVE" = "True" ]; then
    echo "{\"systemMessage\": \"HTI auditor: audit still has FAIL lines after a retry - see SYSTEM_AUDIT.md\"}"; exit 0
  fi
  { echo "HTI auditor gate: the system audit FAILED - fix these before finishing (do not remove strategies or content):"; printf '%s\n' "$FAILS" | head -15; [ $RC -ne 0 ] && printf '%s\n' "$OUT" | tail -5; } >&2
  exit 2
fi
echo "$FP" > "$STATE"
echo "{\"systemMessage\": \"HTI auditor: $(printf '%s\n' "$OUT" | grep -oE 'PASS [0-9]+ · WARN [0-9]+ · FAIL [0-9]+' | head -1)\"}"
exit 0
