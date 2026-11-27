import json, sys, subprocess, urllib.parse, pandas as pd, time
def get(url):
    for a in range(4):
        out=subprocess.run(["curl","-s","-m","40",url],capture_output=True,text=True).stdout
        try:
            d=json.loads(out)
            if d.get("status")=="success": return d["data"]["candles"]
        except Exception: pass
        time.sleep(1.5)
    return []
def fetch(key,start):
    rows=[]
    for y in range(start,2027):
        t=f"{y}-12-31" if y<2026 else "2026-11-24"
        rows+=get(f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key,safe='')}/days/1/{t}/{y}-01-01")
    df=pd.DataFrame(rows,columns=["t","o","h","l","c","v","oi"])
    if df.empty: return df
    df["t"]=pd.to_datetime(df.t.str[:10]); return df.drop_duplicates("t").set_index("t").sort_index()
for a in sys.argv[1:]:
    name,key=a.split("=",1)
    df=fetch(key,2000); df.to_csv(f"data/sealed/{name}.csv")
    print(name,len(df),df.index.min() if len(df) else "-",df.index.max() if len(df) else "-",flush=True)
