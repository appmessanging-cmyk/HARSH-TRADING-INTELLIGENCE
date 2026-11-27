"""Forecast dashboard engine (Part 10): 1M/5M/30M/60M intraday, daily, 5/20/30/60 sessions.
Direction is never forecast (failed at every horizon); magnitude/range are shown with their evidence status. Intraday ranges are EXPERIMENTAL."""
import json, urllib.parse, numpy as np, pandas as pd
import common
from common import CFG, tag
import m1_market as M1
S5 = json.load(open(common.ROOT + "research/results/results_s5.json")); S5L = json.load(open(common.ROOT + "research/results/results_s5_long.json"))
IST = "Asia/Kolkata"
def intraday_today(u):
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try: c = json.loads(common.curl(f"https://api.upstox.com/v3/historical-candle/intraday/{key}/minutes/1")).get("data", {}).get("candles", [])
    except Exception: c = []
    if not c: return pd.DataFrame()
    d = pd.DataFrame(c, columns=["t", "o", "h", "l", "c", "v", "oi"]); d["t"] = pd.to_datetime(d.t).dt.tz_localize(None); return d.set_index("t").sort_index()[["o", "h", "l", "c"]]
def seasonal_profile(u):
    """Mean |1-min log return| by minute of session from development-period intraday data (<= 2024-06), normalised to mean 1."""
    f = common.ROOT + f"data/intraday/{'NIFTY' if u == 'NIFTY' else 'BANKNIFTY'}.parquet"
    try: d = pd.read_parquet(f)
    except Exception: return None, None
    d = d[d.index <= "2024-06-30"]; r = np.log(d.c).groupby(d.index.date).diff().abs()
    mi = (d.index.hour - 9) * 60 + d.index.minute - 15; prof = r.groupby(mi).mean(); prof = prof / prof.mean()
    # empirical standardised quantiles of forward h-minute returns (dev only)
    lr = np.log(d.c).groupby(d.index.date).diff(); sig = lr.abs().groupby(d.index.date).transform(lambda x: x.rolling(30, min_periods=10).mean().shift(1)) * np.sqrt(np.pi / 2)
    q = {}
    for h in [1, 5, 30, 60]:
        fwd = np.log(d.c).groupby(d.index.date).shift(-h) - np.log(d.c); z = (fwd / (sig * np.sqrt(h))).replace([np.inf, -np.inf], np.nan).dropna()
        q[h] = [float(x) for x in np.quantile(z.iloc[::7], [0.1, 0.9])] + [float(z.abs().iloc[::7].mean())]
    return prof, q
