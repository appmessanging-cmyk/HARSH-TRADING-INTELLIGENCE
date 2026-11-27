"""Regime flags R1-R7 exactly as registered in H-2026-11-26-04, plus the validated verdict for every strategy in the active regimes."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
RES = _SLR + "research/results/results_p6_regimes.json"
def flags(df, fc20, iv30):
    c = df.c; lr = np.log(c).diff(); rv5, rv20 = lr.rolling(5).std() * np.sqrt(252), lr.rolling(20).std() * np.sqrt(252)
    s200, s50, m12 = c.rolling(200).mean(), c.rolling(50).mean(), c / c.shift(252) - 1
    fcp = float((fc20.iloc[-750:-1] < fc20.iloc[-1]).mean()); fc = float(fc20.iloc[-1])
    z = (lr ** 2 - (lr ** 2).rolling(250).mean()) / (lr ** 2).rolling(250).std(); S = 0; last = None
    for t, v in z.iloc[-400:].items():
        if v == v: S = max(0, S + v - 0.5)
        if S > 8: last = t; S = 0
    alarm = last is not None and (c.index[-1] - last).days <= 90
    er20 = float(((c - c.shift(20)).abs() / c.diff().abs().rolling(20).sum()).iloc[-1])
    high_tail = bool(rv20.iloc[-1] >= rv20.iloc[-1260:].quantile(0.8) or alarm)
    up = bool(c.iloc[-1] > s200.iloc[-1] * 1.02 and m12.iloc[-1] > 0 and c.iloc[-1] > s50.iloc[-1]); dn = bool(c.iloc[-1] < s200.iloc[-1] * 0.98 and m12.iloc[-1] < 0 and c.iloc[-1] < s50.iloc[-1])
    return {"R1 high expected move & cheap IV": bool(fcp >= 0.6 and iv30 < fc), "R2 low expected move & rich IV": bool(fcp <= 0.4 and iv30 > fc + 0.02),
            "R3 bullish, acceptable risk": up and not high_tail, "R4 bearish, acceptable risk": dn and not high_tail, "R5 range-bound": bool(fcp <= 0.5 and er20 <= 0.3),
            "R6 uncertain direction, rising vol": bool(not up and not dn and (rv5.iloc[-1] / rv20.iloc[-1] >= 1.2 or alarm)), "R7 high tail risk": high_tail,
            "_inputs": dict(fc_pct_750d=round(fcp, 2), fc=round(fc, 4), iv30=round(iv30, 4), er20=round(er20, 2), rv5_over_rv20=round(float(rv5.iloc[-1] / rv20.iloc[-1]), 2), cusum_alarm_90d=alarm)}
def matrix(u, active):
    R = json.load(open(RES)); keys = {k.split()[0] for k, v in active.items() if not k.startswith("_") and v}
    rows = [dict(regime=x["regime"], strategy=x["strategy"], instrument=x["instrument"], dev_n=x["dev_n_in"], dev_mean_bp=x["dev_mean_in_bp_notional"], hold_n=x["hold_n_in"], hold_mean_bp=x["hold_mean_in_bp_notional"], verdict=x["verdict"])
            for x in R["options"] if x["regime"] in keys and x["instrument"].startswith(u)]
    fut = {k: dict(verdict=v["verdict"], dev_excess_cagr=v["dev"]["excess_CAGR_over_cash"], hold_excess_cagr=v["holdout"]["excess_CAGR_over_cash"], dev_calmar=v["dev"]["Calmar"], hold_calmar=v["holdout"]["Calmar"]) for k, v in R["futures"].items() if k.startswith(u)}
    r7 = [x for x in R["R7_reduce_exposure"] if x["instrument"].startswith(u)] if "R7" in keys else []
    return dict(active=sorted(keys), option_pairs=rows, futures=fut, r7=r7)
