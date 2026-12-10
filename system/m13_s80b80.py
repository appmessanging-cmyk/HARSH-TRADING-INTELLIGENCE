"""SELL-80 and BUY-80 strategy families (research H-36..H-38, archive research/archive/SELL80_BUY80.md).
Rule for both: >= 80% winning trades AND average win >= 3x average loss, in both test periods.
This module checks every rule against today's closing data and, when a rule fires and the live chain is reachable, names the contract."""
import os, json, urllib.parse, numpy as np, pandas as pd
import common, data_fo
from common import tag

# ---- history (from results_h36.json, results_h37.json, h38_long_buy_pf3.csv) -------------------------------------------------
SELL = [
 dict(id="SELL-80 #1", und="NIFTY", side="SELL PUT", otm=3, sessions=3, when="NIFTY closes green (above yesterday's close)", cond="green",
      trades=225, win_a=94.8, win_b=91.7, per_a="2019-22", per_b="2023-26", rr="18 : 1", avg_win="+₹800/lot", avg_loss="-₹44/lot", worst="-₹96/lot", total="+₹1.67 lakh/lot (8 yrs)", tradable=True),
 dict(id="SELL-80 #2", und="NIFTY", side="SELL PUT", otm=3, sessions=3, when="NIFTY closes +0.80% or more", cond="up08",
      trades=76, win_a=100.0, win_b=100.0, per_a="2019-22", per_b="2023-26", rr="no loss", avg_win="+₹1,271/lot", avg_loss="none", worst="+₹5/lot", total="+₹96.6k/lot (8 yrs)", tradable=True),
 dict(id="SELL-80 #3", und="NIFTY", side="SELL PUT", otm=4, sessions=3, when="NIFTY closes +0.80% or more", cond="up08",
      trades=76, win_a=95.7, win_b=83.3, per_a="2019-22", per_b="2023-26", rr="25 : 1", avg_win="+₹868/lot", avg_loss="-₹35/lot", worst="-₹57/lot", total="+₹59.7k/lot (8 yrs)", tradable=True),
 dict(id="SELL-80 #4", und="NIFTY", side="SELL PUT", otm=5, sessions=7, when="India VIX below 16 AND NIFTY closes green", cond="vix16green",
      trades=130, win_a=91.7, win_b=97.9, per_a="2019-22", per_b="2023-26", rr="4 : 1 to 28 : 1", avg_win="+₹360/lot", avg_loss="-₹54/lot", worst="-₹148/lot", total="+₹44.7k/lot (8 yrs)", tradable=True),
 dict(id="SELL-80 #5", und="BANKNIFTY", side="SELL PUT", otm=4, sessions=3, when="BANKNIFTY within 3% of its 20-day high AND closes green (MONTHLY expiry, 3 sessions before)", cond="bn5",
      trades=33, win_a=100.0, win_b=87.5, per_a="2019-22", per_b="2023-26", rr="32 : 1", avg_win="", avg_loss="", worst="-₹33/lot", total="+₹32.4k/lot (8 yrs)", tradable=True, monthly=True, stop_x=3.0,
      audit="H-50 (3-Dec-2026): weekly BANKNIFTY options ended Nov-2024, so re-tested on MONTHLY expiries with a stop-loss at +200% of the premium: 33 trades (17 + 16), stop never hit in history. Few trades - INSUFFICIENT evidence."),
 dict(id="SELL-80 #6", und="BANKNIFTY", side="SELL PUT", otm=5, sessions=5, when="India VIX below 16 AND BANKNIFTY closes green (MONTHLY expiry, 5 sessions before)", cond="bn6",
      trades=26, win_a=100.0, win_b=100.0, per_a="2019-22", per_b="2023-26", rr="no loss", avg_win="", avg_loss="", worst="+₹45/lot", total="+₹12.0k/lot (8 yrs)", tradable=True, monthly=True, stop_x=3.0,
      audit="H-50: MONTHLY version with a +200% stop-loss: 26 trades (only 6 in 2019-22), no loss in history. Very few trades - INSUFFICIENT evidence."),
 dict(id="SELL-80 #7", und="BANKNIFTY", side="SELL PUT", otm=6, sessions=7, when="BANKNIFTY 20-day volatility below 15% AND green close (MONTHLY expiry, 7 sessions before)", cond="bn7",
      trades=23, win_a=87.5, win_b=100.0, per_a="2019-22", per_b="2023-26", rr="6.6 : 1", avg_win="", avg_loss="", worst="-₹95/lot", total="+₹11.8k/lot (8 yrs)", tradable=True, monthly=True, stop_x=3.0,
      audit="H-50: MONTHLY version with a +200% stop-loss: 23 trades (8 + 15), stop never hit. Very few trades - INSUFFICIENT evidence."),
 dict(id="SELL-80 #8", und="BANKNIFTY", side="SELL PUT", otm=6, sessions=5, when="India VIX below 18 AND BANKNIFTY above its 50-DMA (MONTHLY expiry, 5 sessions before)", cond="bn8",
      trades=43, win_a=93.8, win_b=88.9, per_a="2019-22", per_b="2023-26", rr="0.8 : 1", avg_win="", avg_loss="", worst="-₹1,027/lot", total="+₹16.0k/lot (8 yrs)", tradable=True, monthly=True, stop_x=3.0,
      audit="H-50: MONTHLY version with a +200% stop-loss: 43 trades; the stop is hit sometimes, so average loss is larger than average win (1 star)."),
 dict(id="SELL-80 #9", und="STOCKS", side="SELL PUT", otm=12, sessions=10, when="Stock below its 50-DMA but above its 200-DMA (dip in an uptrend)", cond="dip",
      trades=353, win_a=99.4, win_b=86.7, per_a="2019-22", per_b="2023-26", rr="16 : 1+", avg_win="+0.15% of share value", avg_loss="-0.01%", worst="-0.02% of share value", total="", tradable=True),
 dict(id="SELL-80 #10", und="STOCKS", side="SELL CALL", otm=12, sessions=7, when="Stock closes red AND NIFTY closes green", cond="redstock",
      trades=391, win_a=98.9, win_b=84.3, per_a="2019-22", per_b="2023-26", rr="4 : 1+", avg_win="+0.17% of share value", avg_loss="-0.01%", worst="-0.13% of share value", total="", tradable=True),
 dict(id="SELL-80 #11", und="STOCKS", side="SELL PUT", otm=10, sessions=7, when="Stock below its 50-DMA but above its 200-DMA", cond="dip",
      trades=339, win_a=96.6, win_b=81.8, per_a="2019-22", per_b="2023-26", rr="3.2 : 1+", avg_win="+0.13% of share value", avg_loss="-0.02%", worst="-0.53% of share value", total="", tradable=True),
]
BUY = [
 dict(id="BUY-80 #1", und="NIFTY", strike=0.80, days=215, trades=110, win_a=85.9, win_b=88.0, avg_win="+76%", avg_loss="-15%", rr="5 : 1", worst="-40%"),
 dict(id="BUY-80 #2", und="NIFTY", strike=0.80, days=190, trades=110, win_a=83.5, win_b=92.0, avg_win="+71%", avg_loss="-14%", rr="5 : 1", worst="-41%"),
 dict(id="BUY-80 #3", und="NIFTY", strike=0.90, days=365, trades=110, win_a=88.2, win_b=84.0, avg_win="+99%", avg_loss="-30%", rr="3.4 : 1", worst="-100%"),
 dict(id="BUY-80 #4", und="BANKNIFTY", strike=0.80, days=255, trades=111, win_a=85.9, win_b=96.2, avg_win="+119%", avg_loss="-32%", rr="3.7 : 1", worst="-89%"),
 dict(id="BUY-80 #5", und="TCS", strike=0.80, days=90, trades=114, win_a=85.4, win_b=84.0, avg_win="+86%", avg_loss="-19%", rr="4.5 : 1", worst="-47%"),
 dict(id="BUY-80 #6", und="NIFTY", strike=0.80, days=500, trades=110, win_a=88.2, win_b=92.0, avg_win="+99%", avg_loss="-25%", rr="4 : 1", worst="-51%",
      audit="Added 30-Nov-2026 after the H-45 audit (5/5): recount matches; at 10% above model price 82% / 3.6 : 1; any-day entry only 60%; 10 episodes; NSE contract listed. At 20% above model the win falls to 72%, at 25% to 67% - buy only near the fair price."),
]

