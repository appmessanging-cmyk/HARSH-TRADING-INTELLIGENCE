"""2-star stock swing strategies that PASSED the H-46 audit (30-Nov-2026). History only; buy at the signal day's close (3:15-3:30 PM),
hold a fixed number of sessions, no stop. Paper trading buys 1 futures-lot worth of shares at the live ask."""
import json, gzip, os, numpy as np, pandas as pd
import common, m9_pattern_scanner as m9
from common import curl
SWING = [dict(id="SWING #1", sym="DIVISLAB", hold=60, pattern="closes near the day's low (bottom 10% of the day's range) while above its 200-day average",
              trades=35, win_a=69.2, win_b=68.2, rr="2.8 : 1", pf="6.0x", avg="+8.8% per trade", worst="-16.6%",
              audit="H-46 audit passed 5/5: independent recount matches (68.2%); with double costs and entry at the NEXT day's open still 68.2%, R:R 2.5, profit/loss 5.3x; any-day entry only 58.5% / 60.5%; 35 trades over 15 years; NSE stock (cash or futures).")]

def _key(sym):
    try: return next(x["instrument_key"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("trading_symbol") == sym and x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ")
    except Exception: return None
def _lot(sym):
    try: return int(next(x["lot_size"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if str(x.get("trading_symbol", "")).startswith(sym + " FUT")))
    except Exception: return 1

def build(live):
    out = []
    for s in SWING:
        r = dict(s); k = _key(s["sym"]); r["instrument_key"] = k
        if k: m9.refresh_stock(s["sym"], k)
        x = pd.read_csv(common.DATA + f"stk/{s['sym']}.csv", parse_dates=["t"]).set_index("t")
        c, h, l = x.c, x.h, x.l; m200 = c.rolling(200).mean(); ibs = (c - l) / (h - l).replace(0, np.nan)
        fire = bool((ibs.iloc[-1] < 0.1) and (c.iloc[-1] > m200.iloc[-1]))
        r["data_date"] = str(x.index[-1].date()); r["close"] = float(c.iloc[-1])
        r["today"] = f"{s['sym']} close {c.iloc[-1]:.1f} on {x.index[-1].date()}: day-range position {ibs.iloc[-1] * 100:.0f}% (needs < 10%), {'above' if c.iloc[-1] > m200.iloc[-1] else 'below'} 200-DMA {m200.iloc[-1]:.0f}"
        r["status"] = "FIRES" if fire else "WAITING"; r["lot"] = _lot(s["sym"])
        r["hold_till"] = str((x.index[-1] + pd.offsets.BDay(s["hold"])).date())
        r["buy"] = f"BUY {s['sym']} shares (or 1 futures lot = {r['lot']} shares) at the close; sell after {s['hold']} sessions; no stop"
        if live and k:
            try:
                q = json.loads(curl("https://api.upstox.com/v2/market-quote/ltp?instrument_key=" + k.replace("|", "%7C")) or "{}").get("data") or {}
                r["ltp"] = list(q.values())[0].get("last_price") if q else None
            except Exception: r["ltp"] = None
        out.append(r)
    return dict(value=dict(swing=out, rule="2-star stock swing rules that passed the H-46 audit; history only"))
