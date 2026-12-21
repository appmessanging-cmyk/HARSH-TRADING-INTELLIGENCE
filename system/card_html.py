"""Render decision cards as one self-contained, theme-aware HTML page."""
import html, json, os
def esc(x): return html.escape(str(x)) if x is not None else "—"
def fmt(x):
    if x is None: return "—"
    if isinstance(x, float): return f"{x:,.2f}"
    if isinstance(x, list): return ", ".join(fmt(v) for v in x) if x else "—"
    return esc(x)
CSS = """
<title>Market Decision Cards</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<style>
/* Layout: a stack of instrument tickets; each ticket = verdict strip, condition panel, answers, comparison grid, validation */
:root{--bg:#f3f5f4;--panel:#ffffff;--ink:#14201d;--muted:#5b6b66;--line:#d6dedb;--accent:#b4570f;--go:#1d7a4a;--stop:#7a8682;--block:#b3261e;--chip:#e8eeec;
--f-sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--f-mono:"IBM Plex Mono",ui-monospace,"SFMono-Regular",Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1513;--panel:#17201d;--ink:#e3ebe8;--muted:#93a39e;--line:#2a3632;--accent:#e08a3c;--go:#4fbf83;--stop:#8a9792;--block:#ef6b62;--chip:#212c28;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0f1513;--panel:#17201d;--ink:#e3ebe8;--muted:#93a39e;--line:#2a3632;--accent:#e08a3c;--go:#4fbf83;--stop:#8a9792;--block:#ef6b62;--chip:#212c28;color-scheme:dark}
body{background:var(--bg);color:var(--ink);font-family:var(--f-sans);font-size:15px;line-height:1.5}
.wrap{max-width:1180px;margin:0 auto;padding-block:24px 48px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:28px}
header h1{font-size:1.6rem;margin:0;text-wrap:balance;letter-spacing:-.01em}
header p{margin:.25rem 0 0;color:var(--muted)}
.banner{border:1px solid var(--accent);color:var(--accent);padding:10px 14px;border-radius:6px;font-weight:600}
.ticket{background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}
.strip{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:baseline;justify-content:space-between;padding:16px 20px;border-bottom:1px solid var(--line)}
.strip h2{margin:0;font-size:1.25rem;letter-spacing:.02em}
.verdict{font-family:var(--f-mono);font-weight:600;font-size:1.05rem;padding:4px 12px;border-radius:4px;border:2px solid currentColor}
.v-trade{color:var(--go)}.v-no{color:var(--stop)}
.meta{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--muted);font-size:.85rem;font-family:var(--f-mono)}
.body{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:0}
.sec{padding:16px 20px;border-bottom:1px solid var(--line);min-width:0}
.sec h3{margin:0 0 10px;font-size:.78rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
dl{display:grid;grid-template-columns:minmax(120px,38%) 1fr;gap:6px 14px;margin:0}
dt{color:var(--muted);font-size:.88rem}dd{margin:0;font-variant-numeric:tabular-nums;min-width:0;overflow-wrap:anywhere}
.qa{display:grid;gap:8px;margin:0;padding:0;list-style:none}
.qa li{display:grid;grid-template-columns:minmax(150px,30%) 1fr;gap:12px;font-size:.92rem}
.qa b{font-weight:600}
.full{grid-column:1/-1}
.tbl{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.82rem;font-variant-numeric:tabular-nums}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{color:var(--muted);font-weight:500;text-transform:uppercase;font-size:.7rem;letter-spacing:.06em;position:sticky;top:0;background:var(--panel)}
td:first-child,th:first-child,td.l{text-align:left}
.mono{font-family:var(--f-mono)}
.chip{display:inline-block;padding:1px 8px;border-radius:10px;font-size:.72rem;background:var(--chip);white-space:nowrap}
.c-ok{color:var(--go)}.c-block{color:var(--block)}.c-test{color:var(--accent)}
.reasons{margin:0;padding-left:1.1rem}
.note{color:var(--muted);font-size:.82rem}
.risk-card{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:0}
.risk-trade{padding:16px 20px;border-bottom:1px solid var(--line)}
.risk-trade h4{margin:0 0 8px;font-size:1rem}
.gauge{display:flex;align-items:center;gap:12px;margin-bottom:12px}
.gauge-bar{flex:1;height:10px;border-radius:5px;background:var(--chip);overflow:hidden}
.gauge-fill{height:100%;border-radius:5px;transition:width .3s}
.gauge-score{font-family:var(--f-mono);font-weight:700;font-size:1.3rem;min-width:48px;text-align:right}
.g-low{background:#1d7a4a}.g-mod{background:#b4570f}.g-high{background:#b3261e}.g-crit{background:#8b0000}
.risk-break{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:6px 14px;margin-bottom:10px}
.rb-item{display:flex;flex-direction:column;font-size:.82rem}
.rb-label{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.04em}
.rb-val{font-family:var(--f-mono);font-weight:600}
.psych-warn{padding:6px 10px;border-radius:4px;font-size:.82rem;border-left:3px solid var(--accent);background:color-mix(in srgb,var(--accent) 8%,transparent);margin-top:6px}
.psych-warn b{display:block;margin-bottom:2px}
@media (max-width:600px){.qa li{grid-template-columns:1fr}dl{grid-template-columns:1fr}}
</style>"""
def status_chip(s):
    cls = "c-ok" if s.startswith("eligible") else "c-test" if "forward" in s or "untested" in s else "c-block"
    return f'<span class="chip {cls}">{esc(s)}</span>'
def _risk_level_cls(score):
    if score < 25: return "g-low"
    if score < 50: return "g-mod"
    if score < 75: return "g-high"
    return "g-crit"

