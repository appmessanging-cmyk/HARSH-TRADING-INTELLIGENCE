"""Part 10 dashboard: one self-contained, theme-aware HTML page with six tabs.
Plain-language decisions on top, evidence one click away. Labels: VALIDATED / EXPERIMENTAL / INSUFFICIENT DATA / NO TRADE / DATA STALE / RISK WARNING.
Rule: only Category A evidence may carry VALIDATED; anything provisional or Category B/D is EXPERIMENTAL."""
import html, json, os
import numpy as np
import common
R = common.ROOT + "research/results/"
def _j(n):
    try: return json.load(open(R + n))
    except Exception: return {}
def esc(x): return "—" if x is None else html.escape(str(x))
def num(x, d=2, suf=""):
    if x is None or (isinstance(x, float) and x != x): return "—"
    if isinstance(x, (int, float)): return f"{x:,.{d}f}{suf}"
    return esc(x)
LABEL = {"VALIDATED": "lb-val", "EXPERIMENTAL": "lb-exp", "INSUFFICIENT DATA": "lb-ins", "NO TRADE": "lb-nt", "DATA STALE": "lb-stale", "RISK WARNING": "lb-risk", "PAPER ONLY": "lb-exp", "BLOCKED": "lb-blk", "TRADE (PAPER)": "lb-exp"}
ICON = {"VALIDATED": "✓", "EXPERIMENTAL": "◐", "INSUFFICIENT DATA": "…", "NO TRADE": "■", "DATA STALE": "⏱", "RISK WARNING": "!", "BLOCKED": "✕", "PAPER ONLY": "◐", "TRADE (PAPER)": "◐"}
def lab(t, extra=""):
    k = t.upper()
    shown = {"EXPERIMENTAL": "HISTORY-TESTED"}.get(k, k)     # user: a rule tested on history is applied with known risk, not an "experiment"
    return f'<span class="lb {LABEL.get(k, "lb-ins")}" title="{esc(extra)}"><i aria-hidden="true">{ICON.get(k, "•")}</i>{esc(shown)}</span>'
def ev_label(status):
    s = (status or "").lower()
    if s.startswith("blocked"): return lab("BLOCKED", status)
    if s.startswith("eligible"): return lab("EXPERIMENTAL", status + " - paper only")
    if "forward" in s: return lab("EXPERIMENTAL", status)
    if "untested" in s or "not offered" in s: return lab("INSUFFICIENT DATA", status)
    if s.startswith("validated"): return lab("VALIDATED", status)
    return lab("INSUFFICIENT DATA", status)
def h_status(s):
    s = s or ""
    if s.startswith("VALIDATED"): return lab("VALIDATED", s)
    if s.startswith("DATA STALE"): return lab("DATA STALE")
    if s.startswith("INSUFFICIENT"): return lab("INSUFFICIENT DATA")
    return lab("EXPERIMENTAL", s)

CSS = """
<title>Harsh_Trading_Intelligence</title>
<meta http-equiv="refresh" content="1200">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700&family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
/* Layout: sticky tab bar over a single column of panels; overview = two index columns + decision board */
:root{--brand-bg:#14213d;--brand-ink:#f5f7ff;--brand-c1:#ffb703;--brand-c2:#2ec4b6;--bg:#f3f5fa;--panel:#ffffff;--ink:#16211f;--muted:#5d6966;--line:#dde2de;--soft:#eef1ee;--accent:#a2560a;--accent-ink:#ffffff;
--val:#1f7a46;--val-bg:#e3f2e8;--exp:#8a5a00;--exp-bg:#fbf0d9;--ins:#5d6966;--ins-bg:#eceeec;--nt:#33403d;--nt-bg:#e2e7e5;--stale:#9a4b12;--stale-bg:#f8e6d8;--risk:#b4232a;--risk-bg:#fbe2e2;--blk:#7d2a2a;--blk-bg:#f3e1e1;
--s1:#257de0;--s2:#f47230;--grid:#e6e9e6;
--f-head:"Sora",system-ui,sans-serif;--f-body:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--f-mono:"IBM Plex Mono",ui-monospace,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--brand-bg:#0b1428;--bg:#0c111c;--panel:#121a2b;--ink:#e4ebe8;--muted:#95a39f;--line:#243049;--soft:#18223a;--accent:#e2903f;--accent-ink:#1a1206;
--val:#59c98a;--val-bg:#173225;--exp:#e7b04a;--exp-bg:#33280f;--ins:#9aa7a3;--ins-bg:#222b29;--nt:#cfd8d5;--nt-bg:#25302d;--stale:#f0a06a;--stale-bg:#3a2516;--risk:#ff7a7f;--risk-bg:#3d1a1c;--blk:#f08a8a;--blk-bg:#3a1d1d;--s1:#338ced;--s2:#e76624;--grid:#25302d;color-scheme:dark}}
:root[data-theme="dark"]{--brand-bg:#0b1428;--bg:#0c111c;--panel:#121a2b;--ink:#e4ebe8;--muted:#95a39f;--line:#243049;--soft:#18223a;--accent:#e2903f;--accent-ink:#1a1206;
--val:#59c98a;--val-bg:#173225;--exp:#e7b04a;--exp-bg:#33280f;--ins:#9aa7a3;--ins-bg:#222b29;--nt:#cfd8d5;--nt-bg:#25302d;--stale:#f0a06a;--stale-bg:#3a2516;--risk:#ff7a7f;--risk-bg:#3d1a1c;--blk:#f08a8a;--blk-bg:#3a1d1d;--s1:#338ced;--s2:#e76624;--grid:#25302d;color-scheme:dark}
body{background:var(--bg);color:var(--ink);font-family:var(--f-body);font-size:15px;line-height:1.55}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--panel)}
.wrap{max-width:1240px;margin:0 auto;padding-block:0 56px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
header.brand{margin-inline:calc(-1 * max(16px,env(safe-area-inset-left,0px)));background:var(--brand-bg);color:var(--brand-ink);margin-top:calc(-1 * env(safe-area-inset-top,0px));padding-top:env(safe-area-inset-top,0px)}
.brand-in{max-width:1240px;margin:0 auto;display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;padding-block:22px 20px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.brand h1{font-family:"Space Grotesk",var(--f-head);font-size:clamp(1.35rem,3.2vw,2rem);margin:0;letter-spacing:-.01em;line-height:1.1}
.brand p{margin:4px 0 0;opacity:.8;font-size:.9rem}.brand .sub{margin-left:auto;font-family:var(--f-mono);font-size:.78rem;opacity:.7}
.logo{display:flex;align-items:flex-end;gap:4px;height:40px;padding:6px;border-radius:10px;background:rgba(255,255,255,.08)}.logo i{display:block;width:6px;border-radius:2px;background:var(--brand-c1)}.logo i:nth-child(2n){background:var(--brand-c2)}
header.top{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:baseline;justify-content:space-between;padding:22px 0 12px}
header.top h1{font-family:var(--f-head);font-size:1.55rem;margin:0;letter-spacing:-.015em;text-wrap:balance}
header.top .sub{color:var(--muted);font-size:.85rem;font-family:var(--f-mono)}
nav.tabs{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--bg);display:flex;gap:4px;overflow-x:auto;padding:8px 0;border-bottom:1px solid var(--line)}
nav.tabs a{flex:none;text-decoration:none;color:var(--muted);padding:8px 14px;border-radius:6px;font-weight:500;font-size:.92rem}
nav.tabs a[aria-current="page"]{background:var(--brand-bg);color:#ffd166}
nav.tabs a:focus-visible,button:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
section.view{display:none;gap:18px;padding-top:18px;scroll-margin-top:60px}section.view:target{display:grid}.wrap:not(:has(section.view:target)) #v-today{display:grid}
.banner{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;padding:12px 16px;border-radius:8px;background:var(--panel);border:1px solid var(--line)}
.banner b{font-family:var(--f-head)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:18px}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px 20px;min-width:0}
.panel h2{font-family:var(--f-head);font-size:1.12rem;margin:0 0 4px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.panel h3{font-size:.75rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin:16px 0 8px;font-weight:600}
.big{font-family:var(--f-mono);font-size:1.9rem;font-weight:500;letter-spacing:-.02em}
.kv{display:grid;grid-template-columns:minmax(130px,40%) 1fr;gap:6px 14px;margin:0}
.kv dt{color:var(--muted);font-size:.88rem}.kv dd{margin:0;font-variant-numeric:tabular-nums;min-width:0;overflow-wrap:anywhere}
.decision{display:flex;align-items:center;gap:12px;padding:14px 16px;border-radius:8px;background:var(--nt-bg);margin:12px 0}
.decision .what{font-family:var(--f-head);font-size:1.25rem;font-weight:700}
.decision.paper{background:var(--exp-bg)}
.lb{display:inline-flex;align-items:center;gap:5px;font-family:var(--f-mono);font-size:.7rem;font-weight:500;letter-spacing:.04em;padding:2px 8px;border-radius:4px;white-space:nowrap;vertical-align:middle}
.lb i{font-style:normal}
.lb-val{color:var(--val);background:var(--val-bg)}.lb-exp{color:var(--exp);background:var(--exp-bg)}.lb-ins{color:var(--ins);background:var(--ins-bg)}.lb-nt{color:var(--nt);background:var(--nt-bg)}
.lb-stale{color:var(--stale);background:var(--stale-bg)}.lb-risk{color:var(--risk);background:var(--risk-bg)}.lb-blk{color:var(--blk);background:var(--blk-bg)}
.answers{list-style:none;margin:0;padding:0;display:grid;gap:0}
.answers li{display:grid;grid-template-columns:minmax(120px,28%) 1fr;gap:12px;padding:9px 0;border-top:1px solid var(--line)}
.answers li:first-child{border-top:0}
.answers b{font-family:var(--f-head);font-size:.86rem;font-weight:600}
.board{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:10px}
.board .cell{border:1px solid var(--line);border-radius:8px;padding:12px;display:grid;gap:4px;align-content:start}
.board .side{font-family:var(--f-head);font-weight:700;font-size:.95rem}
.board .act{font-family:var(--f-mono);font-size:.85rem}
.tbl{overflow-x:auto;border:1px solid var(--line);border-radius:8px}
table{border-collapse:collapse;width:100%;font-size:.82rem;font-variant-numeric:tabular-nums}
th,td{padding:7px 9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{color:var(--muted);font-weight:500;font-size:.68rem;text-transform:uppercase;letter-spacing:.06em;background:var(--soft);position:sticky;top:0}
td.l,th.l{text-align:left}
tr.atm td{background:var(--soft);font-weight:600}
.note{color:var(--muted);font-size:.84rem;margin:6px 0 0}
details{margin-top:10px}summary{cursor:pointer;color:var(--accent);font-weight:500;font-size:.9rem}
details pre{white-space:pre-wrap;font-family:var(--f-mono);font-size:.75rem;color:var(--muted);background:var(--soft);padding:10px;border-radius:6px;overflow-x:auto}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:4px 0 10px}
select,button.seg{font:inherit;font-size:.9rem;padding:6px 10px;border-radius:6px;border:1px solid var(--line);background:var(--panel);color:var(--ink)}
button.seg[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
ul.plain{margin:0;padding-left:1.1rem}ul.plain li{margin:4px 0}
.warn-row{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line)}
svg text{fill:var(--muted);font-family:var(--f-mono);font-size:10px}
@media (max-width:640px){.answers li{grid-template-columns:1fr;gap:2px}.kv{grid-template-columns:1fr}}
@media (max-width:480px){.brand-in{padding-block:10px 8px;gap:6px 10px}.brand .logo{display:none}.brand h1{font-size:1.05rem!important}.brand p{font-size:.72rem;margin:2px 0 0}.td .strip{display:flex!important;flex-wrap:wrap;gap:6px}.td .strip .chip{padding:4px 9px!important;font-size:.76rem!important}html{-webkit-text-size-adjust:100%;text-size-adjust:100%}body{font-size:13.5px;line-height:1.45}h1{font-size:1.15rem!important}h2{font-size:1.05rem!important}header.top{padding:12px 0 8px}nav.tabs a{font-size:.8rem;padding:6px 10px}.td .card{padding:11px;gap:8px}.td .prob b{font-size:1.6rem!important}}
@media (prefers-reduced-motion:no-preference){section.view{animation:fade .18s ease-out}}@keyframes fade{from{opacity:.6}to{opacity:1}}
</style>"""

