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
                 f'<div class="why">An average day moves about <b>{n0(typ) if typ else "—"} points</b> either way (average size of the move; the Risk tab shows the larger 1-standard-deviation figure). The 1-month range is the only one that passed the untouched (sealed) test; longer ones are history-tested only.</div></article>')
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
                 f'<div><div class="k">Stop if bought at {n0(br["near_price"])}</div><div class="v neg">{n0(br["near_price"] - tv["stop_distance_pts"])}</div></div><div><div class="k">Stop distance (2.5 x ATR)</div><div class="v">{n0(tv["stop_distance_pts"])} pts</div></div>'
                 f'<div><div class="k">Risk per lot at the stop</div><div class="v neg">₹{n0(tv["stop_distance_pts"] * tv["lot_size"])}</div></div><div><div class="k">Risk budget per trade</div><div class="v">₹{n0(common.CFG.get("capital_rs", 2500000) * common.CFG.get("risk", {}).get("risk_per_trade_pct", 1) / 100)} → {tv["lots_by_risk_budget"]} lot(s)</div></div>'
                 f'<div><div class="k">Margin per lot (approx)</div><div class="v">₹{n0(tv["margin_per_lot_rs_est"])}</div></div><div><div class="k">Value per lot</div><div class="v">₹{n0(tv["notional_per_lot_rs"])}</div></div></div>'
                 f'<div class="why">Exit when: ' + "; ".join(e(x) for x in tv["exit_rules"]) + f'. Roll: {e(tv["roll_rule"])}</div></article>')
    o.append("</div></div>")
    return "".join(o)

# ------------------------------------------------------------------ shared bits
def _bar(pct, col="var(--g)"):
    p = max(0, min(100, float(pct or 0)))
    return f'<div style="display:flex;align-items:center;gap:8px"><div style="flex:1;height:8px;border-radius:6px;background:var(--bg2);overflow:hidden;min-width:60px"><i style="display:block;height:100%;width:{p:.0f}%;background:{col}"></i></div><b style="min-width:42px;text-align:right">{p:.0f}%</b></div>'
def _chip(text, fg, bg): return f'<span style="font-weight:700;font-size:.74rem;padding:3px 9px;border-radius:999px;color:{fg};background:{bg};white-space:nowrap">{e(text)}</span>'
def _head(code, color, bg, text): return f'<div class="fam" style="--fc:var({color});--fbg:var({bg})"><div class="famhead"><span class="famchip">{e(code)}</span><p>{text}</p></div></div>'
TABLE = 'style="width:100%;border-collapse:collapse;font-size:.88rem"'
def _tbl(head, rows):
    th = "".join(f'<th style="text-align:left;padding:8px;border-bottom:2px solid var(--line);color:var(--mut);font-size:.74rem;text-transform:uppercase;letter-spacing:.05em">{h}</th>' for h in head)
    tr = "".join("<tr>" + "".join(f'<td style="padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left;white-space:normal">{c}</td>' for c in r) + "</tr>" for r in rows)
    return f'<div style="overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:16px"><table {TABLE}><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'

# ------------------------------------------------------------------ RULEBOOK
def _status(key):
    import json as _j
    try: s = _j.load(open(common.ROOT + "research/results/results_h39_truth.json")).get(key, {}).get("status")
    except Exception: s = None
    col = {"APPROVED": ("#fff", "var(--g)"), "CONDITIONAL": ("var(--a)", "var(--a-bg)"), "REJECTED": ("#fff", "var(--r)"), "INSUFFICIENT": ("var(--mut)", "var(--bg2)")}.get(s, ("var(--mut)", "var(--bg2)"))
    return _chip(s or "NOT AUDITED", *col)
