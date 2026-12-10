"""'Today' tab: one clean card per trade idea (Groww-style simplicity). Big probability, BUY CALL/PUT, strike, buy/sell price, stop, hold-till date, max profit, max loss, average result."""
import html, pandas as pd, common
common_root = common.ROOT
def e(x): return "—" if x is None else html.escape(str(x))
def rs(x):
    try: return f"₹{float(x):,.0f}"
    except Exception: return "—"
def p2(x):
    try: return f"₹{float(x):,.2f}"
    except Exception: return "—"
WHY = {"after Nifty +1.5% day": "Nifty closed 1.5%+ up yesterday", "after Nifty -1.5% day": "Nifty fell 1.5%+ yesterday", "VIX>20": "Market fear (VIX) above 20",
       "Bullish marubozu": "Strong green candle (no wicks)", "NR7 breakout up": "Tight 7-day range broke upward", "Inside bar breakout up": "Inside-bar breakout upward",
       "Morning star": "Morning-star reversal candle", "5 down days": "Fell 5 days in a row", "Nifty below 200-DMA": "Nifty below its 200-day average",
       "Nifty below 200-DMA & stock RSI(2)<10": "Market weak + stock deeply oversold"}
CSS = """
<style>
.td{--g:#0a9b6b;--g-bg:#e2f6ee;--r:#d8433a;--r-bg:#fde9e7;--a:#b86e00;--a-bg:#fff1d6;--ink:#14213d;--mut:#5d6884;--line:#e2e6f0;--card:#ffffff;--bg2:#f1f3f9;
--f80:#0a9b6b;--fs:#5a46d8;--fs-bg:#ece9ff;--fb:#e07b00;--fb-bg:#fff0dc;--fl:#d8433a;--fl-bg:#fde9e7;--fp:#0b8ba3;--fp-bg:#dff4f8;--fx:#2b6fd6;--fx-bg:#e3edfd}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .td{--g:#3ddc9f;--g-bg:#0f3327;--r:#ff7d74;--r-bg:#3c1714;--a:#ffbe4d;--a-bg:#3a2a0b;--ink:#e8ecf8;--mut:#9aa5c2;--line:#26304a;--card:#121a2b;--bg2:#0f1626;
--f80:#3ddc9f;--fs:#a596ff;--fs-bg:#231d4d;--fb:#ffad4a;--fb-bg:#3a270b;--fl:#ff7d74;--fl-bg:#3c1714;--fp:#4fd0e6;--fp-bg:#0d2f37;--fx:#7fb0ff;--fx-bg:#14264a}}
:root[data-theme="dark"] .td{--g:#3ddc9f;--g-bg:#0f3327;--r:#ff7d74;--r-bg:#3c1714;--a:#ffbe4d;--a-bg:#3a2a0b;--ink:#e8ecf8;--mut:#9aa5c2;--line:#26304a;--card:#121a2b;--bg2:#0f1626;
--f80:#3ddc9f;--fs:#a596ff;--fs-bg:#231d4d;--fb:#ffad4a;--fb-bg:#3a270b;--fl:#ff7d74;--fl-bg:#3c1714;--fp:#4fd0e6;--fp-bg:#0d2f37;--fx:#7fb0ff;--fx-bg:#14264a}
.td .fam{display:grid;gap:14px;padding:18px;border-radius:20px;background:var(--fbg)}
.td .famhead{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center}
.td .famchip{font-family:"Space Grotesk",system-ui,sans-serif;font-weight:700;font-size:1.05rem;color:#fff;background:var(--fc);padding:6px 14px;border-radius:999px;letter-spacing:.02em}
.td .famhead p{margin:0;color:var(--mut);font-size:.9rem;flex:1 1 280px}
.td .fam .prob b{color:var(--fc)}
.td .fires{background:var(--g);color:#fff}.td .nottr{background:var(--bg2);color:var(--mut)}
.td .actions{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr))}
.td .act{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;display:grid;gap:4px}
.td .act .n{font-family:"Space Grotesk",system-ui,sans-serif;font-size:2rem;font-weight:700;line-height:1}
.td .act .l{color:var(--mut);font-size:.82rem}
.td .firelist{display:flex;flex-wrap:wrap;gap:8px}.td .firelist span{background:var(--g-bg);color:var(--g);border-radius:999px;padding:6px 12px;font-weight:600;font-size:.85rem}
.td{color:var(--ink);display:grid;gap:22px;font-family:"Inter","IBM Plex Sans",system-ui,sans-serif}
.td .strip{display:flex;flex-wrap:wrap;gap:10px}
.td .chip{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:.92rem;display:flex;gap:8px;align-items:baseline}
.td .chip b{font-variant-numeric:tabular-nums}
.td h2{font-family:"Space Grotesk",system-ui,sans-serif;font-size:1.25rem;margin:0;display:flex;gap:10px;align-items:center}
.td .sub{color:var(--mut);font-size:.88rem;margin:4px 0 0}
.td .cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:14px}
.td .card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;display:grid;gap:12px;min-width:0;align-content:start}
.td .top{display:flex;justify-content:space-between;align-items:center;gap:10px}
.td .prob{display:flex;align-items:baseline;gap:6px}
.td .prob b{font-size:2rem;font-weight:700;color:var(--g);font-family:"Space Grotesk",system-ui,sans-serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.td .prob span{color:var(--mut);font-size:.8rem;line-height:1.2}
.td .pill{font-weight:700;font-size:.78rem;padding:5px 10px;border-radius:8px;letter-spacing:.03em}
.td .buy{background:var(--g-bg);color:var(--g)}.td .wait{background:var(--a-bg);color:var(--a)}.td .na{background:var(--bg2);color:var(--mut)}
.td .title{font-size:1.08rem;font-weight:700}
.td .title small{color:var(--mut);font-weight:500;font-size:.85rem}
.td .grid{display:grid;grid-template-columns:1fr 1fr;gap:10px 14px}
.td .k{color:var(--mut);font-size:.75rem;text-transform:uppercase;letter-spacing:.06em}
.td .v{font-weight:600;font-variant-numeric:tabular-nums;font-size:.98rem}
.td .pos{color:var(--g)}.td .neg{color:var(--r)}
.td .tags{display:flex;flex-wrap:wrap;gap:6px}
.td .tag{background:var(--bg2);border-radius:8px;padding:4px 8px;font-size:.78rem;color:var(--mut)}
.td .tag b{color:var(--ink)}
.td .why{font-size:.86rem;color:var(--mut);border-top:1px solid var(--line);padding-top:10px}
.td .bar{height:6px;background:var(--bg2);border-radius:6px;overflow:hidden}.td .bar i{display:block;height:100%;background:var(--a)}
.td .foot{color:var(--mut);font-size:.8rem}
.td .stars{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center}.td .st{color:#F5B544;font-size:1.05rem;letter-spacing:1px}.td .st0{color:var(--line)}.td .stx{font-size:.8rem;color:var(--mut)}
.td a.act{text-decoration:none;color:inherit;cursor:pointer}.td a.act:hover,.td a.act:focus-visible{outline:2px solid var(--g);outline-offset:2px}.td .go{display:block;font-size:.78rem;color:var(--g);font-weight:600;margin-top:2px}.td .firelist a{text-decoration:none;display:inline-block;background:var(--g-bg);color:var(--g);border-radius:999px;padding:6px 12px;font-weight:600;font-size:.85rem}.td .firelist a:hover{filter:brightness(1.1)}.td article.card:target{outline:3px solid var(--g);outline-offset:3px;scroll-margin-top:16px}.td #firing{scroll-margin-top:16px}
.td .empty{background:var(--card);border:1px dashed var(--line);border-radius:16px;padding:18px;color:var(--mut)}
</style>"""
def _details(r, sell):
    s = r.get("stats") or {}
    if not s: return ""
    tt = ""
    if r.get("trigger_table"):
        tt = '<div class="k" style="margin-top:6px">Which trigger works (history 2016-2026)</div><div style="overflow-x:auto"><table style="width:100%;font-size:.8rem;border-collapse:collapse"><tr><th style="text-align:left">Trigger</th><th>Trades</th><th>Profitable</th><th>Avg</th><th>Years +</th><th>2024-26 avg</th></tr>' + "".join(
            f'<tr><td>{e(t["trigger"])}</td><td>{t["n"]}</td><td>{t["profitable"]}%</td><td>{t["avg"]:+.1f}%</td><td>{t["years"]}</td><td class="{"pos" if (t["recent"] or 0) > 0 else "neg"}">{t["recent"]:+.1f}%</td></tr>' for t in r["trigger_table"]) + "</table></div>"
    tgt = "price fell 20%" if sell else "price rose 40%"; stp = "price rose 60%" if sell else "price fell 20%"
    return f'''<details><summary class="k" style="cursor:pointer">Full details &amp; probability</summary><div style="display:grid;gap:6px;font-size:.85rem;margin-top:6px">
<div><b>Rule:</b> {e(r["trigger"])}</div>
<div><b>Out of {s.get("n")} past trades:</b> {s.get("target_hits")} hit target ({tgt}), {s.get("stops")} hit stop ({stp}), {s.get("time_exits")} closed on the last day. Average trade lasted {s.get("avg_exit_session")} sessions.</div>
<div><b>Probability of profit:</b> {s.get("profitable_pct")}% overall · {s.get("profitable_2016_24")}% in 2016-24 · {s.get("profitable_2024_26")}% in Jul-2024 to 2026 ({s.get("n_2024_26")} trades)</div>
<div><b>Average result per trade:</b> {s.get("avg_pct"):+.1f}% overall · {s.get("avg_2016_24"):+.1f}% in 2016-24 · {s.get("avg_2024_26"):+.1f}% in 2024-26 · worst trade {s.get("worst_pct"):+.0f}%</div>
<div><b>Years profitable:</b> {s.get("years_positive")}</div>{tt}
<div style="color:var(--mut)">Tested on real NSE option prices (daily high/low). If target and stop were both touched on the same day, it was counted as a loss. Costs not included (~1% of premium on NIFTY/BANKNIFTY).</div></div></details>'''
import json as _json, os as _os2
def _truth():
    try: return _json.load(open(common.ROOT + "research/results/results_h39_truth.json"))
    except Exception: return {}
