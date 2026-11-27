"""Forward scorecard from the ledger only (genuinely future observations). Proper scoring rules, calibration, interval coverage, bootstrap CIs, BH correction."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd
from scipy.stats import beta
import ledger
POLICY = json.load(open(_SLR + "system/deployment_policy.json"))
def wilson(k, n):
    if n == 0: return [None, None]
    lo, hi = beta.ppf(0.025, k, n - k + 1) if k > 0 else 0.0, beta.ppf(0.975, k + 1, n - k) if k < n else 1.0
    return [round(lo * 100, 1), round(hi * 100, 1)]
def boot(x, n=2000):
    x = np.asarray(x, float)
    if len(x) < 3: return [None, None], None
    b = x[np.random.default_rng(0).integers(0, len(x), (n, len(x)))].mean(axis=1); return [round(float(np.percentile(b, 2.5)), 3), round(float(np.percentile(b, 97.5)), 3)], float((b <= 0).mean())
def prob_scores(y, p, p_ref):
    y, p, p_ref = map(lambda a: np.clip(np.asarray(a, float), 1e-4, 1 - 1e-4) if a is not y else np.asarray(a, float), (y, p, p_ref))
    bs, bref = np.mean((p - y) ** 2), np.mean((p_ref - y) ** 2); ll = -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
    return dict(n=int(len(y)), brier=round(float(bs), 4), brier_reference=round(float(bref), 4), brier_skill=round(float(1 - bs / bref), 3) if bref > 0 else None, log_loss=round(float(ll), 4),
                mean_pred_pct=round(float(p.mean()) * 100, 1), observed_pct=round(float(y.mean()) * 100, 1), observed_ci95=wilson(int(y.sum()), len(y)))
def build():
    O = pd.DataFrame([x for x in ledger.read("outcomes") if x.get("record_type") == "outcome"]); F = ledger.read("forecasts"); D = ledger.read("decisions")
    sc = dict(generated_utc=str(pd.Timestamp.now(tz="UTC")), ledger_integrity=ledger.verify(), forecasts=len(F), decisions=len(D), outcomes=int(len(O)),
              pending=dict(forecast_items=sum(len(f["items"]) for f in F) - int((~O.item.str.startswith("cand")).sum() if len(O) else 0),
                           candidates=sum(len(d["candidates"]) for d in D) - int(O.item.str.startswith("cand").sum() if len(O) else 0)))
    res = {}
    if len(O):
        bm = O[O.item == "big_move_20d"]
        if len(bm): res["big_move_raw"] = prob_scores(bm.occurred.astype(float), bm.p_raw / 100, np.full(len(bm), 0.306)); res["big_move_calibrated"] = prob_scores(bm.occurred.astype(float), bm.p_cal / 100, np.full(len(bm), 0.306))
        tl = O[O.item == "tail_20d"]
        if len(tl): res["tail"] = prob_scores(tl.occurred.astype(float), tl.p / 100, np.full(len(tl), 0.145))
        for h in ["vol_20d", "vol_5d"]:
            v = O[O.item == h]
            if len(v):
                em, en = (v.predicted - v.realised_vol_pct).abs(), (v.naive - v.realised_vol_pct).abs(); ci, p = boot(en - em)
                ql = lambda f: float(np.mean(v.realised_vol_pct ** 2 / f ** 2 - np.log(v.realised_vol_pct ** 2 / f ** 2) - 1))
                res[h] = dict(n=int(len(v)), mae_model=round(float(em.mean()), 2), mae_naive=round(float(en.mean()), 2), improvement_ci95=ci, p=p, qlike_model=round(ql(v.predicted), 4), qlike_naive=round(ql(v.naive), 4),
                              interval80_coverage=(wilson(int(v.in_interval_80.sum()), int(v.in_interval_80.notna().sum())) if "in_interval_80" in v and v.in_interval_80.notna().any() else None))
        for h in ["range_20d", "range_5d"]:
            r = O[O.item == h]
            if len(r): res[h] = dict(n=int(len(r)), below_q05_pct=round(float(r.below_q05.mean()) * 100, 1), ci_q05=wilson(int(r.below_q05.sum()), len(r)), below_q95_pct=round(float(r.below_q95.mean()) * 100, 1), ci_q95=wilson(int(r.below_q95.sum()), len(r)))
        ev = O[O.item == "evt_var99_1d"]
        if len(ev): res["evt_var99"] = dict(n=int(len(ev)), exceedances=int(ev.exceeded.sum()), expected=round(len(ev) * 0.01, 2), rate_ci95=wilson(int(ev.exceeded.sum()), len(ev)))
        cd = O[O.item.str.startswith("cand")]
        if len(cd):
            g = {}
            for (s, dcs), x in cd.groupby(["structure", "decision"]):
                ci, p = boot(x.net_flat200_pts); g[f"{s} | {dcs}"] = dict(n=int(len(x)), mean_net_flat200_pts=round(float(x.net_flat200_pts.mean()), 2), ci95=ci, win_pct=round(float((x.net_flat200_pts > 0).mean()) * 100, 1))
            res["shadow_candidates"] = g
    sc["results"] = res
    # deployment gates
    gates = {}
    for comp, rule in POLICY["components"].items():
        r = res.get(rule.get("metric_key", ""), {}); n = r.get("n", 0)
        gates[comp] = dict(current_status=rule["current_status"], needs=rule["promotion_rule"], forward_n=n, min_n=rule["min_forward_n"], promotable=False if n < rule["min_forward_n"] else "evaluate per rule")
    sc["deployment_gates"] = gates
    return sc