def rulebook_html(rep):
    rb = (rep.get("rulebook") or {}).get("value") or {}; s8 = (rep.get("s80b80") or {}).get("value") or {}; R = {r["id"]: r for r in rb.get("rules", [])}
    def st(active, nt=False): return _chip("NOT TRADABLE", "var(--mut)", "var(--bg2)") if nt else (_chip("SIGNAL TODAY", "#fff", "var(--g)") if active else _chip("WAITING", "var(--a)", "var(--a-bg)"))
    def act(side): return _chip(side, "#fff", "var(--g)" if side.startswith("BUY") else "var(--r)")
    groups = []
    g = [("+0.80 Strategy", "BUY CALL", "NIFTY closes +0.80% or more", 47, "2 : 1", R.get("I7")), ("+0.80 Sell-Put", "SELL PUT", "NIFTY closes +0.80% or more", 84, "1 : 3*", R.get("I8")),
         ("+0.80 BankNifty Sell-Put", "SELL PUT", "NIFTY +0.80% or BankNifty +1.0-1.5%", 80, "1 : 3*", R.get("I9"))]
    groups.append(("+0.80 FAMILY", "--f80", "--g-bg", "Trades taken on a strong up-day close.", [(n, act(a), w, _bar(p), rr, st(bool(r and r["active"]))) for n, a, w, p, rr, r in g]))
    groups.append(("SELL-80", "--fs", "--fs-bg", "Option-selling rules: won 80%+ with the average win 3x+ the average loss.",
                   [(x["id"], act(x["side"]), e(x["when"]), _bar(min(x["win_a"], x["win_b"]), "var(--fs)"), e(x["rr"]) + "<br>" + (_status(x["id"]) if x["und"] != "BANKNIFTY" else _chip("NOT TRADABLE", "var(--mut)", "var(--bg2)")), st(x.get("status") == "FIRES", x.get("status") == "NOT TRADABLE")) for x in s8.get("sell80", [])]))
    groups.append(("BUY-80", "--fb", "--fb-bg", "Long-dated calls bought when fear is high (VIX above 25).",
                   [(x["id"] + f' · {x["und"]}', act("BUY CALL"), f'VIX above 25 → strike {int(x["strike"] * 100)}%, ~{x["days"]} days', _bar(min(x["win_a"], x["win_b"]), "var(--fb)"), e(x["rr"]) + "<br>" + _status("BUY-80"), st(x.get("status") == "FIRES")) for x in s8.get("buy80", [])]))
    rare = [(r["name"], act("BUY CALL"), e(r["trigger"]), _bar({"I1": 100, "I2": 90, "I3": 92, "I4": 88, "I12": 96, "I13": 94}.get(r["id"], 0), "var(--fl)"), "big", st(r["active"], r.get("evidence_label") == "INSUFFICIENT DATA")) for r in rb.get("rules", []) if r.get("rare")]
    groups.append(("RARE EVENTS", "--fl", "--fl-bg", "Once-in-a-while setups. Wait for the trigger, then hold to expiry.", rare))
    lost = [(R[i]["name"], act("SELL PUT"), e(R[i]["trigger"]), _bar(R[i].get("prob_pct", 0), "var(--fl)"), "small wins, rare big loss", st(R[i]["active"])) for i in ("I10", "I11") if i in R]
    groups.append(("LOST STRATEGY", "--fl", "--fl-bg", "The opposite of a strategy that loses 95%+ of the time.", lost))
    other = [(R[i]["name"], act("BUY" if i == "I5" else "BUY CALL+PUT"), e(R[i]["trigger"]), _bar({"I5": 77, "I6": 47}[i], "var(--fx)"), "—", st(R[i]["active"])) for i in ("I5", "I6") if i in R]
    groups.append(("OTHER", "--fx", "--fx-bg", "Tested setups that are not rare and not 80-3X.", other))
    o = ['<div class="td" style="display:grid;gap:18px">', _head("RULEBOOK", "--fs", "--fs-bg", "Every strategy in one place. Status under the win : loss column: CONDITIONAL = worked in history only, REJECTED = failed a check, INSUFFICIENT = cannot be checked with real prices; none is APPROVED yet (see the full-truth panels on the Today page). <b>Win rate</b> = out of 100 past trades, how many made money. <b>Win : loss</b> = how big an average win was compared with an average loss (2 : 1 means wins were twice the size of losses). * the +0.80 sell-puts win small and lose big; the win rate is what carries them.")]
    for code, c, bg, sub, rows in groups:
        if not rows: continue
        o.append(f'<div style="display:grid;gap:10px"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">{_chip(code, "#fff", f"var({c})")}<span style="color:var(--mut);font-size:.9rem">{sub}</span></div>' +
                 _tbl(["Strategy", "Do", "When", "Win rate", "Win : loss", "Today"], [(f"<b>{e(n)}</b>" if not str(n).startswith("<") else n, a, w, b, rr, s) for n, a, w, b, rr, s in rows]) + "</div>")
    o.append('<div class="card" style="display:grid;gap:6px"><b>Example: how to read a row</b><span style="color:var(--mut)">"SELL-80 #1 · SELL PUT · NIFTY closes green · 92% · 18 : 1" means: when NIFTY closes higher than yesterday, sell a put 3% below the price 3 sessions before expiry. In the past 92 of every 100 such trades made money, and an average win was 18 times an average loss.</span></div>')
    o.append("</div>"); return "".join(o)

