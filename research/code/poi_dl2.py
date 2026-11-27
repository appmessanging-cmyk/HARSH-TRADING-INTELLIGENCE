import pandas as pd, subprocess, os
from concurrent.futures import ThreadPoolExecutor
idx = pd.read_csv("data/NIFTY.csv", parse_dates=["t"])["t"]; idx = [t for t in idx if t >= pd.Timestamp("2012-01-01")]
def get(t):
    f = f"data/nse_poi/{t:%Y%m%d}.csv"
    if os.path.exists(f) and os.path.getsize(f) > 300: return 1
    r = subprocess.run(["curl", "-s", "-m", "20", "-A", "strategy-research/1.0", "-o", f, "-w", "%{http_code}",
                        f"https://archives.nseindia.com/content/nsccl/fao_participant_oi_{t:%d%m%Y}.csv"], capture_output=True, text=True).stdout
    if r != "200" and os.path.exists(f): os.remove(f)
    return int(r == "200")
done = 0
with ThreadPoolExecutor(4) as ex:
    for i, ok in enumerate(ex.map(get, idx)):
        done += ok
        if i % 400 == 0: print(idx[i].date(), "files", done, flush=True)
print("DONE files", done, "of", len(idx), flush=True)