_TR = None
_STC = {"APPROVED": ("var(--g)", "var(--g-bg)"), "CONDITIONAL": ("var(--a)", "var(--a-bg)"), "REJECTED": ("var(--r)", "var(--r-bg)"), "INSUFFICIENT": ("var(--mut)", "var(--bg2)")}
_R40 = None
def _r40():
    global _R40
    if _R40 is None:
        try: _R40 = _json.load(open(common.ROOT + "research/results/results_h40_round4.json"))
        except Exception: _R40 = {}
    return _R40
def _open_loss(rid):
    """Round-4 finding: the worst loss WHILE a trade was open (real NSE prices), hidden by 'worst trade' because the trade recovered by expiry."""
    b = (_r40().get(rid) or {}).get("B")
    if not b: return ""
    return (f'<div style="grid-column:1/-1;background:var(--r-bg);border-radius:10px;padding:8px 10px"><div class="k">Worst loss while the trade was open</div>'
            f'<div class="v neg">−₹{-b["worst_intraday_loss_rs"]:,} / lot <small>(day low; −₹{-b["worst_real_mark_to_market_loss_rs"]:,} at close) · entered {b["worst_trade_entry"]}, election-result day crash next morning · ended as a win only because it recovered by expiry</small></div></div>')

_STARS = None
def _stars():
    global _STARS
    if _STARS is None:
        try: _STARS = _json.load(open(common.ROOT + "research/results/results_h42_stars.json"))["strategies"]
        except Exception: _STARS = {}
    return _STARS
def _rank(i): return (_stars().get(i) or {}).get("rank", 999)
def star_html(i):
    """User's rating (history only): stars + win (weaker period) / R:R / profit-to-loss."""
    m = _stars().get(i)
    if not m: return ""
    rr = "no loss" if m["rr"] is None else f'1:{m["rr"]:.1f}'; pf = "no loss" if m["pf"] is None else f'{m["pf"]:.0f}×' if m["pf"] >= 10 else f'{m["pf"]:.1f}×'
    return (f'<div class="stars" title="Rating from history: {e(m["basis"])}"><span class="st">{"★" * m["stars"]}<span class="st0">{"★" * (5 - m["stars"])}</span></span>'
            f'<span class="stx">win {m["win"]:.0f}% · R:R {rr} · profit {pf} loss</span></div>')

