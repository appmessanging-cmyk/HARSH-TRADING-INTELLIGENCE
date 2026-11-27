"""H-2026-11-27-24: can the daily patterns be traded DURING the session? For each day 2022-2026, rebuild today's candle from 30-min bars up to a cut time,
run the same signals, and compare with the signal on the real close. Precision = of intraday fires, % still firing at the close."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))).replace("\\", "/").rstrip("/") + "/"
import sys, json, numpy as np, pandas as pd, multiprocessing as mp
sys.path.insert(0, _SLR + "research/code"); import s2_common as S2
src = open(_SLR + "research/code/h11_stock_techniques.py").read(); exec(src[src.index("VIX = S2.VIX.copy()"):src.index("H = [")])
BOOK = pd.read_csv(_SLR + "research/results/h21_pattern_book.csv"); BOOK = BOOK[BOOK.on == "stock"]; PATS = [p for p in BOOK.pattern.unique() if not p.startswith(("after Nifty", "VIX", "Nifty", "ALL"))]
CUTS = ["10:15", "11:45", "13:15", "14:15", "15:00"]
def one(s):
    D = S2.ohlc(_SLR + f"data/stk/{s}.csv"); I = pd.read_csv(_SLR + f"data/stk30/{s}.csv", parse_dates=["t"]); I["d"] = I.t.dt.normalize(); out = []
    days = [d for d in D.index if d >= pd.Timestamp("2022-03-01") and d in set(I.d)]
    full = signals(D[D.index >= "2020-01-01"])
    for d in days:
        hist = D[(D.index < d) & (D.index >= d - pd.Timedelta(days=500))]; g = I[I.d == d]
        for cut in CUTS:
            b = g[g.t < d + pd.Timedelta(cut + ":00")]
            if b.empty: continue
            row = pd.DataFrame([[b.o.iloc[0], b.h.max(), b.l.min(), b.c.iloc[-1], b.v.sum()]], index=[d], columns=["o", "h", "l", "c", "v"])
            x = pd.concat([hist, row[[c for c in row.columns if c in hist.columns]]]); sg = signals(x)
            for p in PATS:
                if p in sg and p in full: out.append((s, d, cut, p, bool(sg[p].iloc[-1]), bool(full[p].get(d, False)), float(b.c.iloc[-1] / D.c.loc[d] - 1)))
    return out
if __name__ == "__main__":
    import glob; S = [f.split("/")[-1][:-4] for f in glob.glob(_SLR + "data/stk30/*.csv")]
    with mp.Pool(4) as pool: R = sum(pool.map(one, S), [])
    R = pd.DataFrame(R, columns=["stock", "date", "cut", "pattern", "intraday", "close", "px_vs_close"]); R.to_parquet(_SLR + "research/results/h24_intraday_signals.parquet")
    A = R.groupby(["cut", "pattern"]).apply(lambda g: pd.Series(dict(close_fires=int(g.close.sum()), intraday_fires=int(g.intraday.sum()), still_at_close_pct=round(g[g.intraday].close.mean() * 100, 1) if g.intraday.any() else None,
                                                                   caught_pct=round(g[g.close].intraday.mean() * 100, 1) if g.close.any() else None))).reset_index()
    A.to_csv(_SLR + "research/results/h24_intraday_agreement.csv", index=False)
    S_ = A.groupby("cut")[["still_at_close_pct", "caught_pct"]].median(); json.dump({"by_cut_median": S_.to_dict(), "table": A.to_dict("records")}, open(_SLR + "research/results/results_h24_intraday.json", "w"), indent=1, default=str)
    pd.set_option("display.width", 200); print(S_); print(A[A.cut.isin(["13:15", "15:00"])].to_string(index=False))
