"""Live mode: during market hours (Mon-Fri 09:15-15:35 IST) re-run every strategy on live Upstox data every 20 minutes and rewrite the dashboard.
The open dashboard reloads itself every 20 minutes. Live runs are not written to the forward ledger (the end-of-day pipeline does that).
Start: LIVE_EVERY_20_MIN.bat (Windows) or  python system/live_loop.py"""
import os, sys, time, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
EVERY = int(os.environ.get("HTI_EVERY_MIN", "20"))
def ist(): return pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
def one_run():
    import importlib, run
    importlib.reload(run)
    rep = run.main(live=True, refresh=True, record=False)
    s8 = rep.get("s80b80", {}).get("value", {}); rb = rep.get("rulebook", {}).get("value", {})
    fire = [r["name"] for r in rb.get("rules", []) if r.get("active") and r.get("scope") == "INDEX"] + [x["id"] for x in s8.get("sell80", []) + s8.get("buy80", []) if x.get("status") == "FIRES"]
    print(f"[{ist():%H:%M}] NIFTY {s8.get('nifty_change_pct')}%  VIX {s8.get('vix')}  firing: {', '.join(fire) if fire else 'none'}", flush=True)
if __name__ == "__main__":
    print(f"Harsh_Trading_Intelligence live mode - update every {EVERY} min during market hours. Close this window to stop.", flush=True)
    opened = False
    while True:
        n = ist()
        if n.weekday() >= 5: print("Market closed today (weekend)."); break
        if (n.hour, n.minute) < (9, 15):
            wait = (pd.Timestamp(n.date(), tz="Asia/Kolkata") + pd.Timedelta(hours=9, minutes=16) - n).total_seconds(); print(f"Waiting for 9:16 AM ({wait / 60:.0f} min)...", flush=True); time.sleep(max(60, wait)); continue
        if (n.hour, n.minute) > (15, 35): print("Market closed. Run RUN_TRADING_INTELLIGENCE.bat once after 3:35 PM for the end-of-day record."); break
        try: one_run()
        except Exception as e: print("run failed:", str(e)[:200], flush=True)
        if not opened and os.name == "nt":
            os.startfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "DASHBOARD.html")); opened = True
        time.sleep(EVERY * 60)