_PROF = {}
def horizons(u, df, asof, m1, live_session):
    out = {}; S0 = m1["price"]
    if u not in _PROF: _PROF[u] = seasonal_profile(u)
    prof, q = _PROF[u]; it = intraday_today(u); now = pd.Timestamp.now(tz="UTC").tz_convert(IST).tz_localize(None)

    for h, key in [(1, "engine_1min"), (5, "engine_5min"), (30, "engine_30min"), (60, "engine_60min")]:
        e = S5[key]; ev = dict(direction_auc=e["boosting"]["auc"], direction_net_bp_after_costs=e["boosting"]["top10_net_bp"], magnitude_auc=e["magnitude_auc"])
        if it.empty or q is None:
            out[f"{h}M"] = dict(status="INSUFFICIENT DATA", note="no intraday data available", evidence=ev); continue
        lr = np.log(it.c).diff().dropna(); sig1 = float(lr.abs().iloc[-30:].mean() * np.sqrt(np.pi / 2)) if len(lr) >= 10 else np.nan
        last = it.index[-1]; mi = (last.hour - 9) * 60 + last.minute - 15
        seas = float(np.mean([prof.get(min(374, mi + k), 1.0) for k in range(1, h + 1)]) / max(prof.get(mi, 1.0), 1e-6)) if prof is not None else 1.0
        sc = sig1 * np.sqrt(h) * min(max(seas, 0.5), 2.0); lo, hi, mabs = q[h]
        out[f"{h}M"] = dict(status="EXPERIMENTAL" if live_session else "DATA STALE", as_of_bar=str(last), price=round(float(it.c.iloc[-1]), 2),
                            expected_abs_move_pts=round(float(it.c.iloc[-1]) * mabs * sc, 1), range_80_pts=[round(float(it.c.iloc[-1]) * np.expm1(lo * sc), 1), round(float(it.c.iloc[-1]) * np.expm1(hi * sc), 1)],
                            direction="no forecast (tested AUC %.3f, loses %.2f bp per trade after costs)" % (ev["direction_auc"], -ev["direction_net_bp_after_costs"]), evidence=ev,
                            note=("market closed: values describe the last minutes of the session; refresh during market hours" if not live_session else "range from recent 1-min volatility x time-of-day profile (development data); not calibrated on unseen data"))
    v = m1["volatility"]["value"]; rg = m1["expected_range"]["value"]
    d1 = M1.evt_var(df[df.index <= asof])[0] if len(df) > 300 else None
    sig5 = m1["_sigma"][5]
    out["Daily"] = dict(status="EXPERIMENTAL", expected_abs_move_pts=round(S0 * sig5 / np.sqrt(252) * np.sqrt(2 / np.pi), 1), range_80_pts=[round(-1.2816 * S0 * sig5 / np.sqrt(252), 1), round(1.2816 * S0 * sig5 / np.sqrt(252), 1)],
                        evt_99_loss_pct=m1["downside"]["value"]["evt_var99_1d_pct"], direction="no forecast (tested AUC %.3f)" % S5["engine_daily"]["dir"][0],
                        evidence=dict(direction_auc=S5["engine_daily"]["dir"][0], big_move_auc=S5["engine_daily"]["big_move"][0], tail_auc=S5["engine_daily"]["tail_dd"][0]), note="5-session C2 vol scaled to one day; EVT tail")
    for h in [5, 20]:
        r = rg[f"{h}d"]; out[f"{h} sessions"] = dict(status="VALIDATED (volatility)" if h == 20 else "EXPERIMENTAL", vol_forecast_pct=v["forecast_annual_pct"][h], range_5_95_price=[r["price"]["q05"], r["price"]["q95"]],
                                                 one_sigma_pct=r["one_sigma_pct"], direction="no forecast (direction failed: C4 sealed AUC 0.530)", note="C2 volatility validated on 53 sealed instruments (20d); bands approximate (gate marginal)" if h == 20 else "C2 at 5 sessions (not separately sealed-tested)")
    for h, key in [(30, "engine_30_sessions"), (60, "engine_60_sessions"), (90, "engine_90_sessions"), (120, None), (180, "engine_180_sessions")]:
        fc, se, V = M1.vol_forecast(df, h, asof); s = float(fc.iloc[-1]) * np.sqrt(h / 252); c = df.c[df.index <= asof]
        z = (np.log(c.shift(-h) / c) / (fc.reindex(c.index) * np.sqrt(h / 252))).dropna(); q5, q95 = np.quantile(z, [0.05, 0.95])
        e = S5.get(key) or S5L.get(key) or {"dir": [None], "big_move": [None], "tail_dd": [None]}; out[f"{h} sessions"] = dict(status="EXPERIMENTAL", vol_forecast_pct=round(float(fc.iloc[-1]) * 100, 2), range_5_95_price=[round(S0 * np.exp(q5 * s), 1), round(S0 * np.exp(q95 * s), 1)],
                                                 direction=("no forecast (tested AUC %.3f)" % e["dir"][0]) if e["dir"][0] is not None else "no forecast (not separately tested at 120 sessions; 90/180 failed)", evidence=dict(direction_auc=e["dir"][0], big_move_auc=e["big_move"][0], tail_auc=e["tail_dd"][0]),
                                                 note="C2 specification refit at this horizon; not sealed-tested at this horizon")
    return out
