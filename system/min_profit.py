"""User rule (10-Dec-2026, updated 24-Dec-2026): a trade is executed only if its probable profit meets the star-based minimum.
24-Dec-2026 change: use CURRENT TRADE profit (premium × lot for option sells, etc.) instead of history average.
Star-based minimums replace the flat Rs 1,400 — higher-star strategies have a lower bar because their win rate justifies it.
History average is kept as a reference but is no longer the gate. Nothing is approved for live money."""
import json, re
import common

COST = 200
_STAR_MIN = {5: 400, 4: 700, 3: 1000, 2: 1200, 1: 1400}
def MIN_RS(stars=None):
    if stars and stars in _STAR_MIN: return _STAR_MIN[stars]
    return int((common.CFG or {}).get("min_expected_profit_rs", 1400))
_T = None
def _table():
    global _T
    if _T is None:
        try: _T = json.load(open(common.ROOT + "research/results/results_h55_expected_profit.json"))["strategies"]
        except Exception: _T = {}
    return _T

def _pattern(name):
    return str(name or "").split(" · ")[-1]

def _current_trade_profit(side, price, qty, target, stop):
    """Calculate THIS trade's probable profit from current premium/price, not history average."""
    if price is None or price <= 0 or not qty: return None
    if str(side).upper() == "SELL":
        t = float(target) if target is not None else 0.0
        return (price - t) * qty - COST
    else:
        if target is not None and float(target) > 0:
            return (float(target) - price) * qty - COST
    return None

def expected(sid, side, price, qty, lot, name=None, symbol=None, spot=None, target=None, stop=None, stars=None):
    """-> dict(rs, per_lot_rs, basis, gate) for a trade of `qty` units at `price`. gate: EXECUTE / BELOW / NOT CONFIRMED.
    24-Dec-2026: uses current trade profit (from price × qty) as primary gate, history average as reference."""
    sid = str(sid or ""); m = None
    min_rs = MIN_RS(stars)
    try: price = float(price); qty = int(qty); lot = int(lot or qty or 1)
    except (TypeError, ValueError): price = None
    if price is None or price <= 0 or not qty: return dict(rs=None, per_lot_rs=None, basis="no price or size", gate="NOT CONFIRMED", min_rs=min_rs)
    lots = max(1, round(qty / lot)) if lot else 1
    cur = _current_trade_profit(side, price, qty, target, stop)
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
    if m:
        if m["kind"] == "rs_lot": hist_rs = m["value"] * lots
        elif m["kind"] == "pct_spot":
            if not spot:
                k = re.search(r" (\d+(?:\.\d+)?) (CE|PE)$", str(symbol or ""))
                if k: o = m.get("otm", 10) / 100; spot = float(k.group(1)) / (1 - o) if k.group(2) == "PE" else float(k.group(1)) / (1 + o)
            hist_rs = m["value"] / 100 * float(spot) * qty - (0 if m.get("net") else COST) if spot else None
        else: hist_rs = m["value"] / 100 * price * qty - (0 if m.get("net") else COST)
    else:
        hist_rs = None
    rs = int(round(cur)) if cur is not None else (int(round(hist_rs)) if hist_rs is not None else None)
    if rs is None: return dict(rs=None, per_lot_rs=None, basis="no historical average and no current trade profit calculable", gate="NOT CONFIRMED", min_rs=min_rs)
    basis_parts = []
    if cur is not None: basis_parts.append("current trade profit Rs %s (%s × %s%s)" % (format(int(round(cur)), ","), format(int(price), ","), qty, " - cost" if COST else ""))
    if hist_rs is not None: basis_parts.append("history avg Rs %s" % format(int(round(hist_rs)), ","))
    basis = "; ".join(basis_parts) or (m.get("basis", "") if m else "")
    g = "EXECUTE" if rs >= min_rs else "BELOW"
    return dict(rs=rs, per_lot_rs=int(round(rs / lots)), lots=lots, basis=basis, gate=g, min_rs=min_rs,
                trades=(m.get("trades") or m.get("n")) if m else None, hist_avg_rs=int(round(hist_rs)) if hist_rs is not None else None,
                current_rs=int(round(cur)) if cur is not None else None, stars=stars)

def label(e):
    if not e or e.get("rs") is None: return "probable profit not known - not executed under the Rs %s rule" % format(MIN_RS(), ",")
    src = "current trade" if e.get("current_rs") is not None else "history average"
    star_note = " (%s★)" % e["stars"] if e.get("stars") else ""
    return ("probable profit Rs %s (%s) - %s the Rs %s minimum%s" % (format(e["rs"], ","), src, "meets" if e["gate"] == "EXECUTE" else "BELOW", format(e["min_rs"], ","), star_note))
