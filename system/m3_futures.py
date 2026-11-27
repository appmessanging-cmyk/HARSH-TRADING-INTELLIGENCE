"""Module 3 - Futures Intelligence: basis/carry, OI, volume, price-OI context, expiry/roll, trend & vol, sizing, stop and exit conditions."""
import numpy as np, pandas as pd
from common import DATA, CFG, tag, lot, futures_roundtrip_cost_pct
from m1_market import atr, f1_state

def analyse(u, df, futs, m1, asof, capital):
    df = df[df.index <= asof]; c = df.c; S0 = float(c.iloc[-1]); t = df.index[-1]
    f = futs[(futs.inst == "FUTIDX") & (futs.sym == u)]; f = f[f.date <= t]
    last = f[f.date == f.date.max()].sort_values("expiry"); out = {"underlying": u, "as_of": str(t.date()), "futures_data_date": str(f.date.max().date())}
    near = last.iloc[0]; nxt = last.iloc[1] if len(last) > 1 else None
    spot_on_fdate = float(c.loc[f.date.max()]) if f.date.max() in c.index else S0
    dte = (near.expiry - f.date.max()).days
    basis = float(near.close - spot_on_fdate); carry = basis / spot_on_fdate * 365 / max(dte, 1) * 100
    hist = f.sort_values("date").groupby("date").first()          # near-month series
    oi_chg5 = float(hist.oi.iloc[-1] / hist.oi.iloc[-6] - 1) * 100 if len(hist) > 6 else None
    vol_rel = float(hist.contracts.iloc[-1] / hist.contracts.iloc[-21:-1].mean()) if len(hist) > 21 else None
    px5 = float(c.iloc[-1] / c.iloc[-6] - 1) * 100
    quad = None if oi_chg5 is None else ("long build-up" if px5 > 0 and oi_chg5 > 0 else "short build-up" if px5 < 0 and oi_chg5 > 0 else "short covering" if px5 > 0 else "long unwinding")
    out["basis_and_roll"] = tag(dict(near_expiry=str(near.expiry.date()), days_to_expiry=int(dte), near_price=float(near.close), basis_pts=round(basis, 1), annualised_carry_pct=round(carry, 2),
                                     next_expiry=str(nxt.expiry.date()) if nxt is not None else None, calendar_spread_pts=round(float(nxt.close - near.close), 1) if nxt is not None else None,
                                     roll_window=bool(dte <= 3)), "C-context", "P3-basis: basis/rollover not predictive; carry used as cost input only")
    out["oi_volume"] = tag(dict(near_oi=float(near.oi), oi_change_5d_pct=round(oi_chg5, 2) if oi_chg5 is not None else None, volume_vs_20d=round(vol_rel, 2) if vol_rel else None,
                                price_change_5d_pct=round(px5, 2), price_oi_quadrant_5d=quad), "C-context", "P3-oi-price: index 'strong long build-up' untested OOS (D); not a signal")
    # trend, vol, sizing, stop (experimental overlay - prospective test only)
    a20 = float(atr(df, 20).iloc[-1]); st = f1_state(c); fc20 = m1["volatility"]["value"]["forecast_annual_pct"][20] / 100
    L = lot(u, t); notional = S0 * L; k_atr, vt = CFG.get("overlay", {}).get("k_atr", 2.5), CFG.get("overlay", {}).get("vol_target", 0.18)
    vt_frac = min(1.0, vt / fc20)
    risk_rs = capital * CFG["risk"]["risk_per_trade_pct"] / 100; stop_dist = k_atr * a20
    lots_risk = int(risk_rs // (stop_dist * L)); lots_vt = int((capital * vt_frac * CFG["risk"]["max_futures_notional_x"]) // notional)
    lots = max(0, min(lots_risk, lots_vt))
    out["trend_vol_sizing"] = tag(dict(f1_state="UP" if st.iloc[-1] == 1 else "NOT UP", atr20_pts=round(a20, 1), forecast_vol_pct=round(fc20 * 100, 2), lot_size=L, notional_per_lot_rs=round(notional),
                                       margin_per_lot_rs_est=round(notional * CFG["risk"]["margin_pct_notional"]), vol_target_fraction=round(vt_frac, 2),
                                       lots_by_risk_budget=lots_risk, lots_by_vol_target=lots_vt, suggested_lots_if_long=lots, stop_distance_pts=round(stop_dist, 1),
                                       stop_level_if_long_today=round(S0 - stop_dist, 1), max_loss_at_stop_rs=round(lots * stop_dist * L + lots * notional * futures_roundtrip_cost_pct()),
                                       exit_rules=["F1 state turns NOT UP (close < 50-DMA x 0.99, or < 200-DMA x 0.98, or 12m momentum < 0)", f"close < peak - {k_atr} x ATR20 (trailing)", "re-entry only on new 20-day high while F1 is UP"],
                                       roll_rule="roll to next month when days_to_expiry <= 3"),
                                  "D", "Overlay ATR2.5 x VT18 chosen by the pre-declared frontier rule on development data (H-2026-11-26-10): forward candidate only; ATR2xVT10 failed the sealed 70% return gate (C1)")
    return out
