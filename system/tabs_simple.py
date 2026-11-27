"""Plain-language Forecast and Futures tabs with small SVG charts (no libraries). Uses the theme tokens of simple_view (.td)."""
import html, numpy as np, pandas as pd
import common
def e(x): return html.escape(str(x))
def n0(x): return f"{x:,.0f}"

def _fan(u, price, H, last):
    """Fan chart: today's price, then the 90% likely range at each horizon (sessions on x, price on y)."""
    pts = [(0, price, price)]
    for k, s in [("5 sessions", 5), ("20 sessions", 20), ("60 sessions", 60), ("90 sessions", 90), ("120 sessions", 120), ("180 sessions", 180)]:
        r = (H.get(k) or {}).get("range_5_95_price")
        if r: pts.append((s, r[0], r[1]))
    hist = last.iloc[-120:]; W, Hh, L, R, T, B = 640, 260, 58, 16, 14, 30
    lo = min(min(p[1] for p in pts), hist.min()); hi = max(max(p[2] for p in pts), hist.max()); pad = (hi - lo) * 0.06; lo -= pad; hi += pad
    xmin, xmax = -120, 180
    X = lambda s: L + (s - xmin) / (xmax - xmin) * (W - L - R); Y = lambda v: T + (hi - v) / (hi - lo) * (Hh - T - B)
    path_h = " ".join(f"{'M' if i == 0 else 'L'}{X(i - len(hist) + 1):.1f},{Y(v):.1f}" for i, v in enumerate(hist.values))
    up = " ".join(f"L{X(s):.1f},{Y(h):.1f}" for s, l, h in pts); dn = " ".join(f"L{X(s):.1f},{Y(l):.1f}" for s, l, h in reversed(pts))
    band = f"M{X(0):.1f},{Y(price):.1f} {up} {dn} Z"
    ticks = np.linspace(lo, hi, 5)
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="var(--line)"/><text x="{L - 6}" y="{Y(t) + 4:.1f}" text-anchor="end" font-size="11" fill="var(--mut)">{n0(t)}</text>' for t in ticks)
    xl = "".join(f'<text x="{X(s):.1f}" y="{Hh - 8}" text-anchor="middle" font-size="11" fill="var(--mut)">{lab}</text>' for s, lab in [(-120, "6 months ago"), (0, "today"), (20, "1 month"), (60, "3 months"), (120, "6 months"), (180, "9 months")])
    lbl = "".join(f'<circle cx="{X(s):.1f}" cy="{Y(h):.1f}" r="3" fill="var(--fp)"/><circle cx="{X(s):.1f}" cy="{Y(l):.1f}" r="3" fill="var(--fp)"/>' for s, l, h in pts[1:])
    return (f'<svg viewBox="0 0 {W} {Hh}" role="img" aria-label="{e(u)} price history and 90% likely range" style="width:100%;height:auto;display:block">{grid}'
            f'<path d="{band}" fill="var(--fp)" fill-opacity=".16" stroke="var(--fp)" stroke-width="1.5"/><path d="{path_h}" fill="none" stroke="var(--ink)" stroke-width="1.8"/>'
            f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="{T}" y2="{Hh - B}" stroke="var(--mut)" stroke-dasharray="3 4"/>{lbl}{xl}</svg>')

def forecast_html(rep):
    HZ = rep.get("forecast_horizons", {}); M1 = rep["module1_market"]; o = ['<div class="td" style="display:grid;gap:18px">']
    o.append('<div class="fam" style="--fc:var(--fp);--fbg:var(--fp-bg)"><div class="famhead"><span class="famchip">FORECAST</span><p>How far the index may move - not which way. The shaded fan is the range the index stayed inside 90% of the time in past tests. Direction could not be predicted at any horizon, so there is no up/down call here.</p></div></div>')
    o.append('<div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,520px),1fr))">')
    for u in HZ:
        H = HZ[u]; price = float(M1[u]["price"]); last = common.load_daily(u).c
        rows = []
        for k, name in [("Daily", "Tomorrow"), ("5 sessions", "Next week"), ("20 sessions", "Next month"), ("60 sessions", "Next 3 months"), ("120 sessions", "Next 6 months")]:
            x = H.get(k) or {}
            if x.get("range_5_95_price"): lo, hi = x["range_5_95_price"]
            elif x.get("range_80_pts"): lo, hi = price + x["range_80_pts"][0], price + x["range_80_pts"][1]
            else: continue
            conf = "80%" if k == "Daily" else "90%"
            rows.append(f'<div><div class="k">{name}</div><div class="v">{n0(lo)} – {n0(hi)}</div><div style="color:var(--mut);font-size:.78rem">{(lo / price - 1) * 100:+.1f}% / {(hi / price - 1) * 100:+.1f}% · {conf} · {e(x.get("status", ""))}</div></div>')
        typ = (H.get("Daily") or {}).get("expected_abs_move_pts")
        o.append(f'<article class="card"><div class="top"><div class="prob"><b style="color:var(--fp)">{n0(price)}</b><span>{e(u)}<br>last price</span></div><span class="pill" style="background:var(--fp-bg);color:var(--fp)">RANGE, NOT DIRECTION</span></div>'
                 f'{_fan(u, price, H, last)}<div class="grid">{"".join(rows)}</div>'
                 f'<div class="why">A typical day moves about <b>{n0(typ) if typ else "—"} points</b> either way. The 1-month range is the only one that passed the untouched (sealed) test; longer ones are experimental.</div></article>')
    o.append("</div></div>")
    return "".join(o)

def _spark(c, W=640, Hh=220):
    c = c.iloc[-250:]; m50 = c.rolling(50).mean(); m200_full = c.rolling(200).mean()
    L, R, T, B = 58, 16, 12, 26; lo, hi = c.min() * 0.98, c.max() * 1.02
    X = lambda i: L + i / (len(c) - 1) * (W - L - R); Y = lambda v: T + (hi - v) / (hi - lo) * (Hh - T - B)
    def line(s, col, w, dash=""):
        d = " ".join(f"{'M' if j == 0 or np.isnan(s.values[j - 1]) else 'L'}{X(j):.1f},{Y(v):.1f}" for j, v in enumerate(s.values) if not np.isnan(v))
        return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" {dash}/>'
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="var(--line)"/><text x="{L - 6}" y="{Y(t) + 4:.1f}" text-anchor="end" font-size="11" fill="var(--mut)">{n0(t)}</text>' for t in np.linspace(lo, hi, 5))
    return (f'<svg viewBox="0 0 {W} {Hh}" role="img" aria-label="price with 50 and 200 day averages" style="width:100%;height:auto;display:block">{grid}{line(c, "var(--ink)", 1.8)}{line(m50, "var(--fb)", 1.6)}{line(m200_full, "var(--fs)", 1.6, "stroke-dasharray=\'5 4\'")}'
            f'<text x="{L}" y="{Hh - 6}" font-size="11" fill="var(--mut)">1 year ago</text><text x="{W - R}" y="{Hh - 6}" font-size="11" fill="var(--mut)" text-anchor="end">today</text></svg>')

def futures_html(rep):
    M3 = rep["module3_futures"]; o = ['<div class="td" style="display:grid;gap:18px">']
    o.append('<div class="fam" style="--fc:var(--fx);--fbg:var(--fx-bg)"><div class="famhead"><span class="famchip">FUTURES</span><p>Futures are bought only when the trend filter is UP (price above its 50-day and 200-day averages and up over 12 months). Black line = price, orange = 50-day average, violet dashed = 200-day average.</p></div></div>')
    o.append('<div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,520px),1fr))">')
    for u in M3:
        tv, br = M3[u]["trend_vol_sizing"]["value"], M3[u]["basis_and_roll"]["value"]; up = tv["f1_state"] == "UP"; c = common.load_daily(u).c
        lots = tv["suggested_lots_if_long"]
        verdict = (f"BUY {lots} lot(s)" if up and lots else ("Trend UP but risk budget allows 0 lots" if up else "NO TRADE - trend is not up"))
        o.append(f'<article class="card"><div class="top"><div class="prob"><b style="color:var({"--g" if up else "--r"})">{e(tv["f1_state"])}</b><span>{e(u)} trend<br>filter</span></div><span class="pill {"fires" if up and lots else "wait"}">{e(verdict)}</span></div>{_spark(c)}'
                 f'<div class="grid"><div><div class="k">Futures price</div><div class="v">{n0(br["near_price"])}</div></div><div><div class="k">Expiry</div><div class="v">{e(br["near_expiry"])} ({br["days_to_expiry"]} days)</div></div>'
                 f'<div><div class="k">Stop if bought today</div><div class="v neg">{n0(tv["stop_level_if_long_today"])}</div></div><div><div class="k">Stop distance</div><div class="v">{n0(tv["stop_distance_pts"])} pts</div></div>'
                 f'<div><div class="k">Margin per lot (approx)</div><div class="v">₹{n0(tv["margin_per_lot_rs_est"])}</div></div><div><div class="k">Value per lot</div><div class="v">₹{n0(tv["notional_per_lot_rs"])}</div></div></div>'
                 f'<div class="why">Exit when: ' + "; ".join(e(x) for x in tv["exit_rules"]) + f'. Roll: {e(tv["roll_rule"])}</div></article>')
    o.append("</div></div>")
    return "".join(o)