def _render_risk_section(out):
    _SLR = (os.environ.get("STRATEGY_LAB_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
    pg_path = _SLR + "system/output/psych_guard.json"
    if not os.path.exists(pg_path): return
    try: pg = json.load(open(pg_path))
    except Exception: return
    risks = pg.get("open_trade_risk", [])
    warns = pg.get("warnings", [])
    if not risks: return
    out.append('<section class="ticket"><div class="strip"><h2>OPEN TRADE ACTION METER</h2><span class="verdict v-trade">daily re-assessment</span></div><div class="risk-card">')
    for r in risks:
        sc = r["risk_score"]; cls = _risk_level_cls(sc); bd = r["breakdown"]
        tw = [w for w in warns if w.get("trade") == r["id"]]
        act = r.get("action", "HOLD"); act_reason = r.get("action_reason", ""); act_detail = r.get("action_detail", "")
        ev = r.get("expected_value", {})
        act_cls = "c-ok" if act == "HOLD" else "c-block" if act == "EXIT" else "c-test"
        out.append(f'<div class="risk-trade"><h4>{esc(r["id"])} — {esc(r["symbol"])}</h4>')
        out.append(f'<div style="margin-bottom:10px"><span class="verdict" style="color:var({"--go" if act=="HOLD" else "--block" if act=="EXIT" else "--accent"});font-size:1.1rem">{esc(act)}</span> <span style="color:var(--muted);font-size:.88rem;margin-left:8px">{esc(act_reason)}</span></div>')
        if act_detail:
            out.append(f'<div class="psych-warn" style="margin-bottom:10px;border-left-color:var({"--go" if act=="HOLD" else "--block" if act=="EXIT" else "--accent"})"><b>{esc(act_detail)}</b></div>')
        out.append(f'<div class="gauge"><div class="gauge-bar"><div class="gauge-fill {cls}" style="width:{sc}%"></div></div><div class="gauge-score" style="color:var({"--go" if sc < 25 else "--accent" if sc < 50 else "--block" if sc < 75 else "--block"})">{sc}</div><span class="chip">{esc(r["risk_level"])}</span></div>')
        out.append('<div class="risk-break">')
        out.append(f'<div class="rb-item"><span class="rb-label">Time risk</span><span class="rb-val">{bd["time_risk"]}/100</span><span class="note">{esc(bd["time_detail"])}</span></div>')
        out.append(f'<div class="rb-item"><span class="rb-label">P&amp;L risk</span><span class="rb-val">{bd["pnl_risk"]}/100</span><span class="note">{esc(bd["pnl_detail"])}</span></div>')
        out.append(f'<div class="rb-item"><span class="rb-label">Peak drawdown</span><span class="rb-val">{bd["peak_drawdown"]}/100</span><span class="note">{esc(bd["peak_detail"])}</span></div>')
        out.append(f'<div class="rb-item"><span class="rb-label">Target risk</span><span class="rb-val">{bd["target_risk"]}/100</span><span class="note">{esc(bd["target_detail"])}</span></div>')
        out.append(f'<div class="rb-item"><span class="rb-label">Stop</span><span class="rb-val">{esc(bd.get("stop_status", "—"))}</span></div>')
        if bd.get("est_daily_theta_rs"):
            out.append(f'<div class="rb-item"><span class="rb-label">Daily theta</span><span class="rb-val">Rs {bd["est_daily_theta_rs"]:,.0f}/day</span></div>')
        if ev.get("ev_hold_rs") is not None:
            ev_color = "--go" if ev["ev_hold_rs"] > 0 else "--block"
            out.append(f'<div class="rb-item"><span class="rb-label">EV of holding</span><span class="rb-val" style="color:var({ev_color})">Rs {ev["ev_hold_rs"]:+,.0f}</span></div>')
        if ev.get("theta_cost_remaining_rs") and ev["theta_cost_remaining_rs"] > 0:
            out.append(f'<div class="rb-item"><span class="rb-label">Theta cost left</span><span class="rb-val" style="color:var(--block)">Rs {ev["theta_cost_remaining_rs"]:,.0f}</span></div>')
        if ev.get("days_before_theta_eats_profit") is not None:
            out.append(f'<div class="rb-item"><span class="rb-label">Profit eaten in</span><span class="rb-val" style="color:var(--accent)">{ev["days_before_theta_eats_profit"]}d</span></div>')
        out.append(f'<div class="rb-item"><span class="rb-label">Held / remaining</span><span class="rb-val">{r["days_held"]}d / {r["days_remaining"]}d</span></div>')
        if bd.get("daily_pct_needed") is not None:
            out.append(f'<div class="rb-item"><span class="rb-label">Daily % needed</span><span class="rb-val">{bd["daily_pct_needed"]}%/day</span></div>')
        out.append('</div>')
        for w in tw:
            out.append(f'<div class="psych-warn"><b>{esc(w["title"])}</b>{esc(w["detail"])}<br><em>{esc(w["action"])}</em></div>')
        out.append('</div>')
    out.append(f'</div><div class="sec full"><p class="note">Actions: HOLD (on track) · MONITOR (watch closely) · PARTIAL_EXIT (book some) · TRAIL_STOP (protect profit) · EXIT (close now). Re-assessed every pipeline run. EV = expected value of continuing. Generated {esc(pg.get("generated_at", ""))}.</p></div></section>')

def _render_trade_results(out):
    import os, json as _json
    ps_path = os.path.join(os.path.dirname(__file__), "output", "paper_state.json")
    try:
        ps = _json.load(open(ps_path))
    except Exception:
        return
    open_t = ps.get("open", [])
    closed_t = ps.get("closed", [])
    if not open_t and not closed_t:
        return
    def _is_void(t):
        ex = t.get("exit", {})
        return (ex.get("void", False) if isinstance(ex, dict) else t.get("void", False))
    def _pnl(t):
        ex = t.get("exit", {})
        return (ex.get("pnl_rs", 0) if isinstance(ex, dict) else t.get("pnl_rs", 0))
    def _win(t):
        ex = t.get("exit", {})
        return (ex.get("win", False) if isinstance(ex, dict) else False)
    def _reason(t):
        ex = t.get("exit", {})
        return (ex.get("reason", "")[:40] if isinstance(ex, dict) else "")
    sell_closed, sell_open, buy_closed, buy_open, other = [], [], [], [], []
    for t in closed_t + open_t:
        if _is_void(t): continue
        sym = t.get("symbol", "")
        is_opt = any(x in sym for x in ["CE","PE","CALL","PUT"])
        fam = t.get("family", ""); side = t.get("side", "")
        is_sell = "SELL" in fam or side == "SELL"
        is_open = t in open_t
        if is_opt and is_sell:
            (sell_open if is_open else sell_closed).append(t)
        elif is_opt:
            (buy_open if is_open else buy_closed).append(t)
        else:
            other.append(t)
    def _section(title, closed, opn, accent):
        wins = sum(1 for t in closed if _win(t))
        total = sum(_pnl(t) for t in closed)
        pnl_cls = "--go" if total >= 0 else "--block"
        wp = f"{wins}/{len(closed)} ({wins*100//len(closed)}%)" if closed else "—"
        out.append(f'<div style="margin-bottom:16px"><h4 style="color:var({accent});margin-bottom:6px">{esc(title)}</h4>')
        out.append(f'<div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:8px">')
        out.append(f'<span class="chip" style="font-size:.85rem">Trades: {len(closed)}</span>')
        out.append(f'<span class="chip" style="font-size:.85rem">Win%: {wp}</span>')
        out.append(f'<span class="chip" style="font-size:.85rem;color:var({pnl_cls})">PnL: Rs {total:+,}</span>')
        if opn: out.append(f'<span class="chip" style="font-size:.85rem">Open: {len(opn)}</span>')
        out.append('</div>')
        out.append('<div class="tbl"><table style="font-size:.82rem"><thead><tr><th>ID</th><th>Symbol</th><th>Entry</th><th>PnL</th><th>W/L</th><th>Reason</th></tr></thead><tbody>')
        for t in closed:
            p = _pnl(t); w = "W" if _win(t) else "L"
            pc = "--go" if p > 0 else "--block"
            out.append(f'<tr><td>{esc(t.get("id",""))}</td><td class="l">{esc(t.get("symbol",""))}</td><td>{esc(t.get("entry_date",""))}</td><td style="color:var({pc})">Rs {p:+,}</td><td>{w}</td><td>{esc(_reason(t))}</td></tr>')
        for t in opn:
            out.append(f'<tr style="opacity:.7"><td>{esc(t.get("id",""))}</td><td class="l">{esc(t.get("symbol",""))}</td><td>{esc(t.get("entry_date",""))}</td><td>open</td><td>—</td><td>—</td></tr>')
        out.append('</tbody></table></div></div>')
    out.append('<section class="ticket"><div class="strip"><h2>PAPER TRADE RESULTS</h2><span class="verdict v-no">option buying vs selling</span></div><div class="body">')
    _section("OPTION SELLING (Short Premium)", sell_closed, sell_open, "--accent")
    _section("OPTION BUYING (Long Premium)", buy_closed, buy_open, "--go")
    if other:
        other_c = [t for t in other if t not in open_t]
        other_o = [t for t in other if t in open_t]
        _section("STOCKS / FUTURES", other_c, other_o, "--muted")
    grand = sum(_pnl(t) for t in sell_closed + buy_closed + [t for t in other if t not in open_t])
    gc = "--go" if grand >= 0 else "--block"
    out.append(f'<div class="sec full"><p style="font-size:.95rem;font-weight:700">Grand Total (closed): <span style="color:var({gc})">Rs {grand:+,}</span></p></div>')
    out.append('</div></section>')

def _render_magic_filters(out):
    sig_path = os.path.join(os.path.dirname(__file__), "output", "signals.json")
    try: sig = json.load(open(sig_path))
    except Exception: return
    strats = sig.get("all_strategies", [])
    has_magic = [s for s in strats if s.get("magic")]
    if not has_magic: return
    out.append('<section class="ticket"><div class="strip"><h2>MAGIC LOSS-REDUCTION FILTERS (H-67)</h2><span class="verdict v-trade">pre-entry gates</span></div><div class="body"><div class="sec full">')
    out.append('<p class="note">10yr backtest: these filters removed 68% of SELL-80 losses while keeping 94% of profits. Apply before entry.</p>')
    out.append('<div class="tbl"><table><thead><tr><th>Strategy</th><th>Filter</th><th>Status</th><th>Detail</th><th>Effect</th></tr></thead><tbody>')
    for s in has_magic:
        m = s["magic"]; ok = m["pass"]
        cls = "c-ok" if ok else "c-block"
        badge = "PASS" if ok else "SKIP"
        detail_parts = []
        if "vix" in m: detail_parts.append(f"VIX={m['vix']:.1f}")
        if "bn_div" in m: detail_parts.append(f"BN div={m['bn_div']:+.2f}%")
        detail = ", ".join(detail_parts)
        out.append(f'<tr><td class="l">{esc(s["id"])}</td><td class="l" style="font-size:.82rem">{esc(m["rule"])}</td>'
                   f'<td><span class="chip {cls}"><b>{badge}</b></span></td><td class="mono">{esc(detail)}</td><td style="font-size:.82rem">{esc(m["effect"])}</td></tr>')
    out.append('</tbody></table></div>')
    # What-if: paper trade impact
    import pandas as pd
    ps_path = os.path.join(os.path.dirname(__file__), "output", "paper_state.json")
    vix_path = os.path.join(os.path.dirname(__file__), "..", "data", "VIX.csv")
    nifty_path = os.path.join(os.path.dirname(__file__), "..", "data", "NIFTY.csv")
    bank_path = os.path.join(os.path.dirname(__file__), "..", "data", "BANK.csv")
    try:
        ps = json.load(open(ps_path))
        vix = pd.read_csv(vix_path); vix['date'] = pd.to_datetime(vix['t']); vix = vix.set_index('date').sort_index()
        nifty = pd.read_csv(nifty_path); nifty.columns = [c.lower() for c in nifty.columns]; nifty['date'] = pd.to_datetime(nifty['date']); nifty = nifty.set_index('date').sort_index()
        bank = pd.read_csv(bank_path); bank.columns = [c.lower() for c in bank.columns]; bank['date'] = pd.to_datetime(bank['date']); bank = bank.set_index('date').sort_index()
        nifty["chg_pct"] = nifty["c"].pct_change() * 100; bank["chg_pct"] = bank["c"].pct_change() * 100
        closed = [t for t in ps.get("closed", []) if not (t.get("exit", {}).get("void"))]
        total_actual = sum(t.get("exit", {}).get("pnl_rs", 0) for t in closed)
        total_magic = 0; rows_html = []
        for t in closed:
            sid = t.get("strategy_id", t.get("id", ""))
            pnl = t.get("exit", {}).get("pnl_rs", 0)
            ed = pd.Timestamp(t.get("entry_date", ""))
            idx = vix.index.get_indexer([ed], method="nearest")[0]
            entry_vix = float(vix.iloc[idx]["c"]) if idx >= 0 and abs((vix.index[idx] - ed).days) <= 3 else None
            bn_div = round(float(bank.loc[ed, "chg_pct"] - nifty.loc[ed, "chg_pct"]), 2) if ed in nifty.index and ed in bank.index else None
            blocked = False; reason = ""
            if "SELL-80" in sid:
                if entry_vix is not None and not (entry_vix >= 14 or (ed.month in [1,2,3,4,5,6] and entry_vix >= 12)):
                    blocked = True; reason = f"VIX {entry_vix:.1f} < 14"
            elif sid in ("I8", "I9"):
                if bn_div is not None and bn_div > 0.5: blocked = True; reason = f"BN div {bn_div:+.1f}%"
            elif sid == "I7":
                if bn_div is not None and bn_div > 0.5: blocked = True; reason = f"BN div {bn_div:+.1f}%"
            elif sid in ("I10", "I11"):
                if entry_vix is not None and entry_vix >= 16: blocked = True; reason = f"VIX {entry_vix:.1f} >= 16"
            if not blocked: total_magic += pnl
            cls = "c-block" if blocked else "c-ok"
            tag = "BLOCKED" if blocked else "kept"
            rows_html.append(f'<tr><td class="l">{esc(sid)}</td><td>{esc(str(ed.date()))}</td><td class="mono" style="text-align:right">Rs {pnl:+,.0f}</td><td><span class="chip {cls}"><b>{tag}</b></span></td><td>{esc(reason)}</td></tr>')
        saved = total_magic - total_actual
        out.append(f'<h3 style="margin-top:18px">WHAT IF MAGIC FILTERS WERE APPLIED TO PAPER TRADES?</h3>')
        out.append(f'<div style="display:flex;gap:24px;flex-wrap:wrap;margin:8px 0 12px">')
        out.append(f'<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--block);font-family:var(--f-mono)"><b>Actual:</b> Rs {total_actual:+,.0f}</div>')
        out.append(f'<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--go);font-family:var(--f-mono)"><b>With Magic:</b> Rs {total_magic:+,.0f}</div>')
        out.append(f'<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--accent);font-family:var(--f-mono);font-weight:700">SAVED: Rs {saved:+,.0f}</div>')
        out.append('</div>')
        out.append('<div class="tbl"><table><thead><tr><th>Strategy</th><th>Entry</th><th>P&L</th><th>Magic</th><th>Reason</th></tr></thead><tbody>')
        out.append("".join(rows_html))
        out.append('</tbody></table></div>')
        out.append(f'<p class="note">10yr SELL-80 historical: 377 trades → 289 kept by filter, win rate 94%→98%, total Rs 3,23,527→Rs 3,04,025 (₹19,502 of risky low-reward trades skipped). The filter removes 68% of losses while keeping 94% of profits.</p>')
    except Exception:
        pass
    out.append('</div></div></section>')

def _render_portfolio_heat(out):
    sig_path = os.path.join(os.path.dirname(__file__), "output", "signals.json")
    try: sig = json.load(open(sig_path))
    except Exception: return
    heat = sig.get("portfolio_heat")
    if not heat: return
    strats = sig.get("all_strategies", [])
    blocked = [s for s in strats if s.get("heat_blocked")]
    dirs = heat.get("open_today_by_direction", {})
    mx = heat.get("max_per_direction", 2)
    at_limit = heat.get("directions_at_limit", [])
    cls_overall = "c-block" if at_limit else "c-ok"
    badge = "AT LIMIT" if at_limit else "OK"
    out.append(f'<section class="ticket"><div class="strip"><h2>PORTFOLIO HEAT METER</h2><span class="verdict {"v-no" if at_limit else "v-trade"}">{badge}</span></div><div class="body"><div class="sec full">')
    out.append(f'<p class="note">Max {mx} same-direction entries per day. Paper trades show Magic+Heat saved Rs 60,030 vs actual Rs -35,392.</p>')
    out.append('<div style="display:flex;gap:18px;flex-wrap:wrap;margin:8px 0">')
    for d in ["SELL", "BUY", "LONG"]:
        c = dirs.get(d, 0)
        is_hot = d in at_limit
        col = "var(--block)" if is_hot else "var(--go)"
        out.append(f'<div style="padding:8px 16px;border-radius:6px;border:2px solid {col};font-family:var(--f-mono)"><b>{d}:</b> {c}/{mx} {"FULL" if is_hot else ""}</div>')
    out.append('</div>')
    if blocked:
        out.append('<div class="tbl"><table><thead><tr><th>Strategy</th><th>Status</th><th>Reason</th></tr></thead><tbody>')
        for s in blocked:
            out.append(f'<tr><td class="l">{esc(s["id"])}</td><td><span class="chip c-block"><b>HEAT BLOCK</b></span></td><td>{esc(s.get("heat_reason",""))}</td></tr>')
        out.append('</tbody></table></div>')
    out.append('</div></div></section>')

def _render_rule_book(out):
    sig_path = os.path.join(os.path.dirname(__file__), "output", "signals.json")
    try: sig = json.load(open(sig_path))
    except Exception: return
    active = sig.get("rule_book_active", [])
    cfg_path = os.path.join(os.path.dirname(__file__), "config.json")
    try: cfg = json.load(open(cfg_path))
    except Exception: cfg = {}
    all_rules = cfg.get("historical_rule_book", {}).get("rules", [])
    if not all_rules: return
    out.append('<section class="ticket"><div class="strip"><h2>HISTORICAL RULE BOOK (15yr Data)</h2><span class="verdict v-no">ADVISORY ONLY — never blocks trades</span></div><div class="body"><div class="sec full">')
    out.append('<p class="note">15 rules derived from 4,400+ trading days (2009-2026). These provide context, NOT trade restrictions. Active signals are highlighted.</p>')
    # Active signals first
    if active:
        out.append('<h3 style="color:var(--accent);margin-top:12px">ACTIVE TODAY</h3>')
        out.append('<div style="display:grid;gap:8px;margin-bottom:16px">')
        for a in active:
            out.append(f'<div class="psych-warn" style="border-left-color:var(--accent)"><b>{esc(a["name"])}</b> {esc(a["signal"])}<br><span class="note">Edge: {esc(a["edge"])}</span><br><span class="note">Applies to: {esc(", ".join(a["applies_to"]))}</span></div>')
        out.append('</div>')
    else:
        out.append('<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--go);font-family:var(--f-mono);margin-bottom:12px"><b>No active advisory signals today</b> — all clear</div>')
    # Full rule book table
    out.append('<h3>ALL 15 RULES</h3>')
    out.append('<div class="tbl"><table><thead><tr><th>ID</th><th>Rule</th><th>Edge</th><th>Applies To</th><th>Status</th></tr></thead><tbody>')
    active_ids = {a["id"] for a in active}
    for r in all_rules:
        is_active = r["id"] in active_ids
        cls = "c-test" if is_active else ""
        badge = "ACTIVE" if is_active else "quiet"
        badge_cls = "c-block" if is_active else "c-ok"
        out.append(f'<tr><td class="mono">{esc(r["id"])}</td><td class="l">{esc(r["name"])}</td>'
                   f'<td class="l" style="font-size:.82rem">{esc(r["edge"])}</td>'
                   f'<td class="l" style="font-size:.78rem">{esc(", ".join(r["applies_to"]))}</td>'
                   f'<td><span class="chip {badge_cls}"><b>{badge}</b></span></td></tr>')
    out.append('</tbody></table></div>')
    out.append('</div></div></section>')

def _render_novel_patterns(out):
    sig_path = os.path.join(os.path.dirname(__file__), "output", "signals.json")
    try: sig = json.load(open(sig_path))
    except Exception: return
    active = sig.get("novel_patterns_active", [])
    cfg_path = os.path.join(os.path.dirname(__file__), "config.json")
    try: cfg = json.load(open(cfg_path))
    except Exception: cfg = {}
    all_pats = cfg.get("novel_patterns", {}).get("patterns", [])
    if not all_pats: return
    n_active = len(active)
    cls = "v-trade" if n_active else "v-no"
    badge = f"{n_active} FIRING" if n_active else "QUIET"
    out.append(f'<section class="ticket"><div class="strip"><h2>NOVEL PATTERN STRATEGIES (13yr Data)</h2><span class="verdict {cls}">{badge}</span></div><div class="body"><div class="sec full">')
    out.append('<p class="note">7 new strategies discovered from pattern mining on 3,462 trading days (2012-2025). Independent signals — advisory, never block trades.</p>')
    if active:
        out.append('<h3 style="color:var(--go);margin-top:12px">ACTIVE NOW</h3>')
        out.append('<div style="display:grid;gap:10px;margin-bottom:16px">')
        for a in active:
            typ_col = "var(--go)" if a["type"] == "BUY" else "var(--accent)"
            out.append(f'<div style="border-left:4px solid {typ_col};padding:10px 16px;background:var(--chip);border-radius:0 6px 6px 0">'
                       f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">'
                       f'<b>{esc(a["id"])} {esc(a["name"])}</b>'
                       f'<span class="chip" style="background:{typ_col};color:var(--bg);font-weight:700;padding:2px 10px;border-radius:4px">{esc(a["type"])}</span></div>'
                       f'<div style="margin-top:6px;font-family:var(--f-mono);font-size:.85rem">{esc(a["condition"])}</div>'
                       f'<div style="margin-top:4px;font-size:.85rem;color:var(--muted)">{esc(a["edge"])}</div>'
                       f'<div style="margin-top:4px;font-size:.82rem;font-style:italic">{esc(a["note"])}</div></div>')
        out.append('</div>')
    else:
        out.append('<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--muted);font-family:var(--f-mono);margin-bottom:12px"><b>No pattern signals active right now</b></div>')
    out.append('<h3>ALL 7 NOVEL PATTERNS</h3>')
    out.append('<div class="tbl"><table><thead><tr><th>ID</th><th>Pattern</th><th>Condition</th><th>Type</th><th>Edge</th><th>Status</th></tr></thead><tbody>')
    active_ids = {a["id"] for a in active}
    for p in all_pats:
        is_active = p["id"] in active_ids
        badge_cls = "c-block" if is_active else "c-ok"
        badge_txt = "FIRING" if is_active else "quiet"
        typ_cls = "c-test" if p["type"] == "BUY" else ""
        out.append(f'<tr><td class="mono">{esc(p["id"])}</td><td class="l"><b>{esc(p["name"])}</b></td>'
                   f'<td class="l" style="font-size:.82rem">{esc(p["condition"])}</td>'
                   f'<td><span class="chip {typ_cls}"><b>{esc(p["type"])}</b></span></td>'
                   f'<td class="l" style="font-size:.82rem">{esc(p["edge"])}</td>'
                   f'<td><span class="chip {badge_cls}"><b>{badge_txt}</b></span></td></tr>')
    out.append('</tbody></table></div>')
    out.append('</div></div></section>')

def _render_conditional_patterns(out):
    sig_path = os.path.join(os.path.dirname(__file__), "output", "signals.json")
    try: sig = json.load(open(sig_path))
    except Exception: return
    active = sig.get("conditional_patterns_active", [])
    cfg_path = os.path.join(os.path.dirname(__file__), "config.json")
    try: cfg = json.load(open(cfg_path))
    except Exception: cfg = {}
    cp_cfg = cfg.get("conditional_patterns", {})
    all_s = cp_cfg.get("s_tier", [])
    all_a = cp_cfg.get("a_tier", [])
    all_os = cp_cfg.get("option_selling", [])
    total = len(all_s) + len(all_a) + len(all_os)
    if total == 0: return
    n_active = len(active)
    cls = "v-trade" if n_active else "v-no"
    badge = f"{n_active} FIRING" if n_active else "QUIET"
    out.append(f'<section class="ticket"><div class="strip"><h2>CONDITIONAL PATTERNS (17yr Multi-Condition)</h2><span class="verdict {cls}">{badge}</span></div><div class="body"><div class="sec full">')
    out.append('<p class="note">Multi-condition patterns from brute-force search on 4,194 trading days (2009-2026). Split-half validated. Advisory only.</p>')
    if active:
        out.append('<h3 style="color:var(--go);margin-top:12px">ACTIVE NOW</h3>')
        out.append('<div style="display:grid;gap:10px;margin-bottom:16px">')
        for a in active:
            typ_col = "var(--go)" if a["type"] == "BUY" else "var(--stop)" if a["type"] == "SELL_PREMIUM" else "var(--accent)"
            tier_badge = f'<span class="chip" style="background:var(--accent);color:var(--bg);font-weight:700;padding:2px 8px;border-radius:4px;font-size:.75rem">{esc(a.get("tier",""))}-TIER</span>'
            win_txt = f'Win: {a["win_rate"]}%' if a.get("win_rate") else ""
            avg_txt = f' | Avg: +{a["avg_return"]}%' if a.get("avg_return") else ""
            out.append(f'<div style="border-left:4px solid {typ_col};padding:10px 16px;background:var(--chip);border-radius:0 6px 6px 0">'
                       f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">'
                       f'<b>{esc(a["id"])} {esc(a["name"])}</b>'
                       f'<span style="display:flex;gap:6px;align-items:center">{tier_badge}'
                       f'<span class="chip" style="background:{typ_col};color:var(--bg);font-weight:700;padding:2px 10px;border-radius:4px">{esc(a["type"])}</span></span></div>'
                       f'<div style="margin-top:6px;font-family:var(--f-mono);font-size:.85rem">{" + ".join(esc(c) for c in a.get("conditions",[]))}</div>'
                       f'<div style="margin-top:4px;font-size:.85rem;color:var(--go);font-weight:700">{win_txt}{avg_txt} | n={a.get("n",0)} | {esc(a.get("horizon",""))}</div>'
                       f'<div style="margin-top:4px;font-size:.82rem;font-style:italic">{esc(a.get("note",""))}</div></div>')
        out.append('</div>')
    else:
        out.append('<div style="padding:10px 16px;border-radius:6px;border:2px solid var(--muted);font-family:var(--f-mono);margin-bottom:12px"><b>No conditional patterns active right now</b></div>')
    active_ids = {a["id"] for a in active}
    for tier_name, tier_data, tier_label, tier_color in [
        ("S-TIER", all_s, "Highest Conviction (85-100% win)", "#ff6b35"),
        ("A-TIER", all_a, "High Conviction (75%+ win)", "#4ecdc4"),
        ("OPTION SELLING", all_os, "Premium Decay (seller wins)", "#a855f7")
    ]:
        if not tier_data: continue
        out.append(f'<h3 style="margin-top:20px;border-bottom:2px solid {tier_color};padding-bottom:6px">'
                   f'<span style="background:{tier_color};color:#fff;padding:2px 10px;border-radius:4px;font-size:.85rem;margin-right:8px">{tier_name}</span> {tier_label}</h3>')
        out.append('<div style="display:grid;gap:10px;margin-top:10px">')
        for p in tier_data:
            is_active = p["id"] in active_ids
            win_val = p.get("win_rate", p.get("prob_within_2pct", 0))
            avg_val = p.get("avg_return_pct", p.get("avg_abs_move_pct", 0))
            sharpe = p.get("sharpe", 0)
            h1 = p.get("h1_win", "")
            h2 = p.get("h2_win", "")
            status_bg = "var(--go)" if is_active else "var(--chip)"
            status_border = "var(--go)" if is_active else "var(--muted)"
            status_txt = "FIRING NOW" if is_active else "WAITING"
            typ = p.get("type", "BUY")
            typ_col = "var(--go)" if typ == "BUY" else "#a855f7" if typ == "SELL_PREMIUM" else "var(--accent)"
            # Strategy card style
            out.append(f'<div style="border:2px solid {status_border};border-radius:8px;overflow:hidden">')
            # Header bar
            out.append(f'<div style="background:{tier_color};padding:8px 14px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px">'
                       f'<span style="color:#fff;font-weight:700;font-size:.95rem">{esc(p["id"])} — {esc(p["name"])}</span>'
                       f'<span style="display:flex;gap:6px;align-items:center">'
                       f'<span style="background:{typ_col};color:#fff;padding:2px 10px;border-radius:4px;font-weight:700;font-size:.8rem">{esc(typ)}</span>'
                       f'<span style="background:{"var(--go)" if is_active else "rgba(255,255,255,0.2)"};color:#fff;padding:2px 10px;border-radius:4px;font-weight:700;font-size:.8rem">{status_txt}</span>'
                       f'</span></div>')
            # Body
            out.append(f'<div style="padding:10px 14px">')
            # Conditions as pills
            out.append('<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px">')
            for cnd in p.get("conditions", []):
                out.append(f'<span style="background:var(--chip);border:1px solid var(--muted);padding:3px 10px;border-radius:12px;font-size:.82rem;font-family:var(--f-mono)">{esc(cnd)}</span>')
            out.append('</div>')
            # Stats row
            out.append(f'<div style="display:flex;flex-wrap:wrap;gap:16px;margin-top:6px">')
            out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Win Rate</div><div style="font-size:1.3rem;font-weight:800;color:var(--go)">{win_val}%</div></div>')
            out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Avg Return</div><div style="font-size:1.3rem;font-weight:800">+{avg_val}%</div></div>')
            out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Trades</div><div style="font-size:1.3rem;font-weight:800">{p.get("n",0)}</div></div>')
            out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Horizon</div><div style="font-size:1.3rem;font-weight:800">{esc(p.get("horizon",""))}</div></div>')
            if sharpe:
                out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Sharpe</div><div style="font-size:1.3rem;font-weight:800">{sharpe}</div></div>')
            if h1 and h2:
                out.append(f'<div><div style="font-size:.7rem;color:var(--muted);text-transform:uppercase">Split-Half</div><div style="font-size:1rem;font-weight:700">{h1}% / {h2}%</div></div>')
            out.append('</div>')
            # Note
            note = p.get("note", "")
            if note:
                out.append(f'<div style="margin-top:8px;font-size:.82rem;font-style:italic;color:var(--muted);border-top:1px solid var(--chip);padding-top:6px">{esc(note)}</div>')
            out.append('</div></div>')
        out.append('</div>')
    out.append('</div></div></section>')

def _render_star_overview(out):
    """Star-wise strategy overview with target, risk, reward."""
    root = os.path.dirname(os.path.abspath(__file__))
    stars_path = os.path.join(root, "..", "research", "results", "results_h42_stars.json")
    signals_path = os.path.join(root, "output", "signals.json")
    config_path = os.path.join(root, "config.json")
    try:
        with open(stars_path) as f: stars_data = json.load(f)["strategies"]
        with open(signals_path) as f: sig_data = json.load(f)
        with open(config_path) as f: cfg = json.load(f)
    except Exception: return
    all_strats = sig_data.get("all_strategies", [])
    signals = {s["id"]: s for s in sig_data.get("signals", [])}
    risk_rules = cfg.get("strategy_risk_rules", {})
    from collections import defaultdict
    groups = defaultdict(list)
    for st in all_strats:
        sid = st["id"]
        si = stars_data.get(sid, {})
        star = si.get("stars")
        if star is None: continue
        sig = signals.get(sid, {})
        family = st.get("family", "")
        rule = risk_rules.get(family, risk_rules.get(family.split()[0], {}))
        groups[star].append({"id": sid, "name": st.get("name", sid), "stars": star,
            "win": si.get("win", st.get("win")), "rr": si.get("rr"),
            "pf": si.get("pf"), "trades": si.get("trades", 0),
            "target": sig.get("target"), "stop": sig.get("stop"),
            "status": st.get("status", "WAITING"), "family": family,
            "max_loss": rule.get("max_loss_pct_of_capital"), "stop_rule": rule.get("stop_reason", ""),
            "type": rule.get("type", "")})
    if not groups: return
    star_colors = {5: "#ff6b35", 4: "#f59e0b", 3: "#4ecdc4", 2: "#60a5fa", 1: "#94a3b8"}
    out.append('<section class="ticket"><div class="strip"><h2>STRATEGY OVERVIEW BY STAR RATING</h2>'
               '<span class="verdict v-no">target · risk · reward for all 31 strategies</span></div>'
               '<div class="body"><div class="sec full">')
    for star in sorted(groups.keys(), reverse=True):
        strats = sorted(groups[star], key=lambda x: x.get("trades", 0), reverse=True)
        col = star_colors.get(star, "#94a3b8")
        filled = "★" * star + '<span style="opacity:.3">' + "★" * (5 - star) + '</span>'
        out.append(f'<div style="margin-bottom:20px"><h3 style="margin-bottom:10px;border-bottom:2px solid {col};padding-bottom:6px">'
                   f'<span style="color:{col};font-size:1.1rem;margin-right:8px">{filled}</span>'
                   f' {star}-STAR ({len(strats)} strategies)</h3>')
        out.append('<div style="display:grid;gap:8px">')
        for s in strats:
            status_bg = "var(--go)" if s["status"] not in ("WAITING", "NOT TRADABLE") else "var(--chip)"
            status_col = "#fff" if s["status"] not in ("WAITING", "NOT TRADABLE") else "var(--muted)"
            status_txt = s["status"]
            # Determine side
            nm = s["name"].upper()
            if "SELL" in nm or "SELL-PUT" in s["family"].upper(): side = "SELL"
            elif "BUY" in nm or "CALL" in nm or "LONG" in nm or "STRADDLE" in nm: side = "BUY"
            elif "SWING" in s["family"].upper(): side = "SWING"
            else: side = "—"
            side_col = "#a855f7" if side == "SELL" else "var(--go)" if side == "BUY" else "var(--accent)"
            # Target/Stop display
            tgt = s["target"]
            stp = s["stop"]
            if tgt is not None and tgt != 0:
                tgt_str = f"₹{tgt:,.0f}" if isinstance(tgt, (int, float)) else str(tgt)
            elif s["type"] == "option_sell_hold_to_expiry":
                tgt_str = "Full premium decay"
            else:
                tgt_str = "Per trade"
            if stp is not None and stp != 0 and isinstance(stp, (int, float)):
                stp_str = f"₹{stp:,.0f}"
            elif s["stop_rule"]:
                stp_str = s["stop_rule"][:60]
            else:
                stp_str = "Hold to expiry"
            win = s["win"]
            rr = s["rr"]
            pf = s["pf"]
            ml = s["max_loss"]
            out.append(f'<div style="border:1px solid var(--line);border-radius:6px;border-left:4px solid {col};overflow:hidden">')
            # Header
            out.append(f'<div style="padding:8px 12px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:space-between">'
                       f'<span style="font-weight:700;font-size:.9rem">{esc(s["id"])} — {esc(s["name"][:55])}</span>'
                       f'<span style="display:flex;gap:4px">'
                       f'<span style="background:{side_col};color:#fff;padding:1px 8px;border-radius:4px;font-size:.72rem;font-weight:700">{side}</span>'
                       f'<span style="background:{status_bg};color:{status_col};padding:1px 8px;border-radius:4px;font-size:.72rem;font-weight:700">{esc(status_txt)}</span>'
                       f'</span></div>')
            # Stats grid
            out.append(f'<div style="padding:4px 12px 8px;display:flex;flex-wrap:wrap;gap:12px;font-size:.82rem">')
            if win is not None:
                wc = "var(--go)" if win >= 80 else "var(--accent)" if win >= 60 else "var(--block)"
                out.append(f'<div><span style="color:var(--muted)">Win:</span> <b style="color:{wc}">{win}%</b></div>')
            if rr is not None:
                out.append(f'<div><span style="color:var(--muted)">R:R:</span> <b>{rr:.1f}</b></div>')
            if pf is not None:
                out.append(f'<div><span style="color:var(--muted)">PF:</span> <b>{pf:.1f}</b></div>')
            out.append(f'<div><span style="color:var(--muted)">Trades:</span> <b>{s["trades"]}</b></div>')
            out.append(f'<div><span style="color:var(--muted)">Target:</span> <b>{esc(tgt_str)}</b></div>')
            out.append(f'<div><span style="color:var(--muted)">Risk:</span> <b>{esc(stp_str)}</b></div>')
            if ml: out.append(f'<div><span style="color:var(--muted)">Max Loss:</span> <b>{ml}% of capital</b></div>')
            out.append('</div></div>')
        out.append('</div></div>')
    out.append('</div></div></section>')

def render(rep):
    C = rep["decision_cards"]; out = [CSS, '<div class="wrap"><header><h1>Market Decision Cards</h1>',
        f'<p class="mono">{esc(rep["version"])} · run {esc(rep["run_at"][:19])} · daily data to {esc(rep["as_of"])}</p></header>',
        '<div class="banner">Live money is NOT approved. Every entry is a paper trade until forward tests pass.</div>']
    _render_risk_section(out)
    _render_trade_results(out)
    _render_star_overview(out)
    _render_magic_filters(out)
    _render_portfolio_heat(out)
    _render_rule_book(out)
    _render_novel_patterns(out)
    _render_conditional_patterns(out)
    RK = rep.get("opportunity_ranking")
    if RK:
        out.append('<section class="ticket"><div class="strip"><h2>OPPORTUNITY RANKING</h2><span class="verdict v-no">components, not a combined score</span></div><div class="body">')
        out.append(f'<div class="sec full"><h3>Method</h3><p>{esc(RK["methodology"]["score"])}</p><p>{esc(RK["methodology"]["sort_order"])}</p><p><b>{esc(RK["methodology"]["trade_rule"])}</b></p></div>')
        def otable(title, rows, n=8):
            h = ('<div class="sec full"><h3>' + esc(title) + '</h3><div class="tbl"><table><thead><tr><th>#</th><th>Instrument</th><th>Structure</th><th>Expiry</th><th>Legs</th><th>Evidence</th><th>S1 quintile (holdout bp)</th>'
                 '<th>Exp. return: hist / holdout / model pts</th><th>POP hist / model %</th><th>Exp. loss: avg / worst pts</th><th>Risk/reward</th><th>Max DD 1 lot (% cap)</th><th>Liquidity</th><th>IV − fc RV</th><th>P(adverse)</th><th>Capital ₹ (%)</th><th>Forecast reliability</th><th>Strategy-specific risk</th></tr></thead><tbody>')
            for i, r in enumerate(rows[:n], 1):
                e, p, l, rr, dd, lq, iv, pa, cp = r["expected_return"], r["probability_of_profit"], r["expected_loss"], r["risk_reward"], r["max_drawdown_contribution"], r["liquidity"], r["iv_vs_expected_rv"], r["probability_adverse"], r["capital"]
                h += (f"<tr><td>{i}</td><td class='l'>{esc(r['underlying'])}</td><td class='l'>{esc(r['structure'])}</td><td>{esc(r['expiry'])}</td><td class='l mono'>{esc(r['legs'])}</td><td class='l'>{status_chip(r['evidence'])}</td>"
                      f"<td>Q{r['s1_quintile']} ({fmt(r['s1_quintile_holdout_mean_bp'])})</td><td>{fmt(e['historical_mean_pts'])} / {fmt(e['holdout_mean_pts'])} / {fmt(e['model_ev_pts_unvalidated'])}</td><td>{fmt(p['historical_pct'])} / {fmt(p['model_pct_uncalibrated'])}</td>"
                      f"<td>{fmt(l['historical_avg_loss_pts'])} / {fmt(l['worst_trade_pts'])}</td><td>{fmt(rr['max_profit_over_max_loss'])}</td><td>{fmt(dd['historical_max_dd_rs_1lot'])} ({fmt(dd['pct_of_capital'])}%)</td><td>{esc(lq['grade'])} ({fmt(lq['max_leg_spread_pct'])}%)</td>"
                      f"<td>{fmt(iv['gap_pts'])}</td><td>{fmt(pa['p_loss_over_half_max_pct_model'])}% / ul {fmt(pa['p_underlying_drawdown_1_5sigma_pct'])}%</td><td>{fmt(cp['per_lot_rs'])} ({fmt(cp['pct_of_capital'])}%)</td><td class='l'>{esc(r['forecast_reliability'])}</td><td class='l'>{esc(r['strategy_specific_risk'])}</td></tr>")
            return h + "</tbody></table></div></div>"
        out.append(otable("Best options to buy", RK["best_options_to_buy"]))
        out.append(otable("Best defined-risk options to sell", RK["best_defined_risk_sells"]))
        out.append(otable("Best volatility opportunities", RK["best_volatility_opportunities"]))
        out.append('<div class="sec full"><h3>Best futures opportunities</h3><div class="tbl"><table><thead><tr><th>Index</th><th>Rule</th><th>Evidence</th><th>Today</th><th>Excess CAGR dev / holdout</th><th>Holdout max DD</th><th>Holdout Calmar</th><th>Gap days (dev)</th><th>Notional ₹/lot</th><th>Margin ₹/lot</th><th>ATR×k stop pts</th></tr></thead><tbody>'
                   + "".join(f"<tr><td class='l'>{esc(r['underlying'])}</td><td class='l'>{esc(r['rule'])}</td><td class='l'>{status_chip(r['evidence'])}</td><td class='l'>{esc(r['today'])}</td><td>{fmt(r['dev_excess_cagr'])}% / {fmt(r['holdout_excess_cagr'])}%</td><td>{fmt(r['holdout_maxdd'])}%</td><td>{fmt(r['holdout_calmar'])}</td><td>{fmt(r['gap_days_dev'])}</td><td>{fmt(r['notional_per_lot_rs'])}</td><td>{fmt(r['margin_per_lot_rs'])}</td><td>{fmt(r['atr_stop_pts'])}</td></tr>" for r in RK["best_futures_opportunities"]) + "</tbody></table></div></div>")
        out.append('<div class="sec full"><h3>Best underlying opportunities</h3><div class="tbl"><table><thead><tr><th>Index</th><th>Evidence</th><th>Trend state</th><th>Vol forecast %</th><th>Regime</th><th>F7 holdout excess CAGR</th><th>EVT 99% 1-day loss</th></tr></thead><tbody>'
                   + "".join(f"<tr><td class='l'>{esc(r['underlying'])}</td><td class='l'>{status_chip(r['evidence'])}</td><td>{esc(r['trend_state'])}</td><td>{fmt(r['vol_forecast_pct'])}</td><td class='l'>{esc(r['regime'])}</td><td>{fmt(r['holdout_excess_cagr_F7'])}%</td><td>{fmt(r['evt_var99_1d_pct'])}%</td></tr>" for r in RK["best_underlying_opportunities"]) + "</tbody></table></div></div>")
        out.append(otable("Best NO-TRADE candidates (most clearly avoid first)", RK["best_no_trade_candidates"], 10))
        out.append("</div></section>")
    for u, c in C.items():
        mc = c["market_condition"]; v = "v-trade" if c["final"].startswith("TRADE") else "v-no"
        out.append(f'<section class="ticket"><div class="strip"><h2>{esc(c["title"])}</h2><span class="verdict {v}">{esc(c["final"])}</span>'
                   f'<div class="meta full"><span>Analysed {esc(c["timestamp"])}</span><span>Underlying {fmt(c["underlying_price"])}</span><span>Chain: {esc(c["chain_source"])} {esc(c["chain_time"] or "")}</span>'
                   f'<span>Daily close used: {esc(c["daily_close_used"])}</span><span>Freshness: {esc(c["data_freshness"]["status"])}</span></div></div><div class="body">')
        out.append('<div class="sec"><h3>Market condition</h3><dl>' + "".join(f"<dt>{esc(k.replace('_', ' ').capitalize())}</dt><dd>{fmt(val) if not isinstance(val, dict) else '<br>'.join(f'{esc(a)}: {esc(b)}' for a, b in val.items())}</dd>" for k, val in mc.items()) + "</dl></div>")
        t = c["trade"]
        if t:
            out.append('<div class="sec"><h3>Options opportunity</h3><dl>' + "".join(f"<dt>{esc(k.replace('_', ' ').capitalize())}</dt><dd>{fmt(val) if not isinstance(val, dict) else esc(json.dumps(val))}</dd>" for k, val in t.items()) + "</dl></div>")
        else:
            miss = c["data_freshness"]["missing"]
            out.append(f'<div class="sec"><h3>Options opportunity</h3><dl><dt>Decision</dt><dd class="mono"><b>{esc(c["decision"])}</b></dd><dt>Instrument</dt><dd>none</dd><dt>Why no trade</dt><dd><ul class="reasons">'
                       + "".join(f"<li>{esc(r)}</li>" for r in c["no_trade_reasons"]) + "</ul></dd>" + (f"<dt>Unavailable data</dt><dd>{esc('; '.join(miss))}</dd>" if miss else "") + "</dl></div>")
        out.append('<div class="sec full"><h3>Your questions, answered</h3><ul class="qa">' + "".join(f"<li><b>{esc(k)}</b><span>{esc(a)}</span></li>" for k, a in c["answers"].items()) + "</ul></div>")
        rows = sorted(c["grid"], key=lambda g: (g["expiry"], g["structure"]))
        out.append('<div class="sec full"><h3>Every alternative compared (model EV and POP are unvalidated estimates — shown for comparison, never used to decide)</h3><div class="tbl"><table><thead><tr>'
                   '<th>Structure</th><th>Expiry</th><th>Legs</th><th>Net prem</th><th>Entry range</th><th>Max loss</th><th>Max profit</th><th>Break-even</th><th>Costs</th><th>Model POP%</th><th>Model EV</th><th>EV ₹200</th><th>Worst 5%</th><th>P(loss>½max)</th><th>Capital ₹/lot</th><th>Spread%</th><th>History (n · mean · holdout)</th><th>Evidence</th></tr></thead><tbody>')
        for g in rows:
            h = g["history"]; hs = (f"{h['full_2016_26'].get('n')} · {h['full_2016_26'].get('mean_pts')} · {h['holdout_jul2024_on'].get('n')}/{h['holdout_jul2024_on'].get('mean_pts')}" if "full_2016_26" in h
                                    else f"{h.get('sample')} · total {h.get('total_pts', '—')}" if h.get("sample") else esc(h.get("note")))
            legs = " ".join(f"{l['side'][0]}{l['strike']:.0f}{l['type'][0]}" for l in g["legs"])
            out.append(f"<tr><td class='l'>{esc(g['structure'])}</td><td>{esc(g['expiry'])}</td><td class='l mono'>{esc(legs)}</td><td>{fmt(g['net_premium_pts'])}</td><td>{fmt(g['entry_range_pts'])}</td><td>{fmt(g['max_loss_pts'])}</td><td>{fmt(g['max_profit_pts'])}</td>"
                       f"<td>{fmt(g['breakevens'])}</td><td>{fmt(g['costs_pts_realistic'])}</td><td>{fmt(g['model_pop_pct'])}</td><td>{fmt(g['model_ev_pts'])}</td><td>{fmt(g['model_ev_flat200_pts'])}</td><td>{fmt(g['worst5pct_pnl_pts'])}</td><td>{fmt(g['p_loss_over_half_max_pct'])}</td>"
                       f"<td>{fmt(g['capital_per_lot_rs'])}</td><td>{fmt(g['max_leg_spread_pct'])}</td><td class='l'>{hs}</td><td class='l'>{status_chip(g['evidence_status'])}</td></tr>")
        out.append("</tbody></table></div><p class='note'>Points are index points per unit; multiply by the lot shown in the JSON for rupees. History = real NSE prices 2016–2026 with realistic costs (monthly) or 2019–2026 summary (weekly).</p></div>")
        m2e = rep["module2_options"][u]["expiries"]["value"]
        for ex, info in list(m2e.items())[:2]:
            out.append(f'<div class="sec full"><h3>Option chain {esc(ex)} — strike-wise OI, change in OI, Greeks, spreads and probabilities (OI is context only)</h3><div class="tbl"><table><thead><tr><th>Strike</th><th>CE px</th><th>PE px</th><th>CE OI</th><th>PE OI</th><th>CE ΔOI</th><th>PE ΔOI</th><th>CE Δ</th><th>PE Δ</th><th>Γ</th><th>CE Θ/day</th><th>PE Θ/day</th><th>Vega</th><th>CE spr%</th><th>PE spr%</th><th>IV%</th><th>P(above) mkt</th><th>P(above) sys</th><th>P(touch) mkt</th><th>P(touch) sys</th></tr></thead><tbody>'
                       + "".join("<tr>" + "".join(f"<td>{fmt(r.get(k))}</td>" for k in ["strike", "ce_px", "pe_px", "ce_oi", "pe_oi", "ce_chg_oi", "pe_chg_oi", "ce_delta", "pe_delta", "gamma", "ce_theta", "pe_theta", "vega", "ce_spread_pct", "pe_spread_pct", "iv_pct", "p_expire_above_market", "p_expire_above_system", "p_touch_market_approx", "p_touch_system"]) + "</tr>" for r in info["strike_probabilities"])
                       + f"</tbody></table></div><p class='note'>ATM straddle {info['atm_straddle']} · market expected move {info['expected_move_market_pts']} vs system {info['expected_move_system_pts']} · decay {info['decay_share_per_day_pct']}%/day · 25Δ skew {info['skew_25d_put_minus_call_pts']} pts · PCR {info['pcr_oi']} · walls {esc(info['oi_walls'])}. System touch/expiry probabilities are uncalibrated (I4).</p></div>")
        f = c["futures"]; tv = f["trend_vol_sizing"]["value"]; br = f["basis_and_roll"]["value"]; oi = f["oi_volume"]["value"]
        out.append('<div class="sec"><h3>Futures</h3><dl>' + "".join(f"<dt>{esc(a)}</dt><dd>{fmt(b)}</dd>" for a, b in [("Near expiry", br["near_expiry"]), ("Basis / carry", f"{br['basis_pts']} pts / {br['annualised_carry_pct']}% p.a."),
                   ("Roll window", br["roll_window"]), ("OI 5d / price 5d", f"{oi['oi_change_5d_pct']}% / {oi['price_change_5d_pct']}% ({oi['price_oi_quadrant_5d']}, context only)"), ("Trend state", tv["f1_state"]),
                   ("ATR20 · stop distance", f"{tv['atr20_pts']} · {tv['stop_distance_pts']} pts"), ("Lots if long (risk / vol cap)", f"{tv['suggested_lots_if_long']} ({tv['lots_by_risk_budget']} / {tv['lots_by_vol_target']})"),
                   ("Status", "forward candidate (ATR2.5×VT18, frontier rule H-10); the sealed setting failed")]) + "</dl></div>")
        rg = c["regime"]; mx = rg["matrix"]
        out.append('<div class="sec full"><h3>Regime today and what the evidence says about it (H-2026-11-26-04)</h3><p>' + " ".join(f'<span class="chip {"c-test" if v else ""}">{esc(k)}: {"ON" if v else "off"}</span>' for k, v in rg["flags"].items()) + f'</p><p class="note mono">inputs: {esc(rg["inputs"])}</p>'
                   + '<div class="tbl"><table><thead><tr><th>Regime</th><th>Strategy</th><th>Instrument</th><th>Dev n</th><th>Dev mean bp</th><th>Holdout n</th><th>Holdout mean bp</th><th>Verdict</th></tr></thead><tbody>'
                   + "".join(f"<tr><td class='l'>{esc(x['regime'])}</td><td class='l'>{esc(x['strategy'])}</td><td class='l'>{esc(x['instrument'])}</td><td>{fmt(x['dev_n'])}</td><td>{fmt(x['dev_mean_bp'])}</td><td>{fmt(x['hold_n'])}</td><td>{fmt(x['hold_mean_bp'])}</td><td class='l'>{status_chip(x['verdict'])}</td></tr>" for x in mx["option_pairs"])
                   + "</tbody></table></div>" + "".join(f"<p class='note'>R7 test, {esc(x['group'])} ({esc(x['instrument'])}): inside {x['dev_in_mean_bp']} bp vs outside {x['dev_out_mean_bp']} bp (dev) → {esc(x['verdict'])}</p>" for x in mx["r7"])
                   + "".join(f"<p class='note'>Futures {esc(k)}: {esc(v['verdict'])} (excess CAGR dev {v['dev_excess_cagr']}%, holdout {v['hold_excess_cagr']}%; Calmar dev {v['dev_calmar']}, holdout {v['hold_calmar']})</p>" for k, v in mx["futures"].items()) + "</div>")
        fc_ = c.get("futures_candidate")
        if fc_:
            x = fc_["detail"]; out.append(f'<div class="sec"><h3>Futures opportunity (Category B)</h3><dl><dt>Rule</dt><dd>Long near-month futures at 1× capital notional; exposure halved while R7 (high tail risk) is on</dd><dt>Decision</dt><dd class="mono"><b>{esc(fc_["decision"])}</b></dd><dt>Lots</dt><dd>{x["lots"]} (full {x["full_lots"]}; R7 on = {x["r7_active"]})</dd><dt>Notional per lot</dt><dd>₹{fmt(x["notional_per_lot_rs"])}</dd><dt>Stop</dt><dd>{esc(x["stop"])}</dd><dt>Evidence</dt><dd>{esc(x["evidence"])}</dd>' + (f'<dt>Why not</dt><dd>{esc("; ".join(fc_["reasons"]))}</dd>' if fc_["reasons"] else "") + "</dl></div>")
        out.append('<div class="sec"><h3>Forward tests (pre-registered, not advice)</h3><ul class="reasons">' + "".join(f"<li>{esc(x['id'])}: {esc(x['action'])}</li>" for x in c["forward_tests"]) + "</ul></div>")
        out.append("</div></section>")
    sc = rep.get("forward_scorecard")
    if sc:
        out.append('<section class="ticket"><div class="strip"><h2>FORWARD LEDGER &amp; SCORECARD</h2><span class="verdict v-no">genuinely future observations only</span></div><div class="body">')
        out.append(f'<div class="sec"><h3>Ledger</h3><dl><dt>Forecast records</dt><dd>{sc["forecasts"]}</dd><dt>Decision records</dt><dd>{sc["decisions"]}</dd><dt>Outcomes resolved</dt><dd>{sc["outcomes"]}</dd><dt>Pending items</dt><dd>{esc(sc["pending"])}</dd><dt>Hash chain</dt><dd>{esc(sc["ledger_integrity"])}</dd></dl></div>')
        out.append('<div class="sec"><h3>Scores so far</h3>' + (f'<pre class="mono note" style="white-space:pre-wrap">{esc(json.dumps(sc["results"], indent=1))}</pre>' if sc["results"] else '<p class="note">No outcome has matured yet. The first 1-day VaR checks resolve after the next session; 5-day items after about a week; 20-day items and monthly options at their expiry.</p>') + '</div>')
        out.append('<div class="sec full"><h3>Deployment gates (forward evidence only; holdout and sealed set are consumed)</h3><div class="tbl"><table><thead><tr><th>Component</th><th>Current status</th><th>Forward n / needed</th><th>Promotion rule</th></tr></thead><tbody>'
                   + "".join(f"<tr><td class='l'>{esc(k)}</td><td class='l'>{esc(v['current_status'])}</td><td>{v['forward_n']} / {v['min_n']}</td><td class='l'>{esc(v['needs'])}</td></tr>" for k, v in sc["deployment_gates"].items()) + "</tbody></table></div></div></div></section>")
    out.append('<p class="note">Evidence: A = sealed validation passed · B = promising, controlled paper use · C = failed (blocked) · D = insufficient data. Source: research/archive/EVIDENCE_CATEGORIES.md.</p></div>')
    return "\n".join(out)