def truth_box(key):
    """Full-truth panel (SYS-4.0 audit): status, what can go wrong, what was never tested. Always visible."""
    global _TR
    if _TR is None: _TR = _truth()
    t = _TR.get(key)
    if not t: return ""
    fg, bg = _STC.get(t.get("status"), _STC["CONDITIONAL"]); li = []
    if t.get("rule") and t.get("slippage"):
        r, s = t["rule"], t["slippage"]
        li.append(f"Win rate {r['win_pct']}% assumes you sell at the closing price. If you get <b>₹0.5 less</b>: {s['0.5']['win_pct']}% · <b>₹1 less</b>: {s['1.0']['win_pct']}% · <b>₹2 less</b>: {s['2.0']['win_pct']}% (average premium only ₹{t['avg_premium_pts']}, so small gaps flip many wins).")
        li.append(f"Compared with selling this put <b>every</b> week (win {t['all_weeks_baseline']['win_pct']}%, avg ₹{t['all_weeks_baseline']['avg_rs']}/lot): random weeks matched this rule's average {t['random_filter_p_avg'] * 100:.0f}% of the time.")
        li.append(f"<b>Crash stress:</b> {e(t['crash_stress_basis'])} would cost about <b class='neg'>₹{-t['crash_stress_rs']:,} per lot</b>. Worst trade so far ₹{t['worst_trade_rs']:,}; it never happened in this sample, which is why losses look tiny. Margin needed ≈ ₹{t['margin_estimate_rs']:,}/lot (broker decides).")
    if t.get("win_if_fill_worse_by_pct_of_premium"):
        w = t["win_if_fill_worse_by_pct_of_premium"]
        li.append(f"Premium is only about {t['avg_premium_pct_of_share']}% of the share price. Win rate if your fill is worse by 5% / 10% / 20% of the premium: {w['5%']}% / {w['10%']}% / {w['20%']}% (all entries of this structure).")
    if t.get("win_if_fills_worse"):
        w = t["win_if_fills_worse"]
        li.append(f"Average per trade if entry and exit are each 1% / 2% / 4% worse than the close: {w['1%']['avg_pct']:+.1f}% / {w['2%']['avg_pct']:+.1f}% / {w['4%']['avg_pct']:+.1f}% (win rate stays about {w['1%']['win_pct']}%).")
    if t.get("timing"):
        tm = t["timing"]; li.append(f"Signal at 3:20 PM was still true at the close {tm['signal_at_320_still_true_at_close_pct']}% of days (2022-26); {tm['missed_because_it_turned_true_after_320_pct']}% of signals only appeared after 3:20 PM.")
    li += [e(x) for x in t.get("reasons", []) if not x.startswith("one crash")]
    nt = ", ".join(e(x) for x in t.get("not_tested", []))
    # one simple visible line (key numbers) + full detail behind a tap
    quick = []
    if t.get("rule") and t.get("slippage"):
        quick.append(f'{t["rule"]["win_pct"]:.0f}% → <b>{t["slippage"]["1.0"]["win_pct"]:.0f}%</b> if you get ₹1 less')
    _b = (_r40().get(key) or {}).get("B")
    if _b: quick.append(f'worst open loss <b class="neg">−₹{-_b["worst_intraday_loss_rs"] / 1e3:.0f}k</b> (Jun-2024)')
    if t.get("crash_stress_rs"): quick.append(f'crash risk <b class="neg">−₹{-t["crash_stress_rs"] / 1e5:.1f} lakh</b>/lot')
    if t.get("win_if_fill_worse_by_pct_of_premium"): quick.append(f'{t["win_if_fill_worse_by_pct_of_premium"]["20%"]:.0f}% if fill is 20% worse')
    if t.get("win_if_fills_worse"): quick.append(f'avg <b>{t["win_if_fills_worse"]["2%"]["avg_pct"]:+.1f}%</b>/trade if fills 2% worse')
    if not quick and t.get("reasons"): quick.append(e(t["reasons"][0][:90]))
    lab = {"CONDITIONAL": "⚠️ History only", "REJECTED": "⚠️ Passed history - crash risk too high for real money", "INSUFFICIENT": "❔ Not enough real data", "APPROVED": "✅ Approved"}.get(t.get("status"), t.get("status"))
    return (f'<details style="border:1px solid {fg};background:{bg};border-radius:12px;padding:8px 12px;font-size:.84rem">'
            f'<summary style="cursor:pointer;display:flex;gap:8px;align-items:center;flex-wrap:wrap;list-style:none"><b style="color:{fg}">{lab}</b><span>{" · ".join(quick)}</span><span style="margin-left:auto;color:var(--mut);font-size:.78rem">tap: full truth ▾</span></summary>'
            '<div style="display:grid;gap:6px;margin-top:8px">' + "".join(f"<div>• {x}</div>" for x in li) + (f'<div style="color:var(--mut)"><b>Never tested:</b> {nt}</div>' if nt else "") + "</div></details>")

import re as _re
def _cid(i): return "c-" + _re.sub(r"[^A-Za-z0-9]+", "-", str(i)).strip("-")

def _summary(rep, rb):
    s8 = ((rep.get("s80b80") or {}).get("value") or {}); fx = ((rep.get("forex") or {}).get("value") or {})
    rules = rb.get("rules", []); allc = [(r["id"], r["name"], r["active"]) for r in rules if r.get("scope") in ("INDEX", "STOCK") and not r["id"].startswith("S")]
    allc += [(x["id"], x["id"] + " · " + x.get("when", ""), x.get("status") == "FIRES") for x in s8.get("sell80", []) + s8.get("buy80", [])]
    allc += [("FX", f["pair"] + " " + f["rule"], True) for f in fx.get("firing", [])]
    ps = [h for h in ((rep.get("pattern_scanner") or {}).get("value") or {}).get("firing", []) if h.get("rr_plan") and not str(h.get("timing", "")).startswith("STALE")]
    fire = [(i, n) for i, n, a in allc if a] + sorted({("S-" + h["stock"], f"{h['stock']} 1:2 call") for h in ps})
    fire = [(("FX-" + n.split()[0]) if i == "FX" else i, n) for i, n in fire]
    sw = [x for x in ((rep.get("swing") or {}).get("value") or {}).get("swing", []) if x.get("status") == "FIRES"]
    fire += [(x["id"], x["id"] + " · " + x["sym"]) for x in sw]
    tot = len(allc) + len(((rep.get("swing") or {}).get("value") or {}).get("swing", []))
    nt = sum(1 for x in s8.get("sell80", []) if x.get("status") == "NOT TRADABLE")
    o = ['<div class="actions">',
         f'<a class="act tap" href="#firing" title="Show the strategies firing today"><span class="n" style="color:var(--g)">{len(fire)}</span><span class="l">signals on the last close (index rules, stock patterns, swing and forex alerts) <b class="go">tap to see ›</b></span></a>',
         f'<div class="act"><span class="n" style="color:var(--a)">{tot - len(fire) - nt}</span><span class="l">waiting for their trigger</span></div>',
         f'<div class="act"><span class="n" style="color:var(--fs)">{len(s8.get("sell80", []))}</span><span class="l">SELL-80 rules watched</span></div>',
         f'<div class="act"><span class="n" style="color:var(--fb)">{len(s8.get("buy80", []))}</span><span class="l">BUY-80 rules watched</span></div></div>']
    o.append('<div class="firelist" id="firing">' + ("".join(f'<a href="#{_cid(i)}">✔ {e(n)} ›</a>' for i, n in fire) if fire else '<span style="background:var(--bg2);color:var(--mut)">Nothing fires today. Each card below shows what it is waiting for.</span>') + "</div>")
    return "".join(o)