def _sessions_to(expiry, t0):
    return int(np.busday_count(t0.date(), pd.Timestamp(expiry).date()))

def _index_contract(u, expiry, otm_pct, typ="PE"):
    try:
        ch = data_fo.live_chain(u, str(pd.Timestamp(expiry).date())); S0 = float(ch.S.iloc[0])
        c = ch[(ch.type == typ) & ch.bid.notna() & (ch.bid > 0)]
        if c.empty: return dict(error="no live bid")
        K = S0 * (1 - otm_pct / 100) if typ == "PE" else S0 * (1 + otm_pct / 100); r = c.iloc[(c.strike - K).abs().argmin()]
        L = common.lot(u, pd.Timestamp.today()); b = float(r.bid)
        return dict(contract=f"{u} {pd.Timestamp(expiry).date()} {r.strike:.0f} {'PUT' if typ == 'PE' else 'CALL'}", expiry=str(pd.Timestamp(expiry).date()), strike=float(r.strike), spot=S0,
                    sell_at=b, lot=int(L), receive_rs=round(b * L), instrument_key=r.get("instrument_key"), breakeven=round(float(r.strike) - b, 1) if typ == "PE" else round(float(r.strike) + b, 1))
    except Exception as e: return dict(error=str(e)[:100])

def _stock_contract(sym, key, expiry, otm_pct, typ):
    try:
        js = json.loads(common.curl(f"https://api.upstox.com/v2/option/chain?instrument_key={urllib.parse.quote(key, safe='')}&expiry_date={expiry}"))["data"]
        S0 = js[0]["underlying_spot_price"]; K = S0 * (1 - otm_pct / 100) if typ == "PE" else S0 * (1 + otm_pct / 100)
        row = min(js, key=lambda r: abs(r["strike_price"] - K)); side = "put_options" if typ == "PE" else "call_options"; m = row[side]["market_data"]
        lot = int(json.loads(common.curl(f"https://api.upstox.com/v2/option/contract?instrument_key={urllib.parse.quote(key, safe='')}&expiry_date={expiry}"))["data"][0]["lot_size"])
        b = m.get("bid_price") or 0
        return dict(contract=f"{sym} {expiry} {row['strike_price']:.0f} {'PUT' if typ == 'PE' else 'CALL'}", strike=row["strike_price"], spot=S0, sell_at=b, lot=lot, receive_rs=round(b * lot), oi=m.get("oi"), instrument_key=row[side].get("instrument_key"))
    except Exception as e: return dict(error=str(e)[:100])

