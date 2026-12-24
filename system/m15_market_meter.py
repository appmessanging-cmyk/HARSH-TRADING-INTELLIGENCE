"""'True market' meter (SYS-4.9, 1-Dec-2026). Since the closing auction (CAS) the official NIFTY/BANKNIFTY close carries an auction
jump: on 30-Nov NIFTY was frozen at 25,971.55 from 3:15 PM but closed officially at 26,150.55, so the next day's 'index % change'
looked 0.7% worse than the real market. Options follow the FUTURES (which trade continuously), not the auction close.
For each index this module reports: official change, futures change (same-expiry front month vs its previous close), the previous
session's auction jump (official close vs the last free 3:14 PM price) and, during the auction, whether the index is frozen.
Also records one raw quote of an F&O stock during the auction (to learn whether Upstox shows an indicative auction price)."""
import json, gzip, os, urllib.parse, pandas as pd
import common
from common import curl
IDX = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank"}
PROBE = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank", "RELIANCE": "NSE_EQ|INE002A01018", "HDFCBANK": "NSE_EQ|INE040A01034", "ICICIBANK": "NSE_EQ|INE090A01021", "INFY": "NSE_EQ|INE009A01021", "ADANIENT": "NSE_EQ|INE423A01024"}
# 2-Dec-2026 finding: during the auction Upstox shows NO indicative price, but the depth shows auction MARKET orders at the circuit
# limits (buy at the upper, sell at the lower) - RELIANCE 3:22 PM: 198,307 buy vs 18,172 sell -> close +0.42% above the frozen price.
# Recorded for several stocks to measure whether this imbalance predicts the auction close (descriptive; not a strategy yet).

def _j(url):
    try: return json.loads(curl(url) or "{}")
    except Exception: return {}