# ------------------------------------------------------------------ OPTIONS
def _oi_chart(rows, spot, W=640, Hh=230):
    rows = [r for r in rows if r.get("ce_oi") is not None]
    if not rows: return ""
    c = min(range(len(rows)), key=lambda i: abs(rows[i]["strike"] - spot)); a0 = max(0, min(c - 20, len(rows) - 40)); rows = rows[a0:a0 + 40]   # 40 strikes CENTRED on the price (10-Dec-2026: was the lowest 40, so BANKNIFTY's price fell off the chart)
    mx = max(max(r["ce_oi"] or 0, r["pe_oi"] or 0) for r in rows) or 1; n = len(rows); L, R, T, B = 10, 10, 12, 34; bw = (W - L - R) / n
    X = lambda i: L + i * bw; Y = lambda v: T + (1 - v / mx) * (Hh - T - B)
    bars = "".join(f'<rect x="{X(i) + bw * .08:.1f}" y="{Y(r["ce_oi"] or 0):.1f}" width="{bw * .4:.1f}" height="{Hh - B - Y(r["ce_oi"] or 0):.1f}" fill="var(--r)" opacity=".8"/>'
                   f'<rect x="{X(i) + bw * .5:.1f}" y="{Y(r["pe_oi"] or 0):.1f}" width="{bw * .4:.1f}" height="{Hh - B - Y(r["pe_oi"] or 0):.1f}" fill="var(--g)" opacity=".8"/>' for i, r in enumerate(rows))
    labs = "".join(f'<text x="{X(i) + bw / 2:.1f}" y="{Hh - 18}" font-size="9.5" text-anchor="middle" fill="var(--mut)">{r["strike"]:.0f}</text>' for i, r in enumerate(rows) if i % max(1, n // 7) == 0)
    si = min(range(n), key=lambda i: abs(rows[i]["strike"] - spot))
    return (f'<svg viewBox="0 0 {W} {Hh}" role="img" aria-label="open interest by strike" style="width:100%;height:auto;display:block">{bars}{labs}'
            f'<line x1="{X(si) + bw / 2:.1f}" x2="{X(si) + bw / 2:.1f}" y1="{T}" y2="{Hh - B}" stroke="var(--ink)" stroke-dasharray="4 3"/><text x="{X(si) + bw / 2 + 4:.1f}" y="{T + 10}" font-size="11" fill="var(--ink)">price now</text>'
            f'<text x="{L}" y="{Hh - 3}" font-size="11" fill="var(--r)">■ call bets (ceiling)</text><text x="{W - R}" y="{Hh - 3}" font-size="11" fill="var(--g)" text-anchor="end">put bets (floor) ■</text></svg>')
def options_html(rep):
    M2 = rep["module2_options"]; M1 = rep["module1_market"]; o = ['<div class="td" style="display:grid;gap:18px">',
         _head("OPTIONS", "--fp", "--fp-bg", "What the option market is saying, in plain words. Red bars = traders' call positions (often act like a ceiling). Green bars = put positions (often act like a floor). The straddle price is how far the market itself expects the index to move by expiry.")]
    o.append('<div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,520px),1fr))">')
    for u in M2:
        ex = (M2[u].get("expiries") or {}).get("value") or {}; iv = (M2[u].get("implied_vol") or {}).get("value") or {}
        if not ex: continue
        k = list(ex)[0]; x = ex[k]; spot = float(M1[u]["price"]); w = x.get("oi_walls") or {}
        rows = sorted(x.get("strike_probabilities") or [], key=lambda r: r["strike"])
        pcr = x.get("pcr_oi"); mood = "more call bets than put bets (traders lean cautious-to-bearish on writing)" if pcr and pcr < 0.8 else ("more put bets (traders expect support below)" if pcr and pcr > 1.2 else "balanced")
        cheap = iv.get("iv_minus_forecast_pts"); price_note = ("IV below our forecast" if cheap is not None and cheap < -2 else "IV above our forecast" if cheap is not None and cheap > 2 else "IV close to our forecast")
        o.append(f'<article class="card"><div class="top"><div class="prob"><b style="color:var(--fp)">{n0(spot)}</b><span>{e(u)}<br>expiry {e(k)} ({x.get("dte_trading")} sessions)</span></div><span class="pill" style="background:var(--fp-bg);color:var(--fp)">{e(price_note)}</span></div>'
                 f'{_oi_chart(rows, spot)}'
                 '<div class="grid">'
                 f'<div><div class="k">Ceiling (most call bets)</div><div class="v neg">{n0(w["call_wall"]) if w.get("call_wall") else "—"}</div></div><div><div class="k">Floor (most put bets)</div><div class="v pos">{n0(w["put_wall"]) if w.get("put_wall") else "—"}</div></div>'
                 f'<div><div class="k">Market expects by expiry (straddle price)</div><div class="v">± {n0(x["expected_move_market_pts"])} pts</div></div><div><div class="k">Our forecast to expiry (1 std dev)</div><div class="v">± {n0(x["expected_move_system_pts"])} pts</div></div>'
                 f'<div><div class="k">Put-call ratio</div><div class="v">{pcr}</div></div><div><div class="k">Time decay per day</div><div class="v">{x.get("decay_share_per_day_pct")}% of premium</div></div></div>'
                 f'<div class="why">In words: {e(u)} is at {n0(spot)}. Most call bets sit at {n0(w.get("call_wall") or 0)} and most put bets at {n0(w.get("put_wall") or 0)}, so the market sees roughly that band. {e(mood).capitalize()} (open interest does not show who bought and who sold, so ceiling/floor are rough guides, not guarantees). {e(price_note)}: {iv.get("iv30_pct")}% implied (30-day, at-the-money) vs {iv.get("system_forecast_20d_pct")}% our 20-session forecast. This comparison has not been tested as a trading signal, so do not read it as "cheap" or "expensive". An option buyer loses about {x.get("decay_share_per_day_pct")}% of the premium per day if the index does not move.</div></article>')
    o.append("</div></div>"); return "".join(o)

# ------------------------------------------------------------------ RISK
def _gauge(v, lo, hi, bands, label):
    p = (min(max(v, lo), hi) - lo) / (hi - lo) * 100
    seg = "".join(f'<i style="flex:{w};background:{c}"></i>' for w, c in bands)
    return (f'<div style="display:grid;gap:6px"><div style="display:flex;height:12px;border-radius:8px;overflow:hidden">{seg}</div>'
            f'<div style="position:relative;height:14px"><span style="position:absolute;left:calc({p:.0f}% - 7px);top:-6px;font-size:14px">▲</span></div><div style="color:var(--mut);font-size:.84rem">{label}</div></div>')
def _f20(v):
    f = v["forecast_annual_pct"]; return f.get(20, f.get("20"))
def risk_html(rep):
    M1 = rep["module1_market"]; RX = rep.get("risk_extra", {}); cap = common.CFG.get("capital_rs", 2500000); rp = common.CFG.get("risk", {}).get("risk_per_trade_pct", 1)
    o = ['<div class="td" style="display:grid;gap:18px">', _head("RISK", "--fl", "--fl-bg", "How rough the market is right now, the worst day to be ready for, and how much money one trade should risk. Green = calm, amber = normal, red = stormy.")]
    o.append('<div class="cards" style="grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr))">')
    vix = float((rep.get("s80b80") or {}).get("value", {}).get("vix") or 0)
    for u in M1:
        m = M1[u]; v = m["volatility"]["value"]; dn = m["downside"]["value"]; px = float(m["price"]); rx = RX.get(u, {})
        reg = v["regime"]; col = {"low": "var(--g)", "normal": "var(--a)", "high": "var(--r)", "extreme": "var(--r)"}.get(reg, "var(--a)")
        worst = dn.get("evt_var99_1d_pct")
        o.append(f'<article class="card"><div class="top"><div class="prob"><b style="color:{col}">{e(reg.upper())}</b><span>{e(u)}<br>market mood</span></div><span class="pill" style="background:var(--bg2);color:var(--ink)">{_f20(v)}% a year</span></div>'
                 + _gauge(_f20(v), 8, 40, [(2, "var(--g)"), (2, "var(--a)"), (4, "var(--r)")], f'Expected swing (volatility) {_f20(v)}% a year · last 20 days {v["realised_20d_pct"]}%')
                 + '<div class="grid">'
                 f'<div><div class="k">Bad day, 1 in 100 (EVT model, tested on history)</div><div class="v neg">-{worst}% ≈ {n0(px * worst / 100)} pts</div></div><div><div class="k">Typical day (1 standard deviation)</div><div class="v">± {n0(px * _f20(v) / 100 / 15.9)} pts</div></div>'
                 f'<div><div class="k">Chance a buyer is down 5%+ at some point in 20 days (history)</div><div class="v">{rx.get("p_dd_worse_than_5pct", "—")}%</div></div><div><div class="k">… down 10%+ at some point</div><div class="v">{rx.get("p_dd_worse_than_10pct", "—")}%</div></div></div>'
                 f'<div class="why">Example: if you hold 1 lot of {e(u)} futures, a 1-in-100 bad day would move it about {n0(px * worst / 100)} points against you.</div></article>')
    o.append(f'<article class="card"><div class="top"><div class="prob"><b style="color:var(--fl)">₹{n0(cap * rp / 100)}</b><span>max risk<br>per trade</span></div><span class="pill" style="background:var(--bg2);color:var(--ink)">{rp}% of ₹{n0(cap)}</span></div>'
             + _gauge(vix, 8, 40, [(4, "var(--g)"), (2, "var(--a)"), (5, "var(--r)")], f"India VIX (fear gauge) {vix:.1f}: below 16 calm, 16-20 normal, above 25 fear")
             + f'<div class="why">Simple rules: risk at most ₹{n0(cap * rp / 100)} on one trade · for an option you buy, the most you can lose is what you paid · for an option you sell, set aside the margin and expect that one bad week can cost many weeks of profit.</div></article>')
    o.append("</div></div>"); return "".join(o)

# ------------------------------------------------------------------ RESEARCH
def research_html(rep):
    import pandas as pd, os
    p = common.ROOT + "research/archive/ALL_FINDINGS_REGISTER.csv"; F = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame(columns=["category"])
    cnt = F.category.value_counts().to_dict(); tot = max(1, len(F))
    cats = [("A", "Strong - passed an untouched test", "var(--g)"), ("B", "Promising - worked in two separate periods", "var(--fp)"), ("C", "Failed - do not use", "var(--r)"), ("D", "Not enough data", "var(--mut)")]
    bars = "".join(f'<div style="display:grid;grid-template-columns:minmax(120px,1.2fr) 3fr;gap:10px;align-items:center"><span><b>{k}</b> · {e(t)}</span>{_bar(cnt.get(k, 0) / tot * 100, c)}</div>' for k, t, c in cats)
    tested = [("Predict up or down (any timeframe)", "No", "~50% right, like a coin toss", "r"), ("Predict how much it will move (volatility)", "Yes", "beat simple methods on 53 unseen markets", "g"),
              ("Buy options for a quick profit", "No", "most expire worthless", "r"), ("+0.80 Strategy (call after strong close)", "Yes", "47% wins, wins 2x losses, 10 of 11 years up", "g"),
              ("Sell puts after a green day (SELL-80)", "Yes, with risk", "93% wins; one crash can be large", "a"), ("Buy long calls when fear is high (BUY-80)", "Yes", "86% wins, wins 5x losses (modelled prices)", "g"),
              ("Stock patterns (candles, RSI, MACD)", "Mostly no", "a few work only with 1:2 targets", "a"), ("Bearish mirror (buy puts after a fall)", "No", "only 5 of 11 years profitable", "r"),
              ("Forex 99%", "No", "only with a stop 400x the target - loses money", "r"), ("95% range prediction", "Yes", "~95% correct in 2023-26 (fitted on 2019-22)", "g"),
              ("Reward 5x risk at 90% win", "No", "best found was 57%", "r"), ("Crash buy (VIX first close above 30)", "Yes (rare)", "8 of 8 crashes profitable since 2009", "g")]
    colmap = {"g": ("var(--g)", "var(--g-bg)"), "r": ("var(--r)", "var(--r-bg)"), "a": ("var(--a)", "var(--a-bg)")}
    rows = [(f"<b>{e(a)}</b>", _chip(b, *colmap[c]), e(d)) for a, b, d, c in tested]
    led = 0
    try: led = sum(1 for _ in open(common.ROOT + "ledger/forecasts.jsonl"))
    except Exception: pass
    o = ['<div class="td" style="display:grid;gap:18px">', _head("RESEARCH", "--fx", "--fx-bg", f"Everything we tested, in plain words. {len(F)} findings are on record. A rule is trusted only if it also worked on data it was never tuned on."),
         f'<div class="card" style="display:grid;gap:10px"><b>Scorecard of all {len(F)} findings</b>{bars}</div>',
         '<div style="display:grid;gap:10px"><b>What we tested → did it work?</b>' + _tbl(["Idea", "Works?", "Why"], rows) + "</div>",
         f'<div class="card" style="display:grid;gap:6px"><b>How we keep ourselves honest</b><span style="color:var(--mut)">1. Build a rule on old data (for example 2016-2022). 2. Check it on newer data it never saw (2023-2026). 3. Keep it only if it works in both. 4. From now on, every daily forecast is written to a locked diary ({led} entries so far) so future results cannot be edited.</span></div></div>']
    return "".join(o)
