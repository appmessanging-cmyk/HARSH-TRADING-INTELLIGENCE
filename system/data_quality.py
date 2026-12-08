"""Data-quality gates (Part 9): every input is checked; failures downgrade labels (DATA STALE / INSUFFICIENT DATA) and withhold recommendations."""
import os, json, glob, numpy as np, pandas as pd
import common
from common import DATA, CFG
def _expected_last_trading_day(now_ist):
    d = now_ist.normalize().tz_localize(None)
    if now_ist.weekday() < 5 and (now_ist.hour, now_ist.minute) >= common.cas(now_ist.date())["close_known"]: last = d
    else: last = d - pd.offsets.BDay(1) if now_ist.weekday() < 5 else d - pd.offsets.BDay(1)
    return pd.Timestamp(last).normalize()
def check(spot, chains=None, live=False, futs=None):
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); exp = _expected_last_trading_day(now); rows = []
    def add(component, status, detail, requirement=None): rows.append(dict(component=component, status=status, detail=detail, requirement=requirement))
    for u, df in spot.items():
        last = df.index[-1]; lag = int(np.busday_count(last.date(), exp.date()))
        prov = common.PROVISIONAL.get(u)
        st = "PASS" if lag <= 0 else "WARN" if lag <= 2 else "FAIL"
        add(f"{u} daily candles", st, f"last {last.date()}{' (provisional from intraday)' if prov else ''}; expected {exp.date()}; {max(lag, 0)} trading day(s) behind (NSE holidays count as lag)",
            None if st == "PASS" else "refresh daily candles from Upstox (needs network + token)")
        bad = int(((df.h < df.l) | (df.c <= 0) | (df.c > df.h * 1.001) | (df.c < df.l * 0.999)).sum()); dup = int(df.index.duplicated().sum())
        gaps = df.index[-260:].to_series().diff().dt.days; big = int((gaps > 6).sum())
        add(f"{u} candle integrity", "PASS" if bad == 0 and dup == 0 and big == 0 else "WARN", f"OHLC violations {bad}, duplicates {dup}, gaps > 6 days in last year {big}")
    for u in spot:
        P = DATA + f"opt_{u}.parquet"
        try: dmax = pd.read_parquet(P, columns=["date"]).date.max(); lag = int(np.busday_count(dmax.date(), exp.date()))
        except Exception: dmax, lag = None, 99
        add(f"{u} option bhavcopy panel (IV history)", "PASS" if lag <= 1 else "WARN" if lag <= 5 else "FAIL", f"last {dmax.date() if dmax is not None else 'missing'}", None if lag <= 1 else "NSE bhavcopy download (nsearchives.nseindia.com) - published each evening")
        ch = (chains or {}).get(u, {})
        if not live: add(f"{u} live option chain", "FAIL", "not fetched (end-of-day mode) - contract recommendations withheld", "run with --live and a valid Upstox token")
        elif not ch: add(f"{u} live option chain", "FAIL", "empty response", "check Upstox token / network")
        else:
            allc = pd.concat(ch.values()); ivc = float(allc.iv.notna().mean() * 100); ba = float(((allc.get("bid", pd.Series(dtype=float)) > 0) & (allc.get("ask", pd.Series(dtype=float)) > 0)).mean() * 100)
            in_s = now.weekday() < 5 and (9, 15) <= (now.hour, now.minute) < common.cas(now.date())["close_known"]
            st = "PASS" if ivc > 60 and ba > 60 and in_s else "WARN" if ivc > 40 else "FAIL"
            add(f"{u} live option chain", st, f"{len(ch)} expiries, {len(allc)} quotes; IV solved {ivc:.0f}%; two-sided bid/ask {ba:.0f}%; {'market open' if in_s else 'market CLOSED - post-close snapshot'}",
                None if st == "PASS" else ("re-run during market hours (9:15-15:30 IST)" if not in_s else "illiquid chain"))
    if futs is not None:
        fm = futs.date.max(); lag = int(np.busday_count(fm.date(), exp.date()))
        add("Index futures (bhavcopy)", "PASS" if lag <= 1 else "WARN", f"last {fm.date()}; live futures quote not pulled - forward implied from option chain", "optional: Upstox market-quote for live futures")
    for u in spot:
        f = DATA + f"intraday/{'NIFTY' if u == 'NIFTY' else 'BANKNIFTY'}.parquet"
        add(f"{u} intraday history (seasonality)", "PASS" if os.path.exists(f) else "WARN", "1-min history 2022+ present" if os.path.exists(f) else "missing - intraday ranges unavailable")
    add("MCX commodity contracts", "FAIL", "real MCX daily contract history not available (cloud access blocked); commodity work uses international proxies", "download MCX bhavcopy history on a home PC or buy Upstox Plus")
    add("Bid/ask history for backtests", "WARN", "historical slippage is modelled, not observed (no historical quotes)", "record live chains daily (the ledger now stores them going forward)")
    add("Consumed evaluation data", "INFO", "Jul-2024..Nov-2026 holdout and 53 sealed instruments are consumed; only the forward ledger can validate new claims")
    cache = sorted(glob.glob(common.ROOT + "system/cache/*.pkl")); add("Model caches", "PASS" if cache else "WARN", f"{len(cache)} cached model files")
    tok = bool(common.upstox_token()) or bool(os.environ.get("HTTPS_PROXY"))
    add("Upstox access", "PASS" if tok else "FAIL", "token found or session proxy present" if tok else "no token", None if tok else "put your Upstox access token in secrets\\upstox_token.txt")
    worst = "FAIL" if any(r["status"] == "FAIL" and "MCX" not in r["component"] for r in rows) else "WARN" if any(r["status"] == "WARN" for r in rows) else "PASS"
    return dict(checked_at=str(now), expected_last_trading_day=str(exp.date()), overall=worst, checks=rows)
def to_markdown(dq):
    L = [f"# Data-Quality Report — {dq['checked_at'][:16]} IST", "", f"Overall: **{dq['overall']}** (expected last trading day {dq['expected_last_trading_day']})", "", "| Component | Status | Detail | What is needed |", "|---|---|---|---|"]
    L += [f"| {r['component']} | {r['status']} | {r['detail']} | {r['requirement'] or ''} |" for r in dq["checks"]]
    return "\n".join(L)
