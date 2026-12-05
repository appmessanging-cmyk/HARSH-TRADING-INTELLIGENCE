"""Append-only, hash-chained forward ledger (Part 8). Forecasts and decisions are written before outcomes exist; outcomes are appended
to a separate file that references the forecast id. Nothing is ever rewritten; verify() detects any edit."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, hashlib, os, subprocess, glob, numpy as np, pandas as pd
LEDGER = os.environ.get("LEDGER_DIR", _SLR + "ledger/")
def _canon(d): return json.dumps(d, sort_keys=True, separators=(",", ":"), default=str)
def _last_hash(path):
    if not os.path.exists(path) or os.path.getsize(path) == 0: return "GENESIS"
    with open(path, "rb") as f:
        f.seek(0, 2); pos = f.tell() - 2
        while pos > 0:
            f.seek(pos)
            if f.read(1) == b"\n": break
            pos -= 1
        f.seek(pos + 1 if pos > 0 else 0); return json.loads(f.readline())["hash"]
def append(kind, rec):
    os.makedirs(LEDGER, exist_ok=True); path = LEDGER + f"{kind}.jsonl"
    rec = dict(rec); rec["recorded_at_utc"] = str(pd.Timestamp.now(tz="UTC")); rec["prev_hash"] = _last_hash(path)
    rec["hash"] = hashlib.sha256(_canon(rec).encode()).hexdigest()
    with open(path, "a") as f: f.write(_canon(rec) + "\n")
    return rec["hash"]
def read(kind):
    p = LEDGER + f"{kind}.jsonl"
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []
def verify():
    out = {}
    for p in sorted(glob.glob(LEDGER + "*.jsonl")):
        prev = "GENESIS"; ok = True; n = 0
        for l in open(p):
            r = json.loads(l); h = r.pop("hash"); n += 1
            if r["prev_hash"] != prev or hashlib.sha256(_canon(r).encode()).hexdigest() != h: ok = False; break
            prev = h
        out[os.path.basename(p)] = dict(records=n, chain_intact=ok)
    return out
def model_version(cfg):
    try: head = subprocess.run(["git", "-C", _SLR.rstrip("/"), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception: head = "?"
    files = sorted(glob.glob(_SLR + "system/*.py")) + sorted(glob.glob(_SLR + "system/cache/*.pkl"))
    h = hashlib.sha256(b"".join(open(f, "rb").read() for f in files)).hexdigest()[:16]
    return dict(system=cfg["version"], git_head=head, code_and_models_sha256_16=h)

def trading_day_after(t, n):
    return str((pd.Timestamp(t) + pd.offsets.BDay(n)).date())

def record_run(rep, m1s, cards, cfg, live):
    """Write one forecast record per underlying (+ one decision record) unless one already exists for the same data date."""
    existing = {(r["underlying"], r["data_timestamp"]["daily_as_of"], r["data_timestamp"]["chain_date"]) for r in read("forecasts")}
    mv = model_version(cfg); now = str(pd.Timestamp.now(tz="UTC")); written = []
    for u, m1 in m1s.items():
        c = cards[u]; chain_date = str(pd.Timestamp(c["timestamp"]).date())
        key = (u, m1["as_of"], chain_date)
        if key in existing: continue
        v = m1["volatility"]["value"]; rg = m1["expected_range"]["value"]; lm = m1["large_move"]["value"]; dn = m1["downside"]["value"]; tch = m1["touch_20d"]["value"]
        items = [
          dict(item="vol_20d", target="annualised realised vol of daily log returns over the next 20 sessions", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28),
               predicted=v["forecast_annual_pct"][20], interval_80=v["forecast_80pct_interval_20d"], naive_rv20=v["realised_20d_pct"]),
          dict(item="vol_20d_challengers", target="same as vol_20d", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28), predicted=m1["vol_challengers_20d_pct"]["value"], champion=v["forecast_annual_pct"][20]),
          dict(item="crash_watch", target="if triggered: NIFTY ~80% call ~215d profitable at expiry", horizon=150, resolve_after=trading_day_after(m1["as_of"], 160), triggered=bool(rep.get("crash_watch", {}).get("value", {}).get("triggered_today")), vix=rep.get("crash_watch", {}).get("value", {}).get("vix")),
          dict(item="vol_5d", target="annualised realised vol over the next 5 sessions", horizon=5, resolve_after=trading_day_after(m1["as_of"], 7), predicted=v["forecast_annual_pct"][5], naive_rv20=v["realised_20d_pct"]),
          dict(item="big_move_20d", target="|close(t+20)/close(t)-1| > 1 x 60d daily vol x sqrt(20)", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28),
               p_raw=lm["p_big_move_20d_pct_raw_model"], p_calibrated_holdout=lm["holdout_observed_rate_for_this_prediction_level_pct"], p_vol_only=lm["p_vol_only_baseline_pct"]),
          dict(item="tail_20d", target="min low over next 20 sessions / close(t) - 1 < -1.5 x 60d daily vol x sqrt(20)", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28), p=dn["p_drawdown_beyond_1_5sigma_20d_pct"]),
          dict(item="evt_var99_1d", target="next-session close-to-close loss exceeds VaR", horizon=1, resolve_after=trading_day_after(m1["as_of"], 2), var_pct=dn["evt_var99_1d_pct"], p_exceed=1.0),
          dict(item="range_20d", target="close(t+20)/close(t)-1 (quantiles)", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28), quantiles_pct=rg["20d"]["return_pct"]),
          dict(item="range_5d", target="close(t+5)/close(t)-1 (quantiles)", horizon=5, resolve_after=trading_day_after(m1["as_of"], 7), quantiles_pct=rg["5d"]["return_pct"]),
          dict(item="touch_20d", target="intraday high/low touches level within next 20 sessions", horizon=20, resolve_after=trading_day_after(m1["as_of"], 28),
               levels={k: x for k, x in tch["levels"].items()}, first_touch_pm1sigma=tch["first_touch_plus_minus_1sigma"])]
        rec = dict(record_type="forecast", underlying=u, model_version=mv, forecast_timestamp=now, live_chain=live,
                   data_timestamp=dict(provisional_daily=m1["as_of"] in __import__("common").PROVISIONAL.values(), daily_as_of=m1["as_of"], chain_date=chain_date, chain_time=c["chain_time"], futures_data_date=rep["module3_futures"][u]["futures_data_date"], session=c["data_freshness"]["status"]),
                   price_at_forecast=m1["price"], realised_vol_20d_at_forecast=v["realised_20d_pct"], regime={k: x for k, x in c["regime"]["flags"].items()}, items=items)
        written.append(append("forecasts", rec))
        cands = []
        for g in c["grid"]:
            ep = g["entry_range_pts"]
            cands.append(dict(structure=g["structure"], expiry=g["expiry"], legs=g["legs"], lot=g["lot"], evidence=g["evidence_status"], decision="ACCEPTED" if (c["trade"] and g["structure"] == "Buy straddle" and g["expiry"] == c["trade"]["expiry"]) else "REJECTED",
                              entry_mid_pts=g["net_premium_pts"], entry_natural_pts=(ep[1] if ep else None), model_ev_pts=g["model_ev_pts"], model_pop_pct=g["model_pop_pct"]))
        dec = dict(record_type="decision", underlying=u, model_version=mv, forecast_timestamp=now, data_timestamp=rec["data_timestamp"], final=c["final"], decision=c["decision"],
                   no_trade_reasons=c["no_trade_reasons"], trade=c["trade"], futures_candidate=(c.get("futures_candidate") or {}).get("decision"),
                   forward_tests=[dict(id=f["id"], action=f["action"]) for f in c["forward_tests"]], candidates=cands,
                   execution_assumptions=dict(entry="natural price (ask for buys, bid for sells) when live bid/ask exist, else mid", exit="hold to expiry; settle at underlying close on expiry day",
                                              costs="realistic model (brokerage Rs35/order, STT by period, exchange, GST, stamp, slippage) and flat Rs200/trade", lot_source="live Upstox lot size"))
        written.append(append("decisions", dec))
    return written

def resolve(spot):
    """Append outcomes for forecast items and shadow candidate trades whose horizon has passed. Never edits forecasts."""
    done = {(o["forecast_hash"], o["item"]) for o in read("outcomes")}; n = 0
    for f in read("forecasts"):
        df = spot[f["underlying"]]; t0 = pd.Timestamp(f["data_timestamp"]["daily_as_of"])
        if t0 not in df.index: continue
        i0 = df.index.get_loc(t0); c0 = df.c.iloc[i0]; lr = np.log(df.c).diff()
        vol60 = float(lr.iloc[i0 - 59:i0 + 1].std())
        for it in f["items"]:
            if (f["hash"], it["item"]) in done: continue
            h = it["horizon"]
            if i0 + h >= len(df): continue
            fut = df.iloc[i0 + 1:i0 + h + 1]; ret = float(df.c.iloc[i0 + h] / c0 - 1); rv = float(lr.iloc[i0 + 1:i0 + h + 1].std() * np.sqrt(252) * 100)
            o = dict(record_type="outcome", forecast_hash=f["hash"], underlying=f["underlying"], item=it["item"], outcome_date=str(df.index[i0 + h].date()))
            if it["item"] == "crash_watch": continue
            if it["item"] == "vol_20d_challengers": o.update(realised_vol_pct=round(rv, 2), predicted=it["predicted"], champion=it["champion"])
            elif it["item"].startswith("vol_"): o.update(realised_vol_pct=round(rv, 2), predicted=it["predicted"], naive=it["naive_rv20"], in_interval_80=(it["interval_80"][0] <= rv <= it["interval_80"][1]) if "interval_80" in it else None)
            elif it["item"] == "big_move_20d": o.update(occurred=bool(abs(ret) > vol60 * np.sqrt(20)), ret_pct=round(ret * 100, 2), p_raw=it["p_raw"], p_cal=it["p_calibrated_holdout"])
            elif it["item"] == "tail_20d": o.update(occurred=bool(fut.l.min() / c0 - 1 < -1.5 * vol60 * np.sqrt(20)), p=it["p"])
            elif it["item"] == "evt_var99_1d": o.update(exceeded=bool(-ret * 100 > it["var_pct"]), loss_pct=round(-ret * 100, 2))
            elif it["item"].startswith("range_"): q = it["quantiles_pct"]; o.update(ret_pct=round(ret * 100, 2), below_q05=ret * 100 < q["q05"], below_q95=ret * 100 < q["q95"], below_q50=ret * 100 < q["q50"])
            elif it["item"] == "touch_20d": o.update(touched={k: bool((fut.h.max() >= lv["level"]) if lv["level"] >= c0 else (fut.l.min() <= lv["level"])) for k, lv in it["levels"].items()}, p={k: lv["p_touch"] for k, lv in it["levels"].items()})
            append("outcomes", o); n += 1
    # shadow P&L for every candidate (accepted or rejected) at expiry
    for d in read("decisions"):
        df = spot[d["underlying"]]
        for j, cnd in enumerate(d["candidates"]):
            key = (d["hash"], f"cand{j}")
            if key in done: continue
            e = pd.Timestamp(cnd["expiry"])
            if e not in df.index: continue
            ST = float(df.c.loc[e]); pay = sum((1 if l["side"] == "BUY" else -1) * (max(ST - l["strike"], 0) if l["type"] == "CE" else max(l["strike"] - ST, 0)) for l in cnd["legs"])
            entry = cnd["entry_natural_pts"] if cnd["entry_natural_pts"] is not None else cnd["entry_mid_pts"]
            gross = pay - entry; flat = gross - 200 / cnd["lot"]
            append("outcomes", dict(record_type="outcome", forecast_hash=d["hash"], item=f"cand{j}", underlying=d["underlying"], structure=cnd["structure"], expiry=cnd["expiry"], decision=cnd["decision"], evidence=cnd["evidence"],
                                    settle_spot=ST, gross_pts=round(gross, 2), net_flat200_pts=round(flat, 2), net_flat200_rs_per_lot=round(flat * cnd["lot"]), note="shadow result; realistic-cost net is recomputed in the scorecard"))
            n += 1
    return n


# ---------------- SYS-4.1 (audit round 4): complete strategy record, run manifests, completeness check, anchor, outcomes
def record_strategies(sig, cfg, as_of):
    """One line per strategy (ALL strategies, incl. waiting/blocked) when its status changes for a data date, plus one manifest per run.
    The manifest lists every strategy id:status, so a missing line is detectable (verify_completeness)."""
    mv = model_version(cfg); allr = sig.get("all_strategies") or []
    orders = {}
    for o in sig.get("signals") or []: orders.setdefault(o["id"], []).append(dict(symbol=o["symbol"], side=o["side"], price=o["price"], lot=o["lot"], instrument_key=o.get("instrument_key")))
    snap = dict(nifty=sig.get("nifty"), banknifty=sig.get("banknifty"), vix=sig.get("vix"), generated_at=sig.get("generated_at"), data_date=as_of)
    snap_hash = hashlib.sha256(_canon(snap).encode()).hexdigest()[:16]
    have = {(r.get("date"), r.get("id"), r.get("status"), r.get("evidence")) for r in read("strategy_signals")}
    run_id = str(pd.Timestamp.now(tz="UTC").value); n = 0
    # audit E4 (6-Dec-2026): per-stock signals (S-<stock>, STOCK 1:2 family) live only in sig["signals"]; record them as strategies too
    ids = {a["id"] for a in allr}
    extra = [dict(id=o["id"], family=o.get("family", "STOCK 1:2"), status=o.get("status"), evidence=o.get("evidence"), today=o.get("today"), plan=None)
             for o in sig.get("signals") or [] if o["id"] not in ids and str(o["id"]).startswith("S-")]
    seen_x = set(); extra = [x for x in extra if not (x["id"] in seen_x or seen_x.add(x["id"]))]
    allr = list(allr) + extra
    for a in allr:
        k = (as_of, a["id"], a["status"], a.get("evidence"))     # a label change (e.g. CONDITIONAL -> REJECTED) is recorded too
        if k in have: continue
        append("strategy_signals", dict(schema=2, run_id=run_id, date=as_of, id=a["id"], family=a["family"], status=a["status"], evidence=a.get("evidence"), reason=a.get("today"),
                                        plan=a.get("plan"), contracts=orders.get(a["id"], []), model_version=mv, data_snapshot_hash=snap_hash)); n += 1
    append("strategy_runs", dict(run_id=run_id, date=as_of, n_strategies=len(allr), n_new_lines=n, statuses=sorted(f'{a["id"]}={a["status"]}' for a in allr),
                                 model_version=mv, data_snapshot=snap, data_snapshot_hash=snap_hash))
    return n

def verify_completeness():
    """Every id=status listed in a run manifest must have a strategy_signals line for that date (schema 2)."""
    lines = {(r.get("date"), r.get("id"), r.get("status")) for r in read("strategy_signals")}
    missing = []
    for m in read("strategy_runs"):
        for st in m["statuses"]:
            i, s_ = st.rsplit("=", 1)
            if (m["date"], i, s_) not in lines: missing.append((m["run_id"], m["date"], st))
    return dict(manifests=len(read("strategy_runs")), missing=missing[:20], complete=not missing)

def anchor(path):
    """Write the head hash of every ledger file; the file is committed to git and uploaded, so later rewriting of the chain is detectable outside this machine."""
    heads = {os.path.basename(p): _last_hash(p) for p in sorted(glob.glob(LEDGER + "*.jsonl"))}
    d = dict(anchored_at_utc=str(pd.Timestamp.now(tz="UTC")), heads=heads, verify=verify())
    json.dump(d, open(path, "w"), indent=1); return d

def resolve_strategies(spot):
    """Outcome for every FIRES line with an index option contract, after expiry: P&L per lot at the expiry close (shadow - not a real fill)."""
    done = {o["signal_hash"] for o in read("strategy_outcomes")}; n = 0
    for r in read("strategy_signals"):
        if r.get("status") != "FIRES" or r["hash"] in done: continue
        cons = r.get("contracts") or ([dict(symbol=r.get("symbol"), side=r.get("side"), price=r.get("price"), lot=r.get("lot"))] if r.get("symbol") else [])
        for c in cons:
            try:
                u, ex, k, typ = str(c["symbol"]).split()[:4]; ex = pd.Timestamp(ex); k = float(k)
            except Exception: continue
            df = spot.get(u)
            if df is None or ex not in df.index or c.get("price") is None: continue
            ST = float(df.c.loc[ex]); pay = max(ST - k, 0) if typ in ("CE", "CALL") else max(k - ST, 0)
            pnl = (pay - c["price"]) if c["side"] == "BUY" else (c["price"] - pay)
            append("strategy_outcomes", dict(signal_hash=r["hash"], id=r["id"], symbol=c["symbol"], side=c["side"], entry=c["price"], expiry_close=ST, payoff=round(pay, 2),
                                             pnl_rs_per_lot=round(pnl * c["lot"] - 200), note="held to expiry, Rs 200 cost; shadow result, not a broker fill")); n += 1
    return n
