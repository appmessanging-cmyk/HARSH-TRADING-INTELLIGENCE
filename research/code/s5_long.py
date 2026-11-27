import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import json, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
SPLIT = pd.Timestamp('2024-07-01'); rng = np.random.default_rng(7); OUT = {}
NAMES = ['NIFTY', 'BANKNIFTY', 'RELIANCE', 'HDFCBANK', 'ICICIBANK', 'INFY', 'TCS', 'SBIN', 'AXISBANK', 'LT', 'ITC', 'BHARTIARTL']
def boot_auc(y, p, days, reps=100):
    a = roc_auc_score(y, p); ud = np.unique(days); idx = pd.Series(np.arange(len(y))).groupby(days).apply(list)
    out = []
    for _ in range(reps):
        s = rng.choice(ud, len(ud)); ii = np.concatenate([idx[d] for d in s])
        yy = y[ii]
        if yy.min() != yy.max(): out.append(roc_auc_score(yy, p[ii]))
    return round(a, 4), (round(np.percentile(out, 2.5), 4), round(np.percentile(out, 97.5), 4))

# ---------------- daily / 30 / 60-session engines on the same test window (12 instruments, trained on all data before 2024-07)
import sys; sys.path.insert(0, _SLR + "research/code")
from s2_common import INDICES, STOCKS, base_features, pa_features, targets
DMAP = {"NIFTY": INDICES["NIFTY"], "BANKNIFTY": INDICES["BANK"], **{k: STOCKS[k] for k in NAMES[2:] if k in STOCKS}}
ALLD = {**{f"I_{k}": v for k, v in INDICES.items()}, **{f"S_{k}": v for k, v in STOCKS.items()}}
FD = ["ret5", "ret21", "ret63", "ret126", "ret252", "dist50", "dist200", "rv20", "rv60", "rv_ratio", "dd252", "rsi14",
      "body_atr", "uwick_atr", "lwick_atr", "clv", "clv3", "clv10", "upcloses5", "body3_atr", "gap_atr", "range_atr", "compression", "nr7",
      "failed_breakout", "false_breakdown", "rejections60", "er20", "er60", "hh_hl"]
for h in [90, 180]:
    rows = []
    for k, df in ALLD.items():
        Z = base_features(df).join(pa_features(df)).join(targets(df, h)); Z["inst"] = k; Z["known"] = pd.Series(df.index, index=df.index).shift(-h); rows.append(Z)
    Z = pd.concat(rows).reset_index().rename(columns={"t": "date", "index": "date"}).replace([np.inf, -np.inf], np.nan)
    tr = Z[Z.known < SPLIT].dropna(subset=["dir"]).iloc[::max(1, h // 5)]
    te = Z[(Z.date >= SPLIT) & Z.inst.isin([f"I_NIFTY", "I_BANK"] + [f"S_{k}" for k in NAMES[2:]])].dropna(subset=["dir"])
    res = {"test_days": int(te.date.nunique())}
    for tg in ["dir", "big_move", "tail_dd"]:
        trn = tr.dropna(subset=[tg]); ten = te.dropna(subset=[tg])
        if ten[tg].nunique() < 2: continue
        g = HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.05, min_samples_leaf=300, random_state=1).fit(trn[FD], trn[tg])
        res[tg] = boot_auc(ten[tg].values.astype(int), g.predict_proba(ten[FD])[:, 1], ten.date.values, reps=100)
    OUT[f'engine_{h}_sessions'] = res; print(h, res, flush=True)
json.dump(OUT, open('/home/user/strategy-lab/research/results/results_s5_long.json', 'w'), indent=1, default=str)