def _s80b80(rep):
    s8 = ((rep.get("s80b80") or {}).get("value") or {})
    if not s8.get("sell80"): return ""
    o = []
    def pill(st): return {"FIRES": ("fires", "SIGNAL TODAY"), "NOT TRADABLE": ("nottr", "NOT TRADABLE NOW")}.get(st, ("wait", "WAITING"))
    o.append(f'''<div class="fam" style="--fc:var(--fs);--fbg:var(--fs-bg)"><div class="famhead"><span class="famchip">SELL-80</span><p>Option-selling rules that won at least 80% of trades, with the average win at least 3× the average loss, in 2019-22 and again in 2023-26 (real NSE prices, hold to expiry, ₹200 per leg).</p></div><div class="cards">''')
    for x in sorted(s8["sell80"], key=lambda x: _rank(x["id"])):     # best first (star rating)
        pc = pill(x.get("status")); c = x.get("contract") if isinstance(x.get("contract"), dict) and not x["contract"].get("error") else None
        cl = ""
        if c: cl = f'<div class="why" style="border:0;padding:0">{"Example (next entry): " if x.get("contract_is_example") else ("Sell now: " if x.get("status") == "FIRES" else "If it fires: ")}<b>{e(c["contract"])}</b> at {p2(c["sell_at"])} · you receive {rs(c["receive_rs"])}/lot · break-even {c["breakeven"]:,.0f}</div>'
        if x.get("contracts"): cl = "".join(f'<div class="why" style="border:0;padding:0">Sell <b>{e(k.get("contract", k.get("error", "")))}</b> at {p2(k.get("sell_at"))} · receive {rs(k.get("receive_rs"))}/lot</div>' for k in x["contracts"])
        wmin = min(x["win_a"], x["win_b"])
        o.append(f'''<article class="card" id="{_cid(x["id"])}"><div class="top"><div class="prob"><b>{wmin:.0f}%+</b><span>trades won<br>avg win : avg loss {e(x["rr"])}</span></div><span class="pill {pc[0]}">{pc[1]}</span></div>
<div class="title">{e(x["id"])} <small>· {e(x["und"])}</small></div>{star_html(x["id"])}
<div class="grid"><div><div class="k">When</div><div class="v">{e(x["when"])}</div></div><div><div class="k">Do</div><div class="v">{e(x["side"])} {x["otm"]}% {"below" if "PUT" in x["side"] else "above"} price</div></div>
<div><div class="k">Entry</div><div class="v">{x["sessions"]} sessions before {"weekly" if x["und"] != "STOCKS" else "monthly"} expiry, at the close</div></div><div><div class="k">Exit</div><div class="v">Hold to expiry</div></div>
<div><div class="k">Avg win / avg loss</div><div class="v"><span class="pos">{e(x["avg_win"]) or "—"}</span> / <span class="neg">{e(x["avg_loss"]) or "—"}</span></div></div><div><div class="k">Worst final result</div><div class="v neg">{e(x["worst"])}</div></div>{_open_loss(x["id"])}</div>
<div class="tags"><span class="tag">{x["per_a"]}: <b>{x["win_a"]:.1f}%</b></span><span class="tag">{x["per_b"]}: <b>{x["win_b"]:.1f}%</b></span><span class="tag">{x["trades"]} trades</span>{f'<span class="tag">{e(x["total"])}</span>' if x.get("total") else ""}</div>{cl}{truth_box(x["id"]) if x["und"] != "BANKNIFTY" else ""}
<div class="why">Today: {e(x.get("today", ""))}</div></article>''')
    o.append(f'</div><p class="foot"><b class="neg">Risk:</b> {e(s8.get("warning", ""))}</p></div>')
    o.append(f'''<div class="fam" style="--fc:var(--fb);--fbg:var(--fb-bg)"><div class="famhead"><span class="famchip">BUY-80</span><p>Option-buying rules (long-dated calls bought when fear is high) that won at least 80% with the average win at least 3× the average loss, before and after 2016. Prices are modelled from India VIX; ~13 separate fear episodes 2009-2022.</p></div><div class="cards">''')
    for x in sorted(s8["buy80"], key=lambda x: _rank(x["id"])):
        pc = pill(x.get("status")); c = x.get("contract") if isinstance(x.get("contract"), dict) and not x["contract"].get("error") else None
        o.append(f'''<article class="card" id="{_cid(x["id"])}"><div class="top"><div class="prob"><b>{min(x["win_a"], x["win_b"]):.0f}%+</b><span>trades won<br>avg win : avg loss {e(x["rr"])}</span></div><span class="pill {pc[0]}">{pc[1]}</span></div>
<div class="title">{e(x["id"])} <small>· {e(x["und"])}</small></div>{star_html(x["id"])}
<div class="grid"><div><div class="k">When</div><div class="v">{e(x["when"])}</div></div><div><div class="k">Buy</div><div class="v">CALL, strike {int(x["strike"] * 100)}% of spot</div></div>
<div><div class="k">Expiry</div><div class="v">≈ {x["days"]} days</div></div><div><div class="k">Exit</div><div class="v">Hold to expiry, no stop</div></div>
<div><div class="k">Avg win / avg loss</div><div class="v"><span class="pos">{e(x["avg_win"])}</span> / <span class="neg">{e(x["avg_loss"])}</span></div></div><div><div class="k">Worst trade</div><div class="v neg">{e(x["worst"])}</div></div></div>
<div class="tags"><span class="tag">before 2016: <b>{x["win_a"]:.1f}%</b></span><span class="tag">2016 on: <b>{x["win_b"]:.1f}%</b></span><span class="tag">{x["trades"]} entry days</span></div>{('<div class="why" style="color:var(--g)"><b>✓ Audit passed:</b> ' + e(x["audit"]) + '</div>') if x.get("audit") else ""}{truth_box("BUY-80")}
{f'<div class="why" style="border:0;padding:0">Buy <b>{e(c["contract"])}</b> at {p2(c["ask"])} · {rs(c["cost_per_lot"])}/lot</div>' if c else ""}
<div class="why">Today: {e(x.get("today", ""))}</div></article>''')
    o.append("</div></div>")
    return "".join(o)

