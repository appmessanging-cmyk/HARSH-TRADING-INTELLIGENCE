import json, sys, time, urllib.request, urllib.parse, pandas as pd
def fetch(key, start=2000, end=2026):
    rows=[]
    for y in range(start, end+1):
        f=f"{y}-01-01"; t=f"{y}-12-31" if y<2026 else "2026-11-24"
        url=f"https://api.upstox.com/v3/historical-candle/{urllib.parse.quote(key,safe='')}/days/1/{t}/{f}"
        for a in range(3):
            try:
                d=json.load(urllib.request.urlopen(urllib.request.Request(url,headers={"Accept":"application/json"}),timeout=30)); break
            except Exception as e:
                err=e; time.sleep(1)
        else:
            print(key,y,err,file=sys.stderr); continue
        rows+=d["data"]["candles"]
    df=pd.DataFrame(rows,columns=["t","o","h","l","c","v","oi"])
    if df.empty: return df
    df["t"]=pd.to_datetime(df.t.str[:10]); return df.drop_duplicates("t").set_index("t").sort_index()
for name,key in [(a.split("=")[0],a.split("=",1)[1]) for a in sys.argv[1:]]:
    df=fetch(key); df.to_csv(f"data/{name}.csv"); print(name,len(df),df.index.min() if len(df) else None,df.index.max() if len(df) else None)
