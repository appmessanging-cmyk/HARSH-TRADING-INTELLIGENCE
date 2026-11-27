import pandas as pd, subprocess, os, time
idx = pd.read_csv("data/NIFTY.csv", parse_dates=["t"])["t"]
idx = idx[idx >= "2011-06-01"]
ok = miss = 0
for t in idx:
    f = f"data/nse_poi/{t:%Y%m%d}.csv"
    if os.path.exists(f) and os.path.getsize(f) > 300: ok += 1; continue
    u = f"https://archives.nseindia.com/content/nsccl/fao_participant_oi_{t:%d%m%Y}.csv"
    r = subprocess.run(["curl", "-s", "-m", "20", "-A", "strategy-research/1.0", "-o", f, "-w", "%{http_code}", u], capture_output=True, text=True).stdout
    if r == "200": ok += 1
    else:
        miss += 1
        if os.path.exists(f): os.remove(f)
    time.sleep(0.25)
    if (ok + miss) % 250 == 0: print(t.date(), "ok", ok, "missing", miss, flush=True)
print("DONE ok", ok, "missing", miss, flush=True)
