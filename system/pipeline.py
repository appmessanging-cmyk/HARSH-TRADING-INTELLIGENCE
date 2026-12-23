"""One-command pipeline (Part 11): backup -> dependency check -> data refresh + quality gates -> analysis run -> automated tests -> completion report.
Resumable: stages finished earlier today are skipped unless --fresh. Usage: python system/pipeline.py [--fresh] [--eod] [--no-tests]"""
import os, sys, json, time, shutil, zipfile, subprocess, traceback, importlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "output"); os.makedirs(OUT, exist_ok=True)
STATE = os.path.join(OUT, "pipeline_state.json"); REPORT = os.path.join(OUT, "COMPLETION_REPORT.md")
def now(): return time.strftime("%Y-%m-%d %H:%M:%S")
def load_state():
    try: s = json.load(open(STATE))
    except Exception: s = {}
    return s if s.get("date") == time.strftime("%Y-%m-%d") else {"date": time.strftime("%Y-%m-%d"), "stages": {}}
def save_state(s): json.dump(s, open(STATE, "w"), indent=1)
def stage(s, name, fn, fresh):
    if not fresh and s["stages"].get(name, {}).get("status") == "done":
        print(f"[skip] {name} (done earlier today)"); return s["stages"][name].get("result")
    print(f"[run ] {name} ...", flush=True); t0 = time.time()
    try:
        r = fn(); s["stages"][name] = dict(status="done", at=now(), seconds=round(time.time() - t0, 1), result=r)
    except Exception as e:
        s["stages"][name] = dict(status="failed", at=now(), error=f"{type(e).__name__}: {e}", trace=traceback.format_exc()[-1500:]); save_state(s); raise
    save_state(s); return r
