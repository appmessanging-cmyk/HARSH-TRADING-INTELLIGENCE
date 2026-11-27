"""Build the delivery zip: code, docs, archive, ledger, model caches and a trimmed runtime data pack (full research data is rebuildable by the fetch scripts)."""
import os, zipfile, glob, io, time, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"; OUT = ROOT + "dist/"; os.makedirs(OUT, exist_ok=True)
Z = OUT + f"Harsh_Trading_Intelligence_{time.strftime('%Y%m%d')}.zip"; base = "Harsh_Trading_Intelligence/"
skip_dirs = ("__pycache__", ".venv", "backups", "dist", ".git", "system/output/20", "pipeline_state.json")
def add_tree(z, rel, pattern="**/*"):
    for p in glob.glob(ROOT + rel + "/" + pattern, recursive=True):
        r = os.path.relpath(p, ROOT).replace("\\", "/")
        if os.path.isdir(p) or any(s in r for s in skip_dirs): continue
        z.write(p, base + r)
with zipfile.ZipFile(Z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for f in ["FULL_CONVERSATION_AUDIT.md", "SYSTEM_AUDIT.md", "README.md", "INSTALL_AND_RECOVERY.md", "KNOWN_LIMITATIONS_AND_REQUIREMENTS.md", "DELIVERABLES_CHECKLIST.md", "CLAUDE.md", "RUN_TRADING_INTELLIGENCE.bat", "Harsh_Trading_Intelligence.bat", "LIVE_EVERY_20_MIN.bat", "run_trading_intelligence.sh", "requirements.txt", ".gitignore", "secrets/README.txt"]:
        if os.path.exists(ROOT + f): z.write(ROOT + f, base + f)
    for d in ["system", "research/code", "research/archive", "research/registry", "research/reports", "ledger"]: add_tree(z, d)
    for f in glob.glob(ROOT + "research/results/*"):
        if os.path.getsize(f) < 6_000_000 and not f.endswith(("s4_daily_intel.csv", "s4_P.pkl")): z.write(f, base + "research/results/" + os.path.basename(f))
    for f in glob.glob(ROOT + "data/*.csv") + glob.glob(ROOT + "data/stk/*.csv") + glob.glob(ROOT + "data/fx/*.csv"): z.write(f, base + os.path.relpath(f, ROOT))
    z.write(ROOT + "data/nse.json.gz", base + "data/nse.json.gz")
    for f in ["data/intraday/NIFTY.parquet", "data/intraday/BANKNIFTY.parquet"]: z.write(ROOT + f, base + f)
    for name, col, cut in [("futs.parquet", "date", "2024-01-01"), ("opt_NIFTY.parquet", "date", "2025-06-01"), ("opt_BANKNIFTY.parquet", "date", "2025-06-01")]:
        d = pd.read_parquet(ROOT + "data/" + name); d = d[d[col] >= cut]; b = io.BytesIO(); d.to_parquet(b); z.writestr(base + "data/" + name, b.getvalue())
    z.writestr(base + "data/fo/README.txt", "NSE F&O bhavcopies are downloaded here automatically (one file per trading day).\n")
print(Z, round(os.path.getsize(Z) / 1e6, 1), "MB")
