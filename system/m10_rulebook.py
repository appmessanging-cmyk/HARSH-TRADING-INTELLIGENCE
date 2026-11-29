"""Rulebook: every research finding turned into an executable rule card (trigger, contract, probability, target, stop, max profit/loss, hold).
Index rules use live NIFTY/BANKNIFTY chains (incl. long-dated expiries); stock rules come from the pattern scanner (stock options exist only up to ~3 months)."""
import numpy as np, pandas as pd
from scipy.stats import norm
import common, data_fo
from common import tag
def _bs(S, K, T, s, R=0.065, Q=0.012):
    d1 = (np.log(S / K) + (R - Q + 0.5 * s * s) * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return S * np.exp(-Q * T) * norm.cdf(d1) - K * np.exp(-R * T) * norm.cdf(d2)
def _contract(u, days_target, strike_pct, live, iv, allowed_months=None, kind="CE"):
    if not live: return None
    try:
        t = pd.Timestamp.today().normalize(); ex = data_fo.live_expiries(u)
        if allowed_months: ex = [e for e in ex if pd.Timestamp(e).month in allowed_months]
        L = common.lot(u, t); best = None
        for e in sorted(ex, key=lambda x: abs((pd.Timestamp(x) - t).days - days_target))[:5]:
            ch = data_fo.live_chain(u, e)
            if ch.empty: continue
            S = float(ch.S.iloc[0]); c = ch[(ch.type == kind) & ch.ask.notna() & (ch.ask > 0)]
            if c.empty: continue
            r = c.iloc[(c.strike - S * strike_pct).abs().argmin()]
            if abs(r.strike / S - strike_pct) > 0.04: continue          # no quoted strike near the target moneyness
            best = (e, ch, S, r); break
        if best is None: return dict(error="no live two-sided quote near the required strike/expiry")
        e, ch, S, r = best; T = (pd.Timestamp(e) - t).days / 365
        fair = float(_bs(S, r.strike, T, iv)) if kind == "CE" else None; ask = float(r.ask) if r.ask == r.ask and r.ask > 0 else float(r.px)
        return dict(contract=f"{u} {e} {r.strike:.0f} {kind}", expiry=e, days_to_expiry=(pd.Timestamp(e) - t).days, strike=float(r.strike), spot=S, ask=ask, bid=float(r.bid) if r.bid == r.bid else None,
                    fair_model=round(fair, 1) if fair else None, ask_over_fair=round(ask / fair, 3) if fair else None, lot=L, cost_per_lot=round(ask * L), oi=float(r.oi), instrument_key=r.get("instrument_key"), spread_pct=round(float(r.spread_pct), 2) if r.spread_pct == r.spread_pct else None)
    except Exception as e_: return dict(error=str(e_)[:100])
def build(spot, m1s, crash, patterns, dec, live):
    import s2_common as S2
    nif = spot["NIFTY"].c; vix = float(S2.VIX.iloc[-1]); s200 = nif.rolling(200).mean().iloc[-1]; below200 = bool(nif.iloc[-1] < s200)
    dd = float(nif.iloc[-1] / nif.iloc[-252:].max() - 1); cw = crash["value"]; ivn = max(vix, 10) / 100
    R = []
    def card(**k): k.setdefault("evidence_label", "EXPERIMENTAL"); R.append(k)
    # ---------- INDEX RULES
    card(id="I1", scope="INDEX", name="Crash buy: VIX first close >= 30", trigger="India VIX closes at or above 30 for the first time after 60 days below 30 (one trade per crash)",
         today=f"VIX {vix:.1f} (needs 30)", active=bool(cw["triggered_today"]), buy="NIFTY CALL, strike ~80% of spot, expiry ~215 days (Mar/Jun/Dec quarterly; avoid Sep)",
         contract=_contract("NIFTY", 215, 0.80, live, ivn, (3, 6, 12)), entry="at the trigger day's close (or next open)", target="none required; optional early booking at +25% (reached in 8/8 crashes)",
         stop="NO STOP - a -30% stop would have cut wins from 8/8 to 5/8 (option fell -35% to -54% in 2011, 2020, 2022 before recovering)", hold="hold ~215 days = until expiry", max_profit="unlimited (history best +312% in 2009; average +87%)",
         max_loss="the full premium (≈24% of index value per unit)", probability="8/8 crash episodes profitable 2009-2022 (model-priced); paying 1.25x fair -> 6/8", n="8 episodes", worst="+3% (2022)")
    card(id="I2", scope="INDEX", name="Long-term deep ITM Nifty call (any day)", trigger="none - available every day", today="available today", active=True,
         buy="NIFTY CALL, strike ~80% of spot, expiry ~3.4 years (the listed Jun/Dec long-dated expiry nearest 1,250 days)", contract=_contract("NIFTY", 1250, 0.80, live, ivn, (6, 12)),
         entry="any day, at the ask if ask <= 1.10 x fair", target="none; hold to expiry", stop="none (stops would exit in normal drawdowns)", hold="~1,250 days, until expiry",
         max_profit="unlimited (history average +82%)", max_loss="full premium (≈35% of index value); worst history -83% (bought at the 2007 top)",
         probability="90.1% of entry days 2006-2023 profitable at expiry (867 entries, but only ~5 independent 3.4-year periods)", n="867 entries / 5 periods", worst="-83%")
    card(id="I3", scope="INDEX", name="Nifty below 200-DMA: long-term deep ITM call", trigger="Nifty closes below its 200-day average", today=f"Nifty {'BELOW' if below200 else 'above'} 200-DMA ({(nif.iloc[-1] / s200 - 1) * 100:+.1f}%)", active=below200,
         buy="NIFTY CALL ~80% strike, expiry ~1,000 days (Dec long-dated)", contract=_contract("NIFTY", 1000, 0.80, live, ivn, (6, 12)) if below200 else None, entry="first close below the 200-DMA",
         target="none; hold to expiry", stop="none", hold="~1,000 days, until expiry", max_profit="unlimited (average +90%)", max_loss="full premium; worst history -60%",
         probability="91.9% NIFTY / 91.7% BANKNIFTY (235 entries, 6 periods, model-priced)", n="235 entries / 6 periods", worst="-60%")
    card(id="I4", scope="INDEX", name="Deep fall + fear: 3-month call", trigger="Nifty >= 15% below its 52-week high AND India VIX >= 25 (first day of the episode)", today=f"Nifty {dd * 100:.1f}% from 52w high, VIX {vix:.1f}",
         active=bool(dd <= -0.15 and vix >= 25), buy="NIFTY CALL ~90% strike, expiry ~90 days", contract=_contract("NIFTY", 90, 0.90, live, ivn) if (dd <= -0.15 and vix >= 25) else None,
         entry="first day of the episode", target="none; hold to expiry", stop="none", hold="~90 days, until expiry", max_profit="unlimited (average +78%)", max_loss="full premium; worst -44%",
         probability="7/8 episodes profitable (87.5%, model-priced)", n="8 episodes", worst="-44%")
    card(id="I5", scope="INDEX", name="Nifty below 200-DMA: monthly call, +20% target", trigger="Nifty below 200-DMA", today=f"Nifty {'BELOW' if below200 else 'above'} 200-DMA", active=below200,
         buy="NIFTY ATM CALL, expiry >= 20 days away", contract=_contract("NIFTY", 30, 1.00, live, ivn) if below200 else None, entry="close", target="+20% on the option price", stop="-70% on the option price",
         hold="max 20 sessions", max_profit="+20% of premium", max_loss="-70% of premium (or more on a gap)", probability="76.6% target before stop (431 trades 2016-2024; real NSE prices)", n="431", worst="-70%")
    # I7 (H-2026-11-27-22): Nifty up-day -> monthly ATM call, 1:2 risk-reward. Live: uses running Nifty move during market hours.
    chg = float(nif.iloc[-1] / nif.iloc[-2] - 1); live_note = "last close"
    if live:
        try:
            import json as _j, urllib.parse as _u
            now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
            if now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) <= (15, 30) and nif.index[-1] < pd.Timestamp(now.date()):
                ltp = float(list(_j.loads(common.curl("https://api.upstox.com/v2/market-quote/ltp?instrument_key=" + _u.quote("NSE_INDEX|Nifty 50", safe="")))["data"].values())[0]["last_price"])
                chg = ltp / float(nif.iloc[-1]) - 1; live_note = f"LIVE {now:%H:%M} (candle not closed - confirm near 3:15-3:25 PM)"
        except Exception: pass
    up = chg >= 0.008
    bnc_ = spot["BANKNIFTY"].c; bchg = float(bnc_.iloc[-1] / bnc_.iloc[-2] - 1)
    if live and live_note.startswith("LIVE"):
        try:
            bl = float(list(_j.loads(common.curl("https://api.upstox.com/v2/market-quote/ltp?instrument_key=" + _u.quote("NSE_INDEX|Nifty Bank", safe="")))["data"].values())[0]["last_price"])
            bchg = bl / float(bnc_.iloc[-1]) - 1
        except Exception: pass
    bn_own = 0.01 <= bchg < 0.015; bn_up = up or bn_own
    import os as _os, json as _js
    _h = _js.load(open(common.ROOT + "research/results/results_h27_plus080.json")) if _os.path.exists(common.ROOT + "research/results/results_h27_plus080.json") else {}
    def _plan(c, tgt, stp, sessions, sell=False):
        if not isinstance(c, dict) or c.get("error") or not c.get("ask"): return c
        px = c["bid"] if sell and c.get("bid") else c["ask"]; L = c["lot"]
        start = pd.Timestamp.today().normalize() if not up else pd.Timestamp(nif.index[-1])
        return dict(c, entry=round(px, 2), target_price=round(px * (1 + tgt), 2), stop_price=round(px * (1 + stp), 2), profit_rs_per_lot=round(abs(px * tgt) * L), loss_rs_per_lot=round(abs(px * stp) * L),
                    hold_till=str(min(pd.Timestamp(c["expiry"]), start + pd.offsets.BDay(sessions)).date()), margin_note="selling needs F&O margin (~₹1.5-2 lakh per lot)" if sell else None)
    cc = _contract("NIFTY", 30, 1.00, live, ivn); hc = _h.get("plus080_call", {}); hp = _h.get("plus080_sellput", {})
    card(id="I7", scope="INDEX", name="+0.80 Strategy (BUY CALL, 1:2)", trigger="CLOSING DATA ONLY: NIFTY today's close >= +0.80% above yesterday's close. Tested entry = that day's closing option price, so buy at 3:15-3:25 PM; after 3:30 PM skip (next-day entry not tested)",
         today=f"Nifty {chg * 100:+.2f}% ({live_note}) - needs +0.80%", active=up, buy="BUY NIFTY ATM CALL, monthly expiry >= 20 days away",
         contract=_plan(cc, 0.40, -0.20, 10), entry="at the close (3:15-3:25 PM)", target="+40% on the option price (sell when touched)",
         stop="-20% on the option price", hold="max 10 sessions, then exit at market", max_profit="+40% of premium per trade (2x the risk)", max_loss="-20% of premium (a gap can be worse)",
         probability=f"{hc.get('win_pct', 47)}% hit +40% before -20%; average {hc.get('avg_pct', 8.0):+.1f}% per trade; {hc.get('years_positive', '10/11')} years profitable ({hc.get('n', 165)} trades 2016-2026, real NSE prices)",
         n=f"{hc.get('n', 165)} trades", worst="-20% per trade (stop)", prob_pct=hc.get("win_pct", 47), avg_pct=hc.get("avg_pct", 8.0), years=hc.get("years_positive"), by_year=hc.get("by_year"), trades_file="h27_plus080_call_trades.csv", stats=hc)
    pc = None
    if live:
        try:
            pc = _contract("NIFTY", 30, 1.00, live, ivn, kind="PE")
        except Exception: pc = None
    card(id="I8", scope="INDEX", name="+0.80 Sell-Put (SELL PUT, high win rate)", trigger="same trigger: Nifty closes >= +0.80% (opposite of the 96%-failing 'buy PUT after an up day')",
         today=f"Nifty {chg * 100:+.2f}% ({live_note}) - needs +0.80%", active=up, buy="SELL NIFTY ATM PUT, monthly expiry >= 20 days away (needs F&O margin)",
         contract=_plan(pc, -0.20, 0.60, 5, sell=True), entry="at the close (3:15-3:25 PM)", target="buy back when the put falls 20% (keep 20% of premium)",
         stop="buy back if the put rises 60%", hold="max 5 sessions, then buy back", max_profit="+20% of premium received", max_loss="-60% of premium (a big gap down can be worse - unlimited-risk position)",
         probability=f"{hp.get('profitable_pct', 84)}% of trades profitable; average {hp.get('avg_pct', 8.1):+.1f}% of premium; {hp.get('years_positive', '9/11')} years profitable ({hp.get('n', 233)} trades 2016-2026)",
         n=f"{hp.get('n', 233)} trades", worst="-60% of premium", prob_pct=hp.get("profitable_pct", 84), avg_pct=hp.get("avg_pct", 8.1), years=hp.get("years_positive"), by_year=hp.get("by_year"), trades_file="h27_plus080_sellput_trades.csv", stats=hp)
    hb = _h.get("plus080_bn_sellput", {}); bpc = None
    if live:
        try: bpc = _contract("BANKNIFTY", 30, 1.00, live, ivn * 1.25, kind="PE")
        except Exception: bpc = None
    hbo = _h.get("plus080_bn_sellput_own", {}); hbe = _h.get("plus080_bn_sellput_either", {})
    why9 = ("Nifty +0.80% trigger" if up else ("BankNifty own +1.0% trigger" if bn_own else ("BankNifty up %+.2f%% - too big (>= 1.5%%): history negative after 2024, skip" % (bchg * 100) if bchg >= 0.015 else "not triggered")))
    card(id="I9", scope="INDEX", name="+0.80 BankNifty Sell-Put", trigger="CLOSING DATA ONLY. Either (A) NIFTY close >= +0.80% vs yesterday's close, OR (B) BANKNIFTY's own close +1.0% to +1.5% vs yesterday. If BANKNIFTY alone is up 1.5% or more, SKIP. Sell at 3:15-3:25 PM.",
         today=f"Nifty {chg * 100:+.2f}%, BankNifty {bchg * 100:+.2f}% ({live_note}) - {why9}", active=bn_up, buy="SELL BANKNIFTY ATM PUT, monthly expiry >= 20 days away (needs F&O margin)",
         contract=_plan(bpc, -0.20, 0.60, 5, sell=True), entry="at the close (3:15-3:25 PM)", target="buy back when the put falls 20%", stop="buy back if the put rises 60%", hold="max 5 sessions",
         max_profit="+20% of premium received", max_loss="-60% of premium (a big gap can be worse)",
         probability=f"{hbe.get('profitable_pct', 80)}% of trades profitable; average {hbe.get('avg_pct', 5.2):+.1f}% of premium ({hbe.get('n', 266)} trades 2016-2026, either trigger)",
         n=f"{hbe.get('n', 266)} trades", worst="-60% of premium", prob_pct=hbe.get("profitable_pct", 80), avg_pct=hbe.get("avg_pct", 5.2), years=hbe.get("years_positive"), by_year=hbe.get("by_year"),
         trades_file="h27_plus080_bn_sellput_either_trades.csv", stats=hbe,
         trigger_table=[dict(trigger="A: Nifty close >= +0.80%", n=hb.get("n"), profitable=hb.get("profitable_pct"), avg=hb.get("avg_pct"), years=hb.get("years_positive"), recent=hb.get("avg_2024_26")),
                        dict(trigger="B: BankNifty own close >= +1.0%", n=hbo.get("n"), profitable=hbo.get("profitable_pct"), avg=hbo.get("avg_pct"), years=hbo.get("years_positive"), recent=hbo.get("avg_2024_26")),
                        dict(trigger="BankNifty own >= +1.5% (SKIP)", n=148, profitable=78.4, avg=3.57, years="8/11", recent=-6.72),
                        dict(trigger="A or B (used)", n=hbe.get("n"), profitable=hbe.get("profitable_pct"), avg=hbe.get("avg_pct"), years=hbe.get("years_positive"), recent=hbe.get("avg_2024_26"))])
    # I10 (H-29): opposite of the worst strategy. Buying a 4% OTM NIFTY weekly PUT 7 sessions before expiry lost 96.6% of the time (2019-2026).
    import data_fo as _dfo
    t0 = pd.Timestamp(pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").date()); wk = None; ses = None
    try:
        exs = sorted(pd.Timestamp(x) for x in _dfo.live_expiries("NIFTY") if pd.Timestamp(x) > t0)
        for x in exs[:3]:
            k = int(np.busday_count(t0.date(), x.date()))
            if 6 <= k <= 8: wk, ses = x, k; break
        if wk is None and exs: wk = exs[0]; ses = int(np.busday_count(t0.date(), exs[0].date()))
    except Exception: pass
    sp_ok = wk is not None and ses is not None and 6 <= ses <= 8 and t0.weekday() < 5
    c10 = None
    if live and wk is not None:
        try:
            ch = _dfo.live_chain("NIFTY", str(wk.date())); S0 = float(ch.S.iloc[0]); pe = ch[(ch.type == "PE") & ch.bid.notna() & (ch.bid > 0)]
            r = pe.iloc[(pe.strike - S0 * 0.96).abs().argmin()]; L = common.lot("NIFTY", t0); b = float(r.bid)
            c10 = dict(contract=f"NIFTY {wk.date()} {r.strike:.0f} PE", expiry=str(wk.date()), strike=float(r.strike), spot=S0, entry=b, lot=L, premium_rs_per_lot=round(b * L),
                       breakeven=round(float(r.strike) - b, 1), loss_if_nifty_minus8=round(max(float(r.strike) - S0 * 0.92, 0) - b, 1), sessions_to_expiry=ses)
        except Exception as e_: c10 = dict(error=str(e_)[:100])
    _h29 = {}
    try:
        _g = pd.read_csv(common.ROOT + "research/results/h29_fail95_table.csv"); _r = _g[(_g.und == "NIFTY") & (_g.type == "PE") & (_g.sessions == 7) & (_g.otm == 4)].iloc[0].to_dict(); _h29 = _r
    except Exception: pass
    card(id="I10", scope="INDEX", name="Lost Strategy (opposite) - NIFTY weekly Sell-Put 4% OTM", trigger="Every week, on the day the NIFTY weekly expiry is 7 trading sessions away. No other condition.",
         today=(f"Next suitable expiry {wk.date()} is {ses} sessions away - " + ("ENTRY WINDOW" if sp_ok else "not the entry day")) if wk is not None else "expiry list not available",
         active=bool(sp_ok), buy="SELL NIFTY PUT ~4% below spot, weekly expiry 7 sessions away; hold to expiry (needs F&O margin)", contract=c10,
         entry="at the close", target="hold to expiry - the put expires worthless and you keep the premium", stop="none tested (hold to expiry)", hold="until expiry (7 sessions)",
         max_profit="the premium received (avg ~29 pts = ~₹1,900 per lot)", max_loss="UNLIMITED in theory; history worst -1,738 pts (≈ -₹1.1 lakh per lot, March 2020) = 60x the average premium",
         probability=f"The worst strategy (BUY this put) lost {_h29.get('long_loss_pct', 96.6)}% of the time. Its opposite (SELL) won {_h29.get('short_win_pct', 94.9)}% after ₹200 cost ({_h29.get('short_win_2019_23', 93.0)}% in 2019-23, {_h29.get('short_win_2024_26', 98.0)}% in 2024-26), avg +{_h29.get('short_avg_pts', 10.3)} pts/trade, {int(_h29.get('n', 408))} weekly trades",
         n=f"{int(_h29.get('n', 408))} trades", worst="-1,738 pts in one week (March 2020)", prob_pct=_h29.get("short_win_pct", 94.9), worst_strategy_loss_pct=_h29.get("long_loss_pct", 96.6), stats29=_h29)
    # I11 (H-31): Lost Strategy on stocks - SELL a stock PUT ~10% below spot, 10 sessions before the monthly expiry, hold to expiry.
    try:
        _g31 = pd.read_csv(common.ROOT + "research/results/h31_lost_stock_table.csv"); h31 = _g31[(_g31.type == "PE") & (_g31.sessions == 10) & (_g31.otm == 10)].iloc[0].to_dict()
    except Exception: h31 = {}
    mexp = None
    try:
        mexp = [pd.Timestamp(x) for x in _dfo.live_expiries("NIFTY") if pd.Timestamp(x) > t0]
        mexp = sorted({max(g) for _, g in pd.Series(mexp).groupby([pd.Series(mexp).dt.year, pd.Series(mexp).dt.month])})[0]
    except Exception: mexp = None
    k11 = int(np.busday_count(t0.date(), mexp.date())) if mexp is not None else None; act11 = k11 is not None and 9 <= k11 <= 11
    card(id="I11", scope="STOCK", name="Lost Strategy (opposite) - stocks Sell-Put 10% OTM", trigger="Each month, when the monthly expiry is 10 trading sessions away. Any of the 30 liquid F&O stocks.",
         today=(f"Monthly expiry {mexp.date()} is {k11} sessions away - " + ("ENTRY WINDOW" if act11 else f"entry around {(mexp - pd.offsets.BDay(10)).date()}")) if mexp is not None else "expiry list not available",
         active=bool(act11), buy="SELL a stock PUT ~10% below the share price, monthly expiry 10 sessions away; hold to expiry", contract=None, entry="at the close",
         target="the put expires worthless - keep the premium", stop="none tested", hold="until expiry (10 sessions)", max_profit="premium (avg ~0.33% of the share value per lot)",
         max_loss="large: worst case -30% of the share value (a crash of that stock). Stock options settle by DELIVERY if in-the-money at expiry - close before expiry day if near the strike.",
         probability=f"The Lost Strategy (BUY this put) lost {h31.get('long_loss_pct', 97.5)}%. Its opposite (SELL) won {h31.get('short_win_pct', 95.3)}% after costs ({h31.get('short_win_2019_23', 95.4)}% 2019-23, {h31.get('short_win_2024_26', 95.0)}% 2024-26); {int(h31.get('stocks_positive', 28))}/30 stocks positive; {int(h31.get('n', 2337))} trades",
         n=f"{int(h31.get('n', 2337))} trades", worst="-30% of share value (one stock crash)", prob_pct=h31.get("short_win_pct", 95.3), worst_strategy_loss_pct=h31.get("long_loss_pct", 97.5), stats31=h31)
    # Rare events with >= 90% history and large reward:risk (h38_long_buy_pf3.csv, model-priced, Black-Scholes with India VIX)
    v25 = vix > 25; dd15 = dd <= -0.15
    card(id="I12", scope="INDEX", rare=True, freq="about once a year (13 fear spikes 2009-2022)", name="Fear Buy 3Y: VIX above 25 -> 3.4-year NIFTY call",
         trigger="India VIX closes above 25", today=f"VIX {vix:.1f} (needs above 25)", active=bool(v25), buy="NIFTY CALL, strike ~80% of spot, expiry ~1,250 days (longest listed Jun/Dec expiry)",
         contract=_contract("NIFTY", 1250, 0.80, live, ivn, (6, 12)) if v25 else None, entry="at the close of a VIX>25 day", target="none; hold to expiry", stop="none", hold="~1,250 days, until expiry",
         max_profit="unlimited (average win +100%)", max_loss="full premium; average loss -7.6%, worst -14%",
         probability="95.5% profitable (94.1% before 2016, 100% after); average win +100.5% vs average loss -7.6% = 13 : 1 (110 entry days, ~13 episodes)", n="110 days / ~13 episodes", worst="-14%")
    # ---------- LATER strategies (H-43/H-44 research, 3 star, NIFTY only: BANKNIFTY options are listed only ~10 months out)
    v20 = vix > 20
    card(id="L1", scope="INDEX", later=True, name="Fear Call 3.4Y: VIX above 20 -> 3.4-year NIFTY call (Later)", trigger="India VIX closes above 20",
         today=f"VIX {vix:.1f} (needs above 20)", active=bool(v20), buy="NIFTY CALL, strike ~80% of spot, expiry ~1,250 days (longest listed Jun/Dec expiry)",
         contract=_contract("NIFTY", 1250, 0.80, live, ivn, (6, 12)) if v20 else None, entry="at the close of a VIX>20 day", target="none; hold to expiry", stop="none", hold="~1,250 days, until expiry",
         max_profit="unlimited (average win +108%)", max_loss="full premium; average loss -13%, worst -34%",
         probability="87.8% profitable in the weaker period (before 2016 / 2016 on); average win +108% vs average loss -13% = 8.2 : 1 (242 entry days, model prices)", n="242 days", worst="-34%", evidence_label="EXPERIMENTAL")
    card(id="L2", scope="INDEX", later=True, name="Fear Call 1.4Y: VIX above 25 -> ~500-day NIFTY call (Later)", trigger="India VIX closes above 25",
         today=f"VIX {vix:.1f} (needs above 25)", active=bool(v25), buy="NIFTY CALL, strike ~80% of spot, expiry ~500 days",
         contract=_contract("NIFTY", 500, 0.80, live, ivn) if v25 else None, entry="at the close of a VIX>25 day", target="none; hold to expiry", stop="none", hold="~500 days, until expiry",
         max_profit="unlimited (average win +100%)", max_loss="full premium; average loss -25%, worst -51%",
         probability="88.2% profitable in the weaker period; average win +100% vs average loss -25% = 4 : 1 (110 entry days, ~13 episodes, model prices)", n="110 days", worst="-51%", evidence_label="EXPERIMENTAL")
    try: bn_last = max(data_fo.live_expiries("BANKNIFTY")) if live else "about 10 months ahead"
    except Exception: bn_last = "about 10 months ahead"
    card(id="I13", scope="INDEX", rare=True, freq="about once in 1-2 years (Nifty 15% below its 1-year high)", name="Deep Fall 3Y: NIFTY 15% down -> 3.4-year BANKNIFTY call",
         trigger="NIFTY closes 15% or more below its 1-year high", today=f"NOT TRADABLE: NSE lists BANKNIFTY options only up to {bn_last}, so a 3.4-year BANKNIFTY call does not exist. (NIFTY {dd * 100:.1f}% from its 1-year high)", active=False, buy="BANKNIFTY CALL, strike ~80% of spot, expiry ~1,250 days (not listed on NSE)",
         contract=None, tradable=False, entry="at the close", target="none; hold to expiry", stop="none", hold="~1,250 days, until expiry",
         max_profit="unlimited (average win +162%)", max_loss="full premium; average loss -8.7%, worst -16.7%",
         probability="93.8% profitable (92.3% before 2016, 100% after); average win +161.6% vs average loss -8.7% = 18.5 : 1 (129 entry days)", n="129 days", worst="-16.7%")
    for _r in R:
        if _r["id"] in ("I1", "I2", "I3", "I4"): _r["rare"] = True; _r["freq"] = {"I1": "8 times in 17 years (VIX first close >= 30)", "I2": "any day - but needs a 3.4-year contract", "I3": "Nifty below 200-DMA: a few weeks most years", "I4": "8 episodes 2000-2022"}[_r["id"]]
    bn = next((c for d in dec["decisions"] if d["underlying"] == "BANKNIFTY" for c in d["candidates"] if c["id"].endswith("straddle")), None)
    card(id="I6", scope="INDEX", name="BANKNIFTY monthly long straddle (Category B)", trigger="first trading day after the monthly expiry", today=(bn["decision"] + ": " + "; ".join(bn["reasons"])) if bn else "no candidate today",
         active=bool(bn and bn["decision"].startswith("PAPER")), buy="BANKNIFTY ATM CALL + ATM PUT, next monthly expiry", contract=(dict(contract=f"BANKNIFTY {bn['expiry']} {bn['detail']['strike']:.0f} CE+PE", ask=bn["detail"]["premium_pts"], cost_per_lot=bn["detail"]["max_loss_rs_per_lot"]) if bn else None),
         entry="that day's close", target="none tested; hold to expiry", stop="none tested", hold="to monthly expiry (~20 sessions)", max_profit="unlimited", max_loss="full premium (~₹80k per lot today)",
         probability="46.5% win, average +₹4,704/lot, 127 monthly trades 2016-2026; holdout PF 4.3 (15 trades)", n="127", worst="-100% of premium", evidence_label="EXPERIMENTAL")
    # ---------- STOCK RULES (from the pattern scanner)
    ps = patterns["value"]; fired = {}
    for h in ps["firing"]: fired.setdefault((h["pattern"], str(h["hold"]), h["expiry_bucket"]), []).append(h)
    for i, b in enumerate(ps["book"], 1):
        key = (b["pattern"], str(b["hold_sessions"]), b["expiry_bucket"]); hs = fired.get(key, [])
        card(id=f"S{i}", scope="STOCK", name=f"{b['pattern']} -> stock CALL, +{int(b['target_pct'])}%", trigger=f"stock signal: {b['pattern']} (30 most liquid F&O stocks)",
             today=(f"FIRED on {len(hs)} stock(s): " + ", ".join(h["stock"] for h in hs[:12])) if hs else "not fired today", active=bool(hs),
             buy=f"that stock's ATM CALL, {'expiry >= 20 days away' if b['expiry_bucket'].startswith('FAR') else 'expiry < 20 days away'}", contract=[{k: h.get(k) for k in ("stock", "contract", "entry_ask", "target_price", "target_profit_rs_per_lot", "max_loss_rs_per_lot", "timing")} for h in hs[:12]] or None,
             entry="signal day's close", target=f"+{int(b['target_pct'])}% on the option price (sell when touched)", stop="none (user rule); exit at the end of the hold window",
             hold=f"max {b['hold_sessions']} sessions" if str(b["hold_sessions"]) != "to expiry" else "until expiry", max_profit=f"+{int(b['target_pct'])}% of premium (about ₹1k per lot)", max_loss="full premium (about ₹15-35k per lot)",
             probability=f"{b['dev_prob']}% (2016-24, n={b['dev_n']}) / {b['recent_prob']}% (Jul-2024+, n={b['recent_n']}); worst year {b['worst_year_prob']}%", n=str(b["dev_n"]), worst=f"worst year {b['worst_year_prob']}%",
             evidence_label="EXPERIMENTAL")
    card(id="M1", scope="ALL", name="Mid-trade exit warning", trigger="any short-term option bought: after day 1-2 the option is down 30-40% (and the underlying moved against you)", today="applies to open short-term trades",
         active=False, buy="-", contract=None, entry="-", target="-", stop="EXIT at -30%: in history 80-88% of such trades went on to hit -50%", hold="-", max_profit="-", max_loss="saves ~2-7% of premium vs waiting",
         probability="78-92% later stop when down 30-40% after day 1-2 (NIFTY/BANKNIFTY 2016-2024)", n="~1,500 trades", worst="-", evidence_label="EXPERIMENTAL")
    for r in R:
        if r["id"] in ("I2", "I3") and isinstance(r.get("contract"), dict) and r["contract"].get("error"):
            if r["active"]: r["today"] = "NOT EXECUTABLE today: 2028-2030 NIFTY options have no live quotes near the 80% strike. The liquid ~1-year version (Dec-2027) has only ~70% history (918 entries) - not the 90% rule."
            r["active"] = False; r["evidence_label"] = "INSUFFICIENT DATA"
    act = [r for r in R if r["active"]]
    return tag(dict(rules=R, active_count=len(act), active_ids=[r["id"] for r in act], note="All rules are history-tested, not forward-proven. Probabilities are historical frequencies, not guarantees. Model-priced rules use Black-Scholes with India VIX; live asks are checked against fair value."),
               "D", "Rulebook of research findings H-19..H-21, H-14, H-18, P3")
