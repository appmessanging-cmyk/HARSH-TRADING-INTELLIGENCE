"""Analyse H-14 paths: best probability under each success definition, with the gross expectancy of the same rule."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
T = pd.read_parquet(_SLR + "research/results/h14_option_paths.parquet"); T["date"] = pd.to_datetime(T.date)
T["kind"] = np.where(T.und.isin(["NIFTY", "BANKNIFTY"]), "index", "stock")
# conditions
vix = S2.VIX.reindex(pd.date_range("2015-01-01", "2026-12-31")).ffill(); nif = S2.NIFTY.c; n200 = nif.rolling(200).mean()
T["vix"] = vix.reindex(T.date).values; T["nifty_up200"] = (nif > n200).reindex(T.date).values
T["nifty_ret1"] = (nif.pct_change()).reindex(T.date).values
cond = {"ALL": lambda d: np.ones(len(d), bool), "VIX>20": lambda d: d.vix > 20, "VIX>25": lambda d: d.vix > 25, "Nifty above 200-DMA": lambda d: d.nifty_up200 == True,
        "Nifty below 200-DMA": lambda d: d.nifty_up200 == False, "after Nifty -1.5% day": lambda d: d.nifty_ret1 < -0.015, "after Nifty +1.5% day": lambda d: d.nifty_ret1 > 0.015}
# stock signals (calls)
sig_rows = []
for s in T[T.kind == "stock"].und.unique():
    Sg = signals(S2.STOCKS[s][S2.STOCKS[s].index >= "2015-01-01"])
    for nm, m in Sg.items(): sig_rows.append(pd.DataFrame({"und": s, "date": m.index[m.values], "sig": nm}))
SIG = pd.concat(sig_rows)
def summ(d, col):
    months = d.date.dt.to_period("M").nunique()
    return dict(n=int(len(d)), months=int(months), p=round(float((d[col] > 0).mean()) * 100, 1), exp=round(float(d[col].mean()) * 100, 1), med=round(float(d[col].median()) * 100, 1))
res = []
DEV = T[T.date <= "2024-06-30"]; REC = T[T.date >= "2024-07-01"]
cols_tb = [c for c in T.columns if c.startswith("tb")]
def scan(sub, label):
    for (kind, typ, W, bucket), g in sub.groupby(["kind", "type", "W", "bucket"]):
        # D1
        res.append(dict(cond=label, kind=kind, type=typ, W=W, bucket=bucket, definition="D1 close in profit", **summ(g, "close_ret")))
        # D2 touch target (no stop): success = max_up >= t ; expectancy if you SELL at target when touched else exit at window close
        for t_ in [0.05, 0.10, 0.20, 0.30, 0.50, 1.00]:
            gg = g.assign(r=np.where(g.max_up >= t_, t_, g.close_ret))
            res.append(dict(cond=label, kind=kind, type=typ, W=W, bucket=bucket, definition=f"D2 touch +{int(t_ * 100)}% (no stop)", **summ(gg, "r")))
        for c in cols_tb:
            res.append(dict(cond=label, kind=kind, type=typ, W=W, bucket=bucket, definition=f"D3 target +{c.split('_')[0][2:]}% before stop -{c.split('_s')[1]}%", **summ(g, c)))
for nm, f in cond.items(): scan(DEV[f(DEV)], nm)
dev_stock = DEV[(DEV.kind == "stock") & (DEV.type == "CE")].merge(SIG, on=["und", "date"])
for nm, g in dev_stock.groupby("sig"): scan(g, "stock signal: " + nm)
R = pd.DataFrame(res); R = R[(R.n >= 200) & (R.months >= 20)]
R.to_csv(_SLR + "research/results/h14_option_touch_table.csv", index=False)
out = {}
for dfn in ["D1", "D2", "D3"]:
    for b in ["FAR >=20d", "NEAR <20d"]:
        x = R[R.definition.str.startswith(dfn) & (R.bucket == b)].sort_values(["p", "exp"], ascending=False)
        out[f"{dfn} | {b}"] = x.head(15).to_dict(orient="records")
        print(f"\n==== {dfn} | {b}: top by probability (n>=200, >=20 months) ====\n", x.head(10).to_string(index=False))
    x20 = R[(R.definition.str.contains(r"\+20%")) & R.definition.str.startswith(dfn)]
    for b in ["FAR >=20d", "NEAR <20d"]:
        y = x20[x20.bucket == b].sort_values(["p", "exp"], ascending=False); out[f"+20% | {dfn} | {b}"] = y.head(10).to_dict(orient="records")
        print(f"\n---- +20% target | {dfn} | {b} ----\n", y.head(8).to_string(index=False))
# recent-period check of the top D2/D3 rules (consumed data, descriptive)
chk = []
for dfn in ["D2 | FAR >=20d", "D2 | NEAR <20d", "D3 | FAR >=20d", "D3 | NEAR <20d"]:
    for r in out[dfn][:3]:
        sub = REC[(REC.kind == r["kind"]) & (REC.type == r["type"]) & (REC.W == r["W"]) & (REC.bucket == r["bucket"])]
        if r["cond"] != "ALL" and not r["cond"].startswith("stock signal"): sub = sub[cond[r["cond"]](sub)]
        if r["cond"].startswith("stock signal"): sub = sub.merge(SIG[SIG.sig == r["cond"].split(": ", 1)[1]], on=["und", "date"])
        if r["definition"].startswith("D2"):
            t_ = int(r["definition"].split("+")[1].split("%")[0]) / 100; sub = sub.assign(x=np.where(sub.max_up >= t_, t_, sub.close_ret))
        else:
            tg, st = r["definition"].split("+")[1].split("%")[0], r["definition"].split("-")[1].split("%")[0]; sub = sub.assign(x=sub[f"tb{tg}_s{st}"])
        chk.append(dict(rule=f"{r['cond']} | {r['kind']} {r['type']} W={r['W']} | {r['definition']}", dev_p=r["p"], dev_exp=r["exp"], recent=summ(sub, "x") if len(sub) else None))
print("\nRECENT (Jul-2024+, consumed, descriptive):"); [print(" ", c) for c in chk]
json.dump(dict(top=out, recent_check=chk, rows_tested=int(len(R))), open(_SLR + "research/results/results_h14_option_touch.json", "w"), indent=1, default=str)
