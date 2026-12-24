"""Compact list of tradable signals for the phone order app (Cloudflare Worker). Written to system/output/signals.json by run.py
and uploaded to the app's storage by cloud_run.sh. Each item carries the Upstox instrument key so the app can place the order."""
import json, os, pandas as pd

def _num(x):
    try: return None if x is None or x != x else float(x)
    except Exception: return None

def build(rep):
    out = []; rb = (rep.get("rulebook") or {}).get("value") or {}; s8 = (rep.get("s80b80") or {}).get("value") or {}
    R = {r["id"]: r for r in rb.get("rules", [])}
    def add(**k):
        if k.get("instrument_key"): out.append(k)
    # +0.80 family
    for rid, side, tgt, stp, fam in [("I7", "BUY", 0.40, -0.20, "INDEX-OPT"), ("I8", "SELL", -0.20, 0.60, "INDEX-OPT"), ("I9", "SELL", -0.20, 0.60, "INDEX-OPT")]:
        r = R.get(rid); c = (r or {}).get("contract") or {}
        if not r or c.get("error"): continue
        add(id=rid, name=r["name"], family=fam, status="FIRES" if r["active"] else "WAITING", side=side, symbol=c.get("contract"), instrument_key=c.get("instrument_key"), lot=c.get("lot"),
            price=_num(c.get("entry")), target=_num(c.get("target_price")), stop=_num(c.get("stop_price")), hold_till=c.get("hold_till"), product="D",
            prob=f"{r.get('prob_pct')}% · avg {r.get('avg_pct'):+.1f}%/trade", today=r.get("today"))
    # SELL-80 (index and stock contracts) and BUY-80
    def _monthly_rr(x):
        stop_txt = "per trade with the stop: risk about 2x the premium to keep 1x"
        if x["rr"] == "no loss":
            return f'history: no losing trade in {x["trades"]} trades (few trades); {stop_txt}'
        try: v = float(x["rr"].split(":")[0])
        except ValueError: v = None
        if v is not None and v < 1:
            return f'history: the average loss was BIGGER than the average win (avg win : avg loss {x["rr"]}; worst {x["worst"]}); {stop_txt}'
        return f'history: the average win was {x["rr"].split(":")[0].strip()} times the average loss (avg win : avg loss {x["rr"]}); {stop_txt}'
    for x in s8.get("sell80", []):
        cs = [x["contract"]] if isinstance(x.get("contract"), dict) else []
        cs += [k for k in x.get("contracts", []) or [] if isinstance(k, dict)]
        for c in cs:
            if c.get("error"): continue
            add(id=x["id"], name=f'{x["id"]} · {x["when"]}', family="SELL-80", status=x.get("status"), side="SELL", symbol=c.get("contract"), instrument_key=c.get("instrument_key"), lot=c.get("lot"),
                price=_num(c.get("sell_at")), target=0.0, stop=_num(c.get("stop_at")) if c.get("stop_at") else None, hold_till="expiry", product="D", prob=f'{min(x["win_a"], x["win_b"]):.0f}%+ won · avg win : avg loss {x["rr"]}', today=x.get("today"))
    for x in s8.get("buy80", []):
        c = x.get("contract") or {}
        if isinstance(c, dict) and not c.get("error"):
            add(id=x["id"], name=f'{x["id"]} · {x["when"]}', family="BUY-80", status=x.get("status"), side="BUY", symbol=c.get("contract"), instrument_key=c.get("instrument_key"), lot=c.get("lot"),
                price=_num(c.get("ask")), target=None, stop=None, hold_till="expiry", product="D", prob=f'{min(x["win_a"], x["win_b"]):.0f}%+ won · avg win : avg loss {x["rr"]}', today=x.get("today"))
    # rare events and lost strategy
    for rid in ("I1", "I3", "I4", "I12", "I13", "I10"):
        r = R.get(rid); c = (r or {}).get("contract") or {}
        if not r or not isinstance(c, dict) or c.get("error"): continue
        side = "SELL" if rid == "I10" else "BUY"
        add(id=rid, name=r["name"], family="CRASH-BUY" if r.get("rare") else "REV-SIG", status="FIRES" if r["active"] else "WAITING", side=side, symbol=c.get("contract"), instrument_key=c.get("instrument_key"),
            lot=c.get("lot"), price=_num(c.get("entry") if side == "SELL" else c.get("ask")), target=None, stop=None, hold_till="expiry", product="D", prob=(r.get("probability") or "")[:120], today=r.get("today"))
    # 2-star stock swing (H-46 audited)
    for x in ((rep.get("swing") or {}).get("value") or {}).get("swing", []):
        if x.get("instrument_key"):
            add(id=x["id"], name=f'{x["id"]} · {x["sym"]}: {x["pattern"]}', family="SWING", status=x["status"], side="BUY", symbol=f'{x["sym"]} EQ', instrument_key=x["instrument_key"], lot=x["lot"],
                price=_num(x.get("ltp") or x.get("close")), target=None, stop=None, hold_till=x["hold_till"], product="D", prob=f'{min(x["win_a"], x["win_b"]):.0f}% won · R:R {x["rr"]}', today=x.get("today"))
    # stock 1:2 plans
    for h in ((rep.get("pattern_scanner") or {}).get("value") or {}).get("firing", []):
        p = h.get("rr_plan")
        if not p or str(h.get("timing", "")).startswith("STALE"): continue
        add(id=f'S-{h["stock"]}', name=f'{h["stock"]} 1:2 call · {h["pattern"]}', family="STOCK 1:2", status="FIRES", side="BUY", symbol=h.get("contract"), instrument_key=h.get("instrument_key"), lot=h.get("lot"),
            price=_num(p["buy"]), target=_num(p["sell_at"]), stop=_num(p["stop_at"]), hold_till=p.get("hold_till"), product="D", prob=f'{min(p["win_dev"], p["win_rec"]):.0f}% hit the target; avg {min(p["ev_dev"], p["ev_rec"]):+.1f}% per trade (the rest exit at the time limit, so the 1:2 breakeven of 33% does not apply)', today=h.get("timing"))
    try: TR = json.load(open(__import__("common").ROOT + "research/results/results_h39_truth.json"))
    except Exception: TR = {}
    def key(o):
        i = o["id"]
        if i.startswith("SELL-80"): return i
        if i.startswith("BUY-80") or i in ("I2", "I3", "I4", "I12", "I13"): return "BUY-80"
        if i == "I10": return "LOST-NIFTY"
        if i.startswith("SWING"): return i
        if i.startswith("S-"): return "STOCK-1:2"
        return i
    for o in out:
        t = TR.get(key(o)) or {}
        _raw_ev = "INSUFFICIENT" if o["id"] in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8") else t.get("status", "NOT AUDITED")
        o["evidence"] = {"CONDITIONAL": "NEEDS CONDITION", "REJECTED": "HIGH CRASH RISK", "INSUFFICIENT": "TOO FEW TRADES"}.get(_raw_ev, _raw_ev)
        bits = []
        if t.get("slippage"): bits.append(f"win {t['rule']['win_pct']}% at the close price, {t['slippage']['1.0']['win_pct']}% if you sell Rs 1 lower")
        if t.get("crash_stress_rs"): bits.append(f"crash stress about Rs {-t['crash_stress_rs']:,}/lot")
        if t.get("win_if_fills_worse"): bits.append(f"avg {t['win_if_fills_worse']['2%']['avg_pct']:+.1f}% per trade if fills are 2% worse")
        if key(o) == "BUY-80": bits.append("model prices - long-dated options are not in our NSE data")
        o["truth"] = "; ".join(bits)
    seen, uniq = set(), []
    for o in out:
        k = (o["id"], o["instrument_key"])
        if k not in seen: seen.add(k); uniq.append(o)
    # every strategy, even with no orderable contract right now (so nothing looks removed on the phone)
    have = {o["id"] for o in uniq}; allr = []
    H50 = {}
    try:
        _j = json.load(open(__import__("common").ROOT + "research/results/results_h50.json"))
        for r_ in _j["rows"] + _j.get("stock_rows", []): H50[(r_["rule"], r_["stop"])] = r_
    except Exception: pass
    def info(i, name, fam, status, prob, today):
        t = TR.get(key({"id": i})) or TR.get(i) or {}
        import re as _re
        m_ = _re.search(r"(\d+(?:\.\d+)?)%", prob or ""); f_ = _re.search(r"(\d+)/(\d+)", prob or "")
        win = float(m_.group(1)) if m_ else (round(100 * int(f_.group(1)) / int(f_.group(2)), 1) if f_ and int(f_.group(2)) else None)
        ev = t.get("status", "NOT AUDITED"); tr = list(t.get("reasons") or [])
        if (PLAN.get(i) or {}).get("audit"): tr = ["AUDIT PASSED: " + PLAN[i]["audit"]] + tr
        if i in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8") and status != "NOT TRADABLE":
            ev = "INSUFFICIENT"; tr = ["MONTHLY BANKNIFTY version with a +200% stop-loss (H-50, 3-Dec-2026): weekly BANKNIFTY options ended in Nov-2024",
                                       "few trades in history (6-27 per period) - treat as testing until the paper record grows",
                                       "a stop-loss cannot protect against a gap at the open: a crash day can fill far beyond the stop"]
        if ev == "REJECTED":
            h1_ = H50.get((i, "+100%")); h2_ = H50.get((i, "+200%"))
            if h1_ and h2_: tr = ["PASSED HISTORY without a stop. A stop-loss was tested (H-50, 3-Dec-2026): with a +100% / +200% stop the history falls to {} / {} star - normal swings hit the stop and turn winners into losers. A stop also cannot protect a gap at the open.".format(h1_["stars"], h2_["stars"])] + tr
        tr = [x_.replace("REAL-MONEY RISK CHECK FAILED:", "CRASH RISK ABOVE THE Rs 25,000 BUDGET:") for x_ in tr]
        if status == "NOT TRADABLE":
            ev = "NOT TRADABLE"
            tr = ["NSE lists BANKNIFTY options only about 10 months ahead, so a 3.4-year BANKNIFTY call does not exist; shown for history only"] if i == "I13" else ["NSE stopped BANKNIFTY weekly options (Nov 2024); shown for history only - cannot be traded now"]
        try:                                   # CLAUDE.md rule 2: guard.check() for every method (id and family); a blocked one is shown, never traded
            import sys as _sys; _sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../research/code")); import guard as _guard
            _guard.check(i); _guard.check(str(fam))
            _mm = (json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "method_map.json")))["cards"].get(i) or {})   # 6-Dec-2026 mapping
            if _mm.get("match") == "exact" and _mm.get("nearest_blocked"): _guard.check(_mm["nearest_blocked"])
        except PermissionError as _e: ev = "NOT TRADABLE"; status = "NOT TRADABLE"; tr = ["BLOCKED by the method guard: " + str(_e)[:200]] + list(tr)
        except Exception: pass
        _EV_MAP = {"CONDITIONAL": "NEEDS CONDITION", "REJECTED": "HIGH CRASH RISK", "INSUFFICIENT": "TOO FEW TRADES"}
        ev = _EV_MAP.get(ev, ev)
        allr.append(dict(id=i, name=name, family=fam, status=status or "WAITING", prob=prob, today=today, win=win, evidence=ev, testing=i in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8"),
                         truth=tr, never=list(t.get("not_tested") or []), has_order=i in have, plan=_with_rr(PLAN.get(i, {}), win), rating=STARS.get(i)))
    try: STARS = json.load(open(__import__("common").ROOT + "research/results/results_h42_stars.json"))["strategies"]
    except Exception: STARS = {}
    try: R40 = json.load(open(__import__("common").ROOT + "research/results/results_h40_round4.json"))
    except Exception: R40 = {}
    PLAN = {}
    def _with_rr(p, win):      # every card shows risk : reward up front (auditor 6-Dec-2026); buy-and-hold options have a capped risk and no fixed target
        if not p or p.get("rr"): return p
        if "premium" in str(p.get("max_loss", "")).lower() and str(p.get("target", "")).lower().startswith("none"):
            return dict(p, rr="risk = the premium paid (capped) : reward = open, no fixed target" + (" - history win {:.0f}%".format(win) if win is not None else ""))
        return p
    for rid, r in R.items():
        if r.get("target") or r.get("stop"):
            PLAN[rid] = dict(do=(r.get("buy") or "")[:110], target=(r.get("target") or "")[:80], stop=(r.get("stop") or "")[:220], hold=(r.get("hold") or "")[:60],
                             max_profit=(r.get("max_profit") or "")[:80], max_loss=(r.get("max_loss") or "")[:90])
    PLAN.setdefault("I7", {})["rr"] = "risk 1 : reward 2 (-20% / +40% of premium)"
    for rid in ("I8", "I9"): PLAN.setdefault(rid, {})["rr"] = "risk 3 : reward 1 (+60% / -20% of premium) - high win rate pays for it"
    for x in s8.get("sell80", []):
        b = (R40.get(x["id"]) or {}).get("B") or {}; tr_ = TR.get(x["id"]) or {}
        if x.get("monthly"):
            PLAN[x["id"]] = dict(do=f'{x["side"]} {x["otm"]}% below price, {x["sessions"]} sessions before the MONTHLY BANKNIFTY expiry, at the close',
                                 target="keep the full premium (hold to expiry)", stop="buy back if the put trades at 3x the premium you received (+200%)", hold="until expiry",
                                 rr=_monthly_rr(x), max_loss="about 2x the premium at the stop; a gap at the open can fill worse",
                                 worst_final=x["worst"], audit=x.get("audit", ""))
            continue
        h1 = H50.get((x["id"], "+100%")); h2 = H50.get((x["id"], "+200%"))
        PLAN[x["id"]] = dict(do=f'{x["side"]} {x["otm"]}% below price, {x["sessions"]} sessions before {"weekly" if x["und"] != "STOCKS" else "monthly"} expiry, at the close',
                             target="keep the full premium (hold to expiry)", stop=("none - a stop-loss was tested (H-50): with a +100% / +200% stop the history falls to {} star / {} star (normal swings hit the stop and turn winners into losers)".format(h1["stars"], h2["stars"]) if h1 and h2 else "none (stops were tested and hurt results)"), hold="until expiry",
                             rr=f'avg win {x["avg_win"]} : avg loss {x["avg_loss"]} ({x["rr"]})', max_loss="UNLIMITED in theory (naked short put)",
                             worst_final=x["worst"], worst_open=(f'−₹{-b["worst_intraday_loss_rs"]:,}/lot while open (entered {b["worst_trade_entry"]})' if b else ""),
                             crash=(f'−₹{-tr_["crash_stress_rs"]:,}/lot in a worst-case crash' if tr_.get("crash_stress_rs") else ""))
    for x in s8.get("buy80", []):
        PLAN[x["id"]] = dict(do=x.get("buy", ""), target="none - hold to expiry", stop="none", hold=f'about {x.get("days")} days', rr=f'avg win {x["avg_win"]} : avg loss {x["avg_loss"]} ({x["rr"]})',
                             max_loss="the full premium paid", worst_final=x.get("worst", ""), audit=x.get("audit", ""))
    for x in ((rep.get("swing") or {}).get("value") or {}).get("swing", []):
        PLAN[x["id"]] = dict(do=x["buy"], target="none - sell after %d sessions" % x["hold"], stop="none (tested without a stop)", hold=f'{x["hold"]} sessions', rr=f'{x["rr"]} (profit/loss {x["pf"]})',
                             max_loss="what the stock falls in %d sessions (worst so far %s)" % (x["hold"], x["worst"]), worst_final=x["worst"], audit=x.get("audit", ""))
    famof = {"I1": "CRASH-BUY", "I2": "CRASH-BUY", "I3": "CRASH-BUY", "I4": "CRASH-BUY", "I12": "CRASH-BUY", "I13": "CRASH-BUY", "I7": "INDEX-OPT", "I8": "INDEX-OPT", "I9": "INDEX-OPT", "I10": "REV-SIG", "I11": "REV-SIG", "I5": "OTHER", "I6": "OTHER"}
    for rid in ["I7", "I8", "I9", "I1", "I2", "I3", "I4", "I12", "I13", "I10", "I11", "I5", "I6"]:
        r = R.get(rid)
        if r: info(rid, r["name"], famof[rid], "FIRES" if r.get("active") else ("NOT TRADABLE" if r.get("tradable") is False else ("NOT AVAILABLE" if r.get("available") is False else "WAITING")), (r.get("probability") or "")[:140], r.get("today"))
    for x in s8.get("sell80", []) + s8.get("buy80", []):
        info(x["id"], f'{x["id"]} · {x["when"]}', "SELL-80" if x["id"].startswith("SELL") else "BUY-80", x.get("status"), f'{min(x["win_a"], x["win_b"]):.0f}%+ won · avg win : avg loss {x["rr"]} · {x.get("trades", "")} trades', x.get("today"))
    for x in ((rep.get("swing") or {}).get("value") or {}).get("swing", []):
        info(x["id"], f'{x["id"]} · {x["sym"]}: {x["pattern"]}', "SWING", x["status"], f'{min(x["win_a"], x["win_b"]):.0f}% won · R:R {x["rr"]} · {x["trades"]} trades', x.get("today"))
    import min_profit      # 10-Dec-2026 user rule; 24-Dec-2026: star-based minimum + current trade profit
    _stars_map = {a["id"]: (a.get("rating") or {}).get("stars") for a in allr}
    _ep = {}
    for o in uniq:
        o["exp_profit"] = min_profit.expected(o["id"], o.get("side"), o.get("price"), o.get("lot"), o.get("lot"), o.get("name"), o.get("symbol"), target=o.get("target"), stop=o.get("stop"), stars=_stars_map.get(o["id"])); _ep.setdefault(o["id"], o["exp_profit"])
    for a in allr:
        if a["id"] in _ep: a["exp_profit"] = _ep[a["id"]]
    m1 = rep.get("module1_market", {})
    # Historical Rule Book: advisory signals from 15yr data (NEVER blocks trades)
    _hrb_cfg = __import__("common").CFG.get("historical_rule_book", {})
    _hrb_rules = _hrb_cfg.get("rules", [])
    _hrb_active = []
    if _hrb_rules:
        import pandas as _pd2, numpy as _np2
        _now = _pd2.Timestamp.now(tz="Asia/Kolkata")
        _today_dow = _now.dayofweek  # 0=Mon
        _today_month = _now.month
        _today_dom = _now.day
        _vix_val = _num(s8.get("vix"))
        # Load NIFTY for 200 DMA & range checks
        try:
            _nf = _pd2.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "NIFTY.csv"), parse_dates=["t"])
            _nf_last = float(_nf.iloc[-1]["c"])
            _nf_sma200 = float(_nf["c"].rolling(200).mean().iloc[-1]) if len(_nf) >= 200 else None
            _nf_prev_range = float((_nf.iloc[-1]["h"] - _nf.iloc[-1]["l"]) / _nf.iloc[-1]["c"] * 100) if len(_nf) > 1 else 0
            _nf_ret = float(_nf["c"].pct_change().iloc[-1]) if len(_nf) > 1 else 0
            _nf_consec_down = 0
            for _i in range(1, min(10, len(_nf))):
                if float(_nf["c"].pct_change().iloc[-_i]) < 0: _nf_consec_down += 1
                else: break
            _vix_chg = None
            try:
                _vf = _pd2.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "VIX.csv"), parse_dates=["t"])
                if len(_vf) >= 2: _vix_chg = float((_vf.iloc[-1]["c"] - _vf.iloc[-2]["c"]) / _vf.iloc[-2]["c"] * 100)
                # realized vol for overpricing check
                _nf_ret_series = _nf["c"].pct_change().dropna()
                _real_vol = float(_nf_ret_series.tail(20).std() * _np2.sqrt(252) * 100) if len(_nf_ret_series) >= 20 else None
            except Exception: _vix_chg = None; _real_vol = None
            # Expiry check: last Thursday of month
            _this_month_thu = _nf[(_nf["t"].dt.month == _today_month) & (_nf["t"].dt.year == _now.year) & (_nf["t"].dt.dayofweek == 3)]
            _is_expiry_minus1 = False
            if len(_this_month_thu) > 0:
                _last_thu = _this_month_thu.iloc[-1]["t"]
                _is_expiry_minus1 = (_last_thu.date() - _now.date()).days == 1
        except Exception:
            _nf_last = None; _nf_sma200 = None; _nf_prev_range = 0; _nf_ret = 0; _nf_consec_down = 0; _vix_chg = None; _real_vol = None; _is_expiry_minus1 = False
        for _rule in _hrb_rules:
            _rid = _rule["id"]; _firing = False; _signal = None
            if _rid == "HRB-01" and _nf_sma200 is not None:
                _firing = _nf_last is not None and _nf_last < _nf_sma200
                _signal = _rule["signal_when_failing"] if _firing else None
            elif _rid == "HRB-02" and _vix_val is not None and _real_vol is not None:
                _firing = _vix_val < _real_vol
                _signal = _rule["signal_when_failing"] if _firing else f"VIX overpricing active: VIX {_vix_val:.1f} vs realized {_real_vol:.1f} (+{_vix_val - _real_vol:.1f}pp edge)"
            elif _rid == "HRB-03" and _nf_ret != 0:
                _firing = _nf_ret < -0.03
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-04" and _vix_val is not None:
                _firing = _vix_val > 30
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-05":
                _firing = _today_month in (1, 2)
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-06":
                _firing = _today_month in (7, 8, 11, 12)
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-07":
                _firing = _today_dom <= 3 and _today_dow < 5  # first 3 calendar days (covers 1st trading day)
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-08":
                _firing = _today_dow == 2
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-09":
                _firing = _today_dow == 0
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-10":
                _firing = _is_expiry_minus1
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-11":
                _firing = _nf_prev_range > 2.5
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-12" and _vix_chg is not None:
                _firing = _vix_chg > 10
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-13":
                _firing = _nf_consec_down >= 4
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-14":
                _firing = _today_month == 2 and _today_dom <= 3 and _today_dow < 5
                _signal = _rule.get("signal_when_passing") if _firing else None
            elif _rid == "HRB-15" and _vix_val is not None:
                _firing = _vix_val > 23
                _signal = _rule.get("signal_when_passing") if _firing else None
            if _signal:
                _hrb_active.append({"id": _rid, "name": _rule["name"], "signal": _signal, "edge": _rule["edge"], "applies_to": _rule["applies_to"], "action": "advisory"})
    # Novel Patterns: independent strategy signals from 13yr data (NP-1 to NP-7)
    _np_cfg = __import__("common").CFG.get("novel_patterns", {})
    _np_patterns = _np_cfg.get("patterns", [])
    _np_active = []
    if _np_patterns and _nf_last is not None:
        try:
            _nf_ret_series = _nf["c"].pct_change().dropna()
            _rsi_gains = _nf_ret_series.clip(lower=0).rolling(14).mean()
            _rsi_losses = _nf_ret_series.clip(upper=0).abs().rolling(14).mean()
            _rsi14 = float(100 - 100 / (1 + _rsi_gains.iloc[-1] / _rsi_losses.iloc[-1])) if _rsi_losses.iloc[-1] > 0 else 50
            _atr_series = ((_nf["h"] - _nf["l"]) / _nf["c"] * 100).rolling(14).mean()
            _atr_now = float(_atr_series.iloc[-1])
            _atr_90 = float(_atr_series.quantile(0.9))
            _range_now = float((_nf.iloc[-1]["h"] - _nf.iloc[-1]["l"]) / _nf.iloc[-1]["c"] * 100)
            _range_95 = float(((_nf["h"] - _nf["l"]) / _nf["c"] * 100).quantile(0.95))
            _nf_close_up = float(_nf["c"].pct_change().iloc[-1]) > 0 if len(_nf) > 1 else False
            _vix5d_chg = None
            try:
                if len(_vf) >= 6:
                    _vix5d_chg = float((_vf.iloc[-1]["c"] - _vf.iloc[-6]["c"]) / _vf.iloc[-6]["c"] * 100)
            except Exception: pass
            for _pat in _np_patterns:
                _pid = _pat["id"]; _firing = False
                if _pid == "NP-1":
                    _firing = 30 <= _rsi14 < 40
                elif _pid == "NP-2" and _vix_val is not None and _real_vol is not None:
                    _firing = (_vix_val - _real_vol) > 8
                elif _pid == "NP-3":
                    _firing = _range_now >= _range_95 and _nf_close_up
                elif _pid == "NP-4" and _vix5d_chg is not None:
                    _firing = _vix5d_chg < -15
                elif _pid == "NP-5":
                    _firing = 21 <= _today_dom <= 25
                elif _pid == "NP-6":
                    _firing = _atr_now >= _atr_90
                elif _pid == "NP-7":
                    _firing = (30 <= _rsi14 < 40) and (_vix_val is not None and _vix_val > 20)
                if _firing:
                    _np_active.append({"id": _pid, "name": _pat["name"], "type": _pat["type"], "edge": _pat["edge"], "note": _pat["note"], "condition": _pat["condition"], "action": "advisory"})
        except Exception:
            pass
    # H-67 magic filters: attach per-strategy advisory based on current VIX and BankNifty divergence
    _vix = _num(s8.get("vix")); _month = pd.Timestamp.now().month
    _nifty_chg = _num((m1.get("NIFTY") or {}).get("change_pct")); _bn_chg = _num((m1.get("BANKNIFTY") or {}).get("change_pct"))
    _bn_div = round(_bn_chg - _nifty_chg, 2) if _bn_chg is not None and _nifty_chg is not None else None
    _mcfg = __import__("common").CFG.get("magic_filters", {})
    for a in allr:
        fam = a.get("family", "")
        mf = None
        _aid = a.get("id", ""); _aname = a.get("name", "")
        if fam == "SELL-80" and _vix is not None and "SELL-80" in _mcfg:
            p = _mcfg["SELL-80"]["params"]
            ok = _vix >= p["vix_floor"] or (_month in p["seasonal_months"] and _vix >= p["seasonal_vix_floor"])
            mf = {"pass": ok, "rule": _mcfg["SELL-80"]["rule"], "vix": _vix, "effect": _mcfg["SELL-80"]["effect"]}
        elif fam == "INDEX-OPT" and "Sell-Put" in _aname and _bn_div is not None and "INDEX-OPT SELL-PUT" in _mcfg:
            p = _mcfg["INDEX-OPT SELL-PUT"]["params"]
            ok = _bn_div <= p["max_bn_divergence_pct"]
            mf = {"pass": ok, "rule": _mcfg["INDEX-OPT SELL-PUT"]["rule"], "bn_div": _bn_div, "effect": _mcfg["INDEX-OPT SELL-PUT"]["effect"]}
        elif fam == "INDEX-OPT" and "CALL" in _aname and _bn_div is not None and "INDEX-OPT CALL" in _mcfg:
            p = _mcfg["INDEX-OPT CALL"]["params"]
            ok = _bn_div <= p["max_bn_divergence_pct"]
            mf = {"pass": ok, "rule": _mcfg["INDEX-OPT CALL"]["rule"], "bn_div": _bn_div, "effect": _mcfg["INDEX-OPT CALL"]["effect"]}
        elif fam == "REV-SIG" and _vix is not None and "REV-SIG" in _mcfg:
            p = _mcfg["REV-SIG"]["params"]
            ok = _vix < p["nifty_vix_cap"]
            mf = {"pass": ok, "rule": _mcfg["REV-SIG"]["rule"], "vix": _vix, "effect": _mcfg["REV-SIG"]["effect"]}
        if mf: a["magic"] = mf
    # Portfolio Heat: count open trades by direction, flag if at limit
    _hcfg = __import__("common").CFG.get("portfolio_heat", {})
    _max_dir = _hcfg.get("max_same_direction_per_day", 2)
    _dir_map = _hcfg.get("directions", {})
    _fam_to_dir = {}
    for d, fams in _dir_map.items():
        for f in fams: _fam_to_dir[f] = d
    try:
        _ps = json.load(open(os.path.join(os.path.dirname(__file__), "output", "paper_state.json")))
        _open = _ps.get("open", [])
    except Exception: _open = []
    from collections import Counter
    _today = str(pd.Timestamp.now(tz="Asia/Kolkata").date())
    _today_dirs = Counter()
    for ot in _open:
        if str(ot.get("entry_date",""))[:10] == _today:
            ofam = ot.get("strategy_id","")
            for f, d in _fam_to_dir.items():
                if f in ofam: _today_dirs[d] += 1; break
    _heat = {"max_per_direction": _max_dir, "today": _today, "open_today_by_direction": dict(_today_dirs)}
    _heat["directions_at_limit"] = [d for d, c in _today_dirs.items() if c >= _max_dir]
    for a in allr:
        afam = a.get("family", "")
        adir = _fam_to_dir.get(afam)
        if adir and adir in _heat["directions_at_limit"]:
            a["heat_warn"] = True
            a["heat_reason"] = f"{adir} direction: {_today_dirs[adir]}/{_max_dir} today"
    for o in uniq:
        a_match = next((a for a in allr if a["id"] == o["id"]), None)
        if a_match and a_match.get("magic"): o["magic"] = a_match["magic"]
        if a_match and a_match.get("heat_warn"): o["heat_warn"] = True; o["heat_reason"] = a_match["heat_reason"]
    # Attach active rule book signals to each strategy (advisory only)
    for a in allr:
        afam = a.get("family", "")
        a_rules = []
        for _hrb in _hrb_active:
            if "ALL" in _hrb["applies_to"] or afam in _hrb["applies_to"]:
                a_rules.append({"id": _hrb["id"], "name": _hrb["name"], "signal": _hrb["signal"]})
        if a_rules: a["rule_book"] = a_rules
    for o in uniq:
        a_match = next((a for a in allr if a["id"] == o["id"]), None)
        if a_match and a_match.get("rule_book"): o["rule_book"] = a_match["rule_book"]
    # Conditional Patterns: multi-condition patterns from 17yr data (CP-1.0)
    _cp_cfg = __import__("common").CFG.get("conditional_patterns", {})
    _cp_active = []
    if _cp_cfg and _nf_last is not None:
        try:
            _sma50_val = float(_nf["c"].rolling(50).mean().iloc[-1]) if len(_nf) >= 50 else None
            _sma200_val = float(_nf["c"].rolling(200).mean().iloc[-1]) if len(_nf) >= 200 else None
            _ema9_val = float(_nf["c"].ewm(span=9).mean().iloc[-1])
            _ema21_val = float(_nf["c"].ewm(span=21).mean().iloc[-1])
            _nf_close = float(_nf.iloc[-1]["c"])
            _bb_std = float(_nf["c"].rolling(20).std().iloc[-1])
            _bb_sma = float(_nf["c"].rolling(20).mean().iloc[-1])
            _bb_pct = (_nf_close - (_bb_sma - 2*_bb_std)) / (4*_bb_std) if _bb_std > 0 else 0.5
            _macd_hist = float((_nf["c"].ewm(span=12).mean() - _nf["c"].ewm(span=26).mean()).iloc[-1] - (_nf["c"].ewm(span=12).mean() - _nf["c"].ewm(span=26).mean()).ewm(span=9).mean().iloc[-1])
            _prev_macd = float((_nf["c"].ewm(span=12).mean() - _nf["c"].ewm(span=26).mean()).iloc[-2] - (_nf["c"].ewm(span=12).mean() - _nf["c"].ewm(span=26).mean()).ewm(span=9).mean().iloc[-2]) if len(_nf) > 2 else 0
            _dist200 = ((_nf_close / _sma200_val) - 1) * 100 if _sma200_val else 0
            _atr_pctile = float((_nf["h"] - _nf["l"]).div(_nf["c"]).mul(100).rolling(14).mean().rank(pct=True).iloc[-1]) if len(_nf) >= 14 else 0.5
            _vol_ratio = float(_nf.iloc[-1].get("v", 0) / _nf["v"].rolling(20).mean().iloc[-1]) if len(_nf) >= 20 and _nf["v"].rolling(20).mean().iloc[-1] > 0 else 1
            _prev_ret = float(_nf["c"].pct_change().iloc[-1]) if len(_nf) > 1 else 0
            _last_ret = float(_nf["c"].pct_change().iloc[-1]) if len(_nf) > 1 else 0
            _bn_ret = None
            try:
                _bf = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "data", "BANK.csv"))
                _bf["t"] = pd.to_datetime(_bf["t"])
                _bf = _bf.sort_values("t")
                _bn_ret = float(_bf["c"].pct_change().iloc[-1])
            except Exception: pass
            _nb_div = (_last_ret - _bn_ret) if _bn_ret is not None else None

            # Evaluate conditions
            _cond_state = {}
            _cond_state["RSI<30"] = _rsi14 < 30
            _cond_state["RSI 30-40"] = 30 <= _rsi14 < 40
            _cond_state["RSI 40-50"] = 40 <= _rsi14 < 50
            _cond_state["RSI 50-60"] = 50 <= _rsi14 < 60
            _cond_state["RSI>60"] = _rsi14 >= 60
            _cond_state["RSI>70"] = _rsi14 >= 70
            _cond_state["VIX<13"] = _vix_val < 13 if _vix_val else False
            _cond_state["VIX 13-16"] = 13 <= _vix_val < 16 if _vix_val else False
            _cond_state["VIX 16-20"] = 16 <= _vix_val < 20 if _vix_val else False
            _cond_state["VIX>20"] = _vix_val >= 20 if _vix_val else False
            _cond_state["VIX>25"] = _vix_val >= 25 if _vix_val else False
            _cond_state["VIX-RV>5"] = (_vix_val - _real_vol) > 5 if _vix_val and _real_vol else False
            _cond_state["VIX-RV>8"] = (_vix_val - _real_vol) > 8 if _vix_val and _real_vol else False
            _cond_state["VIX-RV<0"] = (_vix_val - _real_vol) < 0 if _vix_val and _real_vol else False
            _cond_state["Above SMA200"] = _nf_close > _sma200_val if _sma200_val else False
            _cond_state["Below SMA200"] = _nf_close < _sma200_val if _sma200_val else False
            _cond_state["Above SMA50"] = _nf_close > _sma50_val if _sma50_val else False
            _cond_state["Below SMA50"] = _nf_close < _sma50_val if _sma50_val else False
            _cond_state["EMA9>EMA21"] = _ema9_val > _ema21_val
            _cond_state["EMA9<EMA21"] = _ema9_val < _ema21_val
            _cond_state["SMA50>SMA200"] = _sma50_val > _sma200_val if _sma50_val and _sma200_val else False
            _cond_state["SMA50<SMA200"] = _sma50_val < _sma200_val if _sma50_val and _sma200_val else False
            _cond_state["BB<0.2"] = _bb_pct < 0.2
            _cond_state["BB>0.8"] = _bb_pct > 0.8
            _cond_state["BB 0.3-0.7"] = 0.3 <= _bb_pct <= 0.7
            _cond_state["MACD bullish"] = _macd_hist > 0
            _cond_state["MACD bearish"] = _macd_hist < 0
            _cond_state["MACD cross up"] = _macd_hist > 0 and _prev_macd < 0
            _cond_state["High volume"] = _vol_ratio > 1.5
            _cond_state["Low volume"] = _vol_ratio < 0.7
            _cond_state["Monday"] = _today_dow == 0 if hasattr(_today_dow, '__class__') else pd.Timestamp.now().dayofweek == 0
            _cond_state["Tuesday"] = pd.Timestamp.now().dayofweek == 1
            _cond_state["Wednesday"] = pd.Timestamp.now().dayofweek == 2
            _cond_state["Thursday"] = pd.Timestamp.now().dayofweek == 3
            _cond_state["Friday"] = pd.Timestamp.now().dayofweek == 4
            _cond_state["Jul-Nov"] = pd.Timestamp.now().month in [7,8,9,10,11]
            _cond_state["Dec-Mar"] = pd.Timestamp.now().month in [12,1,2,3]
            _cond_state["Week4 (day21-25)"] = 21 <= _today_dom <= 25
            _cond_state["Week1 (day1-7)"] = _today_dom <= 7
            _cond_state["3+ up days"] = False
            _cond_state["3+ down days"] = False
            _cond_state["Prev day green"] = _prev_ret > 0
            _cond_state["Prev day red"] = _prev_ret <= 0
            _cond_state["Big drop >1%"] = _last_ret < -0.01
            _cond_state["Big rally >1%"] = _last_ret > 0.01
            _cond_state["High ATR (top 20%)"] = _atr_pctile >= 0.8
            _cond_state["Low ATR (bottom 20%)"] = _atr_pctile <= 0.2
            _cond_state[">5% above SMA200"] = _dist200 > 5
            _cond_state[">5% below SMA200"] = _dist200 < -5
            _cond_state["VIX falling 5d"] = (_vix5d_chg is not None and _vix5d_chg < -10)
            _cond_state["VIX rising 5d"] = (_vix5d_chg is not None and _vix5d_chg > 10)
            _cond_state["BN outperform"] = _nb_div is not None and _nb_div < -0.005
            _cond_state["BN underperform"] = _nb_div is not None and _nb_div > 0.005

            # Check all configured patterns against current state
            _cond_map = {
                "VIX > 25": "VIX>25", "VIX > 20": "VIX>20", "VIX < 13": "VIX<13",
                "VIX-RV gap < 0 (VIX below realized vol)": "VIX-RV<0", "VIX-RV gap < 0": "VIX-RV<0",
                "VIX-RV gap > 8": "VIX-RV>8",
                "MACD histogram bearish": "MACD bearish", "MACD histogram > 0": "MACD bullish",
                "EMA9 < EMA21 (short-term downtrend)": "EMA9<EMA21",
                "RSI(14) 30-40": "RSI 30-40", "RSI(14) 40-50": "RSI 40-50",
                "NIFTY below 200-DMA": "Below SMA200", "NIFTY below SMA200": "Below SMA200",
                "Day 21-25 of month": "Week4 (day21-25)", "Day 1-7 of month": "Week1 (day1-7)",
                "NIFTY >5% below SMA200": ">5% below SMA200",
                "SMA50 > SMA200 (long-term uptrend intact)": "SMA50>SMA200",
                "Month is Jul-Nov": "Jul-Nov",
                "ATR(14) in bottom 20%": "Low ATR (bottom 20%)",
                "Previous day rallied >1%": "Big rally >1%",
                "BankNifty underperforming NIFTY today": "BN underperform",
            }
            for _tier_key in ["s_tier", "a_tier", "option_selling"]:
                for _cp in _cp_cfg.get(_tier_key, []):
                    _all_met = True
                    for _cnd in _cp.get("conditions", []):
                        _mapped = _cond_map.get(_cnd, _cnd)
                        if not _cond_state.get(_mapped, False):
                            _all_met = False; break
                    if _all_met:
                        _cp_active.append({"id": _cp["id"], "name": _cp["name"], "tier": _tier_key.replace("_tier","").upper() if "tier" in _tier_key else "OS",
                            "conditions": _cp["conditions"], "win_rate": _cp.get("win_rate", _cp.get("prob_within_2pct",0)),
                            "avg_return": _cp.get("avg_return_pct", 0), "n": _cp.get("n",0), "horizon": _cp.get("horizon",""),
                            "type": _cp["type"], "note": _cp.get("note",""), "action": "advisory"})
        except Exception:
            pass
    # Unified gate: interlink all meters per signal (SAP ERP style)
    for o in uniq:
        a_match = next((a for a in allr if a["id"] == o["id"]), None)
        ep = o.get("exp_profit") or {}
        g = {}
        g["magic"] = "PASS" if not o.get("magic") else ("PASS" if o["magic"].get("pass") else "WARN")
        g["min_profit"] = "PASS" if ep.get("ok") else ("SKIP" if ep.get("rs") is None else "WARN")
        g["entry_risk"] = "PASS" if not o.get("entry_risk") else ("BLOCK" if (o["entry_risk"].get("risk_score", 0) >= 70) else "PASS")
        g["portfolio_heat"] = "WARN" if o.get("heat_warn") else "PASS"
        g["overall"] = "BLOCK" if g["entry_risk"] == "BLOCK" else ("WARN" if "WARN" in g.values() else "PASS")
        o["gate"] = g
    for a in allr:
        ep = a.get("exp_profit") or {}
        g = {}
        g["magic"] = "PASS" if not a.get("magic") else ("PASS" if a["magic"].get("pass") else "WARN")
        g["min_profit"] = "PASS" if ep.get("ok") else ("SKIP" if ep.get("rs") is None else "WARN")
        g["entry_risk"] = "PASS"
        g["portfolio_heat"] = "WARN" if a.get("heat_warn") else "PASS"
        g["overall"] = "BLOCK" if g["entry_risk"] == "BLOCK" else ("WARN" if "WARN" in g.values() else "PASS")
        a["gate"] = g
    _fp = ((rep.get("market_meter") or {}).get("value") or {}).get("fear_premium", {})
    return dict(rule_book_active=_hrb_active, novel_patterns_active=_np_active, conditional_patterns_active=_cp_active, portfolio_heat=_heat,min_profit_rs=min_profit.MIN_RS(), generated_at=pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").strftime("%Y-%m-%d %H:%M IST"), version=rep.get("version"), freshness=__import__("common").data_freshness(), holidays=sorted(__import__("common").NSE_HOLIDAYS), market_meter=((rep.get("market_meter") or {}).get("value") or {}).get("meter", {}), fear_premium=_fp,
                nifty=_num((m1.get("NIFTY") or {}).get("price")), banknifty=_num((m1.get("BANKNIFTY") or {}).get("price")), vix=_num(s8.get("vix")),
                firing=sum(1 for o in uniq if o["status"] == "FIRES"), signals=uniq, all_strategies=allr,
                rule_book_all=__import__("common").CFG.get("historical_rule_book", {}).get("rules", []),
                novel_patterns_all=__import__("common").CFG.get("novel_patterns", {}).get("patterns", []),
                conditional_patterns_all=(lambda _cp=__import__("common").CFG.get("conditional_patterns", {}): [dict(tier="S", **p) for p in _cp.get("s_tier", [])] + [dict(tier="A", **p) for p in _cp.get("a_tier", [])] + [dict(tier="OPT", **p) for p in _cp.get("option_selling", [])])(),
                magic_filters_config={k: v for k, v in __import__("common").CFG.get("magic_filters", {}).items() if not k.startswith("_")})

def write(rep, out_dir):
    d = build(rep); json.dump(d, open(os.path.join(out_dir, "signals.json"), "w"), indent=1, default=str); return d
