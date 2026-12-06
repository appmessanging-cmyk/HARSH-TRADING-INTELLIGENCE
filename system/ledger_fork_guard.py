"""Ledger fork guard (SA 240 / ITGC data integrity, added 6-Dec-2026).
The ledger lives in two places: the git repo and the Cloudflare KV state. cloud_run.sh restores KV over the repo copy; any line that
existed only in the repo copy was silently lost (35 lines in Dec-2026: runs, forecasts, decisions, outcomes, signals - no paper trades). This guard keeps every such line:
  python system/ledger_fork_guard.py save      (before the restore: snapshot the repo ledger)
  python system/ledger_fork_guard.py check     (after the restore: lines missing from the restored chain go to ledger_orphans/)
Orphan files are append-only evidence, outside the hash chain; nothing in ledger/ is edited."""
import os, sys, json, glob, shutil, datetime
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")) + "/"
SNAP = os.environ.get("HTI_LEDGER_SNAP", "/tmp/hti_ledger_pre/"); ORPH = ROOT + "ledger_orphans/"

def _hashes(p):
    out = {}
    for l in open(p):
        try: out[json.loads(l)["hash"]] = l
        except Exception: pass
    return out

def save():
    shutil.rmtree(SNAP, ignore_errors=True); shutil.copytree(ROOT + "ledger", SNAP)
    shutil.rmtree(SNAP.rstrip("/") + "_orphans", ignore_errors=True)
    if os.path.isdir(ORPH): shutil.copytree(ORPH, SNAP.rstrip("/") + "_orphans")
    print("ledger snapshot saved")

def merge_orphans(snap_orph=None):
    """The KV state also carries ledger_orphans/; a restore must not drop orphan lines that only the repo copy had."""
    snap_orph = snap_orph or SNAP.rstrip("/") + "_orphans/"; n = 0
    for p in sorted(glob.glob(snap_orph + "*.jsonl")):
        f = os.path.basename(p); os.makedirs(ORPH, exist_ok=True); have = _hashes(ORPH + f) if os.path.exists(ORPH + f) else {}
        with open(ORPH + f, "a") as o:
            for h, l in _hashes(p).items():
                if h not in have: o.write(l if l.endswith("\n") else l + "\n"); n += 1
    return n

def check(snap=SNAP, cur=ROOT + "ledger/", tag=None):
    lost = merge_orphans() if snap == SNAP else 0
    for p in sorted(glob.glob(snap + "*.jsonl")):
        f = os.path.basename(p); now = _hashes(cur + f) if os.path.exists(cur + f) else {}
        miss = [l for h, l in _hashes(p).items() if h not in now]
        if miss:
            os.makedirs(ORPH, exist_ok=True); have = _hashes(ORPH + f) if os.path.exists(ORPH + f) else {}
            with open(ORPH + f, "a") as o:
                for l in miss:
                    r = json.loads(l)
                    if r["hash"] in have: continue
                    r["_orphaned"] = dict(at=str(datetime.datetime.now(datetime.timezone.utc))[:19], source=tag or "repo copy overwritten by the KV restore"); o.write(json.dumps(r, sort_keys=True) + "\n"); lost += 1
    print("ledger fork guard: %d line(s) kept in ledger_orphans/" % lost); return lost

if __name__ == "__main__":
    {"save": save, "check": check}[sys.argv[1]]()
