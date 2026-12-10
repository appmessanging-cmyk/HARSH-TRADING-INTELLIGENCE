"""H-57 (user 10-Dec-2026: "ek market move sab rules ko ek saath maarta hai - solve this issue"). Descriptive history check of the +0.80 family
(I7 buy call, I8 Nifty sell put, I9 BankNifty sell put) as ONE bet: how often they fire together, how correlated they are, and what a
same-direction group cap does. History 2016-2026 includes the consumed holdout, so this is DESCRIPTIVE ONLY (no selection); the rule is
judged on the forward ledger (shadow, from 2026-12-11). 1 lot at today's lot sizes (NIFTY 65, BANKNIFTY 30), Rs 200 per trade."""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import guard
guard.check("same_direction_group_cap")
R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../results/")
def ld(f, lot, sell, n):
    d = pd.read_csv(R_ + f); d[n] = d.premium * lot * d.result_pct / 100 - 200; d[n + "_risk"] = d.premium * lot * (0.6 if sell else 0.2) + 200
    return d[["date", n, n + "_risk"]]
D = (ld("h27_plus080_call_trades.csv", 65, False, "I7").merge(ld("h27_plus080_sellput_trades.csv", 65, True, "I8"), on="date", how="outer")
     .merge(ld("h27_plus080_bn_sellput_either_trades.csv", 30, True, "I9"), on="date", how="outer").sort_values("date").reset_index(drop=True))
R = ["I7", "I8", "I9"]; risk = D[[r + "_risk" for r in R]].sum(axis=1)
def st(s):
    s = s.fillna(0); c = s.cumsum(); y = s.groupby(pd.to_datetime(D.date).dt.year).sum()
    return dict(total_rs=int(s.sum()), worst_day_rs=int(s.min()), days_below_minus_25k=int((s < -25000).sum()), max_drawdown_rs=int((c - c.cummax()).min()), losing_years=int((y < 0).sum()))
x8 = D.copy(); x8.loc[x8.I9.notna(), "I8"] = np.nan
x9 = D.copy(); x9.loc[x9.I8.notna(), "I9"] = np.nan
xh = D.copy(); m = xh.I8.notna() & xh.I9.notna(); xh.loc[m, ["I8", "I9"]] *= 0.5
out = dict(id="H-2026-12-10-57", note=__doc__, signal_days=len(D), rules_firing_per_day={int(k): int(v) for k, v in D[R].notna().sum(axis=1).value_counts().items()},
           correlation_when_all_fire=D[D[R].notna().all(axis=1)][R].corr().round(2).to_dict(),
           variants={"A. all three, 1 lot (as now)": st(D[R].sum(axis=1)), "B. same-direction group cap Rs 25,000 (H-57)": st(D[R].sum(axis=1) * np.minimum(1, 25000 / risk)),
                     "C. skip I8 when I9 fires": st(x8[R].sum(axis=1)), "D. skip I9 when I8 fires": st(x9[R].sum(axis=1)), "E. I8 and I9 half size when both fire": st(xh[R].sum(axis=1))},
           worst_days=D.assign(total=D[R].sum(axis=1)).nsmallest(5, "total")[["date"] + R + ["total"]].round(0).to_dict("records"))
def agree(X, Y):          # user 10-Dec-2026: when both fire, is the result mostly the same?
    m = D[D[X].notna() & D[Y].notna()]; w1 = m[X] > 0; w2 = m[Y] > 0
    return dict(days=len(m), both_win=int((w1 & w2).sum()), both_lose=int((~w1 & ~w2).sum()), one_win_one_loss=int((w1 ^ w2).sum()))
out["same_result_when_both_fire"] = {"I8+I9": agree("I8", "I9"), "I7+I8": agree("I7", "I8"), "I7+I9": agree("I7", "I9")}
json.dump(out, open(R_ + "results_h57_group_cap.json", "w"), indent=1, default=str)
for k, v in out["variants"].items(): print(k, v)