def build(spot, live):
    import s2_common as S2, m9_pattern_scanner as m9
    t0 = pd.Timestamp(pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").date())
    nif = spot["NIFTY"].c; chg = float(nif.iloc[-1] / nif.iloc[-2] - 1); vix = float(S2.VIX.iloc[-1]); asof = str(nif.index[-1].date())
    live_note = "last close"
    if live:
        now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
        if now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) < common.cas(now.date())["close_known"] and nif.index[-1] < pd.Timestamp(now.date()):
            try:
                q = json.loads(common.curl("https://api.upstox.com/v2/market-quote/ltp?instrument_key=" + urllib.parse.quote("NSE_INDEX|Nifty 50,NSE_INDEX|India VIX", safe=",")))["data"]
                for k_, v_ in q.items():
                    if "VIX" in k_.upper(): vix = float(v_["last_price"])
                    else: chg = float(v_["last_price"]) / float(nif.iloc[-1]) - 1
                live_note = f"LIVE {now:%H:%M} IST - candle not closed, confirm at 3:15-3:25 PM"
            except Exception: pass
    if live and S2.VIX.index[-1] < pd.Timestamp(pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").date()):
        _v = common.live_vix(); vix = _v if _v else vix      # today's VIX at the close too (auditor 5-Dec-2026)
    green, up08 = chg > 0, chg >= 0.008
    # weekly NIFTY expiries and the monthly (last expiry of each month)
    try: exs = sorted(pd.Timestamp(x) for x in data_fo.live_expiries("NIFTY") if pd.Timestamp(x) > t0)
    except Exception: exs = []
    monthly = sorted({max(g) for _, g in pd.Series(exs).groupby([pd.Series(exs).dt.year, pd.Series(exs).dt.month])}) if exs else []
    def weekly_at(k):
        for x in exs[:4]:
            if _sessions_to(x, t0) == k: return x
        return None
    out_s = []
    stocks_cache = {}
    for s in SELL:
        r = dict(s); r["family"] = "SELL-80"
        if not s["tradable"]:
            r.update(status="NOT TRADABLE", today="not tradable"); out_s.append(r); continue
        if s.get("monthly"):          # BANKNIFTY rules on MONTHLY expiries (H-50, 3-Dec-2026), conditions on the BANKNIFTY index itself
            try:
                b = spot["BANKNIFTY"].c; bchg = float(b.iloc[-1] / b.iloc[-2] - 1); bg = bchg > 0
                dd20 = float(b.iloc[-1] / b.iloc[-20:].max() - 1) * 100; rv20 = float(np.log(b).diff().iloc[-20:].std() * np.sqrt(252) * 100); m50 = bool(b.iloc[-1] > b.rolling(50).mean().iloc[-1])
                cond = dict(bn5=(dd20 > -3 and bg), bn6=(vix < 16 and bg), bn7=(rv20 < 15 and bg), bn8=(vix < 18 and m50))[s["cond"]]
                bexs = sorted(pd.Timestamp(x) for x in data_fo.live_expiries("BANKNIFTY") if pd.Timestamp(x) > t0)
                bmon = sorted({max(g) for _, g in pd.Series(bexs).groupby([pd.Series(bexs).dt.year, pd.Series(bexs).dt.month])}) if bexs else []
                ex = next((m for m in bmon if _sessions_to(m, t0) == s["sessions"]), None); nxt = next((m for m in bmon if _sessions_to(m, t0) >= s["sessions"]), None)
                r["today"] = (f"BANKNIFTY {bchg * 100:+.2f}% · VIX {vix:.1f} · 20-day high gap {dd20:.1f}% · 20-day vol {rv20:.1f}% · condition {'MET' if cond else 'not met'} · "
                              + (f"monthly expiry {ex.date()} is {s['sessions']} sessions away" if ex is not None else (f"next entry day ≈ {(nxt - pd.offsets.BDay(s['sessions'])).date()} (monthly {nxt.date()})" if nxt is not None else "expiry list unavailable")))
                r["status"] = "FIRES" if (cond and ex is not None) else "WAITING"
                if live and (ex is not None or nxt is not None):
                    r["contract"] = _index_contract("BANKNIFTY", ex if ex is not None else nxt, s["otm"]); r["contract_is_example"] = ex is None
                    if r["contract"].get("sell_at"): r["contract"]["stop_at"] = round(r["contract"]["sell_at"] * s["stop_x"], 1)
            except Exception as e: r.update(status="WAITING", today="BANKNIFTY monthly check failed: " + str(e)[:80])
            out_s.append(r); continue
        if s["und"] == "NIFTY":
            cond = dict(green=green, up08=up08, vix16green=(vix < 16 and green))[s["cond"]]; ex = weekly_at(s["sessions"])
            nxt = next((x for x in exs[:4] if _sessions_to(x, t0) >= s["sessions"]), None)
            r["today"] = f"NIFTY {chg * 100:+.2f}% · VIX {vix:.1f} ({live_note}) · condition {'MET' if cond else 'not met'} · " + (f"expiry {ex.date()} is {s['sessions']} sessions away" if ex is not None else (f"next entry day ≈ {(nxt - pd.offsets.BDay(s['sessions'])).date()}" if nxt is not None else "expiry list unavailable"))
            r["status"] = "FIRES" if (cond and ex is not None) else ("WAITING")
            if live and (ex is not None or nxt is not None):
                r["contract"] = _index_contract("NIFTY", ex if ex is not None else nxt, s["otm"]); r["contract_is_example"] = ex is None
        else:
            mx = next((m for m in monthly if _sessions_to(m, t0) >= 1), None); k = _sessions_to(mx, t0) if mx is not None else None
            window = k is not None and abs(k - s["sessions"]) <= 1 and t0.weekday() < 5
            hits = []
            for sym in m9.TOP30:
                f = common.ROOT + f"data/stk/{sym}.csv"
                if not os.path.exists(f): continue
                if sym not in stocks_cache: stocks_cache[sym] = pd.read_csv(f, parse_dates=["t"]).set_index("t").c
                c = stocks_cache[sym]
                if len(c) < 210: continue
                if s["cond"] == "dip": ok = c.iloc[-1] < c.rolling(50).mean().iloc[-1] and c.iloc[-1] > c.rolling(200).mean().iloc[-1]
                else: ok = c.iloc[-1] < c.iloc[-2] and green
                if ok: hits.append(sym)
            r["stocks_meeting_condition"] = hits
            r["today"] = (f"{len(hits)} stock(s) meet the condition: " + (", ".join(hits[:12]) if hits else "none") + " · " +
                          (f"monthly expiry {mx.date()} is {k} sessions away" + (" - ENTRY WINDOW" if window else f" (enter ≈ {(mx - pd.offsets.BDay(s['sessions'])).date()})") if mx is not None else "expiry list unavailable"))
            r["status"] = "FIRES" if (window and hits) else "WAITING"
            if live and window and hits:
                K = m9.keys(); r["contracts"] = [dict(stock=h, **_stock_contract(h, K[h], str(mx.date()), s["otm"], "PE" if "PUT" in s["side"] else "CE")) for h in hits[:6] if h in K]
        out_s.append(r)
    out_b = []
    for b in BUY:
        r = dict(b); r["family"] = "BUY-80"; r["side"] = "BUY CALL"; fire = vix > 25
        r["when"] = "India VIX closes above 25"; r["today"] = f"India VIX {vix:.1f} (needs above 25)"; r["status"] = "FIRES" if fire else "WAITING"
        r["buy"] = f"{b['und']} CALL, strike ≈ {int(b['strike'] * 100)}% of spot, expiry ≈ {b['days']} days, hold to expiry (no stop)"
        if live and fire and b["und"] in ("NIFTY", "BANKNIFTY"):
            import m10_rulebook as m10
            r["contract"] = m10._contract(b["und"], b["days"], b["strike"], live, max(vix, 10) / 100 * (1.25 if b["und"] == "BANKNIFTY" else 1))
        out_b.append(r)
    return tag(dict(sell80=out_s, buy80=out_b, as_of=asof, live_note=live_note, nifty_change_pct=round(chg * 100, 2), vix=vix,
                    rule="Each strategy won at least 80% of trades with average win at least 3x the average loss in both test periods. SELL-80: real NSE prices 2019-2026, hold to expiry, Rs 200 per leg. BUY-80: model-priced long-dated calls, entries 2009-2022 (~13 VIX episodes).",
                    warning="SELL-80 losses were small because no crash followed these conditions in the sample. Selling options has unlimited loss in principle and needs margin."),
               "EXPERIMENTAL", "H-2026-11-28-36..38")
