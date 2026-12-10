"""User rule (10-Dec-2026): a trade is executed only if its PROBABLE (expected) profit is at least the minimum in config.json (min_expected_profit_rs: Rs 3,000 from 10-Dec-2026, Rs 1,400 from the user's change the same day).
Expected profit = the strategy's historical average result per trade (research/results/results_h55_expected_profit.json, H-55)
x this trade's size, minus the Rs 200 cost where the history excludes it. Stock 1:2 plans use the weaker period's average from the
pattern scanner (m9 RRPLAN). No number -> "not confirmed" (never a pass). History only: not a promise; nothing is approved for live money."""
import json, re
import common

COST = 200
def MIN_RS(): return int((common.CFG or {}).get("min_expected_profit_rs", 1400))
_T = None
def _table():
    global _T
    if _T is None:
        try: _T = json.load(open(common.ROOT + "research/results/results_h55_expected_profit.json"))["strategies"]
        except Exception: _T = {}
    return _T

def _pattern(name):
    return str(name or "").split(" · ")[-1]

def expected(sid, side, price, qty, lot, name=None, symbol=None, spot=None):
    """-> dict(rs, per_lot_rs, basis, gate) for a trade of `qty` units at `price`. gate: EXECUTE / BELOW / NOT CONFIRMED."""
    sid = str(sid or ""); m = None
    try: price = float(price); qty = int(qty); lot = int(lot or qty or 1)
    except (TypeError, ValueError): price = None
    if price is None or price <= 0 or not qty: return dict(rs=None, per_lot_rs=None, basis="no price or size", gate="NOT CONFIRMED", min_rs=MIN_RS())
    lots = max(1, round(qty / lot)) if lot else 1
    if sid.startswith("S-"):
        try:
            import m9_pattern_scanner as m9; pl = m9.RRPLAN.get(_pattern(name))
        except Exception: pl = None
        if pl:
            pct = min(pl["ev_dev"], pl["ev_rec"])
            m = dict(kind="pct_premium", value=pct, trades=min(pl["n_dev"], pl["n_rec"]), basis="history average %+.1f%% of premium per trade (weaker of 2016-24 / Jul-2024+), 1:2 plan '%s'" % (pct, _pattern(name)))
    else:
        t = _table().get(sid)
        if t: m = dict(t)
    if not m: return dict(rs=None, per_lot_rs=None, basis="no historical average per trade for this strategy in the repo", gate="NOT CONFIRMED", min_rs=MIN_RS())
    if m["kind"] == "rs_lot": rs = m["value"] * lots
    elif m["kind"] == "pct_spot":
        if not spot:
            k = re.search(r" (\d+(?:\.\d+)?) (CE|PE)$", str(symbol or ""))      # spot from the strike and the rule's OTM distance
            if k: o = m.get("otm", 10) / 100; spot = float(k.group(1)) / (1 - o) if k.group(2) == "PE" else float(k.group(1)) / (1 + o)
        if not spot: return dict(rs=None, per_lot_rs=None, basis="share price unknown", gate="NOT CONFIRMED", min_rs=MIN_RS())
        rs = m["value"] / 100 * float(spot) * qty - (0 if m.get("net") else COST)
    else: rs = m["value"] / 100 * price * qty - (0 if m.get("net") else COST)     # "net": the history average is already after costs
    rs = int(round(rs)); g = "EXECUTE" if rs >= MIN_RS() else "BELOW"
    return dict(rs=rs, per_lot_rs=int(round(rs / lots)), lots=lots, basis=m.get("basis", ""), gate=g, min_rs=MIN_RS(), trades=m.get("trades") or m.get("n"))

def label(e):
    if not e or e.get("rs") is None: return "probable profit not known - not executed under the Rs %s rule" % format(MIN_RS(), ",")
    return ("probable profit Rs %s (history average) - %s the Rs %s minimum" % (format(e["rs"], ","), "meets" if e["gate"] == "EXECUTE" else "BELOW", format(e["min_rs"], ",")))
