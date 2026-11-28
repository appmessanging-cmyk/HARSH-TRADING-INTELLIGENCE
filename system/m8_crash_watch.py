"""Crash-buy watch (H-2026-11-27-19). Trigger: India VIX closes >= 30 for the first time after 60 days below 30 (one trade per crash episode).
Trade (EXPERIMENTAL, forward watch): buy a NIFTY call, strike ~80% of spot, on the quarterly/half-yearly expiry nearest to 215 days, hold ~215 days or to expiry.
History (model-priced, 8 episodes 2009-2022): 8/8 profitable at fair price; 75% if paid 1.25x fair; 12% if paid 2x. Live long-dated Nifty options trade at ~0.94-1.04x model."""
import numpy as np, pandas as pd
from scipy.stats import norm
import common
from common import tag
def _bs(S, K, T, s, R=0.065, Q=0.012):
    d1 = (np.log(S / K) + (R - Q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return S * np.exp(-Q * T) * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2)
def status(nifty_df, live=False):
    import s2_common as S2
    vix = S2.VIX.copy(); c = nifty_df.c; v = vix.reindex(c.index).ffill()
    last_v = float(v.iloc[-1]); above = v >= 30
    # episode logic: first close >= 30 after 60 calendar days below
    prev_on = v.index[above.values][:-1] if above.iloc[-1] else v.index[above.values]
    last_on = prev_on[-1] if len(prev_on) else None
    triggered_today = bool(above.iloc[-1] and (last_on is None or (c.index[-1] - last_on).days > 60))
    in_episode = bool(above.iloc[-1])
    out = dict(vix=round(last_v, 2), trigger_level=30, distance_pts=round(30 - last_v, 2), triggered_today=triggered_today, in_episode=in_episode,
               last_episode_start=None, rule="India VIX closes >= 30 for the first time after 60 days below 30 -> buy NIFTY ~80%-strike call, expiry ~215 days (quarterly/half-yearly), hold ~215 days",
               history="8 crash episodes 2009-2022 (model-priced): 8/8 profitable at fair price, average +87%, worst +3%; paying 1.25x fair -> 75% win; 2x -> 12%. Nifty itself rose in all 8 over 215 days (+4.7% to +87%), but fell up to -27% in between (2020).",
               caution="Only 8 episodes; one trade per crash; option must be bought near fair value (ask <= 1.10 x model); deep-ITM long-dated options need large capital (~24% of index value per unit).")
    eps = []; lo = None
    for t in v.index[above.values]:
        if lo is None or (t - lo).days > 60: eps.append(str(t.date()))
        lo = t
    out["episodes"] = eps; out["last_episode_start"] = eps[-1] if eps else None
    plan = None
    if live:
        try:
            import data_fo
            S = float(c.iloc[-1]); ex = [e for e in data_fo.live_expiries("NIFTY") if pd.Timestamp(e).month in (3, 6, 12)]
            ex = sorted(ex, key=lambda e: abs((pd.Timestamp(e) - pd.Timestamp.today().normalize()).days - 215))
            e = ex[0]; ch = data_fo.live_chain("NIFTY", e); ce = ch[ch.type == "CE"]; r = ce.iloc[(ce.strike - 0.80 * S).abs().argmin()]
            T = (pd.Timestamp(e) - pd.Timestamp.today().normalize()).days / 365; model = float(_bs(S, r.strike, T, max(last_v, 10) / 100))
            ratio = float(r.ask / model) if r.ask == r.ask and r.ask > 0 else None
            plan = dict(contract=f"NIFTY {e} {r.strike:.0f} CE", expiry=e, strike=float(r.strike), bid=r.bid, ask=r.ask, ltp=r.ltp, model_price=round(model, 1), ask_over_model=round(ratio, 3) if ratio else None,
                        lot=common.lot("NIFTY", pd.Timestamp.today()), cost_per_lot_rs=round(float(r.ask) * common.lot("NIFTY", pd.Timestamp.today())) if r.ask == r.ask else None,
                        price_ok=bool(ratio is not None and ratio <= 1.10), open_interest=float(r.oi))
        except Exception as e_: plan = dict(error=str(e_))
    out["contract_if_triggered"] = plan
    out["action_today"] = ("BUY (history-tested only, at your own risk) - crash trigger fired today" if triggered_today and plan and plan.get("price_ok") else
                           "Trigger fired but option price is far above fair value - do not buy" if triggered_today else
                           "In a high-VIX episode that started earlier - the one trade per crash was due on the first day" if in_episode else
                           f"No crash. Waiting: VIX {last_v:.1f} must close at or above 30.")
    return tag(out, "D", "H-2026-11-27-19: 8 episodes, model-priced; forward watch item, not validated")
