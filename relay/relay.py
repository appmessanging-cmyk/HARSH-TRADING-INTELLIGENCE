"""Harsh_Trading_Intelligence order relay - runs on the owner's static-IP server (SEBI: API orders must come from a registered static IP).
The Cloudflare phone app sends signed requests here; the relay places orders on Upstox (Kotak later) and manages target + stop-loss
as a one-cancels-other pair: after the entry fills it places a LIMIT exit (target) and an SL exit (stop) and cancels the other when one fills.
Standard library only. Listens on 127.0.0.1:8787 behind Caddy (HTTPS). Every request must carry an HMAC-SHA256 signature made with RELAY_KEY."""
import hmac, hashlib, json, os, threading, time, urllib.request, urllib.error, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = open(os.environ.get("HTI_KEY_FILE", "/etc/hti/relay.key")).read().strip().encode()
STATE = os.environ.get("HTI_STATE", "/var/lib/hti/brackets.json")
LOG = os.environ.get("HTI_LOG", "/var/lib/hti/relay.log")
HOSTS = ["https://api-hft.upstox.com", "https://api.upstox.com"]   # order host first, general host as fallback
TOKEN = {"upstox": None}
LOCK = threading.Lock()

def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    try: open(LOG, "a").write(line + "\n")
    except Exception: pass

def load():
    try: return json.load(open(STATE))
    except Exception: return {}
def save(d):
    os.makedirs(os.path.dirname(STATE), exist_ok=True); json.dump(d, open(STATE + ".tmp", "w")); os.replace(STATE + ".tmp", STATE)

