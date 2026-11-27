"""Regenerate NIFTY weekly trade lists (rules unchanged from s3_options.py) for the Part 6 regime study."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import pandas as pd
src = open(_SLR + "research/code/s3_options.py").read()
exec(src.split("# ---------------- A. intelligence")[0])
MET = {u: pd.read_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv", parse_dates=[0], index_col=0) for u in ["NIFTY", "BANKNIFTY"]}
exec(src[src.index("def run_strategy"):src.index("res = {}; trades_store")])
out = {}
for nm in ["Long straddle (ATM)", "Long strangle (25d)", "Short strangle (16d)", "Short straddle (ATM)", "Iron condor (16d short / +-gap wings)", "Iron butterfly (ATM short / +-gap wings)",
           "Bull put credit spread (25d / -gap)", "Bear call credit spread (25d / +gap)", "Bull call spread (ATM / +gap)", "Bear put spread (ATM / -gap)", "Long ATM call", "Long ATM put", "Long call butterfly (ATM +-gap)"]:
    out[f"NIFTY|{nm}"] = run_strategy("NIFTY", STRATS[nm]("NIFTY"), nm, cycle="weekly"); print(nm, len(out[f"NIFTY|{nm}"]), flush=True)
pd.concat(out).to_csv(_SLR + "research/results/p6_weekly_trades.csv")
print("DONE")
