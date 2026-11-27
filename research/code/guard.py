"""Guard used by the analysis system: refuses blocked methods unless a passed, registered hypothesis reopens them."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, glob
REG = _SLR + "research/registry/"
def _reopened():
    ok = set()
    for f in glob.glob(REG + "H-*.json"):
        h = json.load(open(f))
        if str(h.get("status", "")).lower().startswith("passed") and h.get("reopens"): ok.add(h["reopens"])
    return ok
def check(method):
    B = json.load(open(REG + "blocked_methods.json"))["blocked"]
    if method in B and method not in _reopened():
        raise PermissionError(f"Blocked method '{method}': {B[method]['evidence']} | allowed use: {B[method]['allowed_use']}")
    return True
if __name__ == "__main__":
    for m in ["weekly_iron_condor", "volatility_forecast"]:
        try: print(m, check(m))
        except PermissionError as e: print("BLOCKED ->", str(e)[:120])

CONSUMED = {"holdout_2024-07_to_2026-11": ("2024-07-01", "2026-11-26"), "sealed_53_instruments": "data/sealed/"}
FORWARD_START = "2026-11-27"
def assert_forward_only(eval_start, purpose="selection or promotion"):
    """Part 8: the Jul-2024..Nov-2026 holdout and the 53-instrument sealed set are consumed; new selection/promotion evidence must be forward-only."""
    import pandas as pd
    if pd.Timestamp(eval_start) < pd.Timestamp(FORWARD_START):
        raise PermissionError(f"Evaluation window starting {eval_start} overlaps consumed data {CONSUMED}; {purpose} requires forward-ledger observations from {FORWARD_START} on")
    return True