def backup():
    d = os.path.join(ROOT, "backups"); os.makedirs(d, exist_ok=True); z = os.path.join(d, f"backup_{time.strftime('%Y%m%d_%H%M%S')}.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as Z:
        for top in ["system", "research/code", "research/archive", "research/registry", "ledger"]:
            for dp, _, fs in os.walk(os.path.join(ROOT, top)):
                if "__pycache__" in dp or os.path.join("system", "output") in dp: continue
                for f in fs: Z.write(os.path.join(dp, f), os.path.relpath(os.path.join(dp, f), ROOT))
    keep = sorted(x for x in os.listdir(d) if x.startswith("backup_"))
    for old in keep[:-10]: os.remove(os.path.join(d, old))
    return dict(backup=os.path.relpath(z, ROOT))
def deps():
    miss = [m for m in ["pandas", "numpy", "scipy", "statsmodels", "sklearn", "pyarrow", "pytest"] if importlib.util.find_spec(m) is None]
    if miss: raise RuntimeError("missing Python packages: " + ", ".join(miss) + " -> run: pip install -r requirements.txt")
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if not curl: raise RuntimeError("curl not found (Windows 10+ includes it)")
    return dict(python=sys.version.split()[0], curl=curl)
def data_validation():
    """Pre-run gate: required files exist and are readable; daily data freshness reported (the full report comes from data_quality after the run)."""
    need = ["data/NIFTY.csv", "data/BANK.csv", "data/VIX.csv", "data/futs.parquet", "data/opt_NIFTY.parquet", "data/opt_BANKNIFTY.parquet",
            "research/results/s3_volmetrics_NIFTY.csv", "research/results/s3_volmetrics_BANKNIFTY.csv", "research/results/results_s5.json", "research/results/p6_trades_with_regimes.csv"]
    miss = [f for f in need if not os.path.exists(os.path.join(ROOT, f))]
    if miss: raise RuntimeError("required data missing: " + ", ".join(miss) + " -> restore the data folder from the package or rebuild (INSTALL_AND_RECOVERY.md)")
    import pandas as pd
    out = {}
    for f in ["data/NIFTY.csv", "data/BANK.csv"]:
        d = pd.read_csv(os.path.join(ROOT, f), parse_dates=["t"]); out[f] = dict(rows=len(d), last=str(d.t.max().date()), bad_rows=int((d.c <= 0).sum()))
        if out[f]["bad_rows"] or len(d) < 1000: raise RuntimeError(f"{f} looks corrupted: {out[f]}")
    stk = len([x for x in os.listdir(os.path.join(ROOT, "data/stk")) if x.endswith(".csv")]) if os.path.isdir(os.path.join(ROOT, "data/stk")) else 0
    if stk < 20: raise RuntimeError(f"data/stk has only {stk} stock files (models need the stock universe)")
    out["stock_files"] = stk; return out
def analysis(eod):
    import common, run
    live = (not eod) and bool(common.upstox_token() or os.environ.get("HTTPS_PROXY"))
    rep = run.main(live=live, refresh=True)
    d = rep["decision_cards"]
    return dict(live=live, as_of=rep["as_of"], decisions={u: c["final"] for u, c in d.items()}, data_quality=rep["data_quality"]["overall"],
                ledger=rep["ledger"], dashboard="system/output/DASHBOARD.html", scorecard_outcomes=rep["forward_scorecard"]["outcomes"])
def tests():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", os.path.join(HERE, "tests")], capture_output=True, text=True, cwd=HERE)
    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
    if r.returncode != 0: raise RuntimeError("tests failed: " + " | ".join(tail))
    return dict(summary=tail[-1] if tail else "")
def verify_ledger():
    import ledger; v = ledger.verify()
    if not all(x["chain_intact"] for x in v.values()): raise RuntimeError(f"LEDGER TAMPERING DETECTED: {v}")
    return v
def report(s):
    st = s["stages"]; a = (st.get("analysis") or {}).get("result") or {}
    L = [f"# Completion report — {now()}", "", "| Stage | Status | Time | Detail |", "|---|---|---|---|"]
    for k, v in st.items(): L.append(f"| {k} | {v['status']} | {v.get('at', '')} | {json.dumps(v.get('result') or v.get('error'), default=str)[:300]} |")
    L += ["", "## Today in plain words"]
    for u, f in (a.get("decisions") or {}).items(): L.append(f"- **{u}: {f}**")
    L += [f"- Data quality: **{a.get('data_quality')}** (details: system/output/DATA_QUALITY_REPORT.md)", f"- Live option chain used: {a.get('live')}",
          "- Open **system/output/DASHBOARD.html** for the full picture. Live money is not approved; everything is paper.", ""]
    failed = [k for k, v in st.items() if v["status"] == "failed"]
    L.append("**Result: COMPLETED**" if not failed else f"**Result: STOPPED at {failed[0]}** - fix the message above, then run again (finished stages are skipped).")
    open(REPORT, "w", encoding="utf-8").write("\n".join(L)); print("\n".join(L[-8:]))
if __name__ == "__main__":
    fresh = "--fresh" in sys.argv; eod = "--eod" in sys.argv; s = load_state()
    try:
        stage(s, "backup", backup, True)
        stage(s, "dependencies", deps, fresh)
        stage(s, "data_validation", data_validation, True)
        stage(s, "ledger_integrity_before", verify_ledger, True)
        stage(s, "analysis", lambda: analysis(eod), True)
        stage(s, "ledger_integrity_after", verify_ledger, True)
        stage(s, "paper_refresh", lambda: __import__("paper").main(), True)
        stage(s, "psych_guard", lambda: __import__("psych_guard").run(), True)
        if "--no-tests" not in sys.argv: stage(s, "automated_tests", tests, fresh)
        stage(s, "deliverables_check", lambda: dict(result=subprocess.run([sys.executable, os.path.join(HERE, "check_deliverables.py")], capture_output=True, text=True).stdout.strip()), True)
    except Exception as e:
        print("ERROR:", e)
    finally:
        report(s)
