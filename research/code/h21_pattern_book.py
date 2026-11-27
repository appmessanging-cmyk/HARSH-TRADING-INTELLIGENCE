"""Pattern book (user's criteria: probability only, costs/stops/averages ignored): every option-buy pattern with >= 85% touch probability, with recent-period check."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
T = pd.read_parquet(_SLR + "research/results/h14_option_paths.parquet"); T["date"] = pd.to_datetime(T.date); T["kind"] = np.where(T.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock")
nif = S2.NIFTY.c; up200 = (nif > nif.rolling(200).mean()); vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill()
T["up200"] = up200.reindex(T.date).values; T["vix"] = vix.reindex(T.date).values; T["r1"] = nif.pct_change().reindex(T.date).values
tab = pd.read_csv(_SLR + "research/results/h14_option_touch_table.csv"); tab = tab[tab.definition.str.startswith("D2")].copy(); tab["target"] = tab.definition.str.extract(r"\+(\d+)%").astype(int)
tab = tab[((tab.target == 5) & (tab.p >= 88)) | ((tab.target == 10) & (tab.p >= 86)) | ((tab.target == 20) & (tab.p >= 80))]
SIG = {}
for s in T[T.kind == "stock"].und.unique():
    for nm, m in signals(S2.STOCKS[s][S2.STOCKS[s].index >= "2015-01-01"]).items(): SIG.setdefault(nm, []).append(pd.DataFrame({"und": s, "date": m.index[m.values]}))
SIG = {k: pd.concat(v) for k, v in SIG.items()}
COND = {"ALL": lambda d: np.ones(len(d), bool), "VIX>20": lambda d: d.vix > 20, "VIX>25": lambda d: d.vix > 25, "Nifty above 200-DMA": lambda d: d.up200 == True, "Nifty below 200-DMA": lambda d: d.up200 == False,
        "after Nifty -1.5% day": lambda d: d.r1 < -0.015, "after Nifty +1.5% day": lambda d: d.r1 > 0.015}
out = []
for r in tab.itertuples():
    sub = T[(T.kind == r.kind) & (T.type == r.type) & (T.W == r.W) & (T.bucket == r.bucket)]
    if r.cond.startswith("stock signal: "): sub = sub.merge(SIG[r.cond.split(": ", 1)[1]], on=["und", "date"])
    else: sub = sub[COND[r.cond](sub)]
    rec = sub[sub.date >= "2024-07-01"]; t = r.target / 100
    yrs = sub[sub.date <= "2024-06-30"].groupby(sub.date.dt.year).max_up.apply(lambda x: round((x >= t).mean() * 100))
    out.append(dict(pattern=r.cond.replace("stock signal: ", ""), on=r.kind, option="CALL" if r.type == "CE" else "PUT", expiry_bucket=r.bucket, hold_sessions=("to expiry" if r.W == 0 else int(r.W)), target_pct=r.target,
                    dev_n=r.n, dev_prob=r.p, recent_n=len(rec), recent_prob=round(float((rec.max_up >= t).mean()) * 100, 1) if len(rec) else None, worst_year_prob=int(yrs.min()) if len(yrs) else None, years=len(yrs)))
B = pd.DataFrame(out).sort_values(["target_pct", "dev_prob"], ascending=[True, False]); B.to_csv(_SLR + "research/results/h21_pattern_book.csv", index=False)
B["both_periods_90"] = (B.dev_prob >= 90) & (B.recent_prob >= 90)
json.dump(B.to_dict(orient="records"), open(_SLR + "research/results/results_h21_pattern_book.json", "w"), indent=1, default=str)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 100); print(B.to_string(index=False))