def calib_svg(dec_a, dec_b, la, lb):
    """Reliability diagram: predicted vs observed by decile, two series + diagonal. Scale 0..60%."""
    W, H, P = 360, 260, 36; mx = 60.0
    X = lambda v: P + (W - 2 * P) * min(v, mx) / mx; Y = lambda v: H - P - (H - 2 * P) * min(v, mx) / mx
    g = "".join(f'<line x1="{X(t)}" y1="{Y(0)}" x2="{X(t)}" y2="{Y(mx)}" stroke="var(--grid)"/><line x1="{X(0)}" y1="{Y(t)}" x2="{X(mx)}" y2="{Y(t)}" stroke="var(--grid)"/>'
                f'<text x="{X(t)}" y="{H - P + 14}" text-anchor="middle">{t}%</text><text x="{P - 6}" y="{Y(t) + 3}" text-anchor="end">{t}%</text>' for t in range(0, 61, 20))
    def series(d, col, name):
        pts = " ".join(f"{X(p['pred']):.1f},{Y(p['obs']):.1f}" for p in d)
        dots = "".join(f'<circle cx="{X(p["pred"]):.1f}" cy="{Y(p["obs"]):.1f}" r="4.5" fill="{col}" stroke="var(--panel)" stroke-width="2"><title>{name}: predicted {p["pred"]}% · observed {p["obs"]}% (n={p["n"]})</title></circle>' for p in d)
        return f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2"/>{dots}'
    leg = f'<g transform="translate({P},{14})"><circle cx="4" cy="0" r="4" fill="var(--s1)"/><text x="12" y="3">{esc(la)}</text><circle cx="170" cy="0" r="4" fill="var(--s2)"/><text x="178" y="3">{esc(lb)}</text></g>'
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:420px" role="img" aria-label="Calibration: predicted versus observed probability">{g}'
            f'<line x1="{X(0)}" y1="{Y(0)}" x2="{X(mx)}" y2="{Y(mx)}" stroke="var(--muted)" stroke-dasharray="4 4"/>{series(dec_a, "var(--s1)", la)}{series(dec_b, "var(--s2)", lb)}{leg}'
            f'<text x="{W / 2}" y="{H - 4}" text-anchor="middle">predicted</text><text x="10" y="{H / 2}" transform="rotate(-90 10 {H / 2})" text-anchor="middle">observed</text></svg>')