def upstox(method, path, body=None, token=None):
    tok = token or TOKEN["upstox"]
    if not tok: raise RuntimeError("Upstox token missing - log in to Upstox in the phone app today")
    last = None
    for host in HOSTS:
        req = urllib.request.Request(host + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": "Bearer " + tok, "Accept": "application/json", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            txt = e.read().decode(errors="ignore"); last = f"HTTP {e.code}: {txt[:300]}"
            if e.code == 404: continue
            raise RuntimeError(last)
    raise RuntimeError(last or "Upstox unreachable")

def order_ids(resp):
    d = resp.get("data") or {}
    return d.get("order_ids") or ([d["order_id"]] if d.get("order_id") else [])

def place(instrument, side, qty, order_type, price=0.0, trigger=0.0, tag="HTI"):
    body = {"quantity": int(qty), "product": "D", "validity": "DAY", "price": float(price), "tag": tag, "instrument_token": instrument,
            "order_type": order_type, "transaction_type": side, "disclosed_quantity": 0, "trigger_price": float(trigger), "is_amo": False, "slice": False}
    r = upstox("POST", "/v3/order/place", body); ids = order_ids(r)
    if not ids: raise RuntimeError("no order id returned: " + json.dumps(r)[:200])
    log("placed", side, order_type, instrument, qty, price, trigger, ids); return ids[0]

def status(oid):
    r = upstox("GET", "/v2/order/details?order_id=" + urllib.parse.quote(oid)); d = r.get("data") or {}
    return (d.get("status") or "").lower(), d

def cancel(oid):
    try: upstox("DELETE", "/v3/order/cancel?order_id=" + urllib.parse.quote(oid)); log("cancelled", oid)
    except Exception as e: log("cancel failed", oid, e)

# ---- bracket manager: entry -> (target LIMIT + stop SL) one-cancels-other
def monitor():
    while True:
        time.sleep(5)
        if not TOKEN["upstox"]: continue
        with LOCK:
            B = load(); changed = False
            for bid, b in B.items():
                if b["state"] in ("done", "cancelled", "error"): continue
                try:
                    if b["state"] == "entry_open":
                        st, d = status(b["entry_id"])
                        if st == "complete":
                            exit_side = "SELL" if b["side"] == "BUY" else "BUY"
                            if b.get("target"): b["target_id"] = place(b["instrument"], exit_side, b["qty"], "LIMIT", b["target"])
                            if b.get("stop"):
                                slip = max(0.05, round(b["stop"] * 0.05, 1))      # limit slightly beyond the trigger so the stop fills
                                lim = b["stop"] - slip if exit_side == "SELL" else b["stop"] + slip
                                b["stop_id"] = place(b["instrument"], exit_side, b["qty"], "SL", round(max(0.05, lim) * 20) / 20, b["stop"])
                            b["state"] = "exits_open" if (b.get("target_id") or b.get("stop_id")) else "done"; changed = True
                        elif st in ("rejected", "cancelled"): b["state"] = "cancelled"; b["note"] = d.get("status_message"); changed = True
                    elif b["state"] == "exits_open":
                        for leg, other in (("target_id", "stop_id"), ("stop_id", "target_id")):
                            if b.get(leg):
                                st, _ = status(b[leg])
                                if st == "complete":
                                    if b.get(other): cancel(b[other])
                                    b["state"] = "done"; b["exit"] = leg.replace("_id", ""); changed = True; break
                except Exception as e:
                    b.setdefault("errors", []).append(str(e)[:200]); log("monitor error", bid, e)
            if changed: save(B)

class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path == "/health": return self._send(200, {"ok": True, "upstox_token": bool(TOKEN["upstox"])})
        return self._send(404, {"error": "not found"})
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)); ts = self.headers.get("X-HTI-Time", "0")
        sig = hmac.new(KEY, (ts + ".").encode() + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, self.headers.get("X-HTI-Sig", "")) or abs(time.time() - float(ts or 0)) > 120:
            return self._send(401, {"error": "bad signature"})
        try: b = json.loads(raw or b"{}")
        except Exception: return self._send(400, {"error": "bad json"})
        try:
            if b.get("upstox_token"): TOKEN["upstox"] = b["upstox_token"]
            if self.path == "/token": return self._send(200, {"ok": True})
            if self.path == "/order":
                side, qty, px = b["side"], int(b["qty"]), float(b["price"])
                if side not in ("BUY", "SELL") or qty <= 0 or px <= 0: raise ValueError("bad order")
                tgt, stp = b.get("target"), b.get("stop")
                if tgt is not None and stp is not None:
                    tgt, stp = float(tgt), float(stp)
                    if side == "BUY" and not (stp < px < tgt): raise ValueError("for a BUY: stop < price < target")
                    if side == "SELL" and not (tgt < px < stp): raise ValueError("for a SELL: target < price < stop")
                oid = place(b["instrument_key"], side, qty, "LIMIT", px)
                with LOCK:
                    B = load(); bid = str(int(time.time() * 1000))
                    B[bid] = dict(id=bid, instrument=b["instrument_key"], symbol=b.get("symbol"), side=side, qty=qty, price=px, target=tgt, stop=stp, entry_id=oid,
                                  state="entry_open" if (tgt or stp) else "done", created=time.strftime("%Y-%m-%d %H:%M:%S"), strategy=b.get("strategy"))
                    save(B)
                return self._send(200, {"ok": True, "order_id": oid, "bracket_id": bid})
            if self.path == "/modify":
                body = {"order_id": b["order_id"], "quantity": int(b["qty"]), "validity": "DAY", "price": float(b["price"]), "order_type": b.get("order_type", "LIMIT"),
                        "disclosed_quantity": 0, "trigger_price": float(b.get("trigger", 0))}
                r = upstox("PUT", "/v3/order/modify", body); log("modified", body); return self._send(200, {"ok": True, "resp": r.get("status")})
            if self.path == "/bracket/update":
                with LOCK:
                    B = load(); x = B.get(b["bracket_id"])
                    if not x: raise ValueError("unknown bracket")
                    for k in ("target", "stop"):
                        if k in b and b[k] is not None:
                            x[k] = float(b[k]); leg = x.get(k + "_id")
                            if leg and x["state"] == "exits_open":
                                ot = "LIMIT" if k == "target" else "SL"; trig = 0 if k == "target" else x[k]
                                slip = max(0.05, round(x[k] * 0.05, 1)); px = x[k] if k == "target" else (x[k] - slip if x["side"] == "BUY" else x[k] + slip)
                                upstox("PUT", "/v3/order/modify", {"order_id": leg, "quantity": x["qty"], "validity": "DAY", "price": round(max(0.05, px) * 20) / 20, "order_type": ot, "disclosed_quantity": 0, "trigger_price": trig})
                    save(B)
                return self._send(200, {"ok": True, "bracket": x})
            if self.path == "/cancel":
                cancel(b["order_id"])
                with LOCK:
                    B = load()
                    for x in B.values():
                        if b["order_id"] in (x.get("entry_id"), x.get("target_id"), x.get("stop_id")) and x["state"] != "done":
                            for leg in ("target_id", "stop_id"):
                                if x.get(leg) and x[leg] != b["order_id"]: cancel(x[leg])
                            x["state"] = "cancelled"
                    save(B)
                return self._send(200, {"ok": True})
            if self.path == "/brackets":
                return self._send(200, {"brackets": sorted(load().values(), key=lambda x: x["id"], reverse=True)[:30]})
            return self._send(404, {"error": "not found"})
        except Exception as e:
            log("error", self.path, e); return self._send(400, {"error": str(e)[:300]})

if __name__ == "__main__":
    threading.Thread(target=monitor, daemon=True).start()
    log("relay up"); ThreadingHTTPServer(("127.0.0.1", 8787), H).serve_forever()
