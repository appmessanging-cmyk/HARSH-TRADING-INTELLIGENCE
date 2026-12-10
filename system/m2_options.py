"""Module 2 - Options Intelligence. Chain structure, OI, IV/IV rank, RV vs IV vs C2 forecast, Greeks, decay, skew, term structure,
liquidity, expected move, and touch / expiry-beyond probabilities under BOTH the market (IV) and the system (C2 + empirical) distributions."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import numpy as np, pandas as pd
from scipy.stats import norm
from common import DATA, tag, slip_opt, option_leg_cost, flat_cost_pts, lot
VM = {u: pd.read_csv(_SLR + f"research/results/s3_volmetrics_{u}.csv", parse_dates=[0], index_col=0) for u in ["NIFTY", "BANKNIFTY"]}

def atm_iv(ch):
    F = ch.F.iloc[0]; k = ch.iloc[(ch.strike - F).abs().argsort()[:4]]; return float(k.iv.mean())
def iv_history(u, P):
    """Daily ~30-day ATM IV history from the bhavcopy panel (interpolated over listed expiries)."""
    p = P[(P.iv.notna()) & (P["T"] * 365 >= 3)]; rows = {}
    for t, g in p.groupby("date"):
        pts = []
        for e, ge in g.groupby("expiry"):
            F = ge.F.iloc[0]; near = ge.iloc[(ge.strike - F).abs().argsort()[:4]]; pts.append((ge["T"].iloc[0] * 365, near.iv.mean()))
        pts = sorted(pts)
        if not pts: continue
        d, v = zip(*pts); rows[t] = float(np.interp(30, d, v))
    return pd.Series(rows).sort_index()
def pick_delta(ch, typ, d):
    c = ch[(ch.type == typ) & ch.delta.notna()]; return None if c.empty else c.iloc[(c.delta.abs() - d).abs().argsort().iloc[0]]

def analyse(u, chains, P_hist, m1, asof, live=False):
    """chains: {expiry: DataFrame in panel schema (live adds bid/ask/spread_pct)}; m1: Module 1 output (for system distribution)."""
    out = {"underlying": u, "source": "live Upstox chain" if live else "NSE bhavcopy close", "as_of": str(pd.Timestamp(asof).date())}
    exps = sorted(chains); S0 = float(next(iter(chains.values())).S.iloc[0])
    # term structure
    term = []
    for e in exps:
        ch = chains[e]; dte = float(ch["T"].iloc[0] * 365)
        if ch.iv.notna().sum() < 6: continue
        term.append(dict(expiry=str(pd.Timestamp(e).date()), dte=round(dte, 1), forward=round(float(ch.F.iloc[0]), 1), atm_iv_pct=round(atm_iv(ch) * 100, 2)))
    out["term_structure"] = tag(term, "context", "descriptive")
    # IV rank / percentile: history from panel + VM file
    h = VM[u].iv30.dropna() if "iv30" in VM[u] else pd.Series(dtype=float)
    recent = iv_history(u, P_hist[P_hist.date > (h.index.max() if len(h) else pd.Timestamp("2000"))]) if len(P_hist) else pd.Series(dtype=float)
    H = pd.concat([h, recent]).sort_index(); H = H[~H.index.duplicated()]
    dl = [(t["dte"], t["atm_iv_pct"] / 100) for t in term]; iv30 = float(np.interp(30, *zip(*dl))) if dl else np.nan
    y1 = H[H.index >= pd.Timestamp(asof) - pd.DateOffset(years=1)]
    ivr = (iv30 - y1.min()) / (y1.max() - y1.min()) if len(y1) > 50 else np.nan; ivp = float((y1 < iv30).mean()) if len(y1) > 50 else np.nan
    rv20 = m1["volatility"]["value"]["realised_20d_pct"] / 100; fc20 = m1["volatility"]["value"]["forecast_annual_pct"][20] / 100
    out["implied_vol"] = tag(dict(iv30_pct=round(iv30 * 100, 2), iv_rank_1y=round(ivr, 2) if ivr == ivr else None, iv_percentile_1y=round(ivp * 100, 1) if ivp == ivp else None,
                                  realised_20d_pct=round(rv20 * 100, 2), system_forecast_20d_pct=round(fc20 * 100, 2),
                                  iv_minus_forecast_pts=round((iv30 - fc20) * 100, 2), iv_minus_realised_pts=round((iv30 - rv20) * 100, 2)),
                             "B", "P3-vrp descriptive (IV>RV 73% of days); forecast is C2 (A). Richness alone did NOT make premium selling profitable.")
    # per-expiry analysis (nearest two)
    per = {}
    for e in exps[:3]:
        ch = chains[e].copy(); ch = ch[ch.iv.notna()]
        if len(ch) < 6: continue
        F = float(ch.F.iloc[0]); T = float(ch["T"].iloc[0]); dte_tr = max(1, int(round(T * 365 * 252 / 365)))
        both = set(ch[ch.type == "CE"].strike) & set(ch[ch.type == "PE"].strike)          # ATM strike must have BOTH a call and a put (fixed 2-Dec-2026)
        if not both: continue
        cs = ch[(ch.type == "CE") & ch.strike.isin(both)]
        ac = cs.iloc[(cs.strike - F).abs().argsort().iloc[0]]; ap = ch[(ch.type == "PE") & (ch.strike == ac.strike)].iloc[0]
        straddle = float(ac.px + ap.px)
        p25, c25 = pick_delta(ch, "PE", .25), pick_delta(ch, "CE", .25)
        skew = float(p25.iv - c25.iv) * 100 if p25 is not None and c25 is not None else None
        # OI structure (context only - walls/PCR have no predictive value: P3-oi)
        oi = ch.pivot_table(index="strike", columns="type", values="oi", aggfunc="sum").fillna(0)
        doi = ch.pivot_table(index="strike", columns="type", values="chg_oi", aggfunc="sum").fillna(0)
        pcr = float(oi.get("PE", pd.Series(0)).sum() / max(oi.get("CE", pd.Series(1)).sum(), 1))
        _S = float(m1.get("price") or F)      # the same price the app shows
        _ce_up = oi["CE"][oi.index >= _S] if "CE" in oi else pd.Series(dtype=float); _pe_dn = oi["PE"][oi.index <= _S] if "PE" in oi else pd.Series(dtype=float)
        # 10-Dec-2026: a ceiling is the biggest call OI AT OR ABOVE the forward and a floor the biggest put OI AT OR BELOW it (the whole-chain
        # maximum could sit on the wrong side of the shown price, e.g. a BANKNIFTY "floor" above the price); the whole-chain maxima are kept as *_max_any
        walls = dict(call_wall=float(_ce_up.idxmax()) if len(_ce_up) and _ce_up.max() > 0 else None, put_wall=float(_pe_dn.idxmax()) if len(_pe_dn) and _pe_dn.max() > 0 else None,
                     call_oi_max_any=float(oi["CE"].idxmax()) if "CE" in oi else None, put_oi_max_any=float(oi["PE"].idxmax()) if "PE" in oi else None,
                     max_call_oi_add=float(doi["CE"].idxmax()) if "CE" in doi else None, max_put_oi_add=float(doi["PE"].idxmax()) if "PE" in doi else None)
        # liquidity
        near = ch[(ch.strike - F).abs() <= 0.05 * F]
        liq = dict(median_spread_pct_near_atm=round(float(near.spread_pct.median()), 2) if "spread_pct" in near and near.spread_pct.notna().any() else None,
                   atm_volume_contracts=float(ac.contracts + ap.contracts), atm_oi=float(ac.oi + ap.oi),
                   modelled_slippage_pts_atm_straddle=round(slip_opt(u, ac.px, ac.delta) + slip_opt(u, ap.px, ap.delta), 2))
        # expected move: market vs system
        sig_sys = m1["_sigma"].get(5 if dte_tr <= 7 else 20, fc20)
        sys_move = S0 * sig_sys * np.sqrt(dte_tr / 252) * np.sqrt(2 / np.pi)       # E|move| under system vol (normal approx)
        mkt_move = straddle * np.exp(0.065 * T)
        # probability table (strikes within +-2 sigma): market (lognormal IV) vs system (C2 MC)
        paths = m1_paths(m1, dte_tr, sig_sys, S0)
        ST = S0 * np.exp(paths[:, -1]); hi = S0 * np.exp(paths.max(axis=1)); lo = S0 * np.exp(paths.min(axis=1))
        rows = []
        sd = F * atm_iv(ch) * np.sqrt(T)
        for K in sorted(ch.strike.unique()):
            if abs(K - F) > 2 * sd: continue
            iv_k = ch[ch.strike == K].iv.mean(); d2 = (np.log(F / K) - 0.5 * iv_k ** 2 * T) / (iv_k * np.sqrt(T))
            above_mkt = norm.cdf(d2); touch_mkt = min(1, 2 * (above_mkt if K > F else 1 - above_mkt))
            ce_ = ch[(ch.strike == K) & (ch.type == "CE")]; pe_ = ch[(ch.strike == K) & (ch.type == "PE")]
            g_ = lambda d, col: (round(float(d[col].iloc[0]), 5) if len(d) and col in d and d[col].iloc[0] == d[col].iloc[0] else None)
            rows.append(dict(strike=K, ce_px=g_(ce_, "px"), pe_px=g_(pe_, "px"), ce_oi=g_(ce_, "oi"), pe_oi=g_(pe_, "oi"), ce_chg_oi=g_(ce_, "chg_oi"), pe_chg_oi=g_(pe_, "chg_oi"),
                             ce_delta=g_(ce_, "delta"), pe_delta=g_(pe_, "delta"), gamma=g_(ce_, "gamma"), ce_theta=g_(ce_, "theta"), pe_theta=g_(pe_, "theta"), vega=g_(ce_, "vega"),
                             ce_spread_pct=g_(ce_, "spread_pct"), pe_spread_pct=g_(pe_, "spread_pct"), iv_pct=round(iv_k * 100, 2), p_expire_above_market=round(above_mkt * 100, 1), p_expire_above_system=round(float((ST > K).mean()) * 100, 1),
                             p_touch_market_approx=round(touch_mkt * 100, 1), p_touch_system=round(float(((hi >= K) if K >= S0 else (lo <= K)).mean()) * 100, 1)))
        theta_day = float(ac.theta + ap.theta)
        g = dict(dte_calendar=round(T * 365, 1), dte_trading=dte_tr, forward=round(F, 1), atm_strike=float(ac.strike), atm_straddle=round(straddle, 2),
                 expected_move_market_pts=round(mkt_move, 1), expected_move_system_pts=round(sys_move, 1), system_over_market=round(sys_move / mkt_move, 3),
                 atm_greeks_straddle=dict(delta=round(float(ac.delta + ap.delta), 3), gamma=round(float(ac.gamma + ap.gamma), 6), vega=round(float(ac.vega + ap.vega), 2), theta_per_day=round(theta_day, 2)),
                 decay_share_per_day_pct=round(-theta_day / straddle * 100, 2), skew_25d_put_minus_call_pts=round(skew, 2) if skew is not None else None,
                 pcr_oi=round(pcr, 2), oi_walls=walls, liquidity=liq, strike_probabilities=rows)
        per[str(pd.Timestamp(e).date())] = g
    out["expiries"] = tag(per, "B", "Greeks R^2 0.995 (P3); expected-move comparison uses C2 (A); OI walls/PCR are context only (P3-oi: no predictive value); system touch probs uncalibrated (I4)")
    out["_chains"] = chains
    return out

def m1_paths(m1, days, sigma, S0=None):
    """Log-return paths for `days` trading days at annual vol `sigma`, from Module 1's bootstrapped unit shocks."""
    Z = m1["_unit"]
    if days > Z.shape[1]: Z = np.concatenate([Z, Z[np.random.default_rng(1).permutation(len(Z))]], axis=1)
    return np.cumsum(Z[:, :days] * sigma / np.sqrt(252), axis=1)
