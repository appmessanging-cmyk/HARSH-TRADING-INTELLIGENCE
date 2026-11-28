"""Test coverage matrix (audit round 4): what each automatic check and each unit test proves - and what it does NOT prove.
Run after audit_system.py: python system/coverage_matrix.py -> system/output/TEST_COVERAGE_MATRIX.md"""
import os, re, ast, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import common
R = common.ROOT; OUT = R + "system/output/"
CAT = {"Data": ("data quality", "real data", "data is current", "data is correct in every row"),
       "Strategies": ("software", "real data", "each strategy ran and produced a status", "the strategy makes money"),
       "Numbers": ("backtest reproduction", "real data", "card numbers equal the research trade files", "the research itself is right or the edge is real"),
       "Live API": ("integration", "live broker data", "live option chain reachable", "orders can be placed"),
       "Dashboard": ("UI", "generated page", "pages open, no script errors, no sideways scroll", "the content is correct"),
       "Truth": ("disclosure", "research results", "limits are shown on cards", "the strategy is safe"),
       "Security": ("software", "code inspection", "guards exist in code", "they cannot be bypassed in production"),
       "Round 4": ("execution / risk / statistics", "real NSE data", "reconstruction, risk-budget, multiple-testing and order gating are in place", "future profitability"),
       "Governance": ("ledger", "ledger files", "hash chain intact, manifests complete, anchor written", "inputs were true or that the forward record shows profit (too young)"),
       "Tests": ("software", "mixed", "unit tests pass", "trading edge")}
rows = []
for l in open(OUT + "SYSTEM_AUDIT.md"):
    m = re.match(r"\| (.+?) \| (.+?) \| .*? (PASS|WARN|FAIL) \| (.*) \|$", l.strip())
    if m and m.group(1) != "Area": rows.append(m.groups())
md = ["# Test coverage matrix", "", "Software tests and display checks do **not** prove a strategy makes money. Only the forward ledger can, once it has enough completed trades.", "",
      "## Automatic audit checks (system/audit_system.py)", "", "| # | Area | Check | Result | Type | Data | Proves | Does NOT prove |", "|---|---|---|---|---|---|---|---|"]
for i, (a, c, r, d) in enumerate(rows, 1):
    t = CAT.get(a, ("other", "-", "-", "-")); md.append(f"| A{i} | {a} | {c} | {r} | {t[0]} | {t[1]} | {t[2]} | {t[3]} |")
md += ["", "## Unit tests (python -m pytest -q system/tests)", "", "| # | Test | What it asserts | Data |", "|---|---|---|---|"]
tree = ast.parse(open(R + "system/tests/test_system.py").read())
for j, f in enumerate([n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")], 1):
    doc = (ast.get_docstring(f) or f.name.replace("test_", "").replace("_", " ")).splitlines()[0]
    src = ast.get_source_segment(open(R + "system/tests/test_system.py").read(), f)
    data = "synthetic/tmp" if "tmp_path" in src else ("pipeline output (real data, no network)" if "rep_eod" in src or "output" in src or "results" in src else "code / fixed inputs")
    md.append(f"| T{j} | {f.name} | {doc} | {data} |")
md += ["", "Reproduce: `bash cloud_run.sh` (pipeline + audit) then `python -m pytest -q system/tests` and `python system/coverage_matrix.py`."]
open(OUT + "TEST_COVERAGE_MATRIX.md", "w").write("\n".join(md) + "\n"); print(len(rows), "checks,", j, "tests")