def practical_sheet(u, c, lot_now):
    """Plain-language sheet: every common option trade with real contract, price, rupee risk, break-even, time and its real historical record."""
    want = ["Buy ATM call", "Buy ATM put", "Bull call debit spread", "Bear put debit spread", "Buy straddle", "Buy strangle"]
    words = {"Buy ATM call": "CALL BUY (market upar jaane par fayda)", "Buy ATM put": "PUT BUY (market neeche jaane par fayda)", "Bull call debit spread": "CALL SPREAD BUY (upar, kam risk)",
             "Bear put debit spread": "PUT SPREAD BUY (neeche, kam risk)", "Buy straddle": "STRADDLE BUY (bada move kisi bhi taraf)", "Buy strangle": "STRANGLE BUY (bahut bada move, sasta)"}
    rows = []
    for g in sorted([g for g in c["grid"] if g["structure"] in want], key=lambda g: (g["expiry"], want.index(g["structure"]))):
        h = g["history"]; L = g["lot"]
        if "full_2016_26" in h: win, avg, n = h["full_2016_26"].get("win_rate"), h["full_2016_26"].get("mean_pts"), h["full_2016_26"].get("n")
        else: win, avg, n = h.get("win_rate"), (round(h["total_pts"] / h["sample"], 1) if h.get("sample") and h.get("total_pts") is not None else None), h.get("sample")
        legs = " + ".join(f"{'BUY' if l['side'] == 'BUY' else 'SELL'} {u} {l['strike']:.0f} {'CE' if l['type'] == 'CE' else 'PE'} @ ₹{l['mid']}" for l in g["legs"])
        entry = g["entry_range_pts"]; ml = g["max_loss_pts"]; mlr = (f"₹{ml * L:,.0f}" if isinstance(ml, float) else "unlimited")
        st = g["evidence_status"]; verdict = ("History-tested - not forward-proven" if st.startswith("eligible") else "Do not trade - failed testing" if st.lower().startswith("blocked") or "(C)" in st else "Do not trade - no proven edge")
        avg_rs = f"₹{avg * L:,.0f}" if isinstance(avg, (int, float)) else "—"
        rows.append(f"<tr><td class='l'><b>{esc(words[g['structure']])}</b></td><td class='l' style='white-space:normal;min-width:220px'>{esc(legs)}</td><td>{esc(g['expiry'])} ({g['trading_days_to_expiry']} din)</td>"
                    f"<td>{num(entry[0]) if entry else num(g['net_premium_pts'])} – {num(entry[1]) if entry else '—'}</td><td><b>{mlr}</b></td><td>{esc(', '.join(f'{b:,.0f}' for b in g['breakevens']))}</td>"
                    f"<td><b>{num(win, 1)}%</b> (n={esc(n)})</td><td>{avg_rs}/lot</td><td class='l'>{ev_label(st)}<br><span class='note'>{esc(verdict)}</span></td></tr>")
    return ('<h3>Practical option sheet (real contracts, real rupees)</h3><p class="note">Har row: aaj ka contract aur price, 1 lot ka maximum nuksaan, breakeven, expiry tak ka time, aur '
            'pichhle saalon mein EXACT isi trade ka asli record (real NSE prices, costs ke baad): kitni baar profit hua aur average nateeja per lot. Ye historical record hai, guarantee nahi. '
            '"Do not trade" = isi trade ne pehle nuksaan ya zero diya.</p><div class="tbl"><table><thead><tr><th class="l">Trade</th><th class="l">Contract &amp; price</th><th>Expiry (time)</th><th>Entry range (pts)</th>'
            '<th>Max loss / lot</th><th>Break-even</th><th>Profit kitni baar (history)</th><th>Average result</th><th class="l">Verdict</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")

def render(rep):
    C, RK, HZ, DQ, SC = rep["decision_cards"], rep.get("opportunity_ranking", {}), rep.get("forecast_horizons", {}), rep.get("data_quality", {}), rep.get("forward_scorecard", {})
    M1, M2, M3, M4, M5, RX = rep["module1_market"], rep["module2_options"], rep["module3_futures"], rep["module4_risk"], rep["module5_decision"], rep.get("risk_extra", {})
    U = list(C)
    any_card = C[U[0]]; session = any_card["data_freshness"]["status"]
    stale = not session.startswith("LIVE")
    out = [CSS, '<div class="wrap">']
    out.append(f'<header class="brand"><div class="brand-in"><div class="logo" aria-hidden="true"><i style="height:38%"></i><i style="height:70%"></i><i style="height:52%"></i><i style="height:92%"></i><i style="height:64%"></i></div><div><h1>Harsh_Trading_Intelligence</h1><p><a href="https://harshgangradefinance.harshgangrade100.workers.dev/" target="_blank" rel="noopener" style="color:#F5B544;font-weight:600">↗ Harsh Gangrade Finance (my other site)</a></p><p>NIFTY · BANKNIFTY · 30 F&amp;O stocks · Forex — research-backed signals, checked every day</p></div><span class="sub">{esc(rep["version"])} · run {esc(rep["run_at"][:16])} UTC · data to {esc(rep["as_of"])}</span></div></header>')
    tabs = [("today", "Today"), ("rulebook", "Rulebook"), ("overview", "Overview"), ("options", "Options scanner"), ("futures", "Futures scanner"), ("forecast", "Forecasts"), ("risk", "Risk"), ("research", "Research & validation")]
    out.append('<nav class="tabs" aria-label="Sections">' + "".join(f'<a href="#v-{k}" data-tab="{k}">{v}</a>' for k, v in tabs) + "</nav>")

    # ---------------- TODAY (simple)
    import simple_view; out.append(simple_view.render(rep))
    # ---------------- RULEBOOK
    RB = (rep.get("rulebook") or {}).get("value")
    if RB:
        import tabs_simple
        rb = ['<section class="view" id="v-rulebook">' + tabs_simple.rulebook_html(rep) + '<details class="panel"><summary>Full rule details (all fields, stock rules S1-S25)</summary>']
        act = [r for r in RB["rules"] if r["active"]]
        rb.append(f'<div class="banner"><b>Active today: {len(act)}</b><span>{esc(", ".join(r["id"] + " " + r["name"] for r in act) or "none")}</span><span class="note">{esc(RB["note"])}</span></div>')
        def ctab(c):
            if not c: return "—"
            if isinstance(c, dict):
                if c.get("error"): return esc(c["error"])
                return (f"<b>{esc(c.get('contract'))}</b><br>ask ₹{num(c.get('ask'))}" + (f" · fair ₹{num(c.get('fair_model'))} (×{num(c.get('ask_over_fair'), 3)})" if c.get("fair_model") else "")
                        + (f"<br>cost ₹{num(c.get('cost_per_lot'), 0)}/lot · lot {c.get('lot')} · OI {num(c.get('oi'), 0)}" if c.get("cost_per_lot") else "") + (f" · {c.get('days_to_expiry')} days to expiry" if c.get("days_to_expiry") else ""))
            return "<br>".join(f"<b>{esc(x.get('stock'))}</b>: {esc(x.get('contract'))} buy ₹{num(x.get('entry_ask'))} → sell ₹{num(x.get('target_price'))} (+₹{num(x.get('target_profit_rs_per_lot'), 0)}/lot; max loss ₹{num(x.get('max_loss_rs_per_lot'), 0)}) <span class='note'>{esc(x.get('timing'))}</span>" for x in c)
        for scope, title in [("INDEX", "Index rules (NIFTY / BANKNIFTY)"), ("STOCK", "Stock option rules (30 most liquid F&O stocks)"), ("ALL", "Trade management")]:
            rs = [r for r in RB["rules"] if r["scope"] == scope]
            rb.append(f'<div class="panel"><h2>{esc(title)}</h2><div class="tbl"><table><thead><tr><th class="l">Rule</th><th class="l">Status today</th><th class="l">Trigger (what the data must say)</th><th class="l">What to buy</th><th class="l">Contract now</th>'
                      '<th class="l">Probability (history)</th><th class="l">Target</th><th class="l">Stop-loss</th><th class="l">Max hold / expiry</th><th class="l">Max profit</th><th class="l">Max loss</th></tr></thead><tbody>'
                      + "".join(f"<tr><td class='l'><b>{esc(r['id'])}</b> {esc(r['name'])}<br>{lab(r['evidence_label'])}</td><td class='l' style='white-space:normal;min-width:160px'>{lab('EXPERIMENTAL', 'active') if r['active'] else lab('NO TRADE', 'not triggered')}<br>{esc(r['today'])}</td>"
                                f"<td class='l' style='white-space:normal;min-width:220px'>{esc(r['trigger'])}</td><td class='l' style='white-space:normal;min-width:200px'>{esc(r['buy'])}<br><span class='note'>entry: {esc(r['entry'])}</span></td><td class='l' style='white-space:normal;min-width:260px'>{ctab(r['contract'])}</td>"
                                f"<td class='l' style='white-space:normal;min-width:220px'><b>{esc(r['probability'])}</b></td><td class='l' style='white-space:normal;min-width:150px'>{esc(r['target'])}</td><td class='l' style='white-space:normal;min-width:200px'>{esc(r['stop'])}</td>"
                                f"<td class='l' style='white-space:normal;min-width:140px'>{esc(r['hold'])}</td><td class='l' style='white-space:normal;min-width:140px'>{esc(r['max_profit'])}</td><td class='l' style='white-space:normal;min-width:160px'>{esc(r['max_loss'])}</td></tr>" for r in rs)
                      + "</tbody></table></div></div>")
        rb.append("</details></section>"); out += rb
    # ---------------- OVERVIEW
    o = ['<section class="view" id="v-overview">']
    mstat = lab("DATA STALE") + f" {esc(session)}" if stale else lab("VALIDATED", "live data") + " Market open — live quotes"
    o.append(f'<div class="banner"><b>Market status</b>{mstat}<span>Data quality: <b>{esc(DQ.get("overall"))}</b></span>{lab("NO TRADE") if all(c["final"] == "NO TRADE" for c in C.values()) else ""}<span class="note">Live money is not approved. Everything here is analysis and paper trading.</span></div>')
    cw = (rep.get("crash_watch") or {}).get("value")
    if cw:
        pl = cw.get("contract_if_triggered") or {}
        o.append(f'<div class="panel"><h2>Crash-buy watch {lab("EXPERIMENTAL", "8 episodes, model-priced; forward watch")} {lab("RISK WARNING") if cw["in_episode"] else ""}</h2>'
                 f'<p class="big" style="font-size:1.2rem">{esc(cw["action_today"])}</p>'
                 f'<dl class="kv"><dt>Rule</dt><dd>{esc(cw["rule"])}</dd><dt>Today</dt><dd>India VIX {num(cw["vix"])} · trigger 30 · gap {num(cw["distance_pts"])} pts</dd>'
                 f'<dt>History</dt><dd>{esc(cw["history"])}</dd><dt>Past triggers</dt><dd>{esc(", ".join(cw["episodes"]))}</dd>'
                 + (f'<dt>Contract if it fires</dt><dd>{esc(pl.get("contract"))} · ask ₹{num(pl.get("ask"))} vs fair ₹{num(pl.get("model_price"))} (×{num(pl.get("ask_over_model"), 3)}) · ₹{num(pl.get("cost_per_lot_rs"), 0)}/lot · OI {num(pl.get("open_interest"), 0)}</dd>' if pl and not pl.get("error") else "")
                 + f'<dt>Caution</dt><dd>{esc(cw["caution"])}</dd></dl></div>')
    ps_ = (rep.get("pattern_scanner") or {}).get("value")
    if ps_:
        fr = ps_["firing"]
        o.append(f'<div class="panel"><h2>Pattern scanner — 90% touch patterns {lab("EXPERIMENTAL", "probability only; costs/stops/averages ignored by request")}</h2>'
                 f'<p class="note">{esc(ps_.get("note", ""))} Rule: {esc(ps_["rule"])} Base rate on any day: {esc(ps_["base_rate_any_day"])}. Data as of {esc(ps_["as_of"])}.</p>'
                 + ('<p><b>No pattern fired today.</b></p>' if not fr else '<div class="tbl"><table><thead><tr><th class="l">Stock</th><th class="l">Pattern</th><th class="l">Contract</th><th>Buy at (ask)</th><th>Sell at (target)</th><th>Hold max</th><th>Touch prob 2016-24</th><th>2024-26</th><th>Worst year</th><th>Profit/lot at target</th><th>Max loss/lot</th><th class="l">Timing</th></tr></thead><tbody>'
                 + "".join(f"<tr><td class='l'><b>{esc(h['stock'])}</b></td><td class='l'>{esc(h['pattern'])}</td><td class='l'>{esc(h.get('contract') or h['expiry_bucket'])}</td><td>{num(h.get('entry_ask'))}</td><td>{num(h.get('target_price'))} (+{h['target_pct']}%)</td><td>{esc(h['hold'])} sessions</td><td><b>{num(h['prob_2016_24'], 1)}%</b> (n={h['n_2016_24']})</td><td><b>{num(h['prob_2024_26'], 1)}%</b> (n={h['n_2024_26']})</td><td>{h['worst_year']}%</td><td>₹{num(h.get('target_profit_rs_per_lot'), 0)}</td><td>₹{num(h.get('max_loss_rs_per_lot'), 0)}</td><td class='l' style='white-space:normal'>{esc(h.get('timing'))}</td></tr>" for h in fr)
                 + "</tbody></table></div>") + "</div>")
    best = [r for r in RK.get("best_options_to_buy", []) + RK.get("best_defined_risk_sells", []) if r["evidence"].startswith("eligible")]
    bf = [r for r in RK.get("best_futures_opportunities", []) if r["evidence"].startswith("eligible")]
    o.append('<div class="panel"><h2>Best validated opportunities today</h2><p>' + ("<b>None.</b> No strategy has passed validation strongly enough to be called a validated trading signal. The candidates below are <b>history-tested (not forward-proven)</b> (paper only) and each is blocked today for the reasons shown." if True else "") + "</p>")
    rows = "".join(f"<tr><td class='l'>{esc(r['underlying'])}</td><td class='l'>{esc(r['structure'])}</td><td>{esc(r['expiry'])}</td><td class='l'>{ev_label(r['evidence'])}</td><td class='l' style='white-space:normal;min-width:280px'>{esc(next((('; '.join(c['reasons']) or c['decision']) for d in M5['decisions'] if d['underlying'] == r['underlying'] for c in d['candidates'] if c['id'].endswith('straddle')), '—'))}</td></tr>" for r in best)
    rows += "".join(f"<tr><td class='l'>{esc(r['underlying'])}</td><td class='l'>Futures {esc(r['rule'])}</td><td>near month</td><td class='l'>{ev_label(r['evidence'])}</td><td class='l'>{esc(r['today'])}</td></tr>" for r in bf)
    o.append(f'<div class="tbl"><table><thead><tr><th class="l">Index</th><th class="l">Strategy</th><th>Expiry</th><th class="l">Status</th><th class="l">Today</th></tr></thead><tbody>{rows}</tbody></table></div></div>')
    o.append('<div class="grid2">')
    for u in U:
        c, m1, m2 = C[u], M1[u], M2[u]; v = m1["volatility"]["value"]; rg = m1["expected_range"]["value"]; prov = rep.get("provisional_daily", {}).get(u)
        warns = []
        if v["regime"] in ("high", "extreme"): warns.append(f"volatility forecast is {v['regime']} ({v['forecast_annual_pct'][20]}%)")
        if m1["conditions"]["value"]["vol_expansion_alarm_last_60d"]: warns.append("volatility-expansion alarm in the last 60 days")
        if c["regime"]["flags"].get("R7 high tail risk"): warns.append("high tail-risk regime (R7)")
        if m1["downside"]["value"]["evt_var99_1d_pct"] > 3.5: warns.append(f"1-in-100 one-day loss beyond {m1['downside']['value']['evt_var99_1d_pct']}%")
        fin = c["final"]; dec_cls = "paper" if fin != "NO TRADE" else ""
        f7 = c.get("futures_candidate")
        a = c["answers"]
        o.append(f'<article class="panel"><h2>{esc(u)} {lab("DATA STALE") if stale else ""} {lab("RISK WARNING", "; ".join(warns)) if warns else ""}</h2>'
                 f'<div class="big">{num(c["underlying_price"])}</div><p class="note">Daily close used: {esc(c["daily_close_used"])}{" · today’s candle is provisional (from 1-minute data)" if prov else ""}</p>'
                 f'<div class="decision {dec_cls}">{lab("NO TRADE") if fin == "NO TRADE" else lab("EXPERIMENTAL")}<span class="what">{esc(fin)}</span></div>'
                 f'<dl class="kv"><dt>Volatility (next month)</dt><dd>{num(v["forecast_annual_pct"][20])}% a year · {esc(v["regime"])} {lab("VALIDATED", "C2 volatility model passed the sealed test")}</dd>'
                 f'<dt>Expected move</dt><dd>1 day ±{num(HZ.get(u, {}).get("Daily", {}).get("expected_abs_move_pts"), 0)} pts typical · next 20 sessions {num(rg["20d"]["price"]["q05"], 0)} – {num(rg["20d"]["price"]["q95"], 0)} (90% band) {lab("EXPERIMENTAL", "bands slightly too wide")}</dd>'
                 f'<dt>Chance of a big move</dt><dd>{esc(m1["large_move"]["value"]["holdout_observed_rate_for_this_prediction_level_pct"])}% in 20 sessions (direction unknown) {lab("EXPERIMENTAL")}</dd>'
                 f'<dt>Downside risk</dt><dd>{num(m1["downside"]["value"]["p_drawdown_beyond_1_5sigma_20d_pct"], 1)}% chance of a sharp fall within 20 sessions · worst day 1-in-100: −{num(m1["downside"]["value"]["evt_var99_1d_pct"])}%</dd>'
                 f'<dt>Options pricing</dt><dd>IV {num(m2["implied_vol"]["value"]["iv30_pct"])}% vs forecast {num(m2["implied_vol"]["value"]["system_forecast_20d_pct"])}% (IV rank {num(m2["implied_vol"]["value"]["iv_rank_1y"])})</dd>'
                 f'<dt>Risk conditions</dt><dd>{esc("; ".join(warns) or "no special warning")}</dd></dl>')
        # buy / sell board
        bb = next((r for r in RK.get("best_options_to_buy", []) if r["underlying"] == u), None); bs = next((r for r in RK.get("best_defined_risk_sells", []) if r["underlying"] == u), None)
        fut_rule = next((r for r in RK.get("best_futures_opportunities", []) if r["underlying"] == u and r["rule"].startswith("F7")), None)
        o.append('<h3>Buy / Sell board</h3><div class="board">')
        o.append(f'<div class="cell"><span class="side">Market direction</span><span class="act">No BUY/SELL call</span>{lab("INSUFFICIENT DATA")}<span class="note">Every direction model tested near coin-flip (best AUC 0.53–0.55) and lost money after costs.</span></div>')
        if bb: o.append(f'<div class="cell"><span class="side">Best option to BUY</span><span class="act">{esc(bb["structure"])} · {esc(bb["expiry"])}<br>{esc(bb["legs"])}</span>{ev_label(bb["evidence"])}<span class="note">Action today: {"see Overview decision" if bb["evidence"].startswith("eligible") else "do not trade"}</span></div>')
        if bs: o.append(f'<div class="cell"><span class="side">Best option/spread to SELL</span><span class="act">{esc(bs["structure"])} · {esc(bs["expiry"])}<br>{esc(bs["legs"])}</span>{ev_label(bs["evidence"])}<span class="note">Action today: do not trade — every selling structure failed testing.</span></div>')
        if fut_rule: o.append(f'<div class="cell"><span class="side">Futures BUY (long)</span><span class="act">{esc(fut_rule["today"])}</span>{ev_label(fut_rule["evidence"])}<span class="note">Futures SELL (short) failed testing — blocked.</span></div>')
        else: o.append(f'<div class="cell"><span class="side">Futures BUY / SELL</span><span class="act">No validated rule</span>{lab("BLOCKED")}<span class="note">Long and short regime rules failed on this index.</span></div>')
        o.append('</div>')
        t = c["trade"]
        q = [("WHAT to trade", t["instrument"] if t else "Nothing today."), ("BUY or SELL", ("BUY (long volatility)" if t else "Neither — stay out. " + a.get("3 Call / put / spread / volatility / stay out", ""))),
             ("WHICH contract", t["instrument"] if t else "None."), ("WHEN to enter", (f"Entry range {t.get('entry_range')} pts during market hours" if t else "Not today. " + ("; ".join(x for x in c["no_trade_reasons"] if "entry rule" in x) or "Wait for an evidence-backed setup."))),
             ("WHERE to stop", t["stop"] if t else "No position, no stop."), ("WHEN to take profit", t["target_1"] if t else "—"),
             ("HOW MUCH to risk", (t["position_size"] if t else f"Nothing. Budget when a trade appears: options max loss ₹{M4['limits']['max_loss_per_options_trade_rs']:,} per trade; futures ₹{M4['limits']['risk_per_trade_rs']:,} at the stop.")),
             ("WHEN to exit", t["time_exit"] if t else "—"), ("WHEN NOT to trade", "; ".join(c["no_trade_reasons"]) or "—"),
             ("WHY", a.get("14 Why this beats alternatives", ""))]
        o.append(practical_sheet(u, c, None))
        o.append('<h3>Your 10 questions</h3><ul class="answers">' + "".join(f"<li><b>{esc(k)}</b><span>{esc(v_)}</span></li>" for k, v_ in q) + "</ul>")
        dt = next((d["decision_trace"] for d in M5["decisions"] if d["underlying"] == u), [])
        if dt:
            o.append('<h3>How the decision was made</h3><div class="tbl"><table><thead><tr><th class="l">Module</th><th class="l">What it sees</th><th class="l">Used for the decision?</th></tr></thead><tbody>'
                     + "".join(f"<tr><td class='l'>{esc(t['module'])}</td><td class='l' style='white-space:normal'>{esc(t['view'])}</td><td class='l' style='white-space:normal'>{'yes' if t['used_for_decision'] else 'no — ' + esc(t['why_not'])}</td></tr>" for t in dt) + "</tbody></table></div>")
        o.append(f'<details><summary>Technical detail</summary><pre>{esc(json.dumps(dict(regime=c["regime"]["flags"], forward_tests=[f["action"] for f in c["forward_tests"]], uncertainty=m1["uncertainty"]), indent=1, default=str))}</pre></details></article>')
    o.append("</div></section>")
    out += o

    # ---------------- OPTIONS SCANNER
    import tabs_simple
    p = ['<section class="view" id="v-options">' + tabs_simple.options_html(rep) + '<details class="panel"><summary>Full option chain and strategy comparison</summary>']
    p.append('<div class="panel"><h2>Options scanner</h2><div class="controls"><label for="o-und">Index</label><select id="o-und">' + "".join(f'<option value="{u}">{u}</option>' for u in U) + '</select><label for="o-exp">Expiry</label><select id="o-exp"></select></div>')
    for u in U:
        for ex, info in M2[u]["expiries"]["value"].items():
            rows = []
            for r in info["strike_probabilities"]:
                atm = abs(r["strike"] - info["atm_strike"]) < 1
                rows.append(f"<tr class='{'atm' if atm else ''}'><td>{num(r.get('ce_oi'), 0)}</td><td>{num(r.get('ce_chg_oi'), 0)}</td><td>{num(r.get('ce_spread_pct'))}</td><td>{num(r.get('ce_theta'))}</td><td>{num(r.get('ce_delta'), 3)}</td><td>{num(r.get('ce_px'))}</td>"
                            f"<td class='l'><b>{num(r['strike'], 0)}</b></td><td>{num(r['iv_pct'])}</td><td>{num(r.get('pe_px'))}</td><td>{num(r.get('pe_delta'), 3)}</td><td>{num(r.get('pe_theta'))}</td><td>{num(r.get('pe_spread_pct'))}</td><td>{num(r.get('pe_chg_oi'), 0)}</td><td>{num(r.get('pe_oi'), 0)}</td>"
                            f"<td>{num(r.get('gamma'), 5)}</td><td>{num(r.get('vega'))}</td><td>{num(r['p_expire_above_market'], 1)}</td><td>{num(r['p_touch_market_approx'], 1)}</td></tr>")
            p.append(f'<div class="chain" data-u="{u}" data-e="{ex}" hidden><p class="note">ATM {num(info["atm_strike"], 0)} · straddle {num(info["atm_straddle"])} pts · market expected move ±{num(info["expected_move_market_pts"], 0)} vs our forecast ±{num(info["expected_move_system_pts"], 0)} · decay {num(info["decay_share_per_day_pct"])}%/day · skew {num(info["skew_25d_put_minus_call_pts"])} pts · spreads near ATM {num(info["liquidity"]["median_spread_pct_near_atm"])}%</p>'
                     '<div class="tbl"><table><thead><tr><th>Call OI</th><th>ΔOI</th><th>Spr%</th><th>Θ/day</th><th>Δ</th><th>Call</th><th class="l">Strike</th><th>IV%</th><th>Put</th><th>Δ</th><th>Θ/day</th><th>Spr%</th><th>ΔOI</th><th>Put OI</th><th>Γ</th><th>Vega</th><th>P(exp. above)</th><th>P(touch)</th></tr></thead><tbody>'
                     + "".join(rows) + '</tbody></table></div><p class="note">Probabilities use market IV. Open interest is context only (it did not predict direction or pinning in tests).</p></div>')
    p.append("</div>")
    def opt_table(title, rows_, note):
        h = (f'<div class="panel"><h2>{esc(title)}</h2><p class="note">{esc(note)}</p><div class="tbl"><table><thead><tr><th class="l">Index</th><th class="l">Structure</th><th>Expiry</th><th class="l">Legs</th><th class="l">Status</th><th>Hist. avg pts</th><th>Holdout avg</th><th>Win% hist</th>'
             '<th>Avg loss</th><th>Worst</th><th>Reward/risk</th><th>Capital ₹/lot</th><th>Liquidity</th><th>IV − forecast</th><th class="l">Main risk</th></tr></thead><tbody>')
        for r in rows_[:10]:
            e, pp, l_, rr = r["expected_return"], r["probability_of_profit"], r["expected_loss"], r["risk_reward"]
            h += (f"<tr><td class='l'>{esc(r['underlying'])}</td><td class='l'>{esc(r['structure'])}</td><td>{esc(r['expiry'])}</td><td class='l'>{esc(r['legs'])}</td><td class='l'>{ev_label(r['evidence'])}</td>"
                  f"<td>{num(e['historical_mean_pts'], 1)}</td><td>{num(e['holdout_mean_pts'], 1)}</td><td>{num(pp['historical_pct'], 1)}</td><td>{num(l_['historical_avg_loss_pts'], 1)}</td><td>{num(l_['worst_trade_pts'], 1)}</td><td>{esc(rr['max_profit_over_max_loss'])}</td>"
                  f"<td>{num(r['capital']['per_lot_rs'], 0)}</td><td>{esc(r['liquidity']['grade'])}</td><td>{num(r['iv_vs_expected_rv']['gap_pts'])}</td><td class='l' style='white-space:normal;min-width:260px'>{esc(r['strategy_specific_risk'])}</td></tr>")
        return h + "</tbody></table></div></div>"
    p.append(opt_table("Best candidates to BUY", RK.get("best_options_to_buy", []), "Sorted by evidence first, then the provisional score quintile, then holdout record. 'Hist.' = real NSE prices 2016–2026 with realistic costs."))
    p.append(opt_table("Best defined-risk candidates to SELL", RK.get("best_defined_risk_sells", []), "All selling structures failed validation: shown so you can see why they are avoided."))
    p.append(opt_table("Volatility strategies", RK.get("best_volatility_opportunities", []), "Long and short volatility, compared on the same terms."))
    comp = []
    for u in U:
        for g in C[u]["grid"]:
            comp.append(f"<tr><td class='l'>{esc(u)}</td><td class='l'>{esc(g['structure'])}</td><td>{esc(g['expiry'])}</td><td>{num(g['net_premium_pts'])}</td><td>{esc(g['entry_range_pts'])}</td><td>{num(g['max_loss_pts']) if isinstance(g['max_loss_pts'], float) else esc(g['max_loss_pts'])}</td><td>{num(g['max_profit_pts']) if isinstance(g['max_profit_pts'], float) else esc(g['max_profit_pts'])}</td><td>{esc(g['breakevens'])}</td><td>{num(g['costs_pts_realistic'])}</td><td>{num(g['worst5pct_pnl_pts'], 1)}</td><td class='l'>{ev_label(g['evidence_status'])}</td></tr>")
    p.append('<div class="panel"><h2>Strategy comparison</h2><p class="note">Every structure priced from the current chain. Model EV and POP are hidden here on purpose: they failed calibration (H-03) and must not drive choices.</p><div class="tbl"><table><thead><tr><th class="l">Index</th><th class="l">Structure</th><th>Expiry</th><th>Net premium</th><th>Entry range</th><th>Max loss</th><th>Max profit</th><th>Break-even</th><th>Costs</th><th>Worst 5%</th><th class="l">Status</th></tr></thead><tbody>' + "".join(comp) + "</tbody></table></div></div></details></section>")
    out += p

    # ---------------- FUTURES
    import tabs_simple
    f = ['<section class="view" id="v-futures">' + tabs_simple.futures_html(rep) + '<details class="panel"><summary>Full futures details (basis, OI, tested rules)</summary><div class="grid2">']
    for u in U:
        m3 = M3[u]; br, oi, tv = m3["basis_and_roll"]["value"], m3["oi_volume"]["value"], m3["trend_vol_sizing"]["value"]
        rules = [r for r in RK.get("best_futures_opportunities", []) if r["underlying"] == u]
        f.append(f'<article class="panel"><h2>{esc(u)} futures {lab("DATA STALE", "bhavcopy close") }</h2><div class="big">{num(br["near_price"])}</div><p class="note">Near month {esc(br["near_expiry"])} · last NSE close {esc(m3["futures_data_date"])} (live futures quote not pulled)</p>'
                 f'<dl class="kv"><dt>Basis / carry</dt><dd>{num(br["basis_pts"], 1)} pts · {num(br["annualised_carry_pct"])}% a year</dd><dt>Days to expiry</dt><dd>{br["days_to_expiry"]} {"· roll window" if br["roll_window"] else ""}</dd>'
                 f'<dt>Open interest / volume</dt><dd>OI {num(oi["near_oi"], 0)} ({num(oi["oi_change_5d_pct"])}% in 5d) · volume ×{num(oi["volume_vs_20d"])} of normal · {esc(oi["price_oi_quadrant_5d"])} (context only)</dd>'
                 f'<dt>Trend</dt><dd>{esc(tv["f1_state"])} (trend filter is history-tested, not forward-proven)</dd><dt>Volatility</dt><dd>{num(tv["forecast_vol_pct"])}% · ATR {num(tv["atr20_pts"], 0)} pts</dd>'
                 f'<dt>Position size</dt><dd>{tv["suggested_lots_if_long"]} lot(s) if long (risk budget {tv["lots_by_risk_budget"]}, vol cap {tv["lots_by_vol_target"]}) · lot {tv["lot_size"]} · notional ₹{num(tv["notional_per_lot_rs"], 0)} · margin ≈ ₹{num(tv["margin_per_lot_rs_est"], 0)}</dd>'
                 f'<dt>Stop (if long)</dt><dd>{num(tv["stop_level_if_long_today"], 0)} ({num(tv["stop_distance_pts"], 0)} pts = ATR×k) · max loss ₹{num(tv["max_loss_at_stop_rs"], 0)}</dd>'
                 f'<dt>Entry / exit rules</dt><dd><ul class="plain">' + "".join(f"<li>{esc(x)}</li>" for x in tv["exit_rules"]) + f'<li>{esc(tv["roll_rule"])}</li></ul></dd></dl>'
                 '<h3>Tested futures rules</h3><div class="tbl"><table><thead><tr><th class="l">Rule</th><th class="l">Status</th><th class="l">Today</th><th>Extra return over cash (dev / holdout)</th><th>Holdout max DD</th><th>Gap days</th></tr></thead><tbody>'
                 + "".join(f"<tr><td class='l'>{esc(r['rule'])}</td><td class='l'>{ev_label(r['evidence'])}</td><td class='l'>{esc(r['today'])}</td><td>{num(r['dev_excess_cagr'])}% / {num(r['holdout_excess_cagr'])}%</td><td>{num(r['holdout_maxdd'], 1)}%</td><td>{r['gap_days_dev']}</td></tr>" for r in rules)
                 + '</tbody></table></div><p class="note">Overnight gaps jump over stops; a stop limits but does not cap the loss.</p></article>')
    f.append("</div></details></section>"); out += f

    # ---------------- FORECASTS
    fc = ['<section class="view" id="v-forecast">' + tabs_simple.forecast_html(rep) + '<details class="panel"><summary>Full forecast table (all horizons 1 minute to 180 sessions)</summary><div class="grid2">']
    order = ["1M", "5M", "30M", "60M", "Daily", "5 sessions", "20 sessions", "30 sessions", "60 sessions", "90 sessions", "120 sessions", "180 sessions"]
    for u in U:
        H = HZ.get(u, {}); rows = []
        for k in order:
            x = H.get(k)
            if not x: continue
            rng = x.get("range_80_pts") and f"{num(x['range_80_pts'][0], 0)} to +{num(x['range_80_pts'][1], 0)} pts (80%)" or (x.get("range_5_95_price") and f"{num(x['range_5_95_price'][0], 0)} – {num(x['range_5_95_price'][1], 0)} (90%)") or "—"
            mv = x.get("expected_abs_move_pts"); vol = x.get("vol_forecast_pct")
            rows.append(f"<tr><td class='l'><b>{esc(k)}</b></td><td class='l'>{h_status(x.get('status'))}</td><td>{num(mv, 1) if mv is not None else '—'}</td><td>{num(vol) + '%' if vol is not None else '—'}</td><td class='l'>{esc(rng)}</td><td class='l' style='white-space:normal'>{esc(x.get('direction'))}</td></tr>")
        fc.append(f'<article class="panel"><h2>{esc(u)}</h2><div class="tbl"><table><thead><tr><th class="l">Horizon</th><th class="l">Status</th><th>Typical move (pts)</th><th>Vol forecast</th><th class="l">Likely range</th><th class="l">Direction</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
                  f'<details><summary>Evidence per horizon</summary><pre>{esc(json.dumps({k: dict(note=H[k].get("note"), evidence=H[k].get("evidence")) for k in order if k in H}, indent=1))}</pre></details>'
                  f'<p class="note">Challenger volatility forecasts being tested forward: {esc(M1[u].get("vol_challengers_20d_pct", {}).get("value"))} (champion {M1[u]["volatility"]["value"]["forecast_annual_pct"][20]}%).</p></article>')
    fc.append("</div></details></section>"); out += fc

    # ---------------- RISK
    rk = ['<section class="view" id="v-risk">' + tabs_simple.risk_html(rep) + '<details class="panel"><summary>Full risk details</summary><div class="grid2">']
    for u in U:
        m1 = M1[u]; x = RX.get(u, {}); r4 = M4["per_underlying"][u]
        warns = [("Volatility", f"{m1['volatility']['value']['regime']} — forecast {m1['volatility']['value']['forecast_annual_pct'][20]}% vs realised {m1['volatility']['value']['realised_20d_pct']}%", m1["volatility"]["value"]["regime"] in ("high", "extreme")),
                 ("Volatility alarm", m1["conditions"]["value"]["vol_expansion_alarm_last_60d"] or "none in 60 days", bool(m1["conditions"]["value"]["vol_expansion_alarm_last_60d"])),
                 ("Tail-risk regime", "ON" if C[u]["regime"]["flags"].get("R7 high tail risk") else "off", bool(C[u]["regime"]["flags"].get("R7 high tail risk"))),
                 ("Forecast uncertainty", "; ".join(r4["uncertainty"]["value"]["flags"]) or "normal", bool(r4["uncertainty"]["value"]["flags"]))]
        rk.append(f'<article class="panel"><h2>{esc(u)} risk</h2><dl class="kv">'
                  f'<dt>Expected drawdown (holding 1× for 20 sessions)</dt><dd>typical {num(x.get("long_1x_20d_drawdown_median_pct"))}% · bad case (worst 5%) {num(x.get("worst_5pct_pct"))}% · chance of a fall beyond 5%: {num(x.get("p_dd_worse_than_5pct"), 1)}%, beyond 10%: {num(x.get("p_dd_worse_than_10pct"), 1)}% {lab("EXPERIMENTAL", "simulation from the validated vol forecast and bootstrapped shocks")}</dd>'
                  f'<dt>Large-move probability</dt><dd>{esc(m1["large_move"]["value"]["holdout_observed_rate_for_this_prediction_level_pct"])}% within 20 sessions (raw model {esc(m1["large_move"]["value"]["p_big_move_20d_pct_raw_model"])}%, overstates)</dd>'
                  f'<dt>Downside risk</dt><dd>{num(m1["downside"]["value"]["p_drawdown_beyond_1_5sigma_20d_pct"], 1)}% (sharp fall within 20 sessions) · 1-in-100 day −{num(m1["downside"]["value"]["evt_var99_1d_pct"])}% · average of worst 1% days −{num(m1["downside"]["value"]["evt_es99_1d_pct"])}%</dd></dl>'
                  '<h3>Warnings</h3>' + "".join(f'<div class="warn-row">{lab("RISK WARNING") if on else lab("VALIDATED", "no warning") if False else "<span class=\'lb lb-ins\'>ok</span>"}<span><b>{esc(n)}</b>: {esc(t_)}</span></div>' for n, t_, on in warns)
                  + f'<h3>Position sizing</h3><p>Futures: {r4["futures_stop_and_size"]["value"]["suggested_lots_if_long"]} lot(s) at a stop of {num(r4["futures_stop_and_size"]["value"]["stop_distance_pts"], 0)} pts (risk budget ₹{M4["limits"]["risk_per_trade_rs"]:,}). Options: max loss budget ₹{M4["limits"]["max_loss_per_options_trade_rs"]:,} per trade.</p></article>')
    ps = M4["portfolio"]
    rk.append(f'<article class="panel"><h2>Portfolio exposure (paper)</h2><dl class="kv"><dt>Open positions</dt><dd>{ps["open_positions"]}</dd><dt>Capital at risk</dt><dd>₹{num(ps["capital_at_risk_rs"], 0)} of ₹{num(common.CFG["capital_rs"], 0)}</dd><dt>Budget left</dt><dd>₹{num(M4["limits"]["capital_at_risk_budget_left_rs"], 0)}</dd><dt>Realised paper P&amp;L</dt><dd>₹{num(ps["realised_pnl_rs"], 0)}</dd><dt>Paper drawdown</dt><dd>{num(ps["drawdown_pct"])}% · {esc(M4["limits"]["rule"])}</dd></dl></article>')
    rk.append("</div></details></section>"); out += rk

    # ---------------- RESEARCH & VALIDATION
    h5, h6, i1, val, s7, p6 = _j("results_h05_card_calibration.json"), _j("results_h06_opportunity_score.json"), _j("results_i1_vol_challengers.json"), _j("results_validation.json"), _j("results_s7_realistic.json"), _j("results_p6_regimes.json")
    rs = ['<section class="view" id="v-research">' + tabs_simple.research_html(rep) + '<details class="panel"><summary>Full research and validation details</summary>']
    status_rows = [("Volatility forecast (C2)", "VALIDATED", "53 unseen instruments: better on 90.6%, error −1.22 vol pts", "63 + 53 instruments"),
                   ("Big-move probability", "EXPERIMENTAL", "ranks well (AUC 0.573 sealed) but raw values overstate; shown as observed rate", "76k rows sealed"),
                   ("Downside (tail) probability", "EXPERIMENTAL", "calibrated on consumed holdout for NIFTY/pooled, not BANKNIFTY", "36k rows"),
                   ("Range bands", "EXPERIMENTAL", "coverage 3.4% / 97.2% vs 5% / 95% target — slightly wide", "145 checks"),
                   ("Direction (any horizon)", "BLOCKED", "AUC 0.50–0.555; negative after costs", "millions of bars"),
                   ("BANKNIFTY monthly long straddle", "EXPERIMENTAL", "positive 2016–26 (mean +157 pts, CI −123..+470) and holdout; few trades", "127 trades"),
                   ("BANKNIFTY futures F7", "EXPERIMENTAL", "passed on BANKNIFTY, failed on NIFTY", "daily 2008–26"),
                   ("Option selling (all forms)", "BLOCKED", "negative expectancy, rare huge losses; regime filters failed (0/51)", "127–404 trades each"),
                   ("Opportunity score S1", "EXPERIMENTAL", "weak (ρ 0.065) on a consumed holdout; quintile only", "2,483 trades"),
                   ("Model EV / POP", "BLOCKED", "ranked trades backwards (H-03)", "256 trades")]
    rs.append('<div class="panel"><h2>Model status</h2><div class="tbl"><table><thead><tr><th class="l">Component</th><th class="l">Status</th><th class="l">Evidence</th><th class="l">Sample</th></tr></thead><tbody>'
              + "".join(f"<tr><td class='l'>{esc(a)}</td><td class='l'>{lab(b, a + ': ' + c_)}</td><td class='l' style='white-space:normal'>{esc(c_)}</td><td class='l'>{esc(d)}</td></tr>" for a, b, c_, d in status_rows) + "</tbody></table></div></div>")
    if h5:
        rs.append(f'<div class="grid2"><div class="panel"><h2>Calibration — do stated probabilities come true?</h2><p class="note">Dots on the dashed line = honest probabilities. Big-move (blue) sits below it: the raw model overstates. Tail risk (orange) sits close. Data: Jul-2024+ holdout, 15 indices + 48 stocks.</p>'
                  f'{calib_svg(h5["pooled"]["p_big_move"]["deciles"], h5["pooled"]["p_tail"]["deciles"], "Big move (raw model)", "Sharp fall")}'
                  f'<details><summary>Table view</summary><pre>{esc(json.dumps({"big_move": h5["pooled"]["p_big_move"]["deciles"], "tail": h5["pooled"]["p_tail"]["deciles"]}, indent=0))}</pre></details></div>')
    bench = []
    if i1: bench += [(f"Vol forecast: {k}", f"QLIKE {v['qlike']} vs champion {v['qlike_champion_same_rows']}; error {v['mae_volpts']} vs {v['mae_champion_same_rows']} vol pts", "forward challenger" if v.get("forward_challenger") else ("champion" if k == "CHAMPION" else "worse")) for k, v in i1.items()]
    if h6: bench += [("Opportunity score S1 vs S2", f"S1 ρ {h6['S1_learned']['spearman']} (p {h6['S1_learned']['p']}) · S2 ρ {h6['S2_history']['spearman']}", "S1 provisional")]
    if s7:
        pk = [k for k in s7 if k.startswith("PORTFOLIO")][0]; bh = s7["baselines"]["Passive: Nifty index ETF buy & hold"]["HOLDOUT"]
        bench.append(("Earlier paper portfolio vs Nifty (holdout)", f"CAGR {s7[pk]['HOLDOUT']['CAGR']}% / DD {s7[pk]['HOLDOUT']['maxDD']}% vs Nifty {bh['CAGR']}% / {bh['maxDD']}%", "superseded (contained failed sleeves)"))
    bench.append(("Long ATM call vs equal-delta futures", "no edge beyond market drift on NIFTY weekly/monthly and BANKNIFTY (H-01)", "failed"))
    rs.append('<div class="panel"><h2>Benchmark comparisons</h2><div class="tbl"><table><thead><tr><th class="l">Comparison</th><th class="l">Result</th><th class="l">Verdict</th></tr></thead><tbody>' + "".join(f"<tr><td class='l'>{esc(a)}</td><td class='l' style='white-space:normal'>{esc(b)}</td><td class='l'>{esc(c_)}</td></tr>" for a, b, c_ in bench) + "</tbody></table></div></div></div>")
    hp = []
    for u in U:
        for g in C[u]["grid"]:
            h = g["history"]
            if "full_2016_26" in h: hp.append(f"<tr><td class='l'>{esc(u)}</td><td class='l'>{esc(g['structure'])} (monthly)</td><td>{h['sample']}</td><td>{num(h['full_2016_26'].get('mean_pts'), 1)}</td><td>{esc(h['full_2016_26'].get('ci95'))}</td><td>{num(h['full_2016_26'].get('win_rate'), 1)}</td><td>{h['holdout_jul2024_on'].get('n')}</td><td>{num(h['holdout_jul2024_on'].get('mean_pts'), 1)}</td><td class='l'>{ev_label(g['evidence_status'])}</td></tr>")
    rs.append('<div class="panel"><h2>Historical performance (real NSE prices, realistic costs)</h2><div class="tbl"><table><thead><tr><th class="l">Index</th><th class="l">Strategy</th><th>Trades</th><th>Avg pts</th><th>95% CI</th><th>Win %</th><th>Holdout n</th><th>Holdout avg</th><th class="l">Status</th></tr></thead><tbody>' + "".join(dict.fromkeys(hp)) + "</tbody></table></div></div>")
    rs.append(f'<div class="panel"><h2>Forward paper results (the only clean test from now on)</h2><dl class="kv"><dt>Forecast records</dt><dd>{SC.get("forecasts")}</dd><dt>Decision records</dt><dd>{SC.get("decisions")}</dd><dt>Outcomes resolved</dt><dd>{SC.get("outcomes")}</dd><dt>Ledger integrity</dt><dd>{esc(SC.get("ledger_integrity"))}</dd></dl>'
              + (f'<details open><summary>Scores</summary><pre>{esc(json.dumps(SC.get("results"), indent=1))}</pre></details>' if SC.get("results") else f'<p>{lab("INSUFFICIENT DATA")} No forecast has matured yet. 1-day checks resolve after the next session, 20-session items in about a month.</p>')
              + '<h3>Deployment gates</h3><div class="tbl"><table><thead><tr><th class="l">Component</th><th class="l">Status</th><th>Forward n / needed</th></tr></thead><tbody>'
              + "".join(f"<tr><td class='l'>{esc(k)}</td><td class='l'>{esc(v['current_status'])}</td><td>{v['forward_n']} / {v['min_n']}</td></tr>" for k, v in (SC.get("deployment_gates") or {}).items()) + "</tbody></table></div></div>")
    lim = ["Direction cannot be forecast reliably at any horizon; the system never gives a validated BUY/SELL market call.",
           "Only the volatility forecast is fully validated. Every trade candidate is history-tested only; if you apply it, it is at your own risk.",
           "The Jul-2024–Nov-2026 holdout and the 53 sealed instruments are used up; new claims need the forward ledger.",
           "Big-move probabilities overstate; touch probabilities and intraday ranges are not calibrated on unseen data.",
           "No live futures quote; futures prices are the last NSE close. Options quotes after 15:30 are stale.",
           "Real MCX contract history is missing; commodity research used international proxies.",
           "Historical slippage is modelled, not observed.",
           "₹25 lakh capital is small for index futures (one BANKNIFTY lot ≈ ₹19 lakh notional) and for a BANKNIFTY straddle (max loss ≈ ₹80k > budget).",
           "The pipeline must be run every trading day for the forward record to build; missed days cannot be filled later."]
    dqrows = "".join(f"<tr><td class='l'>{esc(r['component'])}</td><td class='l'>{lab('VALIDATED', 'pass') if r['status'] == 'PASS' else lab('DATA STALE') if r['status'] == 'WARN' else lab('INSUFFICIENT DATA') if r['status'] == 'FAIL' else esc(r['status'])}</td><td class='l' style='white-space:normal'>{esc(r['detail'])}</td><td class='l' style='white-space:normal'>{esc(r['requirement'] or '')}</td></tr>" for r in DQ.get("checks", []))
    rs.append(f'<div class="grid2"><div class="panel"><h2>Known limitations</h2><ul class="plain">' + "".join(f"<li>{esc(x)}</li>" for x in lim) + '</ul></div>'
              f'<div class="panel"><h2>Data quality</h2><div class="tbl"><table><thead><tr><th class="l">Input</th><th class="l">Status</th><th class="l">Detail</th><th class="l">Needed</th></tr></thead><tbody>{dqrows}</tbody></table></div></div></div></details></section>')
    out += rs
    out.append('<p class="note">Labels: VALIDATED = passed an untouched test · HISTORY-TESTED = worked on past data, not yet proven forward - apply at your own risk · INSUFFICIENT DATA = not enough evidence · BLOCKED = failed testing · NO TRADE = stay out · DATA STALE = not live · RISK WARNING = elevated risk. Full archive: research/archive/.</p></div>')
    out.append("""<script>
(function(){
  function mark(){ try{ var h=(location.hash||"#v-today").replace("#v-",""); var L=document.querySelectorAll("nav.tabs a"); for(var i=0;i<L.length;i++){ if(L[i].getAttribute("data-tab")===h) L[i].setAttribute("aria-current","page"); else L[i].removeAttribute("aria-current"); } }catch(e){} }
  window.addEventListener("hashchange",mark); mark();
  var und=document.getElementById("o-und"), exp=document.getElementById("o-exp");
  function fillExp(){var u=und.value; var es=[]; var cs=document.querySelectorAll(".chain"); for(var i=0;i<cs.length;i++){ if(cs[i].getAttribute("data-u")===u) es.push(cs[i].getAttribute("data-e")); }
    exp.innerHTML=es.map(function(e){return '<option value="'+e+'">'+e+'</option>';}).join(""); showChain();}
  function showChain(){var cs=document.querySelectorAll(".chain"); for(var i=0;i<cs.length;i++){ cs[i].hidden=!(cs[i].getAttribute("data-u")===und.value && cs[i].getAttribute("data-e")===exp.value); }}
  if(und&&exp){und.addEventListener("change",fillExp); exp.addEventListener("change",showChain); fillExp();}
})();
</script>""")
    return "\n".join(out)