def _quote(k):
    q = list((_j("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote(k)).get("data") or {}).values())
    return q[0] if q else {}
def _mins(k, day):
    u = urllib.parse.quote(k); now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    url = (f"https://api.upstox.com/v3/historical-candle/intraday/{u}/minutes/1" if str(day) == str(now.date())
           else f"https://api.upstox.com/v3/historical-candle/{u}/minutes/1/{day}/{day}")
    r = (_j(url).get("data") or {}).get("candles") or []
    if not r: return pd.Series(dtype=float)
    d = pd.DataFrame([x[:5] for x in r], columns=["t", "o", "h", "l", "c"]); d["t"] = pd.to_datetime(d.t)
    return d.set_index("t").c.sort_index()
def front_future(name, today):
    try: M = json.load(gzip.open(common.DATA + "nse.json.gz"))
    except Exception: return None
    f = [x for x in M if x.get("instrument_type") == "FUT" and str(x.get("trading_symbol", "")).startswith(name + " FUT")]
    f = [x for x in f if pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").date() >= today]
    return min(f, key=lambda x: int(x["expiry"]))["instrument_key"] if f else None

def _fear_premium():
    """Fear premium = VIX minus 20-day realised vol (annualised).
    Historical edge: top-decile fear premium → fwd20d +3.47%, 68.8% win (n=439).
    Combined with 5%+ drawdown → fwd20d +3.39%, 73.8% win (n=191).
    VIX 25-35 regime → fwd20d +3.59%, 76.6% win (n=394)."""
    try:
        nifty = pd.read_csv(common.DATA + "NIFTY.csv", parse_dates=["t"]).set_index("t").sort_index()
        vix = pd.read_csv(common.DATA + "VIX.csv", parse_dates=["t"]).set_index("t").sort_index()
        df = nifty.join(vix[["c"]].rename(columns={"c": "vix"}), how="inner")
        df["ret"] = df["c"].pct_change()
        rv20 = df["ret"].rolling(20).std().iloc[-1] * (252 ** 0.5) * 100
        cur_vix = df["vix"].iloc[-1]
        fear = cur_vix - rv20
        # percentile rank over trailing 1yr
        fear_series = df["vix"] - df["ret"].rolling(20).std() * (252 ** 0.5) * 100
        rank_1y = fear_series.iloc[-252:].rank(pct=True).iloc[-1] if len(fear_series) >= 252 else None
        # drawdown
        peak = df["c"].cummax(); dd = ((df["c"].iloc[-1] - peak.iloc[-1]) / peak.iloc[-1]) * 100
        # VIX regime bucket
        regime = "extreme" if cur_vix >= 35 else "high" if cur_vix >= 25 else "elevated" if cur_vix >= 20 else "normal" if cur_vix >= 15 else "low"
        # composite opportunity score (0-100)
        fear_score = (rank_1y or 0.5) * 25
        vix_pct = df["vix"].iloc[-252:].rank(pct=True).iloc[-1] if len(df) >= 252 else 0.5
        vix_score = vix_pct * 25
        mom3 = df["c"].pct_change(63).iloc[-1]
        mom_rank = df["c"].pct_change(63).iloc[-252:].rank(pct=True).iloc[-1] if len(df) >= 315 else 0.5
        mom_score = (1 - mom_rank) * 25
        dom = pd.Timestamp.now().day
        tom_score = 25 if (dom <= 3 or dom >= 28) else 10
        composite = round(fear_score + vix_score + mom_score + tom_score)
        label = "HIGH OPPORTUNITY" if composite >= 70 else "OPPORTUNITY" if composite >= 55 else "NEUTRAL" if composite >= 35 else "LOW"
        # --- Capital Deployment Score (extends composite with VRP + DD depth) ---
        vrp = fear  # VRP = IV - RV = fear premium
        vrp_score = min(max(vrp, 0), 15) / 15 * 25
        dd_depth_score = min(max(-dd, 0), 20) / 20 * 25
        vix_deploy = min(max(cur_vix - 10, 0), 30) / 30 * 25
        mr_score = min(max(-mom3, 0), 0.15) / 0.15 * 12.5 + 12.5
        deploy_score = round(vrp_score + dd_depth_score + vix_deploy + mr_score)
        deploy_label = ("DEPLOY MAX" if deploy_score >= 80 else "DEPLOY HIGH" if deploy_score >= 60
                        else "NORMAL" if deploy_score >= 40 else "CONSERVE")
        # --- Golden Combo Alert: VRP>10 + DD>5% + VIX>25 → 81% WR, +4.94% fwd20d ---
        golden_combo = vrp > 10 and dd < -5 and cur_vix > 25
        # --- Theta Edge: option sellers' edge by VIX level ---
        theta_edge = ("excellent +1.31pp" if cur_vix >= 25 else "good +1.09pp" if cur_vix >= 20
                       else "normal +0.69pp" if cur_vix >= 15 else "base +0.52pp")
        return dict(fear_premium=round(fear, 1), rv20=round(rv20, 1), vix=round(cur_vix, 1),
                    fear_rank_1y=round(rank_1y, 2) if rank_1y else None, drawdown_pct=round(dd, 1),
                    vix_regime=regime, composite_score=composite, composite_label=label,
                    mom3_pct=round(mom3 * 100, 1), tom_bonus=dom <= 3 or dom >= 28,
                    deploy_score=deploy_score, deploy_label=deploy_label,
                    golden_combo=golden_combo, theta_edge=theta_edge)
    except Exception as e:
        return dict(error=str(e)[:120])

def build(live):
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); out = {}
    if not live: return dict(value=dict(meter={}, fear_premium=_fear_premium(), note="not live"))
    C_ = common.cas(now.date()); hm = (now.hour, now.minute)
    for n, k in IDX.items():
        r = dict(name=n)
        try:
            q = _quote(k); ltp, chg = q.get("last_price"), q.get("net_change")
            r["official"] = ltp; r["official_chg_pct"] = round(chg / (ltp - chg) * 100, 2) if ltp and chg is not None and ltp != chg else None
            fk = front_future(n, now.date()); fq = _quote(fk) if fk else {}
            if fq.get("last_price") and fq.get("net_change") is not None:
                r["future"] = fq["last_price"]; r["future_chg_pct"] = round(fq["net_change"] / (fq["last_price"] - fq["net_change"]) * 100, 2)
            # previous session's auction jump: official close vs the last free price at 3:14 PM
            prev = pd.bdate_range(end=now.normalize().tz_localize(None) - pd.Timedelta(days=1), periods=6)[::-1]
            for d in prev:
                s = _mins(k, str(d.date()))
                if len(s):
                    free = s[s.index.strftime("%H:%M") <= "15:14"]
                    if len(free) and ltp and chg is not None:
                        pc = ltp - chg; r["prev_day"] = str(d.date()); r["prev_free_314"] = float(free.iloc[-1]); r["prev_official_close"] = round(pc, 2)
                        r["prev_auction_jump_pts"] = round(pc - float(free.iloc[-1]), 2); r["prev_auction_jump_pct"] = round((pc / float(free.iloc[-1]) - 1) * 100, 2)
                    break
            r["frozen_now"] = bool(now.weekday() < 5 and (15, 15) <= hm < C_["close_known"] and C_["close_known"] == (15, 30))
            if r.get("official_chg_pct") is not None and r.get("future_chg_pct") is not None:
                gap = r["official_chg_pct"] - r["future_chg_pct"]
                r["explain"] = (f"Real market (futures) {r['future_chg_pct']:+.2f}% vs index {r['official_chg_pct']:+.2f}%. "
                                + (f"Yesterday's auction moved the official close {r['prev_auction_jump_pts']:+.0f} points from the 3:14 PM price, so today's index % is distorted. " if abs(r.get("prev_auction_jump_pct") or 0) >= 0.2 else "")
                                + ("Options follow the futures." if abs(gap) >= 0.2 else "Index and futures agree today."))
        except Exception as e: r["error"] = str(e)[:120]
        out[n] = r
    probe = None
    if now.weekday() < 5 and (15, 15) <= hm <= C_["deriv_close"]:  # learn what Upstox shows during the auction (window follows the CAS phase)
        try:
            probe = dict(time=str(now)[:19], quotes={n: _quote(k) for n, k in PROBE.items()})
            os.makedirs(common.SYS + "output/reports/", exist_ok=True)
            fn = common.SYS + f"output/reports/cas_probe_{now.date()}.json"
            old = json.load(open(fn)) if os.path.exists(fn) else []
            json.dump(old + [probe], open(fn, "w"), indent=1, default=str)
        except Exception: pass
    return dict(value=dict(meter=out, cas=C_["rule"], probe_saved=bool(probe), fear_premium=_fear_premium()))

if __name__ == "__main__": print(json.dumps(build(True), indent=1, default=str))