def render(rep):
    rb = (rep.get("rulebook") or {}).get("value") or {"rules": []}; ps = (rep.get("pattern_scanner") or {}).get("value") or {"firing": []}
    m1 = rep["module1_market"]; cw = (rep.get("crash_watch") or {}).get("value") or {}; cards = rep.get("decision_cards", {})
    session = next(iter(cards.values()))["data_freshness"]["status"] if cards else ""
    o = [CSS, '<section class="view td" id="v-today">']
    nif, bnk = m1.get("NIFTY", {}), m1.get("BANKNIFTY", {})
    o.append('<div class="strip">' + f'<div class="chip">NIFTY <b>{nif.get("price", 0):,.2f}</b></div><div class="chip">BANK NIFTY <b>{bnk.get("price", 0):,.2f}</b></div>'
             + f'<div class="chip">India VIX <b>{e(cw.get("vix"))}</b></div><div class="chip">{"🟢 Market open" if session.startswith("LIVE") else "⚪ Market closed — prices from last close"}</div></div>')
    o.append('''<details style="border:2px solid var(--a);background:var(--a-bg);border-radius:16px;padding:12px 16px;font-size:.9rem"><summary style="cursor:pointer;list-style:none;display:flex;gap:8px;flex-wrap:wrap;align-items:center"><b style="font-size:1rem">⚠️ No strategy is approved for real money yet</b><span>— all % are from history</span><span style="margin-left:auto;color:var(--mut);font-size:.8rem">tap: why ▾</span></summary><div style="display:grid;gap:6px;margin-top:8px">
<div>• <b>No strategy is APPROVED yet.</b> Every win rate below comes from history that was also used to choose the rule. Only the forward record that starts now is a clean test. Labels: <b>CONDITIONAL</b> = worked in history, trade small or paper · <b>REJECTED</b> = failed a check · <b>INSUFFICIENT</b> = cannot be checked with real prices.</div>
<div>• <b>Option-selling win rates depend on your fill price.</b> Premiums are small (₹8-23), so selling just ₹1 below the closing price drops SELL-80 #1 from 93% to 80% wins. Each card shows this.</div>
<div>• <b>Losses look tiny only because no crash happened after these signals in 2019-26.</b> One crash week could cost about ₹2-3 lakh per lot. Each card shows the stress loss.</div>
<div>• <b>BUY-80 and the 3-year rare-event calls use model prices</b> - our NSE option data only goes up to about 70 days to expiry, so these long-dated options cannot be checked with real prices.</div>
<div>• Signals use the closing price. Checking at 3:20 PM matched the close on 97-98% of days; the option price at 3:20 PM vs close was never tested.</div></div></details>''')
    o.append('<div><h2>Today at a glance</h2></div>' + _summary(rep, rb))
    # ---- +0.80 strategies (hero)
    import os as _os
    o.append('''<div><h2>+0.80 Strategy</h2><div class="empty" style="border-style:solid;color:var(--ink);display:grid;gap:6px;font-size:.92rem">
<b>📌 How it works (closing data only)</b>
<div>1. Trigger = NIFTY <b>closing price</b> today vs <b>closing price</b> yesterday. It must be <b>+0.80% or more</b>. Intraday high does not count.</div>
<div>2. History test: the option was bought at that day's <b>closing price</b>. So buy at <b>3:15-3:25 PM</b> if NIFTY is still +0.80% or more at that time.</div>
<div>3. If you see it after 3:30 PM, the tested entry is gone. Next-day buying was <b>not tested</b>, so skip that day.</div>
<div>4. After buying: place the target and stop-loss shown on the card. If neither is hit, exit on the "Hold till" date.</div>
<div style="color:var(--mut)">Example: yesterday NIFTY closed at 25,000. At 3:20 PM today it is 25,220 (+0.88%), so the trigger is ON. If it is 25,150 (+0.60%), the trigger is OFF.</div></div></div><div class="cards">''')
    for rid in sorted(("I7", "I8", "I9"), key=_rank):
        r = next((x for x in rb["rules"] if x["id"] == rid), None)
        if not r: continue
        c = r.get("contract") if isinstance(r.get("contract"), dict) and not r["contract"].get("error") and r["contract"].get("entry") else None
        sell = rid in ("I8", "I9"); pill = ("buy", ("SELL PUT" if sell else "BUY CALL") + " NOW") if r["active"] else ("wait", "WAITING")
        tl = ""
        tf = common_root + "research/results/" + r.get("trades_file", "")
        if r.get("trades_file") and _os.path.exists(tf):
            T_ = pd.read_csv(tf).tail(8).iloc[::-1]
            tl = '<details><summary class="k" style="cursor:pointer">Last 8 trades in history</summary><div style="overflow-x:auto"><table style="width:100%;font-size:.8rem;border-collapse:collapse">' + "".join(
                f'<tr><td>{t.date}</td><td>{("BankNifty %+.2f%%" % t.banknifty_move_pct) if getattr(t, "trigger", "").startswith("BankNifty") else ("Nifty %+.2f%%" % t.nifty_move_pct)}</td><td>{e(t.outcome)}</td><td class="{"pos" if t.result_pct > 0 else "neg"}">{t.result_pct:+.0f}%</td></tr>' for t in T_.itertuples()) + "</table></div></details>"
        yrs = " ".join(f'<span class="tag">{y}: <b class="{"pos" if v_ > 0 else "neg"}">{v_:+.0f}%</b></span>' for y, v_ in (r.get("by_year") or {}).items())
        cline = (f'<b>{e(c["contract"].replace(" CE", " CALL").replace(" PE", " PUT"))}</b>' if c else "contract shown when the live chain is available")
        o.append(f'''<article class="card" id="{_cid(rid)}"><div class="top"><div class="prob"><b>{r.get("prob_pct", 0):.0f}%</b><span>{"trades profitable" if sell else "hit +40% before -20%"}<br>avg {r.get("avg_pct", 0):+.1f}% / trade</span></div><span class="pill {pill[0]}">{pill[1]}</span></div>
<div class="title">{e(r["name"])}</div>{star_html(r["id"])}
<div class="why" style="border:0;padding:0">{"SELL" if sell else "BUY"}: {cline}</div>
<div class="grid"><div><div class="k">{"Sell at" if sell else "Buy at"}</div><div class="v">{p2(c["entry"]) if c else "—"}</div></div><div><div class="k">Target ({"buy back" if sell else "sell"})</div><div class="v pos">{p2(c["target_price"]) if c else "—"} <small>({"-20%" if sell else "+40%"})</small></div></div>
<div><div class="k">Stop-loss</div><div class="v neg">{p2(c["stop_price"]) if c else "—"} <small>({"+60%" if sell else "-20%"})</small></div></div><div><div class="k">Hold till (max)</div><div class="v">{pd.Timestamp(c["hold_till"]).strftime("%d %b %Y") if c else ("5" if sell else "10") + " sessions"}</div></div>
<div><div class="k">Profit at target</div><div class="v pos">{rs(c["profit_rs_per_lot"]) + " / lot" if c else ("+20%" if sell else "+40%")}</div></div><div><div class="k">Loss at stop</div><div class="v neg">{rs(c["loss_rs_per_lot"]) + " / lot" if c else ("-60%" if sell else "-20%")}</div></div>
<div><div class="k">Expiry</div><div class="v">{pd.Timestamp(c["expiry"]).strftime("%d %b %Y") if c else "monthly, 20+ days"}</div></div><div><div class="k">Lot size</div><div class="v">{int(c["lot"]) if c else "—"}</div></div></div>
<div class="tags">{yrs}</div>
{_details(r, sell)}{truth_box(rid)}
<div class="why">Today: {e(r["today"])}{" · " + e(c["margin_note"]) if c and c.get("margin_note") else ""}{"" if r["active"] else " · prices above = example if it fires today"}</div>{tl}</article>''')
    o.append("</div>")
    o.append(_s80b80(rep))
    # ---- worst strategy and its opposite + 95% predictions
    r10 = next((x for x in rb["rules"] if x["id"] == "I10"), None)
    if r10:
        c = r10.get("contract") if isinstance(r10.get("contract"), dict) and not r10["contract"].get("error") else None; s = r10.get("stats29") or {}
        o.append('<div><h2>Lost Strategy (loses 95%+) and its opposite</h2><p class="sub">2019-2026, real NSE weekly option prices, every week, no survivorship.</p></div><div class="cards">')
        o.append(f'''<article class="card"><div class="top"><div class="prob"><b class="neg" style="color:var(--r)">{s.get("long_loss_pct", 96.6):.1f}%</b><span>of trades LOST<br>(the worst strategy)</span></div><span class="pill na">DO NOT DO</span></div>
<div class="title">Lost Strategy: BUY a NIFTY PUT 4% below spot, 7 sessions before weekly expiry, hold to expiry</div>
<div class="why">Lost in {s.get("long_loss_pct", 96.6):.1f}% of {int(s.get("n", 408))} weeks. Why: NIFTY rarely falls 4% in 7 sessions, so the put expires worthless.</div></article>''')
        o.append(f'''<article class="card" id="{_cid("I10")}"><div class="top"><div class="prob"><b>{s.get("short_win_pct", 94.9):.1f}%</b><span>trades profitable<br>after ₹200 cost</span></div><span class="pill {"buy" if r10["active"] else "wait"}">{"SELL PUT - ENTRY WINDOW" if r10["active"] else "WAITING"}</span></div>
<div class="title">Lost Strategy opposite: SELL that NIFTY PUT (hold to expiry)</div>{star_html("I10")}
<div class="why" style="border:0;padding:0">SELL: <b>{e(c["contract"].replace(" PE", " PUT")) if c else "contract shown when the live chain is available"}</b></div>
<div class="grid"><div><div class="k">Sell at</div><div class="v">{p2(c["entry"]) if c else "—"}</div></div><div><div class="k">You receive</div><div class="v pos">{rs(c["premium_rs_per_lot"]) + " / lot" if c else "—"}</div></div>
<div><div class="k">Target</div><div class="v">Expire worthless</div></div><div><div class="k">Hold till</div><div class="v">{pd.Timestamp(c["expiry"]).strftime("%d %b %Y") if c else "expiry"}</div></div>
<div><div class="k">Break-even NIFTY</div><div class="v">{f'{c["breakeven"]:,.0f}' if c else "—"}</div></div><div><div class="k">Stop-loss</div><div class="v neg">None tested</div></div>
<div><div class="k">Avg result</div><div class="v pos">+{s.get("short_avg_pts", 10.3):.1f} pts / trade</div></div><div><div class="k">Worst week</div><div class="v neg">{s.get("short_worst_pts", -1738):,.0f} pts</div></div></div>
<div class="tags"><span class="tag">2019-23: <b>{s.get("short_win_2019_23", 93.0)}%</b></span><span class="tag">2024-26: <b>{s.get("short_win_2024_26", 98.0)}%</b></span><span class="tag">{int(s.get("n", 408))} weeks</span></div>
{truth_box("LOST-NIFTY")}<div class="why"><b class="neg">Danger:</b> one bad week (March 2020) lost -1,738 pts ≈ -₹1.1 lakh per lot = about 60 weeks of average profit. Needs margin. Today: {e(r10["today"])}</div></article></div>''')
    r11 = next((x for x in rb["rules"] if x["id"] == "I11"), None)
    if r11:
        s3 = r11.get("stats31") or {}
        o.append(f'''<div class="cards"><article class="card" id="{_cid("I11")}"><div class="top"><div class="prob"><b>{s3.get("short_win_pct", 95.3):.1f}%</b><span>trades profitable<br>(stocks, after costs)</span></div><span class="pill {"buy" if r11["active"] else "wait"}">{"ENTRY WINDOW" if r11["active"] else "WAITING"}</span></div>
<div class="title">Lost Strategy opposite - STOCKS: SELL a stock PUT 10% below price</div>{star_html("I11")}
<div class="grid"><div><div class="k">Lost Strategy (buy) lost</div><div class="v neg">{s3.get("long_loss_pct", 97.5)}%</div></div><div><div class="k">Opposite (sell) won</div><div class="v pos">{s3.get("short_win_pct", 95.3)}%</div></div>
<div><div class="k">When</div><div class="v">10 sessions before monthly expiry</div></div><div><div class="k">Hold</div><div class="v">to expiry</div></div>
<div><div class="k">Avg result</div><div class="v pos">+{s3.get("short_avg_pct_spot", 0.16):.2f}% of share value</div></div><div><div class="k">Worst trade</div><div class="v neg">{s3.get("short_worst_pct_spot", -30.4):.0f}% of share value</div></div></div>
<div class="tags"><span class="tag">2019-23: <b>{s3.get("short_win_2019_23", 95.4)}%</b></span><span class="tag">2024-26: <b>{s3.get("short_win_2024_26", 95.0)}%</b></span><span class="tag">{int(s3.get("stocks_positive", 28))}/30 stocks positive</span><span class="tag">{int(s3.get("n", 2337))} trades</span></div>
{truth_box("I11")}<div class="why"><b class="neg">Danger:</b> stock options settle by delivery - if the put is in-the-money near expiry, buy it back before expiry day. Today: {e(r11["today"])}</div></article></div>''')
    pr = ((rep.get("predict95") or {}).get("value") or {}).get("predictions") or []
    if pr:
        o.append('<div><h2>95% predictions for the next sessions</h2><p class="sub">"Will NOT go beyond this level" — measured on the day\'s low/high, so the level is not even touched. Fitted 2019-22, checked 2023-26.</p></div><div class="cards">')
        for u in ("NIFTY", "BANKNIFTY"):
            rows_ = [p for p in pr if p["und"] == u and p["sessions"] in (1, 3, 7, 20)]
            if not rows_: continue
            t_ = "".join(f'<tr><td>{p["sessions"]}</td><td style="text-align:left">{"not below" if p["side"] == "down" else "not above"} <b>{p["level"]:,.0f}</b> ({p["pct"]:+.1f}%)</td><td><b>{p["hit_2023_26"]:.0f}%</b></td></tr>' for p in rows_)
            o.append(f'''<article class="card"><div class="top"><div class="prob"><b>95%</b><span>{u}<br>close {rows_[0]["close"]:,.0f}</span></div><span class="pill buy">PREDICTION</span></div>
<div style="overflow-x:auto"><table style="width:100%;font-size:.85rem;border-collapse:collapse"><tr><th style="text-align:left">Days</th><th style="text-align:left">Prediction</th><th>Correct*</th></tr>{t_}</table></div>
<div class="why">Example: "{e(rows_[1]["text"] if len(rows_) > 1 else rows_[0]["text"])}". *Correct = out-of-sample hit rate 2023-26 (fitted on 2019-22). Use: a put sold below the "not below" level stayed out-of-the-money ~95% of the time.</div></article>''')
        sp_ = [p for p in pr if p.get("kind") == "stock"]
        if sp_:
            by = {}
            for p in sp_: by.setdefault(p["und"], {})[p["side"]] = p
            t2 = "".join(f'<tr><td style="text-align:left">{e(k)}</td><td>{d_["down"]["close"]:,.1f}</td><td>{d_["down"]["level"]:,.1f} ({d_["down"]["pct"]:+.1f}%)</td><td>{d_["up"]["level"]:,.1f} ({d_["up"]["pct"]:+.1f}%)</td><td>{min(d_["down"]["hit_2023_26"], d_["up"]["hit_2023_26"]):.0f}%</td></tr>' for k, d_ in sorted(by.items()) if "down" in d_ and "up" in d_)
            o.append(f'''<article class="card" style="grid-column:1/-1"><div class="top"><div class="prob"><b>95%</b><span>30 STOCKS<br>next 7 sessions</span></div><span class="pill buy">PREDICTION</span></div>
<div style="overflow-x:auto;max-height:420px"><table style="width:100%;font-size:.82rem;border-collapse:collapse"><tr><th style="text-align:left">Stock</th><th>Close</th><th>Will NOT fall below</th><th>Will NOT rise above</th><th>Correct 2023-26 (lower side)</th></tr>{t2}</table></div>
<div class="why">Median out-of-sample hit rate across the 30 stocks: ~96% (worst stock ~93%). Fitted 2019-22 per stock, checked 2023-26.</div></article>''')
        o.append("</div>")
    # ---- today's ideas: one card per stock
    price_time = (pd.Timestamp(rep["run_at"]) + pd.Timedelta(hours=5, minutes=30)).strftime("%d %b, %I:%M %p")
    o.append('<div><h2>Today\'s stock option ideas (risk-reward 1:2)</h2><p class="sub">Only patterns that stayed profitable with a real stop-loss, in 2016-24 AND Jul-2024 onward. Same-day target+stop counted as a loss.</p></div>')
    rows = [h for h in (ps.get("firing") or []) if h.get("rr_plan")]
    if not rows: o.append('<div class="empty">No 1:2 stock setup today. Check again near 3:15 PM or after the close.</div>')
    else:
        best = {}
        for h in rows:
            k = h["stock"]; sc = min(h["rr_plan"]["ev_dev"], h["rr_plan"]["ev_rec"])
            if k not in best or sc > best[k][0]: best[k] = (sc, h)
        cards_ = []
        for sc, h in sorted(best.values(), key=lambda x: -x[0]):
            p = h["rr_plan"]; win = min(p["win_dev"], p["win_rec"]); live_ = str(h.get("timing", "")).startswith("LIVE"); stale = str(h.get("timing", "")).startswith("STALE")
            cards_.append(f'''<article class="card" id="{_cid("S-" + h["stock"])}"><div class="top"><div class="prob"><b>{win:.0f}%</b><span>chance: +{p["target_pct"]}% before -{p["stop_pct"]}%<br>risk-reward {p["rr"]}</span></div>{'<span class="pill wait">OLD - DO NOT BUY</span>' if stale else '<span class="pill buy">BUY CALL</span>'}</div>
<div class="title">{e(h["stock"])} {h["strike"]:,.0f} CE <small>· expiry {pd.Timestamp(h["expiry"]).strftime("%d %b %Y")}</small></div>
<div class="grid"><div><div class="k">Buy at</div><div class="v">{p2(p["buy"])}</div></div><div><div class="k">Sell at (target)</div><div class="v pos">{p2(p["sell_at"])} <small>(+{p["target_pct"]}%)</small></div></div>
<div><div class="k">Stop-loss</div><div class="v neg">{p2(p["stop_at"])} <small>(-{p["stop_pct"]}%)</small></div></div><div><div class="k">Hold till</div><div class="v">{pd.Timestamp(p["hold_till"]).strftime("%d %b %Y")}</div></div>
<div><div class="k">Profit at target</div><div class="v pos">{rs(p["profit_rs_per_lot"])} / lot</div></div><div><div class="k">Loss at stop</div><div class="v neg">{rs(p["loss_rs_per_lot"])} / lot</div></div>
<div><div class="k">Avg result (history)</div><div class="v pos">{p["ev_dev"]:+.1f}% / {p["ev_rec"]:+.1f}% per trade</div></div><div><div class="k">Lot size</div><div class="v">{int(h["lot"])}</div></div></div>
<div class="why">📅 Signal on <b>{pd.Timestamp(h["date"]).strftime("%d %b")}</b>{" (LIVE candle - confirm at 3:15-3:25 PM)" if live_ else " close → buy next session"} · price as of <b>{price_time}</b> IST{' · <b class="neg">old signal - do not chase</b>' if stale else ''}</div>
<div class="why">Why: {e(WHY.get(h["pattern"], h["pattern"]))} · past trades {p["n_dev"] + p["n_rec"]:,} · wins 2016-24 {p["win_dev"]:.0f}%, 2024-26 {p["win_rec"]:.0f}%</div></article>''')
        o.append('<div class="cards">' + "".join(cards_) + "</div>")
    # ---- big setups (index)
    for grp, ttl, sub, fam in [("rare", "RARE EVENTS", "Once-in-a-while setups with 88-100% history and large reward : risk. Long-dated calls; prices modelled from India VIX. Wait for the trigger, then hold to expiry.", ("--fl", "--fl-bg")),
                               ("other", "OTHER NIFTY SETUPS", "Tested setups that are not rare events and do not meet the SELL-80 / BUY-80 bar.", ("--fx", "--fx-bg"))]:
      sel = [x for x in rb["rules"] if x["scope"] == "INDEX" and x["id"] not in ("I7", "I8", "I9", "I10") and bool(x.get("rare")) == (grp == "rare")]
      o.append(f'<div class="fam" style="--fc:var({fam[0]});--fbg:var({fam[1]})"><div class="famhead"><span class="famchip">{ttl}</span><p>{sub}</p></div><div class="cards">')
      for r in sorted(sel, key=lambda x: _rank(x["id"])):
        c = r.get("contract") if isinstance(r.get("contract"), dict) and not r["contract"].get("error") else None
        status = ("buy", "BUY NOW") if r["active"] else (("na", "NOT AVAILABLE") if r.get("evidence_label") == "INSUFFICIENT DATA" else ("wait", "WAITING"))
        pnum = {"I1": "100%", "I2": "90%", "I3": "92%", "I4": "88%", "I5": "77%", "I6": "47%", "I12": "96%", "I13": "94%"}.get(r["id"], "")
        bar = ""
        if r["id"] == "I1" and cw.get("vix"): bar = f'<div><div class="k">VIX {cw["vix"]} of 30 needed</div><div class="bar"><i style="width:{min(100, cw["vix"] / 30 * 100):.0f}%"></i></div></div>'
        o.append(f'''<article class="card" id="{_cid(r["id"])}"><div class="top"><div class="prob"><b>{pnum}</b><span>history<br>{e(r["n"])}</span></div><span class="pill {status[0]}">{status[1]}</span></div>
<div class="title">{e(r["name"])}</div>{star_html(r["id"])}{bar}
<div class="grid"><div><div class="k">Buy</div><div class="v">{e(r["buy"])}</div></div><div><div class="k">When</div><div class="v">{e(r["trigger"])}</div></div>
<div><div class="k">Stop-loss</div><div class="v">{e(r["stop"].split(" - ")[0])}</div></div><div><div class="k">Hold</div><div class="v">{e(r["hold"])}</div></div>
<div><div class="k">Max profit</div><div class="v pos">{e(r["max_profit"].split(" (")[0])}</div></div><div><div class="k">Max loss</div><div class="v neg">{e(r["max_loss"].split(";")[0])}</div></div></div>
{f'<div class="why">Contract if it fires: <b>{e(c.get("contract"))}</b> · ask {p2(c.get("ask"))} · {rs(c.get("cost_per_lot"))}/lot</div>' if c else ''}
{f'<div class="tags"><span class="tag">How often: <b>{e(r["freq"])}</b></span><span class="tag">{e(r["probability"][:150])}</span></div>' if r.get("rare") else ''}{truth_box("BUY-80") if r["id"] in ("I2", "I3", "I4", "I12", "I13") else truth_box(r["id"]) if r["id"] in ("I1", "I5", "I6") else ""}
<div class="why">Today: {e(r["today"])}</div></article>''')
      o.append("</div></div>")
    # ---- 2-star stock swing (audited)
    sw = ((rep.get("swing") or {}).get("value") or {}).get("swing", [])
    if sw:
        o.append('<div class="fam" style="--fc:var(--fx);--fbg:var(--fx-bg)"><div class="famhead"><span class="famchip">STOCK SWING</span><p>2-star stock rules from the 20-year research that passed a 5-check audit (recount, double costs + next-day entry, beats any-day entry, 20+ trades over 8+ years, tradable). History only.</p></div><div class="cards">')
        for x in sw:
            pcls = "buy" if x["status"] == "FIRES" else "wait"
            o.append(f'''<article class="card" id="{_cid(x["id"])}"><div class="top"><div class="prob"><b>{min(x["win_a"], x["win_b"]):.0f}%</b><span>trades won<br>R:R {e(x["rr"])}</span></div><span class="pill {pcls}">{"BUY NOW" if x["status"] == "FIRES" else "WAITING"}</span></div>
<div class="title">{e(x["id"])} <small>· {e(x["sym"])}</small></div>{star_html(x["id"])}
<div class="grid"><div><div class="k">When</div><div class="v">{e(x["pattern"])}</div></div><div><div class="k">Do</div><div class="v">Buy shares at the close, sell after {x["hold"]} sessions (no stop)</div></div>
<div><div class="k">Profit ÷ loss</div><div class="v pos">{e(x["pf"])}</div></div><div><div class="k">Worst trade</div><div class="v neg">{e(x["worst"])}</div></div></div>
<div class="tags"><span class="tag">2006-15: <b>{x["win_a"]:.1f}%</b></span><span class="tag">2016-26: <b>{x["win_b"]:.1f}%</b></span><span class="tag">{x["trades"]} trades</span><span class="tag">avg {e(x["avg"])}</span></div>
<div class="why" style="color:var(--g)"><b>✓ Audit passed:</b> {e(x["audit"])}</div>{truth_box(x["id"])}
<div class="why">Today: {e(x["today"])}</div></article>''')
        o.append("</div></div>")
    # ---- forex
    fx = (rep.get("forex") or {}).get("value") or {}
    o.append(truth_box("FOREX"))
    o.append('<div><h2>Forex (11 pairs)</h2><p class="sub">Tested on 22 years of daily data (2004-2026). Risk-reward 1:1 and 1:2. 99% was not found with RR 1:1 or better.</p></div><div class="cards">')
    if fx.get("firing"):
        for f in fx["firing"]:
            o.append(f'''<article class="card" id="{_cid("FX-" + f["pair"])}"><div class="top"><div class="prob"><b>{f["prob"]:.0f}%</b><span>target before stop<br>RR {f["rr"]}</span></div><span class="pill {'buy' if f['side'] == 'BUY' else 'wait'}">{f["side"]}</span></div>
<div class="title">{e(f["pair"])} <small>· rule {e(f["rule"])}</small></div>
<div class="grid"><div><div class="k">Entry</div><div class="v">{f["entry"]}</div></div><div><div class="k">Target</div><div class="v pos">{f["target"]}</div></div>
<div><div class="k">Stop-loss</div><div class="v neg">{f["stop"]}</div></div><div><div class="k">Hold till</div><div class="v">{pd.Timestamp(f["hold_till"]).strftime("%d %b %Y")}</div></div>
<div><div class="k">Avg result</div><div class="v pos">+{f["avg_atr"]} ATR / trade</div></div><div><div class="k">1 ATR</div><div class="v">{f["atr"]}</div></div></div>
<div class="why">Signal on {pd.Timestamp(f["date"]).strftime("%d %b")} close · RSI(2) {f["rsi2"]}</div></article>''')
    else:
        w = ", ".join(f'{x["pair"]} {x["rsi2"]}' for x in fx.get("watch", []) if x["above_200dma"])
        o.append(f'<div class="empty">No forex signal today. BUY rule needs RSI(2) below 5 on a pair above its 200-DMA. Above 200-DMA now (RSI2): {e(w) or "none"}.</div>')
    o.append("</div>")
    o.append('''<div><h2>Tested ideas that lost money in history (not used)</h2></div><div class="cards"><article class="card"><ul style="margin:0;padding-left:18px;display:grid;gap:8px;font-size:.9rem">
<li><b>+0.80 on BANKNIFTY (buy CALL)</b>: -0.6% avg, 5/11 years. <b>+0.80 on stocks</b>: buy CALL +3.8%/trade and sell PUT +3.8% before costs; stock option spreads (~2-3%) eat most of it - not used.</li>
<li><b>Bearish mirror</b> (Nifty falls 0.8%+ → buy PUT): profitable in only 5 of 11 years, average +1 to +3%. Not reliable.</li>
<li><b>90% with reward 5× risk</b>: not found. Best was 57% (and that needs a 5% option stop). With no edge the math gives ~17%.</li>
<li><b>Strategies that fail 95%+</b>: buying a far out-of-the-money weekly option and holding it to expiry (fails 96-98%). Its opposite is shown above (sell the put): ~95% wins but a very large loss in a crash week.</li>
<li><b>Indicators (RSI, MACD, candles) for direction</b>: none fail 95%; all are near 50%, so the opposite is also ~50%.</li>
<li><b>Forex 99%</b>: found (99.2%, 2004-2026) only with target 0.05 ATR and stop 20 ATR (risk 400× reward). It loses money on average after the spread.</li></ul></article></div>''')
    o.append('<p class="foot">Probability = how often this worked in past NSE data. It is not a promise. Max loss on a bought option is the money you paid. Paper-trade before using real money. Full details: Rulebook tab.</p></section>')
    return "\n".join(o)
