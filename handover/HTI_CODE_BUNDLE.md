# HTI code bundle (Harsh Trading Intelligence)
Version SYS-4.46, 10-Dec-2026. The full repository has more (analysis modules m1-m15, research/, tests). This bundle holds what a merge needs: the phone app (one Cloudflare Worker) and the Python files that produce the KV data it reads.
No secrets are in this code: PIN and API keys are Cloudflare secrets (env.APP_PIN, env.UPSTOX_API_KEY, ...).

## Files
- `phone_app/README.md`
- `phone_app/deploy.sh`
- `phone_app/worker.js`
- `cloud_run.sh`
- `system/config.json`
- `system/common.py`
- `system/export_signals.py`
- `system/paper.py`
- `system/min_profit.py`
- `system/paper_analysis.py`
- `system/shadow_exec.py`
- `system/shadow_spreads.py`
- `system/run.py`
- `system/ledger.py`


## `phone_app/README.md`

````markdown
# Harsh_Trading_Intelligence phone app
Live at https://hti.harshti.workers.dev (Cloudflare Worker `hti`, KV namespace `HTI`).
- Signals: `cloud_run.sh` uploads `system/output/signals.json` to KV key `signals` every hourly cloud run.
- Orders: the app never sends orders (SEBI static-IP rule since 1-Apr-2026). It shows the order, copies it, and keeps a journal (paper / placed by you).
- Tracking: Upstox (daily OAuth login, read-only order book and history) and Kotak Neo (daily TOTP + MPIN; mis.kotaksecurities.com tradeApiLogin/tradeApiValidate, then {baseUrl}/quick/user/orders and /quick/order/history).
- Secrets (owner sets in Cloudflare dashboard, never in code): APP_PIN (required); UPSTOX_API_KEY, UPSTOX_API_SECRET; KOTAK_CONSUMER_KEY, KOTAK_MOBILE, KOTAK_UCC.
- Upstox developer app redirect URL: https://hti.harshti.workers.dev/upstox/callback
- Deploy: `./phone_app/deploy.sh` (needs the Cloudflare API credential).

````


## `phone_app/deploy.sh`

````bash
#!/usr/bin/env bash
# Deploy the phone app to Cloudflare Workers (credential injected by the cloud proxy). Usage: ./deploy.sh
set -e; cd "$(dirname "$0")"
A=da89c71e100fe04ce5634b3cf6d7c363; NS=555df17f9da04ca3b47587c045e25516; N=hti
cat > /tmp/hti_meta.json <<J
{"main_module":"worker.js","compatibility_date":"2025-09-01","bindings":[{"type":"kv_namespace","name":"KV","namespace_id":"$NS"}],"keep_bindings":["secret_text"]}
J
curl -s -X PUT "https://api.cloudflare.com/client/v4/accounts/$A/workers/scripts/$N" -F "metadata=@/tmp/hti_meta.json;type=application/json" -F "worker.js=@worker.js;type=application/javascript+module" | python3 -c "import sys,json;d=json.load(sys.stdin);print('deploy',d['success'],d.get('errors'))"
curl -s -X POST -H "Content-Type: application/json" -d '{"enabled":true,"previews_enabled":false}' "https://api.cloudflare.com/client/v4/accounts/$A/workers/scripts/$N/subdomain" | python3 -c "import sys,json;d=json.load(sys.stdin);print('workers.dev',d['success'],d.get('errors'))"

````


## `phone_app/worker.js`

````javascript
// Harsh_Trading_Intelligence phone app (Cloudflare Worker, no server, no laptop).
// Signals: uploaded by the hourly cloud run into KV key "signals".
// Orders: placed on the user's own Upstox account with a daily Upstox login (OAuth). Default mode is PAPER (nothing is sent).
// Secrets (set by the owner in the Cloudflare dashboard, never in code): APP_PIN (required); UPSTOX_API_KEY, UPSTOX_API_SECRET (Upstox order tracking);
// KOTAK_CONSUMER_KEY, KOTAK_MOBILE (+91...), KOTAK_UCC (Kotak order tracking). Real orders are placed by hand: since 1-Apr-2026 SEBI requires API orders from a registered static IP.
// KV binding: KV.

const DASH = "/dash";
const API = "https://api.upstox.com", KOTAK = "https://mis.kotaksecurities.com";

const enc = new TextEncoder();
async function hmac(key, msg) {
  const k = await crypto.subtle.importKey("raw", enc.encode(key), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const s = await crypto.subtle.sign("HMAC", k, enc.encode(msg));
  return [...new Uint8Array(s)].map(b => b.toString(16).padStart(2, "0")).join("");
}
function cookies(req) { const o = {}; (req.headers.get("Cookie") || "").split(";").forEach(c => { const i = c.indexOf("="); if (i > 0) o[c.slice(0, i).trim()] = c.slice(i + 1).trim(); }); return o; }
async function authed(req, env) {
  if (!env.APP_PIN) return false;
  const c = cookies(req).hti; if (!c) return false;
  const [exp, sig] = c.split("."); if (!exp || Date.now() > Number(exp)) return false;
  return sig === await hmac(env.APP_PIN, "hti|" + exp);
}
const J = (d, s = 200) => new Response(JSON.stringify(d), { status: s, headers: { "content-type": "application/json", "cache-control": "no-store" } });
const istDate = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10);
// Closing auction (CAS) lock for STOCK options: while the stock is in the auction its price is hidden and the option can jump
// (ADANIENT 30-Nov-2026: CE 119 -> 88 in 7 minutes). Phase 1 (to 4-Dec-2026): 3:15-3:30 PM; from 7-Dec-2026: 3:30-3:40 PM.
const IDXU = ["NIFTY", "BANKNIFTY", "SENSEX", "FINNIFTY", "MIDCPNIFTY", "BANKEX"];
function casLock(symbol) {
  const d = new Date(Date.now() + 5.5 * 3600e3), wd = d.getUTCDay(), m = d.getUTCHours() * 60 + d.getUTCMinutes();
  if (wd === 0 || wd === 6 || IDXU.includes(String(symbol || "").split(" ")[0])) return null;
  const [a, b] = d.toISOString().slice(0, 10) >= "2026-12-07" ? [930, 940] : [915, 930];
  return m >= a && m < b ? "Closing auction running (" + (a === 915 ? "3:15-3:30" : "3:30-3:40") + " PM): the stock price is hidden and its option can jump. Stock-option orders are locked until the official close is out." : null;
}

async function getJSON(env, key, dflt) { try { const v = await env.KV.get(key); return v ? JSON.parse(v) : dflt; } catch { return dflt; } }
async function settings(env) { return Object.assign({ mode: "PAPER", max_lots: 1, max_orders_per_day: 5 }, await getJSON(env, "settings", {})); }
async function token(env) { const t = await getJSON(env, "upstox_token", null); return t && t.exp > Date.now() ? t : null; }
async function upstox(env, method, url, body) {
  const t = await token(env); if (!t) throw new Error("Upstox not logged in today. Tap 'Login with Upstox'.");
  const r = await fetch(url, { method, headers: { Authorization: "Bearer " + t.access_token, Accept: "application/json", "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const d = await r.json().catch(() => ({})); if (!r.ok || d.status === "error") throw new Error((d.errors && d.errors[0] && (d.errors[0].message || d.errors[0].errorCode)) || ("Upstox HTTP " + r.status));
  return d;
}

async function relay(env, path, body) {
  if (!env.RELAY_URL || !env.RELAY_KEY) throw new Error("Direct orders are not set up (RELAY_URL / RELAY_KEY missing).");
  const t = await token(env); if (!t) throw new Error("Log in to Upstox first (daily).");
  const raw = JSON.stringify(Object.assign({ upstox_token: t.access_token }, body)); const ts = String(Date.now() / 1000);
  const sig = await hmac(env.RELAY_KEY, ts + "." + raw);
  const r = await fetch(env.RELAY_URL.replace(/\/$/, "") + path, { method: "POST", headers: { "Content-Type": "application/json", "X-HTI-Time": ts, "X-HTI-Sig": sig }, body: raw });
  const d = await r.json().catch(() => ({ error: "Relay did not answer" })); if (!r.ok || d.error) throw new Error(d.error || ("Relay HTTP " + r.status)); return d;
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url); const p = url.pathname;
    if (p === "/manifest.json") return J({ name: "Harsh Trading Intelligence", short_name: "HTI", start_url: "/", display: "standalone", background_color: "#EEF0ED", theme_color: "#EEF0ED",
      icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }] });
    if (p === "/icon.svg") return new Response(ICON, { headers: { "content-type": "image/svg+xml" } });
    if (p === "/privacy" || p === "/terms") return new Response(page(p === "/privacy" ? PRIVACY : TERMS), { headers: { "content-type": "text/html; charset=utf-8" } });
    if (!env.APP_PIN) {
      if (p === "/") return new Response(page(SETUP), { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    if (p === "/pin" && req.method === "POST") {
      const fails = await getJSON(env, "pin_fails", { n: 0, until: 0 });
      if (fails.until > Date.now()) return new Response(page(PINPAGE.replace("{{ERR}}", '<div class="err">Too many wrong PINs. Locked for 15 minutes.</div>')), { status: 429, headers: { "content-type": "text/html; charset=utf-8" } });
      const f = await req.formData();
      if (String(f.get("pin") || "") !== String(env.APP_PIN || "\u0000")) {
        fails.n += 1; if (fails.n >= 5) { fails.until = Date.now() + 15 * 60e3; fails.n = 0; } await env.KV.put("pin_fails", JSON.stringify(fails));
        return new Response(page(PINPAGE.replace("{{ERR}}", '<div class="err">Wrong PIN</div>')), { status: 401, headers: { "content-type": "text/html; charset=utf-8" } });
      }
      await env.KV.put("pin_fails", JSON.stringify({ n: 0, until: 0 }));
      const exp = Date.now() + 30 * 864e5; const sig = await hmac(env.APP_PIN, "hti|" + exp);
      return new Response(null, { status: 302, headers: { Location: "/", "Set-Cookie": `hti=${exp}.${sig}; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax` } });
    }
    if (!(await authed(req, env))) {
      if (p.startsWith("/api/")) return J({ error: "Enter your PIN again." }, 401);
      return new Response(page(PINPAGE.replace("{{ERR}}", "")), { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    if (p === "/dash") {
      const h = await env.KV.get("dashboard");
      const skin = '<meta name="color-scheme" content="only light"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap"><style>:root:root:root{--brand-bg:#EEF0ED;--brand-ink:#1D232B;--brand-c1:#1D232B;--brand-c2:#5C6570;--bg:#EEF0ED;--panel:#FFFFFF;--ink:#1D232B;--muted:#5C6570;--line:#D8DCDA;--soft:#F4F5F3;--accent:#24508F;--accent-ink:#FFFFFF;--f-head:var(--f-body);--f-mono:var(--f-body);--f-body:\"IBM Plex Sans\",-apple-system,\"Segoe UI\",Roboto,sans-serif;color-scheme:light}:root:root:root .td,:root:root:root .td *{--card:#FFFFFF;--ink:#1D232B;--mut:#5C6570;--line:#D8DCDA;--bg2:#F4F5F3;--g:#157347;--g-bg:#E6F2EB;--r:#B03A2E;--r-bg:#F8E8E5;--a:#7A5200;--a-bg:#F6EEDC;--fbg:transparent;--fc:#1D232B}@media print and (prefers-color-scheme:dark){:root:root:root{--brand-bg:#161A1F;--brand-ink:#E4E8EC;--brand-c1:#E4E8EC;--brand-c2:#98A1AB;--bg:#161A1F;--panel:#1D2229;--ink:#E4E8EC;--muted:#98A1AB;--line:#2F363F;--soft:#242A32;--accent:#8DADE3;--accent-ink:#161A1F;color-scheme:dark}:root:root:root .td,:root:root:root .td *{--card:#1D2229;--ink:#E4E8EC;--mut:#98A1AB;--line:#2F363F;--bg2:#242A32;--g:#5DBB89;--g-bg:#18281F;--r:#E77B6B;--r-bg:#2E1B18;--a:#D9AE62;--a-bg:#2B2417;--fbg:transparent;--fc:#E4E8EC}}body{background:var(--bg)!important;color:var(--ink);padding-bottom:110px}body,button,input,select,h1,h2,h3,b,.big,.lb,.sub,.act,svg text,code,pre{font-family:var(--f-body)!important}header.brand{background:var(--bg)!important;color:var(--ink)!important;border-bottom:1px solid var(--line)}.brand .sub,.brand p{opacity:1!important;color:var(--muted)!important}.brand a{color:var(--accent)!important}nav.tabs a[aria-current=page]{background:var(--ink)!important;color:var(--bg)!important}.td .card,.panel,.td article{border:1px solid var(--line)!important;border-radius:10px!important;box-shadow:none!important;background:var(--panel)!important}.td .chip,.td .tag,.td .tags .tag,.td .famchip{border:1px solid var(--line)!important;background:transparent!important;color:var(--ink)!important;border-radius:4px!important;text-transform:none!important;letter-spacing:0!important}.td .act{background:var(--panel)!important;border:1px solid var(--line)!important;border-radius:8px!important;box-shadow:none!important}.td details,.td .fam,.td .empty{box-shadow:none!important}.td .fam{background:transparent!important;border-radius:0!important;padding:14px 0!important;border-top:1px solid var(--line)}.td details[style]{background:var(--soft)!important;border:1px solid var(--line)!important;border-radius:8px!important}.lb,th,.panel h3{text-transform:none!important;letter-spacing:0!important}.td .act .n{color:var(--ink)!important;font-weight:600!important}.td *:not(svg):not(svg *){font-family:var(--f-body)!important}nav.tabs a{font-size:13px!important}small,.k,.td .tag{font-size:13px!important;text-transform:none!important;letter-spacing:0!important}</style>';
      return new Response(h ? h.replace(/<meta name="claude:[^>]*>/g, "").replace(/Harsh_Trading_Intelligence/g, "HTI research").replace(/ \u203a</g, "<").replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}](\u{FE0F})? ?/gu, m => /[\u2605\u2713\u2715\u2714]/u.test(m) ? m : "") + skin : page('<main><div class="card">Dashboard not uploaded yet - the next cloud update (market days) uploads it.</div></main>'), { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
    }
    const redirect = url.origin + "/upstox/callback";
    if (p === "/upstox/login") {
      if (!env.UPSTOX_API_KEY) return new Response("Add UPSTOX_API_KEY and UPSTOX_API_SECRET secrets in Cloudflare first.", { status: 400 });
      const state = crypto.randomUUID(); await env.KV.put("oauth_state", state, { expirationTtl: 900 });
      return Response.redirect(`${API}/v2/login/authorization/dialog?response_type=code&client_id=${encodeURIComponent(env.UPSTOX_API_KEY)}&redirect_uri=${encodeURIComponent(redirect)}&state=${state}`, 302);
    }
    if (p === "/upstox/callback") {
      const st = await env.KV.get("oauth_state"); if (!st || st !== url.searchParams.get("state")) return new Response("Login link expired. Go back and tap Login with Upstox again.", { status: 400 });
      const body = new URLSearchParams({ code: url.searchParams.get("code") || "", client_id: env.UPSTOX_API_KEY, client_secret: env.UPSTOX_API_SECRET, redirect_uri: redirect, grant_type: "authorization_code" });
      const r = await fetch(`${API}/v2/login/authorization/token`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded", Accept: "application/json" }, body });
      const d = await r.json().catch(() => ({}));
      if (!d.access_token) return new Response("Upstox login failed: " + JSON.stringify(d.errors || d).slice(0, 300), { status: 400 });
      // Upstox tokens expire at 3:30 AM IST the next day
      const now = new Date(Date.now() + 5.5 * 3600e3); const exp = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + (now.getUTCHours() >= 3 ? 1 : 0), 3, 30) - 5.5 * 3600e3;
      await env.KV.put("upstox_token", JSON.stringify({ access_token: d.access_token, user: d.user_name || d.user_id || "", exp }));
      return Response.redirect(url.origin + "/#orders", 302);
    }
    if (p === "/upstox/logout" && req.method === "POST") { await env.KV.delete("upstox_token"); return J({ ok: true }); }
    if (p === "/api/paper") return J(await getJSON(env, "paper", {}));
    if (p === "/api/report") {
      const d = url.searchParams.get("d") || "";
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return J({ error: "bad date" }, 400);
      return J(await getJSON(env, "report_" + d, { error: "This report is not uploaded yet." }));
    }
    if (p === "/api/state") {
      const t = await token(env); const s = await settings(env); const paper = (await getJSON(env, "paper_orders", [])).filter(o => o.date === istDate());
      const sig = await getJSON(env, "signals", { signals: [] }); const today = await getJSON(env, "count_" + istDate(), 0);
      const k = await getJSON(env, "kotak_session", null);
      return J({ signals: sig, settings: s, upstox: t ? { connected: true, user: t.user } : { connected: false }, upstox_setup: !!(env.UPSTOX_API_KEY && env.UPSTOX_API_SECRET),
                 kotak: { connected: !!(k && k.exp > Date.now()), setup: !!(env.KOTAK_CONSUMER_KEY && env.KOTAK_MOBILE && env.KOTAK_UCC) }, relay: !!(env.RELAY_URL && env.RELAY_KEY), paper_today: paper, live_orders_today: today, dashboard: DASH });
    }
    if (p === "/api/settings" && req.method === "POST") {
      const b = await req.json(); const s = await settings(env);
      if (b.mode === "LIVE" && !(env.RELAY_URL && env.RELAY_KEY)) return J({ error: "Direct orders are not set up yet (static-IP relay)." }, 400);
      if (b.mode === "LIVE") { if (b.confirm !== "LIVE" || String(b.pin) !== String(env.APP_PIN)) return J({ error: "To switch to LIVE type LIVE and your PIN." }, 400); s.mode = "LIVE"; }
      if (b.mode === "PAPER") s.mode = "PAPER";
      if (b.max_lots) s.max_lots = Math.max(1, Math.min(10, Number(b.max_lots) | 0));
      if (b.max_orders_per_day) s.max_orders_per_day = Math.max(1, Math.min(20, Number(b.max_orders_per_day) | 0));
      await env.KV.put("settings", JSON.stringify(s)); return J(s);
    }
    if (p === "/api/ltp") {
      try { const d = await upstox(env, "GET", `${API}/v3/market-quote/ltp?instrument_key=${encodeURIComponent(url.searchParams.get("key"))}`); const v = Object.values(d.data || {})[0]; return J({ ltp: v ? v.last_price : null }); }
      catch (e) { return J({ ltp: null, error: e.message }); }
    }
    if (p === "/api/order" && req.method === "POST") {
      const b = await req.json(); const s = await settings(env);
      const lots = Number(b.lots) | 0, lot = Number(b.lot) | 0, price = Math.round(Number(b.price) * 20) / 20;
      if (!b.symbol || !lot || lots < 1 || !(price > 0) || !["BUY", "SELL"].includes(b.side)) return J({ error: "Order details are incomplete." }, 400);
      if (casLock(b.symbol)) return J({ error: casLock(b.symbol) }, 400);
      if (lots > s.max_lots) return J({ error: `Limit is ${s.max_lots} lot(s) per order (change it in Settings).` }, 400);
      const rec = { id: "P" + Date.now(), date: istDate(), time: new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(11, 19), symbol: b.symbol, side: b.side, lots, qty: lots * lot, price, strategy: b.strategy, target: b.target, stop: b.stop,
                    status: b.kind === "manual" ? "Your note: placed by you in the " + (b.broker || "broker") + " app (this app sent nothing)" : "Paper trade - nothing sent" };
      const all = await getJSON(env, "paper_orders", []); all.unshift(rec); await env.KV.put("paper_orders", JSON.stringify(all.slice(0, 300)));
      return J({ ok: true, paper: true, order: rec });
    }
    if (p === "/api/live/order" && req.method === "POST") {
      const b = await req.json(); const s = await settings(env);
      if (s.mode !== "LIVE") return J({ error: "Switch to LIVE in Settings first." }, 400);
      if (casLock(b.symbol)) return J({ error: casLock(b.symbol) }, 400);
      const lots = Number(b.lots) | 0, lot = Number(b.lot) | 0;
      if (lots < 1 || lots > s.max_lots) return J({ error: `Lots must be 1-${s.max_lots} (change the limit in Settings).` }, 400);
      const sg = await getJSON(env, "signals", { signals: [] });
      const ok = (sg.signals || []).find(x => x.id === b.strategy && x.instrument_key === b.instrument_key && x.side === b.side);
      if (!ok) return J({ error: "This contract/side does not belong to that strategy - order blocked." }, 400);
      if (ok.status !== "FIRES") return J({ error: "The strategy condition is NOT met today - order blocked. It unlocks only when the card says SIGNAL NOW." }, 400);
      if (!ok.exp_profit || ok.exp_profit.gate !== "EXECUTE") return J({ error: "Probable profit (history average) is below the minimum of Rs " + (sg.min_profit_rs || 1400) + " per trade - order blocked. Paper tracking continues." }, 400);   // user rule 10-Dec-2026 (H-55)
      const stg = (sg.all_strategies || []).find(a => a.id === b.strategy);
      if (stg && /REJECTED|NOT TRADABLE/.test(String(stg.evidence || "") + String(stg.status || ""))) return J({ error: "This strategy passed history but carries high crash risk (or cannot be traded). It is tracked in paper only - order blocked." }, 400);
      const cnt = await getJSON(env, "count_" + istDate(), 0); if (cnt >= s.max_orders_per_day) return J({ error: `Daily limit of ${s.max_orders_per_day} live orders reached.` }, 400);
      try {
        const d = await relay(env, "/order", { instrument_key: b.instrument_key, symbol: b.symbol, side: b.side, qty: lots * lot, price: Number(b.price), target: b.target === "" ? null : b.target, stop: b.stop === "" ? null : b.stop, strategy: b.strategy });
        await env.KV.put("count_" + istDate(), JSON.stringify(cnt + 1), { expirationTtl: 172800 }); return J(d);
      } catch (e) { return J({ error: e.message }, 400); }
    }
    if (p === "/api/live/brackets") { try { return J(await relay(env, "/brackets", {})); } catch (e) { return J({ brackets: [], error: e.message }); } }
    if (p === "/api/live/bracket" && req.method === "POST") { const b = await req.json(); try { return J(await relay(env, "/bracket/update", b)); } catch (e) { return J({ error: e.message }, 400); } }
    if (p === "/api/live/modify" && req.method === "POST") { const b = await req.json(); try { return J(await relay(env, "/modify", b)); } catch (e) { return J({ error: e.message }, 400); } }
    if (p === "/api/live/cancel" && req.method === "POST") { const b = await req.json(); try { return J(await relay(env, "/cancel", b)); } catch (e) { return J({ error: e.message }, 400); } }
    if (p === "/api/journal/delete" && req.method === "POST") {
      const b = await req.json(); const all = (await getJSON(env, "paper_orders", [])).filter(o => o.id !== b.id); await env.KV.put("paper_orders", JSON.stringify(all)); return J({ ok: true });
    }
    if (p === "/api/orders") {
      const paper = (await getJSON(env, "paper_orders", [])).slice(0, 50); let live = [], err = null;
      try { const d = await upstox(env, "GET", `${API}/v2/order/retrieve-all`); live = (d.data || []).filter(o => o.tag === "HTI" || true).map(o => ({ order_id: o.order_id, symbol: o.trading_symbol, side: o.transaction_type, qty: o.quantity, filled: o.filled_quantity, price: o.price, avg: o.average_price, status: o.status, msg: o.status_message, time: o.order_timestamp, tag: o.tag })); }
      catch (e) { err = e.message; }
      return J({ live, paper, live_error: err, meta: await getJSON(env, "order_meta", {}) });
    }
    if (p === "/api/order/history") {
      try { const d = await upstox(env, "GET", `${API}/v2/order/history?order_id=${encodeURIComponent(url.searchParams.get("id"))}`); return J({ steps: (d.data || []).map(o => ({ status: o.status, time: o.order_timestamp || o.exchange_timestamp, msg: o.status_message, filled: o.filled_quantity, avg: o.average_price })) }); }
      catch (e) { return J({ error: e.message }, 400); }
    }
    if (p === "/kotak/login" && req.method === "POST") {
      if (!env.KOTAK_CONSUMER_KEY || !env.KOTAK_MOBILE || !env.KOTAK_UCC) return J({ error: "Add KOTAK_CONSUMER_KEY, KOTAK_MOBILE and KOTAK_UCC secrets in Cloudflare first." }, 400);
      const b = await req.json(); const H = { Authorization: env.KOTAK_CONSUMER_KEY, "neo-fin-key": "neotradeapi", "Content-Type": "application/json" };
      let r = await fetch(KOTAK + "/login/1.0/tradeApiLogin", { method: "POST", headers: H, body: JSON.stringify({ mobileNumber: env.KOTAK_MOBILE, ucc: env.KOTAK_UCC, totp: String(b.totp || "") }) });
      let d = await r.json().catch(() => ({})); const v = d.data || {};
      if (!r.ok || !v.token) return J({ error: "Kotak TOTP login failed: " + (d.message || d.errMsg || JSON.stringify(d).slice(0, 160)) }, 400);
      r = await fetch(KOTAK + "/login/1.0/tradeApiValidate", { method: "POST", headers: { Authorization: env.KOTAK_CONSUMER_KEY, sid: v.sid, Auth: v.token, "neo-fin-key": "neotradeapi", "Content-Type": "application/json" }, body: JSON.stringify({ mpin: String(b.mpin || "") }) });
      d = await r.json().catch(() => ({})); const t = d.data || {};
      if (!r.ok || !t.token) return J({ error: "Kotak MPIN check failed: " + (d.message || d.errMsg || JSON.stringify(d).slice(0, 160)) }, 400);
      const now = new Date(Date.now() + 5.5 * 3600e3); const exp = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 23, 59) - 5.5 * 3600e3;
      await env.KV.put("kotak_session", JSON.stringify({ token: t.token, sid: t.sid, server: t.hsServerId || "", base: (t.baseUrl || "").replace(/\/$/, ""), exp }));
      return J({ ok: true });
    }
    if (p === "/api/kotak/orders") {
      const k = await getJSON(env, "kotak_session", null); if (!k || k.exp < Date.now() || !k.base) return J({ connected: false, orders: [] });
      const r = await fetch(`${k.base}/quick/user/orders?sId=${encodeURIComponent(k.server)}`, { headers: { Sid: k.sid, Auth: k.token, accept: "application/json" } });
      const d = await r.json().catch(() => ({})); if (r.status === 403 || r.status === 401) { await env.KV.delete("kotak_session"); return J({ connected: false, orders: [], error: "Kotak session expired - log in again." }); }
      return J({ connected: true, orders: (d.data || []).map(o => ({ order_id: o.nOrdNo, symbol: o.trdSym, side: o.trnsTp === "B" ? "BUY" : o.trnsTp === "S" ? "SELL" : o.trnsTp, qty: o.qty, filled: o.fldQty, price: o.prc, avg: o.avgPrc, status: o.ordSt || o.stat, msg: o.rejRsn && o.rejRsn !== "--" ? o.rejRsn : "", time: o.ordDtTm || o.ordEntTm })) });
    }
    if (p === "/api/kotak/history") {
      const k = await getJSON(env, "kotak_session", null); if (!k) return J({ error: "Log in to Kotak first." }, 400);
      const r = await fetch(`${k.base}/quick/order/history?sId=${encodeURIComponent(k.server)}`, { method: "POST", headers: { Sid: k.sid, Auth: k.token, "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ jData: JSON.stringify({ nOrdNo: url.searchParams.get("id") }) }) });
      const d = await r.json().catch(() => ({})); const rows = (d.data && (d.data.data || d.data)) || [];
      return J({ steps: (Array.isArray(rows) ? rows : []).map(o => ({ status: o.ordSt || o.stat, time: o.flDtTm || o.ordDtTm || o.exCfmTm, msg: o.rejRsn && o.rejRsn !== "--" ? o.rejRsn : "", filled: o.fldQty, avg: o.avgPrc })) });
    }
    if (p === "/kotak/logout" && req.method === "POST") { await env.KV.delete("kotak_session"); return J({ ok: true }); }
    if (p === "/") return new Response(page(APP), { headers: { "content-type": "text/html; charset=utf-8" } });
    return new Response("Not found", { status: 404 });
  }
};

const ICON = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#1D232B"/><path d="M17 44 L29 31 L36 37 L47 22" fill="none" stroke="#EEF0ED" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

function page(body) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>TP</title><meta name="description" content="Private paper-trading journal for NSE index and stock options, with star ratings from 20 years of tested data and full risk disclosure. Not investment advice."><meta property="og:title" content="HTI Paper Desk – options signals for NIFTY"><meta property="og:description" content="Paper-trading journal for NSE options. Not investment advice."><meta property="og:image" content="https://hti.harshti.workers.dev/icon.svg"><meta property="og:type" content="website"><link rel="canonical" href="https://hti.harshti.workers.dev/"><meta name="theme-color" content="#EEF0ED"><meta name="color-scheme" content="only light"><link rel="manifest" href="/manifest.json"><link rel="icon" href="/icon.svg">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Outfit:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#f3f5fa;--card:#fff;--ink:#14213d;--mut:#5d6884;--line:#e2e6f0;--brand:#14213d;--g:#0a9b6b;--gbg:#e2f6ee;--r:#d8433a;--rbg:#fde9e7;--a:#b86e00;--abg:#fff1d6;--v:#5a46d8;--vbg:#ece9ff;--o:#e07b00}
@media print and (prefers-color-scheme:dark){:root{--bg:#0c111c;--card:#121a2b;--ink:#e8ecf8;--mut:#9aa5c2;--line:#26304a;--brand:#0b1428;--g:#3ddc9f;--gbg:#0f3327;--r:#ff7d74;--rbg:#3c1714;--a:#ffbe4d;--abg:#3a2a0b;--v:#a596ff;--vbg:#231d4d;--o:#ffad4a;color-scheme:dark}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,system-ui,sans-serif}
header{background:var(--brand);color:#f5f7ff;padding:calc(env(safe-area-inset-top,0px) + 14px) max(16px,env(safe-area-inset-right,0px)) 14px max(16px,env(safe-area-inset-left,0px));position:sticky;top:0;z-index:5}
header h1{font:700 1.2rem "Space Grotesk",sans-serif;margin:0}header small{opacity:.75}
.mode{display:inline-block;margin-left:8px;padding:2px 10px;border-radius:999px;font:700 .72rem Inter;letter-spacing:.05em}.PAPER{background:#ffd166;color:#3a2a0b}.LIVE{background:#ff5d5d;color:#fff}
nav{display:flex;gap:6px;margin-top:10px}nav button{flex:1;border:0;border-radius:10px;padding:9px 4px;background:rgba(255,255,255,.1);color:#fff;font:600 .9rem Inter}nav button.on{background:#ffd166;color:#14213d}
main{padding:14px max(16px,env(safe-area-inset-right,0px)) 90px max(16px,env(safe-area-inset-left,0px));display:grid;gap:12px;max-width:720px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;display:grid;gap:8px}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.pill{font:700 .72rem Inter;padding:4px 9px;border-radius:8px;letter-spacing:.03em}.FIRES{background:var(--gbg);color:var(--g)}.WAITING{background:var(--abg);color:var(--a)}
.fam{font:700 .72rem Inter;color:#fff;background:var(--v);padding:3px 9px;border-radius:999px}
.sym{font:700 1.02rem "Space Grotesk",sans-serif}.k{color:var(--mut);font-size:.72rem;text-transform:uppercase;letter-spacing:.06em}.v{font-weight:600}
.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.mut{color:var(--mut);font-size:.84rem}
.btn{border:0;border-radius:12px;padding:12px;font:700 .95rem Inter;width:100%}.buy{background:var(--g);color:#fff}.sell{background:var(--r);color:#fff}.ghost{background:transparent;border:1px solid var(--line);color:var(--ink)}.prim{background:var(--brand);color:#ffd166}
.sheet{position:fixed;inset:auto 0 0 0;background:var(--card);border-radius:20px 20px 0 0;padding:18px max(16px,env(safe-area-inset-right,0px)) calc(18px + env(safe-area-inset-bottom,0px)) max(16px,env(safe-area-inset-left,0px));box-shadow:0 -10px 40px rgba(0,0,0,.25);display:grid;gap:10px;z-index:9;max-height:88vh;overflow:auto}
.dim{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:8}
input,select{width:100%;padding:11px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:600 1rem Inter}
.step{display:flex;gap:8px;align-items:center}.step button{width:44px;height:44px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:700 1.2rem Inter}
.ok{background:var(--gbg);color:var(--g);padding:10px;border-radius:10px}.err{background:var(--rbg);color:var(--r);padding:10px;border-radius:10px}
.tl{border-left:3px solid var(--line);padding-left:12px;display:grid;gap:6px}
a{color:var(--v)}[hidden]{display:none!important}
body{font-size:16px}
header h1{font-size:1.15rem;line-height:1.15}
nav.bn{position:fixed;left:0;right:0;bottom:0;margin:0;z-index:7;display:flex;gap:0;background:var(--card);border-top:1px solid var(--line);padding:6px 8px calc(6px + env(safe-area-inset-bottom,0px))}
nav.bn button{flex:1;background:transparent;color:var(--mut);display:flex;flex-direction:column;align-items:center;gap:2px;font:600 .78rem Inter;padding:6px 0;border-radius:12px}
nav.bn button i{font-style:normal;font-size:1.25rem}nav.bn button.on{background:var(--vbg);color:var(--v)}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.tile{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:10px;text-align:center}
.tn{font:700 1.6rem "Space Grotesk",sans-serif}.tn.pos{color:var(--g)}.tk{color:var(--mut);font-size:.75rem}
.note{background:var(--abg);color:var(--ink);border-radius:12px;padding:10px 12px;font-size:.86rem}
.chips{display:flex;gap:8px;overflow-x:auto;padding:2px 0 4px;margin:0 -16px;padding-left:16px;padding-right:16px;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
.chip{flex:none;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:8px 14px;font:600 .88rem Inter}
.chip span{color:var(--mut);font-weight:500}.chip.on{background:var(--ink);color:var(--card);border-color:var(--ink)}.chip.on span{color:inherit;opacity:.7}
.sc{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--fc);border-radius:16px;padding:14px;display:grid;gap:8px;min-width:0}
.big{display:flex;align-items:center;gap:10px}.big b{font:700 2.1rem/1 "Space Grotesk",sans-serif;color:var(--fc)}.big span{color:var(--mut);font-size:.78rem;line-height:1.2}
.nm{font-weight:600;line-height:1.35;overflow-wrap:anywhere}.today{background:var(--bg);border-radius:10px;padding:8px 10px;font-size:.86rem;overflow-wrap:anywhere}
.ct{display:flex;justify-content:space-between;align-items:center;gap:10px;border:1px dashed var(--line);border-radius:12px;padding:10px}.ct .v{overflow-wrap:anywhere}
.btn.sm{width:auto;padding:10px 18px;flex:none}
.OFF{background:var(--line);color:var(--mut)}
details.tr{border-top:1px solid var(--line);padding-top:8px}details.tr summary{cursor:pointer;font-weight:600;list-style:none;display:flex;align-items:center;gap:8px}details.tr summary::after{content:"▾";margin-left:auto;color:var(--mut)}details.tr[open] summary::after{content:"▴"}
details.tr ul{margin:8px 0;padding-left:18px;font-size:.88rem;display:grid;gap:4px}
.ev{font:700 .7rem Inter;padding:3px 8px;border-radius:6px;letter-spacing:.03em}.ev.amb{background:var(--abg);color:var(--a)}.ev.red{background:var(--rbg);color:var(--r)}.ev.gry{background:var(--line);color:var(--mut)}.ev.grn{background:var(--gbg);color:var(--g)}
.shd{display:flex;gap:12px;align-items:center;position:sticky;top:-18px;background:var(--card);padding:4px 0 8px;z-index:1}.x{width:44px;height:44px;flex:none;border-radius:50%;border:1px solid var(--line);background:var(--bg);color:var(--ink);font:700 1.1rem Inter}.pos{color:var(--g)}

html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{font-size:14px;line-height:1.4}
header{padding-top:calc(env(safe-area-inset-top,0px) + 8px);padding-bottom:8px}
header h1{font-size:1rem;line-height:1.2}header h1 br{display:none}header small{font-size:.72rem;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mode{font-size:.62rem;padding:2px 8px}
main{gap:10px;padding-left:12px;padding-right:12px}
.tiles{gap:6px}.tile{padding:6px}.tn{font-size:1.25rem}.tk{font-size:.68rem}
.note{font-size:.78rem;padding:8px 10px}
.chips{margin:0 -12px;padding-left:12px;padding-right:12px;gap:6px}.chip{padding:6px 11px;font-size:.8rem}
.sc{padding:11px 12px;gap:6px;border-radius:14px}
.big b{font-size:1.55rem}.big span{font-size:.7rem}
.nm{font-size:.92rem}.mut{font-size:.78rem}.today{font-size:.8rem;padding:6px 9px}
.fam,.pill{font-size:.64rem;padding:2px 7px}
.ct{padding:8px 10px}.ct .v{font-size:.9rem;font-weight:600}.k{font-size:.64rem}
.ct.off{opacity:.75;border-style:dotted}.lock{font-size:.72rem;color:var(--mut);text-align:right;flex:none;line-height:1.3}
.btn{padding:10px;font-size:.88rem}.btn.sm{padding:8px 16px}
details.tr summary{font-size:.86rem}details.tr ul{font-size:.8rem}
nav.bn button{font-size:.68rem;padding:4px 0}nav.bn button i{font-size:1.05rem}
input,select{padding:9px;font-size:.95rem}.step button{width:40px;height:40px}
.sheet{gap:8px;font-size:.88rem}.x{width:38px;height:38px}
.pdo{font-size:.8rem;background:var(--vbg);border-radius:8px;padding:6px 8px}
.pg{display:grid;grid-template-columns:1fr 1fr;gap:6px}.pc{background:var(--bg);border-radius:8px;padding:5px 8px;min-width:0}.pv{font-size:.78rem;font-weight:600;overflow-wrap:anywhere;line-height:1.3}.pv.g{color:var(--g)}.pv.r{color:var(--r)}
.warn{background:var(--rbg);color:var(--r);border-radius:8px;padding:6px 8px;font-size:.78rem;font-weight:600}
#splash{position:fixed;inset:0;z-index:50;display:grid;place-items:center;background:var(--bg);color:var(--text);transition:opacity .3s}
#splash.gone{opacity:0;pointer-events:none}.sp-in{display:grid;justify-items:center;gap:8px;animation:pop .45s ease-out}
.sp-in b{font:700 1.25rem "Space Grotesk",sans-serif}.sp-in span{color:#ffd166;font:600 .9rem Inter;letter-spacing:.2em;text-transform:uppercase}
.sp-logo{display:flex;align-items:flex-end;gap:5px;height:44px}.sp-logo i{width:9px;border-radius:3px;background:#2ec4b6}.sp-logo i:nth-child(1){height:40%;background:#ffb703}.sp-logo i:nth-child(2){height:75%}.sp-logo i:nth-child(3){height:55%;background:#ffb703}.sp-logo i:nth-child(4){height:100%}
@keyframes pop{from{transform:scale(.85);opacity:0}to{transform:none;opacity:1}}
@media print and (prefers-color-scheme:dark){.sc,.tile,.chip{box-shadow:0 1px 0 rgba(255,255,255,.04) inset,0 6px 18px rgba(0,0,0,.35)}.sc{background:#151e31}}
.sc{box-shadow:0 4px 14px rgba(20,33,61,.06)}
.dbar{position:fixed;top:0;left:0;right:0;height:56px;display:flex;align-items:center;gap:12px;padding:0 16px;padding-top:env(safe-area-inset-top,0px);background:var(--bg);border-bottom:1px solid var(--line);z-index:5}.dashf.dashf2{top:56px;height:calc(100% - 56px - 54px - env(safe-area-inset-bottom,0px))}
.dashf{position:fixed;top:0;left:0;right:0;bottom:calc(54px + env(safe-area-inset-bottom,0px));width:100%;height:calc(100% - 54px - env(safe-area-inset-bottom,0px));border:0;background:var(--bg);z-index:3}
main{padding-bottom:calc(90px + env(safe-area-inset-bottom,0px))}



@property --p{syntax:"<number>";inherits:false;initial-value:0}
:root,:root[data-x]{--bg:#0E1522;--bg-deep:#0A101B;--surface:#162033;--surface-2:#1E2B44;--line:#26324A;--text:#EAF0F8;--muted:#9AA8BF;--amber:#F5B544;--amber-bg:#2A2210;--amber-text:#F3D9A0;--gain:#3DDC97;--loss:#FF7A70;--on-gain:#07281B;--on-loss:#2B0A07;
 --card:var(--surface);--ink:var(--text);--mut:var(--muted);--brand:var(--bg);--g:var(--gain);--gbg:#12352A;--r:var(--loss);--rbg:#2E1714;--a:var(--amber);--abg:var(--amber-bg);--v:var(--amber);--vbg:var(--surface-2);color-scheme:dark}
html,body{background:var(--bg);color:var(--text)}
body{font:400 14px/1.45 Inter,system-ui,sans-serif;-webkit-tap-highlight-color:transparent}
.num,.itv,.tn,.heroN,.stripN,.ring-in,.v,.pv,input{font-family:"Space Grotesk",Inter,sans-serif;font-variant-numeric:tabular-nums}
*:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
header.hd{position:static;background:var(--bg);color:var(--text);padding:calc(env(safe-area-inset-top,0px) + 20px) 20px 6px;display:grid;gap:14px}
.hrow{display:flex;justify-content:space-between;align-items:center;gap:10px}
header.hd h1{font:700 20px/1.2 "Space Grotesk",sans-serif;letter-spacing:-.01em;margin:0}
.mode{font:600 12px Inter;padding:4px 10px;border-radius:999px;background:var(--amber-bg);color:var(--amber);letter-spacing:0;text-transform:none}.mode.LIVE{background:#2E1714;color:var(--loss)}
.itiles{display:flex;gap:8px}.it{flex:1;background:var(--surface);border-radius:14px;padding:10px 12px;min-width:0}.itk{font-size:13px;color:var(--muted)}.itv{font-weight:600;font-size:18px;transition:color .3s}
.itv.fl-g{color:var(--gain)}.itv.fl-r{color:var(--loss)}.arr{font-size:11px;margin-left:4px}
main{padding:14px 20px calc(120px + env(safe-area-inset-bottom,0px));gap:14px;max-width:720px}
.card,.sc{background:var(--surface);border:0;border-left:0;border-radius:20px;padding:16px;gap:12px;box-shadow:none}
@media print and (prefers-color-scheme:dark){.sc,.tile,.chip{box-shadow:none}.sc{background:var(--surface)}}
.hero{background:var(--surface);border-radius:24px;padding:22px 20px;display:grid;gap:16px}
.heroRow{display:flex;align-items:baseline;gap:12px}.heroN{font-weight:700;font-size:72px;line-height:1;letter-spacing:-.03em}.heroT{font-size:18px;font-weight:500;line-height:1.3}
.heroTiles{display:flex;gap:10px}.strip{flex:1;background:var(--bg);border-radius:14px;padding:10px 12px;min-width:0}.stripN{font-weight:600;font-size:22px}
.note{background:var(--amber-bg);color:var(--amber-text);border-radius:16px;padding:14px 16px;display:flex;gap:12px;align-items:flex-start;font-size:14px;line-height:1.45}.note svg{color:var(--amber);margin-top:1px}
.chips{position:relative;display:flex;gap:8px;overflow-x:auto;flex-wrap:nowrap;margin:0 -20px;padding:2px 20px 4px;scrollbar-width:none}
.chip{position:relative;z-index:1;flex:none;height:44px;padding:0 16px;border:0;border-radius:999px;background:var(--surface);color:var(--text);font:500 14px Inter;transition:color .2s}
.chip span{color:var(--muted);font-weight:500}.chip.on{background:transparent;color:#1A1300}.chip.on span{color:#1A1300;opacity:.7}
.chipbg{position:absolute;z-index:0;left:0;top:2px;height:44px;border-radius:999px;background:var(--amber);transition:transform .25s cubic-bezier(.34,1.4,.64,1),width .25s}
.lst{display:grid;gap:14px}
.row{gap:8px}
.fam{background:var(--surface-2);color:var(--muted);font:600 12px Inter;padding:4px 10px;border-radius:999px}
.pill,.ev{font:600 12px Inter;padding:4px 10px;border-radius:999px;letter-spacing:0}
.pill,.ev,.fam{text-transform:lowercase;display:inline-block}.pill::first-letter,.ev::first-letter,.fam::first-letter{text-transform:uppercase}
.FIRES{background:var(--gain);color:var(--on-gain)}.WAITING{background:var(--amber-bg);color:var(--amber)}.OFF{background:var(--surface-2);color:var(--muted)}
.ev.amb{background:var(--amber-bg);color:var(--amber)}.ev.red{background:#2E1714;color:var(--loss)}.ev.gry{background:var(--surface-2);color:var(--muted)}.ev.grn{background:var(--gain);color:var(--on-gain)}
.scTop{display:flex;justify-content:space-between;align-items:center;gap:12px}.nm{font-size:16px;font-weight:600;line-height:1.35}
.ring{flex:none;width:56px;height:56px;border-radius:50%;background:conic-gradient(var(--gain) calc(var(--p)*1%),var(--line) 0);display:grid;place-items:center;transition:--p .7s ease-out}
.ring-in{width:44px;height:44px;border-radius:50%;background:var(--surface);display:grid;place-items:center;font:700 15px "Space Grotesk",sans-serif}
.k{font-size:13px;color:var(--muted);text-transform:none;letter-spacing:0}.mut{font-size:13px;color:var(--muted)}
.pdo,.today,.ct,.pc{background:var(--bg);border-radius:14px;padding:10px 12px;font-size:13px}
.pg{gap:8px}.pv{font-size:13px;font-weight:600;line-height:1.35}.pv.g{color:var(--gain)}.pv.r{color:var(--loss)}
.warn{display:flex;gap:8px;align-items:flex-start;background:#2E1714;color:var(--loss);border-radius:14px;padding:10px 12px;font-size:13px;font-weight:600}
.ct{border:0}.ct.off{opacity:1}.ct .v{font-size:15px;font-weight:600}
.lock{display:flex;gap:6px;align-items:center;color:var(--muted);font-size:13px;line-height:1.3;text-align:left}
.btn{min-height:44px;border-radius:12px;font:600 14px Inter;padding:10px 16px;border:0;transition:transform .1s,background .1s}
.btn.buy{background:var(--gain);color:var(--on-gain)}.btn.sell{background:var(--loss);color:var(--on-loss)}.btn.prim{background:var(--amber);color:#1A1300}.btn.ghost{background:var(--surface-2);color:var(--text);border:0}
.btn:disabled,.btn[disabled]{background:var(--surface-2)!important;color:var(--muted)!important;opacity:1!important}
.btn.sm{min-width:72px}
details.tr{border-top:1px solid var(--line);padding-top:12px}details.tr summary{font-size:14px;min-height:28px}details.tr ul{font-size:13px}
.ok{background:var(--gbg);color:var(--gain);border-radius:14px}.err{background:#2E1714;color:var(--loss);border-radius:14px}
.btn:active,.chip:active,details.tr summary:active,.card:active{transform:scale(.98)}.card:active{background:var(--surface-2)}
input,select{background:var(--bg);border:1px solid var(--line);color:var(--text);border-radius:12px;font-size:15px;min-height:44px}
.step button{width:44px;height:44px;border-radius:12px;background:var(--surface-2);border:0;color:var(--text)}
.sheet{background:var(--surface);border-radius:24px 24px 0 0;gap:12px;font-size:14px;padding:20px 20px calc(20px + env(safe-area-inset-bottom,0px))}.shd{background:var(--surface)}.x{width:44px;height:44px;background:var(--surface-2);border:0;color:var(--muted)}
.dim{background:rgba(5,9,16,.6)}

nav.bn{position:fixed;left:16px;right:16px;bottom:max(16px,env(safe-area-inset-bottom,0px));height:64px;border-radius:28px;display:flex;align-items:center;justify-content:space-between;gap:0;padding:0 8px;margin:0;z-index:7;
 background:var(--surface);border:1px solid rgba(255,255,255,.08);transition:transform .25s,opacity .25s}
@supports ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){nav.bn{background:rgba(22,32,51,.72);backdrop-filter:blur(18px) saturate(140%);-webkit-backdrop-filter:blur(18px) saturate(140%)}}
nav.bn.shy{transform:scale(.96);opacity:.85}
nav.bn button{position:relative;z-index:1;flex:1;min-width:64px;min-height:48px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;background:transparent!important;color:var(--muted);font:600 12px Inter;border:0;padding:0;border-radius:20px}
nav.bn button svg{width:22px;height:22px}nav.bn button.on{color:var(--amber)}
nav.bn button.pop svg{animation:ipop .25s ease-out}@keyframes ipop{50%{transform:scale(1.1)}}
.bub{position:absolute;z-index:0;left:0;top:8px;height:48px;border-radius:20px;background:rgba(245,181,68,.16);transition:transform .25s cubic-bezier(.34,1.4,.64,1),width .25s}
iframe.dashf{bottom:0!important;height:100%!important}.dashf.dashf2{top:56px!important;height:calc(100% - 56px)!important}

#splash{background:var(--bg);color:var(--text);transition:opacity .2s}
#splash .sp-in{animation:spin .25s ease-out both}@keyframes spin{from{opacity:0;transform:scale(.94)}to{opacity:1;transform:none}}
#splash .sp-in b{font:700 22px "Space Grotesk",sans-serif}#splash .sp-in span{color:var(--muted);font:400 14px Inter;letter-spacing:0;text-transform:none}
.sp-logo i{background:var(--gain)}.sp-logo i:nth-child(1),.sp-logo i:nth-child(3){background:var(--amber)}

.rise{animation:rise .25s ease-out both}@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.skel{height:150px;border-radius:24px;background:linear-gradient(100deg,var(--surface) 40%,var(--surface-2) 50%,var(--surface) 60%) 0 0/200% 100%;animation:shim 1.6s linear infinite}.skel.s2{height:110px;border-radius:20px}
@keyframes shim{to{background-position:-200% 0}}
#ptr{position:fixed;top:calc(env(safe-area-inset-top,0px) + 10px);left:50%;transform:translateX(-50%);z-index:20;opacity:0;transition:opacity .15s;pointer-events:none}
#ptr.show{opacity:1}#ptr i{display:block;width:28px;height:28px;border-radius:50%;background:conic-gradient(var(--amber) calc(var(--pp,0)*1%),transparent 0);-webkit-mask:radial-gradient(circle,transparent 10px,#000 11px);mask:radial-gradient(circle,transparent 10px,#000 11px)}
#ptr.spin i{animation:rot .7s linear infinite;background:conic-gradient(var(--amber) 70%,transparent 0)}@keyframes rot{to{transform:rotate(1turn)}}
.srow{display:flex;justify-content:space-between;align-items:center}.st{color:var(--amber);font-size:18px;letter-spacing:2px}.st0{color:var(--line)}
.sm3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.sm3 .stripN{font-size:17px}.sm3 .mut{font-size:13px;line-height:1.25}
.hbtn{flex:none;width:44px;height:44px;border-radius:50%;background:var(--surface);color:var(--muted);display:grid;place-items:center}.lnk{display:flex!important;flex-direction:row;justify-content:space-between;align-items:center;text-decoration:none;color:var(--text)}.lnk svg{color:var(--amber)}
.sec{font:600 17px "Space Grotesk",sans-serif;margin:8px 0 0}.pos{color:var(--gain)}.neg{color:var(--loss)}nav.bn button{min-width:56px}
.herotap{background:none;border:0;color:inherit;text-align:left;padding:0;cursor:pointer;width:100%}.tapme{display:block;font-size:13px;color:var(--gain);font-weight:600;margin-top:4px}
header.hd small{font-size:13px}.hrow h1{flex:1;min-width:0}.mode{white-space:nowrap;flex:none}
.sheet .note{display:block}.sheet .note b{color:var(--amber)}
.sheet .card{background:var(--bg)}

:root{--s5:#d28e05;--s4:#9887ef;--s3:#00a888;--s2:#338ced;--s1:#5f6878;--acc:#F5B544}
body[data-tab=home]{--acc:#F5B544}body[data-tab=signals]{--acc:#3DDC97}body[data-tab=paper]{--acc:#9887ef}body[data-tab=orders]{--acc:#338ced}body[data-tab=settings]{--acc:#9AA8BF}
nav.bn button.on{color:var(--amber)!important}.bub{background:rgba(245,181,68,.16)!important}nav.bn{background:#162033!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important;max-width:560px;margin:0 auto!important}#m{padding-bottom:120px}.ft{margin:20px 0 8px;padding:14px;border-radius:16px;background:var(--surface);color:var(--muted);font-size:13px;line-height:1.5}.ft a{color:var(--amber)}.ft b{color:var(--text)}.sec{color:var(--acc)}
article.sc[data-s]{border-top:4px solid var(--sc,var(--line))!important}
article.sc[data-s="5"]{--sc:var(--s5)}article.sc[data-s="4"]{--sc:var(--s4)}article.sc[data-s="3"]{--sc:var(--s3)}article.sc[data-s="2"]{--sc:var(--s2)}article.sc[data-s="1"]{--sc:var(--s1)}
article.sc[data-s] .st{color:var(--sc)}
.sb{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:4px 10px;font:700 12px Inter;letter-spacing:.02em;background:color-mix(in srgb,var(--sc,var(--s1)) 20%,transparent);color:var(--text)}
.sb i{width:8px;height:8px;border-radius:50%;background:var(--sc,var(--s1))}
.trust{display:grid;gap:8px;border-radius:20px;padding:14px;background:var(--surface)}
.trust b{font:700 17px "Space Grotesk",sans-serif}.trust .t2{color:var(--muted);font-size:14px}
.kp{background:rgba(255,255,255,.05);border-radius:16px;padding:10px;display:grid;gap:2px}.kp .n{font:700 22px "Space Grotesk",sans-serif}.kp .l{color:var(--muted);font-size:13px;line-height:1.25}
.todo{border-radius:20px;padding:14px;background:var(--surface);display:grid;gap:6px;border-left:6px solid var(--acc)}.todo b{font-size:16px}
.sbars{display:grid;gap:10px}.sbar{display:grid;grid-template-columns:64px 1fr 36px;align-items:center;gap:8px;background:none;border:0;color:var(--text);padding:6px 0;font:600 14px Inter;text-align:left;cursor:pointer;min-height:44px}
.sbar .tr{height:14px;border-radius:7px;background:var(--surface-2);overflow:hidden}.sbar .fl{height:100%;border-radius:0 4px 4px 0;background:var(--sc)}
.sbar .lb{display:flex;align-items:center;gap:6px}.sbar .lb i{width:10px;height:10px;border-radius:50%;background:var(--sc)}.sbar .cn{justify-self:end;font-variant-numeric:tabular-nums;white-space:nowrap}.kp .n{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chart{position:relative}.chart svg{display:block;width:100%;height:auto;overflow:visible}.chart .tip{position:absolute;pointer-events:none;background:var(--bg-deep);border:1px solid var(--line);border-radius:10px;padding:6px 8px;font-size:13px;white-space:nowrap;transform:translate(-50%,-110%);opacity:0;transition:opacity .1s}
.chart .tip.on{opacity:1}.ax{fill:var(--muted);font:500 10px Inter}.gl{stroke:var(--line);stroke-width:1}
.hgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.hlink{border-radius:18px;padding:14px;background:var(--surface);color:var(--text);text-decoration:none;display:grid;gap:4px;border:0;text-align:left;font:inherit;cursor:pointer;min-height:44px}
.hlink b{font-size:15px}.hlink span{color:var(--muted);font-size:13px}.hlink.a1{border-top:4px solid #3DDC97}.hlink.a2{border-top:4px solid #9887ef}.hlink.a3{border-top:4px solid #338ced}.hlink.a4{border-top:4px solid #F5B544}
#m.homem{padding-bottom:120px}
.ess{display:grid;gap:6px;background:var(--bg);border-radius:14px;padding:12px;font-size:15px}.ess i{font-style:normal;margin-right:6px}.ess .ek{color:var(--muted)}
.sumc .sumg{display:grid;grid-template-columns:1fr 1fr;gap:8px}.sumc .sumg>div{background:var(--bg);border-radius:12px;padding:8px 10px;display:grid;gap:2px;min-width:0}.sumc .k{color:var(--muted);font-size:13px}
.langb{justify-self:start;background:rgba(255,255,255,.08);border:0;color:var(--text);border-radius:999px;padding:6px 12px;font:700 13px Inter;cursor:pointer;min-height:36px}
.fresh{display:inline-block;margin-top:6px;border-radius:10px;padding:6px 10px;font:700 13px Inter}.fresh.ok{background:#12352A;color:#3DDC97}.fresh.bad{background:#2E1714;color:#FF7A70;display:block}
.kp .n{font-size:clamp(15px,4.6vw,22px)!important;overflow:visible!important;text-overflow:clip!important}
.kl{display:grid;gap:4px;background:var(--bg);border-radius:12px;padding:10px 12px;font-size:14px}.kl i{font-style:normal;margin-right:6px}
details.fp>summary{cursor:pointer;color:var(--amber);font-weight:600;padding:8px 0;min-height:44px;display:flex;align-items:center}
.lnk2{background:none;border:0;color:var(--amber);font:600 14px Inter;padding:4px 0;cursor:pointer;min-height:32px}
.tbl th[scope=row]{color:var(--text)}
[data-go]{cursor:pointer;position:relative;-webkit-tap-highlight-color:transparent;transition:transform .12s}[data-go]:active{transform:scale(.97)}[data-go]:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
.go::after{content:"›";position:absolute;right:6px;top:2px;color:var(--amber);font:700 14px Inter;opacity:.7}.kp.go{padding-right:14px}
.flash{animation:flash 1.4s ease-out}@keyframes flash{0%,40%{box-shadow:0 0 0 3px var(--amber)}100%{box-shadow:0 0 0 0 transparent}}
a.brand{color:inherit;text-decoration:none}a.brand .ext{font:600 12px Inter;color:var(--muted);-webkit-text-fill-color:var(--muted);margin-left:6px}
.stx{display:inline-flex;align-items:center;border-radius:8px;padding:4px 8px;font:700 13px Inter;letter-spacing:.02em}.st-rely{background:#12352A;color:#3DDC97}.st-test{background:#1E2B44;color:#9AA8BF}.st-risk{background:#2E1714;color:#FF7A70}
article.sc.dem{opacity:.86;border-top:4px solid var(--line)!important}article.sc.dem .nm{color:var(--muted)}
.tbl{width:100%;border-collapse:collapse;font-size:13px}.tbl th,.tbl td{text-align:left;padding:6px 4px;border-bottom:1px solid var(--line)}.tbl td.n{text-align:right;font-variant-numeric:tabular-nums}
.chart{max-width:420px}
.hgrid>*,.sm3>*,.kpi>*,#m>*,.sc>*,.card>*,details>*{min-width:0}.row>div{min-width:0}.row b,.mut{overflow-wrap:anywhere}.hlink{width:100%;overflow-wrap:anywhere}.sm3 .mut,.kp .l{overflow-wrap:anywhere}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}

:root,:root[data-x]{--font:"IBM Plex Sans",-apple-system,"Segoe UI",Roboto,sans-serif;
 --bg:#EEF0ED;--bg-deep:#E4E7E3;--surface:#FFFFFF;--surface-2:#F4F5F3;--line:#D8DCDA;--text:#1D232B;--muted:#5C6570;
 --amber:#24508F;--amber-bg:#E9EEF6;--amber-text:#1D232B;--gain:#157347;--loss:#B03A2E;--on-gain:#FFFFFF;--on-loss:#FFFFFF;
 --card:var(--surface);--ink:var(--text);--mut:var(--muted);--brand:var(--bg);--g:var(--gain);--gbg:#E6F2EB;--r:var(--loss);--rbg:#F8E8E5;--a:#7A5200;--abg:#F6EEDC;--v:var(--amber);--vbg:var(--amber-bg);
 --s5:#7A5200;--s4:#5546B0;--s3:#157347;--s2:#24508F;--s1:#5C6570;--acc:var(--amber);color-scheme:only light}
@media print and (prefers-color-scheme:dark){:root,:root[data-x]{--bg:#161A1F;--bg-deep:#111418;--surface:#1D2229;--surface-2:#242A32;--line:#2F363F;--text:#E4E8EC;--muted:#98A1AB;
 --amber:#8DADE3;--amber-bg:#202A3A;--amber-text:#E4E8EC;--gain:#5DBB89;--loss:#E77B6B;--on-gain:#0D1F15;--on-loss:#2A0E0A;--gbg:#18281F;--rbg:#2E1B18;--a:#D9AE62;--abg:#2B2417;
 --s5:#D9AE62;--s4:#A89CF0;--s3:#5DBB89;--s2:#8DADE3;--s1:#98A1AB;color-scheme:dark}}
html,body{background:var(--bg)!important;color:var(--text)}
body,button,input,select,textarea{font-family:var(--font)!important}
body{font-size:15px;line-height:1.5;-webkit-font-smoothing:antialiased}
*,.num,.itv,.tn,.heroN,.stripN,.ring-in,.v,.pv,input,.kp .n,.sym,.sec,h1,h2,.trust b{font-family:var(--font)!important}
.num,.itv,.tn,.heroN,.stripN,.ring-in,.v,.pv,.kp .n,.bign,.stv,.prv,.segn,.pb,td.n{font-variant-numeric:tabular-nums lining-nums}
header.hd{padding:calc(env(safe-area-inset-top,0px) + 14px) 18px 2px;gap:12px}
.hrow{align-items:center}.hrow a.brand{flex:1;min-width:0;color:var(--text);text-decoration:none}
.wm{margin:0;display:flex;align-items:center;gap:10px;font:600 16px/1.2 var(--font)!important}
.wm i{display:inline-block;width:22px;height:22px;border-radius:5px;background:var(--text);position:relative;flex:none}
.wm i::after{content:"";position:absolute;left:5px;right:5px;bottom:6px;height:9px;border-left:2px solid var(--bg);border-bottom:2px solid var(--bg);transform:skewX(-14deg)}
.wm span{font-weight:400;color:var(--muted);font-size:14px}
.mode{background:transparent!important;color:var(--muted)!important;border:1px solid var(--line)!important;font:500 12px var(--font)!important;letter-spacing:0!important;text-transform:none!important;padding:3px 9px!important;border-radius:6px!important}
.mode.LIVE{color:var(--loss)!important;border-color:var(--loss)!important}
.itiles{gap:0;background:var(--surface);border:1px solid var(--line);border-radius:10px}.it{background:transparent;border:0;border-radius:0;padding:8px 12px}.it+.it{border-left:1px solid var(--line)}
.itk{font-size:12px;color:var(--muted)}.itv{font-size:16px;font-weight:500}
main{gap:10px;padding-left:18px;padding-right:18px}
.card,.sc,.hero,.todo,.trust,.ft,.sumc,.seg{background:var(--surface)!important;border:1px solid var(--line)!important;border-radius:10px!important;box-shadow:none!important}
.hlink{background:transparent!important;border:0!important;border-radius:0!important;border-top:1px solid var(--line)!important;padding:12px 2px!important;box-shadow:none!important}
.hgrid{gap:0 18px}
.todo{border-left:3px solid var(--amber)!important;border-radius:0 10px 10px 0!important}
article.sc[data-s]{border-top:1px solid var(--line)!important;border-left:3px solid var(--sc,var(--line))!important}
.trust{background:var(--surface)!important}
.sec{font:600 16px/1.3 var(--font)!important;color:var(--text)!important;text-transform:none!important;letter-spacing:0!important;margin:18px 0 0!important}
.k{font-size:13px;color:var(--muted);text-transform:none;letter-spacing:0}
.mut{color:var(--muted)}
.fam,.pill,.ev,.tg,.stx,.sb{text-transform:none!important;letter-spacing:0!important;border-radius:4px!important;font:500 12px var(--font)!important}
.pill::first-letter,.ev::first-letter,.fam::first-letter{text-transform:none}
.chip{height:34px;border:1px solid var(--line);background:var(--surface);font:500 14px var(--font)!important;border-radius:6px;transition:none}
.chip.on,.chip.on span{color:var(--surface)}.chipbg{height:34px;top:2px;background:var(--text);border-radius:6px;transition:none!important}
.FIRES{background:var(--gbg);color:var(--gain)}.WAITING{background:var(--abg);color:var(--a)}.OFF{background:var(--surface-2);color:var(--muted)}
.btn{border-radius:8px;font:600 15px var(--font)!important}
.btn.prim{background:var(--text);color:var(--surface)}.btn.buy{background:var(--gain);color:var(--on-gain)}.btn.sell{background:var(--loss);color:var(--on-loss)}.btn.ghost{background:transparent;border:1px solid var(--line)}
.note{background:var(--surface-2);color:var(--text);border:1px solid var(--line);border-radius:8px}.note svg{color:var(--muted)}
.warn{background:var(--rbg);border-radius:8px}.ok{background:var(--gbg);border-radius:8px}.err{background:var(--rbg);border-radius:8px}
.pdo,.today,.ct,.pc,.ess,.kl,.strip,.sumc .sumg>div{background:var(--surface-2)!important;border-radius:6px!important}
.heroN{font-weight:600;letter-spacing:-.02em}
.ring{background:conic-gradient(var(--gain) calc(var(--p)*1%),var(--line) 0)}.ring-in{background:var(--surface);font-weight:600}
nav.bn{left:0!important;right:0!important;bottom:0!important;height:auto;border-radius:0!important;max-width:none!important;margin:0!important;padding:2px 6px calc(2px + env(safe-area-inset-bottom,0px))!important;
 background:var(--surface)!important;border:0!important;border-top:1px solid var(--line)!important;backdrop-filter:none!important;-webkit-backdrop-filter:none!important;transition:none}
nav.bn button{font:500 11px var(--font)!important;min-height:52px;color:var(--muted);gap:3px}nav.bn button.on{color:var(--text)!important}nav.bn button.on svg{stroke-width:2.3}nav.bn button svg{width:21px;height:21px}
nav.bn.shy{transform:none;opacity:1}nav.bn button.pop svg{animation:none}
.bub,#splash{display:none!important}
.rise{animation:none!important}.skel{animation:none!important;background:var(--surface)!important;border:1px solid var(--line);border-radius:10px!important}
.ft{font-size:13px;background:transparent!important;border:0!important;border-top:1px solid var(--line)!important;border-radius:0!important;padding:14px 2px!important}
.ft a,.lnk2,details.fp>summary,a{color:var(--amber)}
.st-rely{background:var(--gbg);color:var(--gain)}.st-test{background:var(--surface-2);color:var(--muted)}.st-risk{background:var(--rbg);color:var(--loss)}
.fresh{font:500 13px var(--font)!important;border-radius:6px}.fresh.ok{background:var(--gbg);color:var(--gain)}.fresh.bad{background:var(--rbg);color:var(--loss)}
.chart .tip{background:var(--surface);color:var(--text);border-radius:6px}
.ev.grn{background:var(--gbg);color:var(--gain)}.ev.red{background:var(--rbg);color:var(--loss)}.ev.amb{background:var(--abg);color:var(--a)}
.sheet{background:var(--surface);border-radius:14px 14px 0 0}.shd{background:var(--surface)}.dim{background:rgba(20,24,28,.45)}
.x{border-radius:8px!important}
.go::after{display:none}
.stmt{padding:16px 16px 12px!important;gap:12px!important}
.sthd{display:flex;justify-content:space-between;align-items:baseline;gap:12px}.sthd .k{font-size:14px;color:var(--text);font-weight:500}
.bign{font:600 36px/1.05 var(--font);letter-spacing:-.02em}
.stl{display:grid;border-top:1px solid var(--line)}.stl>*{display:block;padding:9px 0;border-bottom:1px solid var(--line);font-size:15px}.stl>div{display:flex;justify-content:space-between;align-items:baseline}
.stl>div:last-child{border-bottom:0}.stl .stv{font-weight:500}.stl a{color:inherit;text-decoration:none}
.stf{font-size:13px;color:var(--muted)}
.seg{padding:0!important;overflow:hidden;gap:0!important}.segh{display:flex;justify-content:space-between;align-items:flex-end;gap:10px;padding:14px 16px 12px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.segh .k{font-size:14px;color:var(--text);font-weight:500}.segn{font:600 22px var(--font)}.segs{display:flex;gap:14px;font-size:13px;color:var(--muted);flex-wrap:wrap}.segs b{color:var(--text);font-weight:500}.segs b.pos{color:var(--gain)}.segs b.neg{color:var(--loss)}
.pl{display:grid}.pr{padding:11px 16px;border-top:1px solid var(--line);display:grid;gap:2px}.pr:first-child{border-top:0}.pr1{display:flex;align-items:baseline}.pr1 .tid{font-weight:600}
.prv{margin-left:auto;font-weight:500;white-space:nowrap;padding-left:10px}.mt{color:var(--muted);font-size:13px;line-height:1.4;overflow-wrap:anywhere}
.pb{display:inline-block;font-weight:500;color:var(--text);margin-right:8px}
.tg{display:inline-block;border-radius:4px;padding:0 5px;margin-left:8px;background:var(--surface-2);color:var(--muted);font-size:12px!important;line-height:18px}.tg.o{background:var(--amber-bg);color:var(--amber)}
.segempty{padding:14px 16px;color:var(--muted);font-size:14px}
.notes{display:grid;gap:10px}
.mt b,.segs b{white-space:nowrap}
.sm3{gap:0!important;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.strip{background:transparent!important;border-radius:0!important;padding:9px 10px 9px 0!important}.strip+.strip{border-left:1px solid var(--line);padding-left:12px!important}
.stripN{font-size:17px!important;font-weight:600}
.pg{gap:0 16px!important}.pc{background:transparent!important;border-radius:0!important;padding:7px 0!important;border-top:1px solid var(--line)}
.sumc .sumg{gap:0 16px!important}.sumc .sumg>div{background:transparent!important;border-radius:0!important;padding:8px 0!important;border-top:1px solid var(--line)}
.today{background:transparent!important;border-radius:0!important;padding:0!important;font-size:14px!important}
.heroT{font-size:15px!important;font-weight:500;color:var(--muted)}.tapme{color:var(--amber)!important;font-weight:500!important}
.todo{border-left:1px solid var(--line)!important;border-radius:10px!important}
article.sc[data-s]{border-left:1px solid var(--line)!important}

/* TP home dashboard (8-Dec-2026, user): colourful, home page only - every rule is scoped to .tp */
.tp{--tp-ink:#1B1F3B;--tp-mut:#6B7194;--tp-card:#FFFFFF;--tp-bg:#F2F3FA;--tp-v1:#5B4BF5;--tp-v2:#9B5CF6;--tp-coral:#FF6B5E;--tp-sky:#2FA7F2;--tp-amber:#FFAE1F;--tp-teal:#12B39A;--tp-up:#0E9F6E;--tp-dn:#E5484D;display:grid;gap:14px;margin:0 0 18px;color:var(--tp-ink)}
.tp *{box-sizing:border-box}
.tp .tpn{font-family:Outfit,"IBM Plex Sans",sans-serif;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.tp .tp-hi{display:flex;align-items:center;gap:12px}
.tp .tp-lg{width:44px;height:44px;border-radius:14px;display:grid;place-items:center;background:linear-gradient(135deg,var(--tp-coral),var(--tp-amber));color:#fff;font:700 18px Outfit,sans-serif;box-shadow:0 6px 16px rgba(255,107,94,.35)}
.tp .tp-hi b{display:block;font:600 19px Outfit,sans-serif}.tp .tp-hi span{color:var(--tp-mut);font-size:13px}
.tp .tp-bal{position:relative;overflow:hidden;border-radius:24px;padding:20px 20px 16px;color:#fff;background:linear-gradient(140deg,var(--tp-v1) 0%,var(--tp-v2) 100%);box-shadow:0 14px 30px rgba(91,75,245,.32)}
.tp .tp-bal:before{content:"";position:absolute;right:-50px;top:-60px;width:190px;height:190px;border-radius:50%;background:rgba(255,255,255,.12)}
.tp .tp-bal:after{content:"";position:absolute;right:40px;bottom:-80px;width:150px;height:150px;border-radius:50%;background:rgba(255,255,255,.08)}
.tp .tp-bal .tp-t{position:relative;display:flex;justify-content:space-between;font-size:13px;opacity:.9}
.tp .tp-bal .tp-n{position:relative;font:700 38px/1.1 Outfit,sans-serif;margin:8px 0 2px}
.tp .tp-bal svg{position:relative;display:block;width:100%;height:54px;margin:6px 0 8px}
.tp .tp-bal .tp-ch{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:8px}
.tp .tp-bal .tp-ch a{display:block;border-radius:14px;padding:9px 12px;background:rgba(255,255,255,.16);color:#fff;text-decoration:none;cursor:pointer}
.tp .tp-bal .tp-ch a span{display:block;font-size:12px;opacity:.85}.tp .tp-bal .tp-ch a b{font:600 16px Outfit,sans-serif}
.tp .tp-rd td{white-space:normal!important}.tp .tp-rd td:first-child{width:40%}.tp .tp-ls{margin:6px 0 0;padding-left:18px;display:grid;gap:9px;font-size:13.5px;line-height:1.45}.tp .tp-pg{display:block;height:5px;border-radius:5px;background:#EEF0F7;margin-top:6px;overflow:hidden;max-width:120px}.tp .tp-pg i{display:block;height:100%;background:#5B4BF5}.tg.ep{background:#FDECEC;color:#A4262C}.tg.ep.ok{background:#E6F6EE;color:#0B6B3A}.ep2{color:#A4262C}.ep2.ok{color:#0B6B3A}.tp .tp-bal{cursor:pointer}.tp .tp-bal .tp-more{position:relative;margin-top:10px;display:inline-block;padding:6px 12px;border-radius:999px;background:rgba(255,255,255,.22);font-size:12.5px;font-weight:600}.tp .tp-tbl2 td.pos,.tp .tp-tbl2 td .pos{color:var(--tp-up)}.tp .tp-tbl2 td.neg{color:var(--tp-dn)}.tp .tp-tbl2 td:not(:first-child){text-align:right;white-space:nowrap}.tp .tp-tbl2 td:not(:first-child),.tp .tp-tbl2 th:not(:first-child){padding-left:10px;text-align:right}.tp .tp-tbl2 td:first-child{padding-right:4px}
.tp .tp-bal .tp-ft{position:relative;margin-top:10px;font-size:12px;opacity:.85}
.tp .tp-tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.tp .tp-tile{border:0;background:var(--tp-card);border-radius:18px;padding:12px 4px 10px;display:grid;justify-items:center;gap:7px;font:500 12px "IBM Plex Sans",sans-serif;color:var(--tp-ink);cursor:pointer;box-shadow:0 2px 10px rgba(27,31,59,.06)}
.tp .tp-tile i{width:42px;height:42px;border-radius:13px;display:grid;place-items:center;color:#fff}
.tp .tp-tile:focus-visible,.tp .tp-bal a:focus-visible,.tp .tp-tbl2 tr:focus-visible{outline:3px solid var(--tp-amber);outline-offset:2px}
.tp .tp-c{background:var(--tp-card);border-radius:22px;padding:16px;box-shadow:0 2px 12px rgba(27,31,59,.06)}
.tp .tp-c h2.tp-h{margin:0 0 12px;font:600 16px Outfit,sans-serif;display:flex;justify-content:space-between;align-items:baseline}.tp .tp-c h2.tp-h small{font:400 12px "IBM Plex Sans",sans-serif;color:var(--tp-mut)}
.tp .tp-rings{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;text-align:center}
.tp .tp-ring{position:relative;width:84px;height:84px;margin:0 auto 6px}
.tp .tp-ring svg{width:84px;height:84px;transform:rotate(-90deg)}
.tp .tp-ring .tp-v{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;font:700 18px Outfit,sans-serif}
.tp .tp-rings span{font-size:12px;color:var(--tp-mut);line-height:1.3;display:block}
.tp .tp-arc{animation:tpfill 1.1s cubic-bezier(.2,.8,.2,1) both}
@keyframes tpfill{from{stroke-dashoffset:var(--full)}}
@media (prefers-reduced-motion:reduce){.tp .tp-arc{animation:none}}
.tp .tp-dn{display:grid;grid-template-columns:128px 1fr;gap:14px;align-items:center}
.tp .tp-dn .tp-ring,.tp .tp-dn .tp-ring svg{width:128px;height:128px}.tp .tp-dn .tp-ring .tp-v{font-size:13.5px;text-align:center;line-height:1.25}.tp .tp-dn .tp-ring .tp-v small{display:block;font:400 11px "IBM Plex Sans",sans-serif;color:var(--tp-mut)}
.tp .tp-lgd{display:grid;gap:10px;font-size:13px}.tp .tp-lgd div{display:grid;grid-template-columns:12px 1fr;gap:8px;align-items:start}.tp .tp-lgd i{width:12px;height:12px;border-radius:4px;margin-top:3px}.tp .tp-lgd b{display:block;font:600 15px Outfit,sans-serif}
.tp .tp-bars{display:block;width:100%;height:130px}
.tp .tp-bars div{flex:1;display:flex;flex-direction:column;height:100%}
.tp .tp-bars .tp-u,.tp .tp-bars .tp-d{flex:1;display:flex}.tp .tp-bars .tp-u{align-items:flex-end}.tp .tp-bars .tp-d{align-items:flex-start;border-top:1.5px dashed #D9DCEB}
.tp .tp-bars i{display:block;width:100%;border-radius:6px;min-height:4px}
.tp .tp-bk{display:flex;justify-content:space-between;font-size:12px;color:var(--tp-mut);margin-top:8px}
.tp .tp-tbl2{width:100%;border-collapse:collapse;font-size:13px}
.tp .tp-tbl2 th{font-weight:500;color:var(--tp-mut);text-align:left;padding:0 0 8px;font-size:12px}.tp .tp-tbl2 th:last-child,.tp .tp-tbl2 td:last-child{text-align:right}
.tp .tp-tbl2 td{padding:10px 0;border-top:1px solid #EEF0F7;vertical-align:middle}
.tp .tp-tbl2 tr[data-go]{cursor:pointer}
.tp .tp-tbl2 .tp-id{display:inline-grid;place-items:center;min-width:54px;height:26px;padding:0 6px;border-radius:9px;font:600 12px Outfit,sans-serif;color:#fff;margin-right:8px}
.tp .tp-tbl2 .tp-sy{color:var(--tp-mut);font-size:12px;display:block;margin-top:2px}
.tp .tp-up{color:var(--tp-up)}.tp .tp-dw{color:var(--tp-dn)}
.tp .tp-tbl2 td b{font:600 14px Outfit,sans-serif}
</style></head><body>${body}</body></html>`;
}

const PRIVACY = `<header><h1>Privacy</h1><small>Harsh Trading Intelligence</small></header><main><div class="card"><p>This is a personal research app. It is protected by a PIN.</p>
<p><b>What is stored:</b> the market signals, paper-trading records and the app settings, on Cloudflare (Workers KV). If you connect a broker, only a session token for that day is kept; your MPIN and passwords are never stored.</p>
<p><b>What is not done:</b> no ads, no tracking scripts, no selling or sharing of data.</p><p><b>Contact:</b> through the owner's site <a href="https://harshgangradefinance.harshgangrade100.workers.dev/">Harsh Gangrade Finance</a>.</p><p><a href="/">‹ Back to the app</a></p></div></main>`;
const TERMS = `<header><h1>Terms and risk disclosure</h1><small>Harsh Trading Intelligence</small></header><main><div class="card">
<p><b>Not investment advice.</b> This app shows research results and paper trades for personal study. It is not a recommendation to buy or sell any security, and its author is not presented here as a SEBI-registered investment adviser or research analyst.</p>
<p><b>Past results do not predict future returns.</b> Win rates and star ratings come from historical tests and paper trading.</p>
<p><b>Options can lose more than shown.</b> Selling options can lose many times the premium received; a stop-loss cannot protect against a gap at the open.</p>
<p>Every order is your own decision and your own responsibility. Check any use of these signals with a qualified, SEBI-registered professional.</p><p><a href="/">‹ Back to the app</a></p></div></main>`;
const SETUP = `<header><h1>Harsh_Trading_Intelligence</h1><small>Setup needed</small></header><main><div class="card"><b>Almost ready.</b>
<p class="mut">Cloudflare → Workers &amp; Pages → <b>hti</b> → Settings → Variables and Secrets → Add (type: Secret):</p>
<p><b>APP_PIN</b> – a 6-digit PIN you choose (required)</p>
<p class="mut">Optional, for order tracking:<br><b>UPSTOX_API_KEY</b>, <b>UPSTOX_API_SECRET</b> (Upstox developer app; redirect URL https://hti.harshti.workers.dev/upstox/callback)<br>
<b>KOTAK_CONSUMER_KEY</b> (Neo app → Invest → Trade API), <b>KOTAK_MOBILE</b> (+91…), <b>KOTAK_UCC</b> (client code)</p></div></main>`;

const PINPAGE = `<header><h1>Harsh_Trading_Intelligence</h1><small>Enter your PIN</small></header><main><form class="card" method="post" action="/pin">
<label class="k" for="pin">PIN</label><input id="pin" name="pin" type="password" inputmode="numeric" autocomplete="current-password" required>
{{ERR}}<button class="btn prim" type="submit">Open</button></form></main>`;

const APP = `<header class="hd"><div class="hrow"><a class="brand" href="https://harshgangradefinance.harshgangrade100.workers.dev/" target="_blank" rel="noopener" aria-label="HTI - open the owner's other site, Harsh Gangrade Finance"><h1 class="wm"><i aria-hidden="true"></i>HTI<span>Paper desk</span></h1></a><span id="mode" class="mode PAPER">…</span></div><div class="itiles"><div class="it" data-go="home#meter" tabindex="0" role="link" aria-label="NIFTY - open the real market meter"><div class="itk">Nifty</div><div class="itv" id="hN">—</div></div><div class="it"><div class="itk">India VIX</div><div class="itv" id="hV">—</div></div><div class="it"><div class="itk">Updated</div><div class="itv" id="hU">—</div></div></div><small id="sub" hidden>loading…</small>
</header><nav class="bn" id="bn"><span class="bub" id="bub" aria-hidden="true"></span><button data-t="home"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/></svg><span>Home</span></button><button data-t="signals"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/></svg><span>Trade</span></button><button data-t="paper"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3h6v4l4 9a3 3 0 0 1-3 4H8a3 3 0 0 1-3-4l4-9z"/><path d="M8 13h8"/></svg><span>Paper</span></button><button data-t="orders"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg><span>Orders</span></button><button data-t="settings"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/></svg><span>Settings</span></button></nav>
<div id="splash" hidden><div class="sp-in"><div class="sp-logo"><i></i><i></i><i></i><i></i></div><b>HTI</b><span>Paper trading desk</span></div></div><div id="ptr" aria-hidden="true"><i></i></div><main id="m"><div class="skel"></div><div class="skel s2"></div><div class="skel s2"></div></main><div id="dim" class="dim" hidden></div><div id="sheet" class="sheet" hidden></div>
<script>
let flt="all";
const FAM=[["all","All"],["now","Signal now"],["s5","★★★★★"],["s4","★★★★"],["s3","★★★"],["s2","★★"],["s1","★"],["+0.80","+0.80"],["SELL-80","SELL-80"],["BUY-80","BUY-80"],["RARE","Rare events"],["SWING","Stock swing"],["LOST","Lost"],["OTHER","Other"]];
const FCOL={"+0.80":"#e07b00","SELL-80":"#5a46d8","BUY-80":"#0a9b6b","RARE":"#d8433a","LOST":"#14213d","OTHER":"#2b7bd8"};
const EVC={CONDITIONAL:"amb",REJECTED:"red",INSUFFICIENT:"gry","NOT TRADABLE":"gry","NOT AUDITED":"gry",APPROVED:"grn"};
function istHM(){const d=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000);return d.getHours()*60+d.getMinutes()}
function provisional(a){const m=istHM(),wd=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000).getDay();return a&&a.status==="FIRES"&&wd>0&&wd<6&&m>=555&&m<930}
function stLabel(x,a){return x==="FIRES"?(provisional(a)?"Signal (provisional)":"SIGNAL NOW"):x}
function stCls(x){return x==="FIRES"?"FIRES":(x==="WAITING"?"WAITING":"OFF")}
function ess(p){if(!p||!Object.keys(p).length)return "";const t=x=>esc(String(x||"—").split(" (")[0].split(" - ")[0].slice(0,70));
 const risk=[p.max_loss?'max loss '+esc(p.max_loss):'',p.rr?'R:R '+esc(String(p.rr).split(" (")[0]):''].filter(Boolean).join(", ")||"—";
 return '<div class="ess"><div><i></i><span class="ek">What to do:</span> <b>'+esc(p.do||"—")+'</b></div><div><i></i><span class="ek">Target:</span> <b>'+t(p.target)+'</b></div><div><i></i><span class="ek">Stop-loss:</span> <b>'+esc(p.stop||"—")+'</b></div><div><i></i><span class="ek">Risk:</span> <b class="neg">'+risk+'</b></div></div>'}
function keyLine(p){if(!p||!Object.keys(p).length)return "";const t=x=>esc(String(x||"—").split(" (")[0].split(" - ")[0].slice(0,60));
 return '<div class="kl"><span><i></i>Target: <b>'+t(p.target)+'</b></span><span><i></i>Stop-loss: <b>'+esc(p.stop||"—")+'</b></span>'+(p.rr?'<span><i></i>Risk : reward: <b>'+esc(p.rr)+'</b></span>':'')+(p.max_loss?'<span><i></i>Max loss: <b class="neg">'+esc(p.max_loss)+'</b></span>':'')+'<span><i></i>Hold: <b>'+t(p.hold)+'</b></span></div>'}
function planH(p){if(!p||!Object.keys(p).length)return "";const c=(k,v,cl)=>v?'<div class="pc"><div class="k">'+k+'</div><div class="pv '+(cl||"")+'">'+esc(v)+'</div></div>':"";
 return (p.do?'<div class="pdo">'+esc(p.do)+'</div>':'')+'<div class="pg">'+c("Target",p.target,"g")+c("Stop-loss",p.stop,"r")+c("Risk : reward",p.rr)+c("Max loss",p.max_loss,"r")+c("Hold",p.hold)+c("Worst final result",p.worst_final,"r")+'</div>'+
 (p.worst_open?'<div class="warn">'+ICW+'<span>Worst loss while the trade was open: '+esc(p.worst_open.replace(" while open",""))+'</span></div>':'')+(p.crash?'<div class="warn">'+ICW+'<span>'+esc(p.crash)+'</span></div>':'')}
const ICW='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true" style="flex:none"><path d="M12 3 2.5 20h19L12 3z"/><path d="M12 10v4M12 17.5v.01"/></svg>';
const ICL='<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
let firstSig=true;
function cards(){const g=S.signals||{},A=g.all_strategies||[],O=g.signals||[];const byId={};O.forEach((o,i)=>{(byId[o.id]=byId[o.id]||[]).push(i)});
 const rk=a=>(a.rating||{}).rank||999;let L=A.filter(a=>flt==="all"||(flt==="now"?a.status==="FIRES":flt.startsWith("s")?((a.rating||{}).stars===+flt.slice(1)):a.family===flt));L=L.slice().sort((x,y)=>rk(x)-rk(y));
 if(!L.length)return '<div class="card mut">Nothing here right now.</div>';
 const isBad=a=>!relyOf(a)[0]&&relyOf(a)[1]!=="TESTING",good=L.filter(a=>!isBad(a)),badL=L.filter(isBad);
 return one(good)+(badL.length?'<details class="card" style="margin-top:8px"><summary><b>Passed history - but not for real money yet ('+badL.length+')</b><div class="mut">High crash risk (no stop-loss protects it) or cannot be traded on NSE. Kept so nothing is hidden and tracked in paper; orders are blocked. Tap to see why.</div></summary>'+one(badL)+'</details>':'');
 function one(L){return L.map((a,k)=>{const ord=(byId[a.id]||[]);
  const sv=(a.rating||{}).stars||1,rl=relyOf(a),dem=!rl[0]&&rl[1]!=="TESTING";
  return '<article id="c-'+slug(a.id)+'" class="sc'+(dem?' dem':'')+(firstSig?' rise':'')+'" data-s="'+(dem?"x":sv)+'" style="animation-delay:'+(k*40)+'ms"><div class="row"><span class="stx st-'+(rl[0]?"rely":dem?"risk":"test")+'">'+(rl[0]?"✓ ":dem?"⚠ ":"")+rl[1]+'</span>'+(dem?'':'<span class="sb"><i></i>'+sv+'★</span>')+'<span class="fam">'+esc(a.family)+'</span><span class="pill '+stCls(a.status)+'">'+esc(stLabel(a.status,a))+'</span></div>'+(provisional(a)?'<div class="note" style="padding:8px 12px">'+ICW+'<div>Closing-price rule: the signal must still be true on the official close. Since the closing auction (CAS) prices freeze from 3:15 PM; the close is known about 3:30 PM and options trade till about 3:40 PM. Paper trade (and any real order) only then.</div></div>':'')+
  '<div class="scTop"><div class="nm">'+esc(a.name)+'</div>'+(a.win!=null&&!dem?'<div class="ring" data-p="'+Math.round(a.win)+'" style="--p:0"><div class="ring-in">'+Math.round(a.win)+'%</div></div>':'')+'</div>'+
  ess(a.plan||{})+
  ord.map(i=>{const o=O[i],bad=!relyOf(a)[0]&&relyOf(a)[1]!=="TESTING",on=a.status==="FIRES"&&!bad;return '<div class="ct'+(on?'':' off')+'"><div style="min-width:0"><div class="k">'+(on?esc(o.side)+' now':'Contract if it fires ('+esc(o.side)+')')+'</div><div class="v num">'+esc(o.symbol)+'</div><div class="mut num">'+rs(o.price)+', lot '+esc(o.lot)+'</div>'+epLine(o.exp_profit)+'</div>'+(on&&epOk(o.exp_profit)?'<button class="btn sm '+(o.side==="BUY"?"buy":"sell")+'" data-o="'+i+'">'+(o.side==="BUY"?"Buy":"Sell")+'</button>':'<span class="lock">'+ICL+'<span>'+(bad?'Crash risk:<br>paper only':on?'Below '+rs(((S.signals||{}).min_profit_rs)||1400)+'<br>probable profit':'Waits for<br>condition')+'</span></span>')+'</div>'}).join("")+
  '<details class="fp"><summary>More: rating, today, full plan &amp; proof</summary>'+(dem?'<div class="mut">History rating '+sv+'★ (win '+Math.round((a.rating||{}).win||0)+'% before a stop-loss) - not shown as a rating because one crash can wipe out years of profit. Read why below.</div>':starH(a.rating))+(a.today?'<div class="today"><b>Today:</b> '+esc(a.today)+'</div>':'')+keyLine(a.plan||{})+planH(a.plan||{})+'</details>'+
  '<details class="tr"><summary><span class="ev '+(EVC[a.evidence]||"gry")+'">'+esc(a.evidence==="REJECTED"?"HIGH CRASH RISK":a.evidence)+'</span> Full truth</summary><ul>'+(a.truth||[]).map(t=>'<li>'+esc(t)+'</li>').join("")+'</ul>'+((a.never||[]).length?'<div class="mut"><b>Never tested:</b> '+esc(a.never.join(", "))+'</div>':'')+'</details></article>'}).join("")}}
function starH(r){if(!r)return "";const rr=r.rr==null?"no loss":"1:"+(+r.rr).toFixed(1),pf=r.pf==null?"no loss":(r.pf>=10?Math.round(r.pf):(+r.pf).toFixed(1))+"×";
 return '<div class="srow"><span class="st" aria-label="'+r.stars+' of 5 stars">'+"★".repeat(r.stars)+'<span class="st0">'+"★".repeat(5-r.stars)+'</span></span><span class="mut">#'+r.rank+' of '+(((S.signals||{}).all_strategies||[]).length||"")+'</span></div>'+
 '<div class="sm3"><div class="strip"><div class="num stripN">'+Math.round(r.win)+'%</div><div class="mut">win (weaker period)</div></div><div class="strip"><div class="num stripN">'+rr+'</div><div class="mut">risk : reward</div></div><div class="strip"><div class="num stripN">'+pf+'</div><div class="mut">profit ÷ loss</div></div></div>'}
function pnl(x){return x==null?"—":(x>0?"+":x<0?"−":"")+"₹"+Math.abs(Math.round(x)).toLocaleString("en-IN")}
function inr(x){return x==null?"—":(x<0?"−":"")+"₹"+Math.abs(Math.round(x)).toLocaleString("en-IN")}
function pc(x){return x==null?"":(x>0?"pos":x<0?"neg":"")}
function meterBox(M){M=M||{};const ks=Object.keys(M).filter(k=>M[k]&&M[k].official_chg_pct!=null);if(!ks.length)return "";
 const sg=x=>x==null?"—":(x>0?"+":"")+x+"%",row=k=>{const r=M[k];return '<tr><th scope="row">'+esc(k)+'</th><td class="n '+pc(r.official_chg_pct)+'">'+sg(r.official_chg_pct)+'</td><td class="n '+pc(r.future_chg_pct)+'"><b>'+sg(r.future_chg_pct)+'</b></td><td class="n '+pc(r.prev_auction_jump_pts)+'">'+(r.prev_auction_jump_pts==null?"—":(r.prev_auction_jump_pts>0?"+":"")+Math.round(r.prev_auction_jump_pts))+'</td></tr>'};
 const big=ks.filter(k=>Math.abs((M[k].official_chg_pct||0)-(M[k].future_chg_pct||0))>=0.2);
 return '<section class="card" id="meter"><div class="mut" style="font-size:15px"><b>Real market meter</b>, options follow the futures</div><table class="tbl"><tr><th></th><th class="n">Index</th><th class="n">Futures (real)</th><th class="n">Auction jump pts</th></tr>'+ks.map(row).join("")+'</table>'+
  (big.length?'<div class="mut">'+esc(big.join(" & "))+': index % is distorted by the last closing auction - trust the futures column.</div>':'<div class="mut">Index and futures agree today.</div>')+'<details><summary class="mut">Explain each index</summary>'+ks.map(k=>'<div class="mut" style="margin-top:6px"><b>'+esc(k)+':</b> '+esc(M[k].explain||"")+'</div>').join("")+'</details>'+(ks.some(k=>M[k].frozen_now)?'<div class="note" style="padding:8px 12px">'+ICW+'<div>Closing auction now: the index is frozen, futures and options keep trading.</div></div>':'')+'</section>'}
function casBanner(){const m=istHM(),wd=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000).getDay();return wd>0&&wd<6&&m>=915&&m<940?'<div class="note" style="border-color:var(--red,#e5484d)">'+ICW+'<div><b>Closing auction (CAS) time.</b> Stock prices are frozen while the auction runs; stock options can jump when the close comes out. Stock-option orders are locked; index options still trade.</div></div>':""}
function whyBox(o){const w=o.why,u=String(o.symbol||"").split(" ")[0];if(!w&&o.underlying_today_pct==null)return "";
 let h='<div class="card" style="margin-top:8px"><div class="mut" style="font-size:15px"><b>Why did it move?</b> '+esc(u)+(o.underlying_today_pct!=null?' index today <b class="'+pc(o.underlying_today_pct)+'">'+(o.underlying_today_pct>0?"+":"")+o.underlying_today_pct+'%</b>':'')+(o.future_today_pct!=null?', futures (real market) today <b class="'+pc(o.future_today_pct)+'">'+(o.future_today_pct>0?"+":"")+o.future_today_pct+'%</b>':'')+(w?', since entry <b class="'+pc(w.underlying_move_pct)+'">'+(w.underlying_move_pct>0?"+":"")+w.underlying_move_pct+'%</b> ('+(w.future_entry?'futures '+w.future_entry+' → '+w.future_now:w.underlying_entry+' → '+w.underlying_now)+')':'')+'</div>';
 if(w)h+='<div class="sm3"><div class="strip"><div class="num stripN '+pc(w.move_rs)+'">'+inr(w.move_rs)+'</div><div class="mut">market move</div></div><div class="strip"><div class="num stripN '+pc(w.time_rs)+'">'+inr(w.time_rs)+'</div><div class="mut">time decay</div></div><div class="strip"><div class="num stripN '+pc(w.iv_rs)+'">'+inr(w.iv_rs)+'</div><div class="mut">volatility (IV '+w.iv_entry+'% → '+w.iv_now+'%)</div></div></div><div class="mut">'+(o.side==="SELL"?"Sold option: you gain when its price falls. ":"Bought option: you gain when its price rises. ")+'An option price moves with the market, with time left and with volatility - so the market can fall while one of your trades still gains. '+esc(w.note)+'</div>';
 return h+'</div>'}
function byStrat(P){const G={},sc=P.scorecard||{};
 (P.closed||[]).forEach(c=>{(G[c.id]=G[c.id]||{c:[],o:[]}).c.push(c)});(P.open||[]).forEach(o=>{(G[o.id]=G[o.id]||{c:[],o:[]}).o.push(o)});
 const ks=Object.keys(G);if(!ks.length)return "";
 const tot=k=>G[k].c.filter(c=>!c.exit.void).reduce((a,c)=>a+(c.exit.pnl_rs||0),0);
 ks.sort((a,b)=>tot(b)-tot(a));const d=x=>esc(String(x||"").slice(0,10)),tm=x=>esc(String(x||"").slice(11,16));
 return '<h2 class="sec">Profit / loss by strategy</h2>'+ks.map(k=>{const g=G[k],cl=g.c.filter(c=>!c.exit.void),w=cl.filter(c=>c.exit.pnl_rs>0).length,op=g.o.reduce((a,o)=>a+(o.open_pnl_rs||0),0),cap=cl.reduce((a,c)=>a+(c.capital_rs||0),0),t=tot(k),v=sc[k]||{};
  const rows=g.o.map(o=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+d(o.entry_time)+'</b> '+tm(o.entry_time)+', '+esc(o.side)+' '+esc(o.symbol)+(o.reconstructed?', reconstructed':o.manual?', manual':'')+'<div class="mut">entry '+esc(o.entry)+' → now '+esc(o.ltp??"—")+', still open</div></div><b class="num '+pc(o.open_pnl_rs)+'">'+pnl(o.open_pnl_rs)+'</b></div>').join("")+
   g.c.map(c=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+d(c.entry_time)+' → '+d(c.exit.exit_time)+'</b>, '+esc(c.side)+' '+esc(c.symbol)+(c.manual?', manual':'')+'<div class="mut">entry '+esc(c.entry)+' ('+tm(c.entry_time)+') → exit '+esc(c.exit.exit)+' ('+tm(c.exit.exit_time)+'), '+esc(String(c.exit.reason||"").split(" - ")[0])+(c.return_pct!=null?', '+c.return_pct+'% on money used':'')+'</div></div>'+(c.exit.void?'<span class="pill OFF">Void</span>':'<b class="num '+pc(c.exit.pnl_rs)+'">'+pnl(c.exit.pnl_rs)+'</b>')+'</div>').join("");
  return '<article class="sc" id="ps-'+slug(k)+'"><div class="row"><b class="go" data-go="signals?f=all#c-'+slug(k)+'" tabindex="0" role="link" style="padding-right:16px">'+esc(k)+'</b><span class="st">'+"★".repeat(v.stars||0)+'</span></div><div class="mut">'+esc(v.name||"")+'</div>'+
   '<div class="sm3"><div class="strip"><div class="num stripN '+pc(t)+'">'+pnl(t)+'</div><div class="mut">booked</div></div><div class="strip"><div class="num stripN">'+cl.length+' ('+w+' won)</div><div class="mut">closed trades</div></div><div class="strip"><div class="num stripN '+pc(op)+'">'+(g.o.length?pnl(op):"—")+'</div><div class="mut">open P&amp;L</div></div></div>'+
   (cap?'<div class="mut">Money used '+inr(cap)+' → '+(cap?Math.round(t/cap*1000)/10:0)+'% return</div>':'')+'<details><summary class="mut">Trades ('+(g.c.length+g.o.length)+') - date, entry, exit</summary>'+rows+'</details></article>'}).join("")}
function paperTab(P){const T=P.totals||{};if(!P.updated)return '<div class="note">'+ICW+'<div>Paper trading starts with the next market-hours update. Every firing strategy gets one paper trade of 1 lot at the live bid/ask; results and a daily audit report appear here.</div></div>';
 let h='<section class="hero"><div class="mut" style="font-size:15px">Paper trading, since start</div><div class="heroRow" data-go="paper#p-closed" tabindex="0" role="link"><div class="heroN num '+pc(T.realised_pnl_rs)+'" style="font-size:clamp(30px,10vw,52px);white-space:nowrap">'+pnl(T.realised_pnl_rs)+'</div><div class="heroT">booked<br>profit / loss<span class="tapme">tap for closed trades</span></div></div>'+
  '<div class="sm3"><div class="strip" data-go="paper#p-open" tabindex="0" role="link"><div class="num stripN">'+(T.open||0)+'</div><div class="mut">open trades</div></div><div class="strip" data-go="paper#p-closed" tabindex="0" role="link"><div class="num stripN">'+(T.closed||0)+'</div><div class="mut">closed</div></div><div class="strip" data-go="paper#p-score" tabindex="0" role="link"><div class="num stripN">'+(T.win_pct==null?"—":T.win_pct+"%")+'</div><div class="mut">won, rule trades</div></div></div>'+
  (T.closed_capital_rs?'<div class="today">Closed trades used '+inr(T.closed_capital_rs)+' → booked '+pnl(T.realised_pnl_rs)+' = <b class="'+pc(T.return_on_capital_pct)+'">'+T.return_on_capital_pct+'% return on money used</b></div>':'')+
  '<div class="mut">Open trades now: <b class="'+pc(T.open_pnl_rs)+'">'+pnl(T.open_pnl_rs)+'</b>, updated '+esc(P.updated)+'</div></section>'+
  (T.capital_in_use_rs!=null?'<section class="card"><div class="mut" style="font-size:15px">Money needed for the open trades (1 lot each)</div><div class="heroN num" style="font-size:40px">'+inr(T.capital_in_use_rs)+'</div><div class="sm3"><div class="strip"><div class="num stripN">'+inr(T.invested_premium_rs)+'</div><div class="mut">paid for BUY trades (premium or shares)</div></div><div class="strip"><div class="num stripN">'+inr(T.margin_blocked_rs)+'</div><div class="mut">margin blocked (SELL)</div></div><div class="strip"><div class="num stripN pos">'+inr(T.premium_received_rs)+'</div><div class="mut">premium received (SELL)</div></div></div><div class="mut">SELL margin = Upstox margin calculator (SPAN + exposure, the amount the broker blocks). If the API is down a 9%-of-strike estimate is shown and labelled.</div></section>':'');
 h+='<h2 class="sec">P&amp;L by segment</h2>'+segTables(P)+spreadBox(P);
 h+=meterBox((S.signals||{}).market_meter);
 h+='<div class="note">'+ICW+'<div>Paper only: 1 lot per signal at the live bid/ask, ₹200 cost. No real order is placed. A forward win % means something after about 30 closed trades per strategy.</div></div>';
 if((P.pending||[]).length)h+='<h2 class="sec">Waiting to enter</h2><div class="card">'+P.pending.map(x=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+esc(x.id)+'</b>, '+esc(x.side)+' '+esc(x.symbol)+'<div class="mut">'+esc(x.reason)+'</div></div><span class="pill WAITING">Pending</span></div>').join("")+'</div>';
 h+='<h2 class="sec">Profit / loss over time</h2><section class="card">'+pnlLine(P)+'</section>'+byStrat(P);
 h+='<h2 class="sec" id="p-open">Open paper trades</h2>'+((P.open||[]).length?(P.open.map(o=>'<article class="sc"><div class="row"><span class="fam">'+esc(o.family)+'</span><span class="pill WAITING">'+(o.reconstructed?"Open, reconstructed":o.manual?"Open, manual":"Open")+'</span>'+epTag(o.exp_profit)+'</div>'+(o.reconstructed?'<div class="note" style="padding:8px 12px">'+ICW+'<div>'+esc(o.note||"Booked after a system bug from real 1-minute prices")+'</div></div>':o.manual?'<div class="mut">Manual entry at your request (the rule enters at the close) - not counted in the forward win %</div>':'')+'<div class="nm go" data-go="signals?f=all#c-'+slug(o.parent||o.id)+'" tabindex="0" role="link" style="padding-right:18px">'+esc(o.id)+', '+esc(o.side)+' '+esc(o.symbol)+(o.legs?' (spread)':'')+'</div>'+legsLine(o)+
  '<div class="sm3"><div class="strip"><div class="num stripN">'+esc(o.entry)+'</div><div class="mut">entry ('+esc(o.entry_basis)+')</div></div><div class="strip"><div class="num stripN">'+esc(o.ltp??"—")+'</div><div class="mut">now</div></div><div class="strip"><div class="num stripN '+pc(o.open_pnl_rs)+'">'+pnl(o.open_pnl_rs)+'</div><div class="mut">open P&amp;L</div></div></div>'+
  '<div class="pg"><div class="pc"><div class="k">Target'+(o.legs?' (spread value)':'')+'</div><div class="pv g">'+esc(o.target??"expiry")+'</div></div><div class="pc"><div class="k">Stop-loss'+(o.legs?' (spread value)':'')+'</div><div class="pv r">'+esc(o.stop??"none")+'</div></div><div class="pc"><div class="k">Worst so far</div><div class="pv r">'+inr(o.worst_open_rs)+'</div></div><div class="pc"><div class="k">Entered</div><div class="pv">'+esc(String(o.entry_time).slice(0,16))+'</div></div></div>'+(o.side==="SELL"&&o.stop==null?'<div class="note" style="padding:8px 12px">'+ICW+'<div><b>No stop-loss on this sold option.</b> The rule was tested holding to expiry (adding a stop did not help in the stop test, H-50), but a sold option can lose many times its premium in a big move. Money blocked: '+inr(o.capital_rs)+'.</div></div>':'')+whyBox(o)+(o.capital_rs!=null?'<div class="today">'+(o.side==="BUY"?"Investment":"Margin blocked")+': <b>'+inr(o.capital_rs)+'</b> <span class="mut">('+esc(o.capital_basis||"")+')</span></div>':'')+'</article>').join("")):'<div class="card mut">No open paper trade.</div>');
 (P.disclosures||[]).filter(d=>d&&d.kind==="corrections").forEach(d=>{h+='<div class="note" id="p-corr">'+ICW+'<div><b>Corrected '+esc(d.date)+' (you approved):</b> '+esc(d.why)+' '+d.items.map(x=>'<b>'+esc(x.id)+'</b> '+(x.action==="void"?'voided (was '+pnl(x.old_pnl_rs)+')':'re-booked at '+(x.new?esc(x.new.time)+' @ '+x.new.entry:'rule time')+' (was '+pnl(x.old_pnl_rs)+')')).join(", ")+'. Booked P&amp;L: '+pnl(d.old_total_rs)+' → <b>'+pnl(d.new_total_rs)+'</b>. New results are in the list below.</div></div>'});
 (P.disclosures||[]).filter(d=>d&&d.items&&d.kind!=="corrections").forEach(d=>{h+='<div class="note" id="p-disc">'+ICW+'<div><b>Audit note (SA 450) - '+esc(d.opinion||"")+':</b> some 30-Nov entries were taken before the official close. Effect on booked P&amp;L vs a rule-perfect entry (+ = shown better than it should be, − = shown worse): '+
 d.items.map(x=>'<b>'+esc(String(x.item).split(" ")[0])+'</b> '+pnl(x.rs)+(x.range_rs?' <span class="mut">('+pnl(x.range_rs[0])+' to '+pnl(x.range_rs[1])+')</span>':'')).join(", ")+'. Net '+pnl(d.net_rs)+', gross '+cmp(d.gross_rs).replace("+","")+' vs audit materiality '+cmp(d.overall_rs).replace("+","")+'. Rule-perfect booked P&amp;L would be <b>about '+pnl(d.restated_realised_rs)+'</b> (estimate: '+esc(d.limitation||"exits not re-simulated")+'). The ledger is append-only, so trades stay as booked.</div></div>'});
 h+='<h2 class="sec" id="p-closed">Closed paper trades</h2>'+((P.closed||[]).length?'<div class="card">'+P.closed.slice(0,40).map(c=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0"><div style="min-width:0"><b>'+esc(c.id)+'</b>, '+esc(c.symbol)+(c.legs?' (spread)':'')+legsLine(c)+'<div class="mut">'+esc(c.exit.reason)+', '+esc(String(c.exit.exit_time).slice(0,10))+', entry '+esc(c.entry)+' → '+esc(c.exit.exit)+(c.capital_rs?'<br>'+(c.side==="BUY"?"invested ":"margin ")+inr(c.capital_rs)+' → return <b class="'+pc(c.return_pct)+'">'+c.return_pct+'%</b>':'')+'</div></div>'+(c.exit.void?'<span class="pill OFF">Void</span>':'<b class="num '+pc(c.exit.pnl_rs)+'">'+pnl(c.exit.pnl_rs)+'</b>')+'</div>').join("")+'</div>':'<div class="card mut">No closed paper trade yet.</div>');
 const SC=Object.entries(P.scorecard||{}).sort((a,b)=>((b[1].stars||0)-(a[1].stars||0))||(b[1].closed-a[1].closed));const act=SC.filter(x=>x[1].closed||x[1].open),idle=SC.filter(x=>!(x[1].closed||x[1].open));
 h+='<h2 class="sec" id="p-score">Forward scorecard vs history</h2>'+(act.length?act.map(([k,v])=>'<div class="card go" data-go="signals?f=all#c-'+slug(k==="I7S"?"I7":k)+'" tabindex="0" role="link" aria-label="'+esc(k)+' - open the strategy card"><div class="row"><b>'+esc(k)+'</b><span class="st">'+"★".repeat(v.stars||0)+'</span></div><div class="sm3"><div class="strip"><div class="num stripN">'+(v.win_pct==null?"—":v.win_pct+"%")+'</div><div class="mut">forward win ('+v.closed+')</div></div><div class="strip"><div class="num stripN">'+(v.history_win==null?"—":Math.round(v.history_win)+"%")+'</div><div class="mut">history win</div></div><div class="strip"><div class="num stripN '+pc(v.total_pnl_rs)+'">'+pnl(v.total_pnl_rs)+'</div><div class="mut">P&amp;L</div></div></div>'+(v.capital_used_rs?'<div class="today">Money used '+inr(v.capital_used_rs)+' → earned <b class="'+pc(v.total_pnl_rs)+'">'+pnl(v.total_pnl_rs)+'</b> = <b class="'+pc(v.return_on_capital_pct)+'">'+v.return_on_capital_pct+'%</b> return</div>':'')+'<div class="mut">'+esc(v.verdict)+(v.avg_entry_vs_signal!=null?', fill vs signal price '+v.avg_entry_vs_signal:'')+'</div></div>').join(""):'<div class="card mut">No strategy has a forward trade yet.</div>')+
  (idle.length?'<details class="card tr"><summary>'+idle.length+' strategies waiting for their first signal</summary><ul>'+idle.map(([k,v])=>'<li>'+esc(k)+' '+"★".repeat(v.stars||0)+', history win '+(v.history_win==null?"—":Math.round(v.history_win)+"%")+'</li>').join("")+'</ul></details>':'');
 h+='<h2 class="sec">Daily audit reports</h2>'+((P.reports||[]).length?'<div class="chips" style="flex-wrap:wrap;margin:0;padding:0">'+P.reports.slice().reverse().map(d=>'<button class="chip rep" data-d="'+esc(d)+'">'+esc(d)+'</button>').join("")+'</div>':'<div class="card mut">The first report appears after today’s close.</div>');
 if((P.skips||[]).length)h+='<details class="card tr"><summary>Signals with no tradable contract ('+P.skips.length+')</summary><ul>'+P.skips.slice().reverse().map(x=>'<li>'+esc(x.date)+', '+esc(x.id)+' – '+esc(x.reason)+'</li>').join("")+'</ul></details>';
 return h}
function bindPaper(){document.querySelectorAll(".rep").forEach(b=>b.onclick=()=>{buzz();openReport(b.dataset.d)});bindLine()}
async function openReport(d){const sh=openSheet();sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Close">✕</button><div><div class="k">Daily audit report</div><b class="sym">'+esc(d)+'</b></div></div><div class="skel s2"></div>';$("#cx").onclick=closeSheet;
 const R=await api("/api/report?d="+encodeURIComponent(d));if(R.error){sh.innerHTML+='<div class="err">'+esc(R.error)+'</div>';return}
 const li=(a,f)=>(a&&a.length)?'<ul>'+a.map(f).join("")+'</ul>':'<div class="mut">none</div>';
 sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Close">✕</button><div><div class="k">Daily audit report'+(R.final?'':' (so far)')+'</div><b class="sym">'+esc(d)+'</b></div></div>'+
  '<div class="today">NIFTY '+esc(R.nifty??"—")+', VIX '+esc(R.vix??"—")+', system runs '+esc(R.runs_today)+', '+esc(R.version||"")+'</div>'+
  '<div class="'+((R.issues||[]).join("")==="none"?"ok":"err")+'" style="padding:10px 12px"><b>Checks:</b> '+esc((R.issues||[]).join("; "))+', ledger '+(R.ledger&&R.ledger.complete?"complete":"INCOMPLETE")+'</div>'+
  '<h2 class="sec">Strategies that fired</h2>'+li(R.fired_today,x=>'<li>'+esc(x)+'</li>')+
  '<h2 class="sec">New paper trades</h2>'+li(R.entries,t=>'<li>'+esc(t.id)+', '+esc(t.side)+' '+esc(t.symbol)+' @ '+esc(t.entry)+' ('+esc(t.entry_basis)+')</li>')+
  '<h2 class="sec">Closed today</h2>'+li(R.exits,e=>'<li>'+esc(e.id)+', '+esc(e.symbol)+', '+esc(e.reason)+', <b class="'+pc(e.pnl_rs)+'">'+inr(e.pnl_rs)+'</b></li>')+
  '<h2 class="sec">Open at the end of the day</h2>'+li(R.open,o=>'<li>'+esc(o.id)+', '+esc(o.symbol)+', open P&amp;L <b class="'+pc(o.open_pnl_rs)+'">'+inr(o.open_pnl_rs)+'</b></li>')+
  ((R.expiry||[]).length?'<h2 class="sec">Expiry today</h2>'+li(R.expiry,c=>'<li>'+esc(c.id)+', '+esc(c.symbol)+(c.exit?', '+esc(c.exit.reason)+', <b>'+inr(c.exit.pnl_rs)+'</b>':', still open')+'</li>'):'')+
  '<h2 class="sec">Totals since start</h2><div class="today">closed '+esc((R.totals||{}).closed)+', won '+esc((R.totals||{}).win_pct??"—")+'%, booked '+inr((R.totals||{}).realised_pnl_rs)+((R.totals||{}).capital_in_use_rs!=null?', money in use '+inr(R.totals.capital_in_use_rs)+' (premium '+inr(R.totals.invested_premium_rs)+' + margin '+inr(R.totals.margin_blocked_rs)+')':'')+'</div><div class="mut">'+esc(R.note||"")+'</div>'+
  '<button class="btn ghost" id="cx2">Close</button>';$("#cx").onclick=closeSheet;$("#cx2").onclick=closeSheet}
const SNAME={5:"Best",4:"Very good",3:"Good - rely",2:"Testing",1:"Testing"};
function relyOf(a){const sv=(a.rating||{}).stars||1,ev=String(a.evidence||"").toUpperCase();if(ev==="REJECTED")return [false,"HIGH CRASH RISK"];if(ev==="NOT TRADABLE"||a.status==="NOT TRADABLE")return [false,"NOT TRADABLE"];if(a.testing)return [false,"TESTING"];return sv>=3?[true,"RELY"]:[false,"TESTING"]}
function cmp(x){if(x==null)return "—";const a=Math.abs(x),sg=x>0?"+":x<0?"−":"";return sg+"₹"+(a>=1e5?(a/1e5).toFixed(a>=1e6?1:2)+"L":a>=1e3?(a/1e3).toFixed(1)+"k":Math.round(a))}
const DOW=["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];function dlab(d){if(!d)return "—";const x=new Date(d+"T12:00:00");return DOW[x.getDay()]+" "+x.getDate()+" "+["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][x.getMonth()]}
let HOL=["2026-12-25"];   // replaced by the server's NSE holiday list (signals.json "holidays") - one source
function expSession(){const n=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000),ymd=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
 const ck=ymd(n)>="2026-12-07"?940:930,tr=d=>d.getDay()>0&&d.getDay()<6&&!HOL.includes(ymd(d));let d=new Date(n);
 if(!(tr(d)&&n.getHours()*60+n.getMinutes()>=ck)){do{d.setDate(d.getDate()-1)}while(!tr(d))}return ymd(d)}
function freshChip(g){const f=(g||{}).freshness;if(!f||!f.data_date)return "";if(Array.isArray((g||{}).holidays))HOL=g.holidays;const ex=expSession();
 if(f.data_date<ex)return '<span class="fresh bad" role="alert">⚠ Old data: close of '+dlab(f.data_date)+' (expected '+dlab(ex)+') - the system has not updated after the last close; do not act</span>';
 return '<span class="fresh ok" title="Signals are built on this official close; index levels, prices and open P&amp;L are live">✓ Signals: close of '+dlab(f.data_date)+'. Prices and open P&amp;L: live</span>'}
const GLOSS=[["Call (CE)","Gains when the market goes UP. / Market upar jaaye to fayda."],["Put (PE)","Gains when the market goes DOWN. / Market neeche jaaye to fayda."],["BUY an option","You pay a small amount (premium); the most you can lose is that amount. / Sirf diya hua premium hi doob sakta hai."],["SELL an option","You receive the premium now but can lose much more if the market moves against you; needs margin. / Premium milta hai, par nuksaan bahut bada ho sakta hai."],["Premium","The price of one option. / Option ki keemat."],["Strike","The price level written in the option name (e.g. NIFTY 24400 PE). / Option ka level."],["Expiry","The last day of the option. / Option ka aakhri din."],["Lot","The fixed quantity you must trade (NIFTY 65, BANKNIFTY 30). / Kam se kam itni quantity."],["Target","Price where the trade books profit. / Yahan munafa le lo."],["Stop-loss","Price where the trade exits to stop a bigger loss; a gap at the open can fill worse. / Yahan nuksaan rok do."],["India VIX","The market's fear meter: higher = bigger expected moves. / Darr ka meter."],["Paper trade","A practice trade with no real money, to test a rule. / Bina asli paise ki trade."],["RELY / TESTING / HIGH CRASH RISK","RELY: 3★+, tradable, risk inside the budget. TESTING: still being checked. HIGH CRASH RISK: passed history but one crash can wipe out years of profit - paper only."],["Closing auction (CAS)","From 3:15/3:30 PM NSE sets the official closing price in an auction; the signals use that close. / Official close auction se banta hai."]];
function openGloss(){const sh=openSheet();sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Close">✕</button><div><div class="k">Simple words</div><b class="sym">What do these words mean?</b></div></div>'+GLOSS.map(g=>'<div class="card" style="margin-top:8px"><b>'+esc(g[0])+'</b><span class="mut">'+esc(LANG==="hi"?g[1]:String(g[1]).split(" / ")[0])+'</span></div>').join("");$("#cx").onclick=closeSheet}
document.addEventListener("click",e=>{if(e.target.closest("[data-gloss]")){e.preventDefault();openGloss()}});
function trustBox(){return '<section class="trust" id="trust"><b>Only cards marked RELY (3 stars and above) are meant to be acted on.</b><div class="t2" style="font-size:14px">Everything else is in testing or high-risk - watch only. <button class="lnk2" data-gloss>What do the words mean?</button></div><details><summary class="mut">Why?</summary><div class="t2">1 and 2 star strategies are still being tested - watch them, do not rely on them. A 3-5 star card marked HIGH CRASH RISK (passed history, but one crash can wipe out years of profit and no stop-loss protects it) or NOT TRADABLE is not for real money. Nothing is approved for real money yet; every number comes from history and from paper trading.</div></details></section>'}
function starBars(A){const c=[5,4,3,2,1].map(x=>[x,A.filter(a=>((a.rating||{}).stars||1)===x).length]),mx=Math.max(1,...c.map(x=>x[1]));
 return '<div class="sbars">'+c.map(([x,n])=>'<button class="sbar" data-sf="s'+x+'" style="--sc:var(--s'+x+')" aria-label="'+x+' star: '+n+' strategies - open the list"><span class="lb"><i></i>'+x+'★</span><span class="tr"><span class="fl" style="display:block;width:'+Math.round(n/mx*100)+'%"></span></span><span class="cn">'+n+'</span></button>').join("")+'</div><div class="mut" style="font-size:13px"><b style="color:var(--s3)">'+A.filter(a=>relyOf(a)[0]).length+' marked RELY.</b> Tap a bar to open those strategies.</div><details><summary class="mut">Show as a table</summary><table class="tbl"><tr><th>Rating</th><th class="n">Strategies</th><th class="n">RELY</th></tr>'+[5,4,3,2,1].map(x=>'<tr><td>'+x+'★</td><td class="n">'+A.filter(a=>((a.rating||{}).stars||1)===x).length+'</td><td class="n">'+A.filter(a=>((a.rating||{}).stars||1)===x&&relyOf(a)[0]).length+'</td></tr>').join("")+'</table></details>'}
function pnlLine(P){const C=(P.closed||[]).filter(c=>!c.exit.void).slice().sort((a,b)=>new Date(String(a.exit.exit_time).replace(" ","T"))-new Date(String(b.exit.exit_time).replace(" ","T")));if(C.length<1)return '<div class="mut">The profit / loss line appears after the first closed paper trade.</div>';
 let cum=0;const pts=[{d:"start",v:0,lab:"start"}].concat(C.map(c=>{cum+=c.exit.pnl_rs||0;return {d:String(c.exit.exit_time).slice(0,16).replace("T"," "),v:cum,lab:c.id+" "+pnl(c.exit.pnl_rs)}}));
 const W=320,H=160,pl=66,pr=10,pt=14,pb=22,lo=Math.min(0,...pts.map(p=>p.v)),hi=Math.max(0,...pts.map(p=>p.v)),rg=(hi-lo)||1;
 const X=i=>pl+i*(W-pl-pr)/Math.max(1,pts.length-1),Y=v=>pt+(hi-v)*(H-pt-pb)/rg,last=pts[pts.length-1].v,col=last>=0?"var(--gain)":"var(--loss)";
 const d=pts.map((p,i)=>(i?"L":"M")+X(i).toFixed(1)+" "+Y(p.v).toFixed(1)).join(" ");
 const tk=[hi,0,lo].filter((v,i,a)=>a.indexOf(v)===i);
 return '<div class="mut">Booked paper profit / loss since start (closed trades only) - now <b class="'+pc(last)+'">'+pnl(last)+'</b> (the Booked figure on the home page; the headline adds open trades).</div><div class="chart" id="pl"><svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Booked paper profit or loss over time, now '+pnl(last)+'">'+tk.map(v=>'<line class="gl" x1="'+pl+'" x2="'+(W-pr)+'" y1="'+Y(v).toFixed(1)+'" y2="'+Y(v).toFixed(1)+'"'+(v===0?'':' stroke-dasharray="3 4"')+'/><text class="ax" x="'+(pl-6)+'" y="'+(Y(v)+4).toFixed(1)+'" text-anchor="end">'+(v===0?"₹0":pnl(v))+'</text>').join("")+
  '<path d="'+d+'" fill="none" stroke="'+col+'" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'+pts.map((p,i)=>'<circle cx="'+X(i).toFixed(1)+'" cy="'+Y(p.v).toFixed(1)+'" r="4" fill="'+col+'" stroke="var(--surface)" stroke-width="2"/><rect data-i="'+i+'" x="'+Math.max(0,X(i)-14).toFixed(1)+'" y="0" width="'+(Math.min(W,X(i)+14)-Math.max(0,X(i)-14)).toFixed(1)+'" height="'+H+'" fill="transparent"/>').join("")+
  '<text class="ax" x="'+pl+'" y="'+(H-4)+'">'+esc(pts[1]?pts[1].d:"")+'</text><text class="ax" x="'+(W-pr)+'" y="'+(H-4)+'" text-anchor="end">'+esc(pts[pts.length-1].d)+'</text></svg><div class="tip" id="plt"></div></div>'+
  '<details><summary class="mut">Show as a table</summary><table class="tbl"><tr><th>Closed</th><th>Trade</th><th class="n">Result</th><th class="n">Running total</th></tr>'+pts.slice(1).map(p=>'<tr><td>'+esc(p.d)+'</td><td>'+esc(String(p.lab).split(" ")[0])+'</td><td class="n">'+esc(String(p.lab).split(" ").slice(1).join(" "))+'</td><td class="n">'+pnl(p.v)+'</td></tr>').join("")+'</table></details>'+
  '<script type="application/json" id="pld">'+JSON.stringify(pts.map(p=>[p.d,p.v,p.lab]))+'<\\/script>'}
function bindLine(){const c=$("#pl");if(!c)return;const D=JSON.parse(($("#pld")||{}).textContent||"[]"),t=$("#plt");
 c.querySelectorAll("rect[data-i]").forEach(r=>{const show=()=>{const p=D[+r.dataset.i],b=r.getBoundingClientRect(),cb=c.getBoundingClientRect();t.innerHTML='<b>'+esc(p[0])+'</b>, running total '+pnl(p[1])+'<br><span class="mut">'+esc(p[2])+'</span>';t.style.left=(b.left-cb.left+b.width/2)+"px";t.style.top="20px";t.classList.add("on")};r.onmouseenter=show;r.onclick=show;r.onmouseleave=()=>t.classList.remove("on")})}
function stratBars(P){const G={};(P.closed||[]).filter(c=>!c.exit.void).forEach(c=>G[c.id]=(G[c.id]||0)+(c.exit.pnl_rs||0));const ks=Object.keys(G).sort((a,b)=>G[b]-G[a]);if(!ks.length)return "";
 const mx=Math.max(1,...ks.map(k=>Math.abs(G[k])));
 return '<div class="sbars">'+ks.map(k=>'<div style="display:grid;gap:6px;padding-right:18px" class="go" data-go="paper#ps-'+slug(k)+'" tabindex="0" role="link" aria-label="'+esc(k)+' - open its paper trades"><div class="row"><b>'+esc(k)+'</b><b class="num '+pc(G[k])+'">'+pnl(G[k])+'</b></div><div style="display:grid;grid-template-columns:1fr 2px 1fr;align-items:center"><span style="display:flex;justify-content:flex-end">'+(G[k]<0?'<span style="display:block;height:12px;width:'+Math.max(4,Math.round(-G[k]/mx*100))+'%;border-radius:4px 0 0 4px;background:var(--loss)"></span>':'')+'</span><span style="height:20px;background:var(--line)"></span><span style="display:flex">'+(G[k]>=0?'<span style="display:block;height:12px;width:'+Math.max(4,Math.round(G[k]/mx*100))+'%;border-radius:0 4px 4px 0;background:var(--gain)"></span>':'')+'</span></div></div>').join("")+'</div><div class="mut" style="font-size:13px">Left of the line = loss (−), right = profit (+). Booked paper trades.</div><details><summary class="mut">Show as a table</summary><table class="tbl"><tr><th>Strategy</th><th class="n">Booked</th></tr>'+ks.map(k=>'<tr><td>'+esc(k)+'</td><td class="n">'+pnl(G[k])+'</td></tr>').join("")+'</table></details>'}
function segOf(t){return t.segment||(/^(NIFTY|BANKNIFTY|SENSEX|FINNIFTY|MIDCPNIFTY|BANKEX)\\b/.test(String(t.symbol||""))?"Index":"Stock")}
function legsLine(t){const L=t.legs;if(!L||L.length<2)return "";return '<div class="mt">Spread: BUY '+esc(L[0].symbol)+' at '+esc(L[0].price)+', SELL '+esc(L[1].symbol)+' at '+esc(L[1].price)+'. Net debit '+esc(t.entry)+', max loss '+inr(t.max_loss_rs)+', max profit '+inr(t.max_profit_rs)+'. Exit checked at each session close.</div>'}
function spreadOf(P,h){return ((P.shadow_spreads||{}).rows||[]).find(x=>x.hash===h)||null}
function spreadLine(P,h){const r=spreadOf(P,h);if(!r)return "";if(r.net==null)return '<div class="mt">Spread version: not available ('+esc(r.status)+')</div>';const v=r.status==="closed"?r.pnl_rs:r.open_pnl_rs;return '<div class="mt">Spread version: '+(v==null?esc(r.status):'<b class="'+pc(v)+'">'+pnl(v)+'</b>'+(r.status==="open"?' open':' booked'))+', max loss '+inr(r.max_loss_rs)+'</div>'}
function spreadBox(P){const S=P.shadow_spreads||{},R=S.rows||[];if(!R.length)return "";const m=S.summary||{};
 let h='<h2 class="sec" id="p-spread">Spread versions of the +0.80 trades</h2><section class="card seg"><div class="segh"><div><div class="k">Same trades as spreads (illustration until trades from 9 Dec 2026 are counted)</div><div class="segn '+pc(m.spread_rs)+'">'+pnl(m.spread_rs||0)+'</div></div><div class="segs"><span>Paper (no hedge) <b class="'+pc(m.naked_rs)+'">'+pnl(m.naked_rs||0)+'</b></span><span>Trades <b>'+(m.trades||0)+'</b></span><span>Counted in the test <b>'+(m.counted_h54||0)+'</b></span></div></div><div class="pl">';
 R.forEach(r=>{if(r.net==null){h+='<div class="pr"><div class="pr1"><span class="tid">'+esc(r.id)+'</span><span class="tg">No spread</span></div><div class="mt">'+esc(r.paper_symbol)+': spread not available ('+esc(r.status)+')</div></div>';return}const v=r.status==="closed"?r.pnl_rs:r.open_pnl_rs;h+='<div class="pr"><div class="pr1"><span class="tid">'+esc(r.id)+'</span><span class="tg'+(r.status==="open"?" o":"")+'">'+(r.status==="closed"?"Closed":"Open")+'</span>'+(r.manual?'<span class="tg" title="Manual or rebuilt paper entry">Not counted</span>':r.counted_h54?'':'<span class="tg" title="Entered before the forward test started on 9 Dec 2026">Before the test</span>')+'<span class="prv '+pc(v)+'">'+(v==null?"—":pnl(v))+'</span></div>'+
  '<div class="mt">'+esc(r.paper_symbol)+' '+(r.hedge_side==="BUY"?"SELL":"BUY")+', plus '+esc(r.hedge_side)+' '+esc(r.hedge)+'</div><div class="mt">Net '+esc(r.net_kind)+' '+esc(r.net)+(r.status==="closed"?', '+esc(r.reason)+' on '+esc(r.exit_date):', now '+esc(r.now_value))+'. Max loss '+inr(r.max_loss_rs)+', max profit '+inr(r.max_profit_rs)+'. Paper result without the hedge: <b class="'+pc(r.naked_rs)+'">'+(r.naked_rs==null?"—":pnl(r.naked_rs))+'</b></div></div>'});
 return h+'</div></section><div class="mut" style="font-size:13px">Shadow only, never an order. Each +0.80 paper trade is also tracked as a spread. I7 (call buyer) also sells a call about 3% higher: this lowers the cost and caps the profit; this spread passed the 2016-2026 test. I8 and I9 (put sellers) also buy a put 3% (NIFTY) or 4% (BANKNIFTY) lower: this caps the loss, but in the 2016-2026 test these put spreads did not pass the profit rule, so they are being checked forward (H-54b). Checked at each session close; Rs 200 per leg. The hedge leg uses the last traded 1-minute price, not the bid or ask. Only trades from 9 Dec 2026 are counted; the earlier ones are an illustration, not evidence.</div>'}
function epOk(e){return !!(e&&e.gate==="EXECUTE")}
function epTag(e){const m=((S.signals||{}).min_profit_rs)||(e&&e.min_rs)||1400;if(!e)return '';return '<span class="tg ep'+(epOk(e)?' ok':'')+'" title="'+esc(e.basis||'')+'">'+(e.rs==null?'Probable profit unknown':'Probable '+rs(e.rs))+(epOk(e)?' ✓':' < '+rs(m))+(e.trades!=null&&e.trades<30?' ('+e.trades+' past trades only)':'')+'</span>'}
function epLine(e){const m=((S.signals||{}).min_profit_rs)||(e&&e.min_rs)||1400;if(!e)return '';return '<div class="mut num ep2'+(epOk(e)?' ok':'')+'" title="'+esc(e.basis||'')+'">'+(e.rs==null?'Probable profit not known: not executed under the '+rs(m)+' rule':'Probable profit '+rs(e.rs)+' (history average, per 1 lot; the minimum applies per lot): '+(epOk(e)?'meets the '+rs(m)+' minimum':'below the '+rs(m)+' minimum, do not execute')+(e.trades!=null&&e.trades<30?'. Based on only '+e.trades+' past trades: weak evidence':''))+'</div>'}
function segTables(P){const rows=[];(P.closed||[]).filter(c=>!c.exit.void).forEach(c=>rows.push({t:c,st:"Closed",pl:c.exit.pnl_rs}));(P.open||[]).forEach(o=>rows.push({t:o,st:"Open",pl:o.open_pnl_rs}));
 return ["Index","Stock"].map(sg=>{const R=rows.filter(r=>segOf(r.t)===sg).sort((x,y)=>(y.pl||0)-(x.pl||0));
  const C=R.filter(r=>r.st==="Closed"),bk=C.reduce((x,r)=>x+(r.pl||0),0),op=R.filter(r=>r.st==="Open").reduce((x,r)=>x+(r.pl||0),0),CR=C.filter(r=>!(r.t.manual||r.t.reconstructed)),w=CR.filter(r=>r.pl>0).length;
  let h='<section class="card seg"><div class="segh"><div><div class="k">'+(sg==="Index"?"Index options":"Stocks and stock options")+'</div><div class="segn '+pc(bk+op)+'">'+pnl(bk+op)+'</div></div><div class="segs"><span>Booked <b class="'+pc(bk)+'">'+pnl(bk)+'</b></span><span>Open <b class="'+pc(op)+'">'+pnl(op)+'</b></span><span>Won <b>'+w+'/'+CR.length+'</b></span></div></div>';
  if(!R.length)return h+'<div class="segempty">No '+sg.toLowerCase()+' trades yet.</div></section>';
  h+='<div class="pl">';
  R.forEach(r=>{const t=r.t,ex=t.manual||t.reconstructed;h+='<div class="pr"><div class="pr1"><span class="tid">'+esc(t.id)+'</span><span class="tg'+(r.st==="Open"?" o":"")+'">'+r.st+'</span>'+(ex?'<span class="tg" title="Manual or rebuilt entry, not counted in the win rate">Not counted</span>':'')+epTag(t.exp_profit)+'<span class="prv '+pc(r.pl)+'">'+pnl(r.pl)+'</span></div>'+
   '<div class="mt">'+esc(String(t.symbol||""))+', '+esc(t.side||"")+'</div><div class="mt"><span class="pb" title="'+esc(t.prob_basis||"")+'">'+(t.prob_pct==null?"No backtest rate":(+t.prob_pct).toFixed(0)+"% backtest win rate")+'</span>'+esc(String(t.method||t.name||"").replace(/^[A-Z0-9#+. -]+, /,"").replace(/ \u00b7 /g,", "))+'</div>'+legsLine(t)+spreadLine(P,t.hash)+'</div>'});
  return h+'</div></section>'}).join("")}
function tpRing(pct,col,lab,val,size){const r=size==="L"?52:34,sw=size==="L"?16:9,c=2*Math.PI*r,f=Math.max(0,Math.min(1,pct||0)),W=2*(r+sw/2);
 return '<div class="tp-ring"><svg viewBox="0 0 '+W+' '+W+'" aria-hidden="true"><circle cx="'+W/2+'" cy="'+W/2+'" r="'+r+'" fill="none" stroke="#EEF0F8" stroke-width="'+sw+'"/><circle class="tp-arc" style="--full:'+c.toFixed(1)+'" cx="'+W/2+'" cy="'+W/2+'" r="'+r+'" fill="none" stroke="'+col+'" stroke-width="'+sw+'" stroke-linecap="round" stroke-dasharray="'+c.toFixed(1)+'" stroke-dashoffset="'+(c*(1-f)).toFixed(1)+'"/></svg><div class="tp-v tpn">'+val+'</div></div>'+(lab?'<span>'+lab+'</span>':'')}
function tpDash(P,T,A,fires,tot,g){const IC=(d)=>'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';
 const C=(P.closed||[]).filter(c=>!c.exit.void).slice().sort((a,b)=>new Date(String(a.exit.exit_time).replace(" ","T"))-new Date(String(b.exit.exit_time).replace(" ","T")));
 let run=0;const pts=[0].concat(C.map(c=>run+=(c.exit.pnl_rs||0)));const lo=Math.min(...pts),hi=Math.max(...pts),sp=(hi-lo)||1,W=300,H=54;
 const xy=pts.map((v,i)=>[(pts.length>1?i/(pts.length-1):0)*W,H-4-(v-lo)/sp*(H-8)]);const line=xy.map((p,i)=>(i?"L":"M")+p[0].toFixed(1)+" "+p[1].toFixed(1)).join(" ");
 const spark=pts.length>1?'<svg viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" aria-label="Running booked total after each closed trade"><path d="'+line+' L'+W+' '+H+' L0 '+H+' Z" fill="rgba(255,255,255,.16)"/><path d="'+line+'" fill="none" stroke="#fff" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>':'';
 let h='<div class="tp"><div class="tp-hi"><div class="tp-lg" aria-hidden="true">TP</div><div><b>Trading desk</b><span>'+esc(dlab(String(g.generated_at||"").slice(0,10)))+', paper money only</span></div></div>';
 window._TPP=P;h+='<section class="tp-bal" id="tpbal" aria-label="Net paper profit and loss - tap for the full breakdown" tabindex="0" role="button"><div class="tp-t"><span>Net P&amp;L, paper</span><span>'+(T.closed||0)+' closed, '+(T.open||0)+' open</span></div><div class="tp-n tpn">'+pnl(tot)+'</div>'+spark+
  '<div class="tp-ch"><a data-go="paper#p-closed" role="link" tabindex="0"><span>Booked</span><b>'+pnl(T.realised_pnl_rs)+'</b></a><a data-go="paper#p-open" role="link" tabindex="0"><span>Open trades ('+(T.open||0)+')</span><b>'+pnl(T.open_pnl_rs)+'</b></a></div>'+
  '<div class="tp-ft">'+(T.closed||0)+' trades closed so far. Paper money; no orders reach a broker.</div><div class="tp-more">Tap for the full breakdown</div></section>';
 h+='<div class="tp-tiles"><button class="tp-tile" data-go="signals" title="Signals with target and stop" aria-label="Signals with target and stop"><i style="background:var(--tp-coral)">'+IC('<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>')+'</i>Trade</button>'+
  '<button class="tp-tile" data-go="paper" title="Every paper trade" aria-label="Every paper trade"><i style="background:var(--tp-sky)">'+IC('<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 8h8M8 12h8M8 16h5"/>')+'</i>Paper</button>'+
  '<button class="tp-tile" data-go="orders" title="Kotak / Upstox orders" aria-label="Kotak / Upstox orders"><i style="background:var(--tp-amber)">'+IC('<path d="M6 6h15l-2 9H8L6 3H3"/><circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/>')+'</i>Orders</button>'+
  '<button class="tp-tile" id="fulld" title="Full dashboard, all details" aria-label="Full dashboard, all details"><i style="background:var(--tp-teal)">'+IC('<rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/>')+'</i>Dashboard</button></div>';
 const wr=T.win_pct,wa=T.win_pct_all,nf=fires.length,na=A.length||1;
 h+='<section class="tp-c"><h2 class="tp-h">At a glance<small>forward paper trades</small></h2><div class="tp-rings">'+
  '<div>'+tpRing((wr||0)/100,"#5B4BF5","Win rate, rule trades",wr==null?"—":Math.round(wr)+"%")+'</div>'+
  '<div>'+tpRing((wa||0)/100,"#12B39A","Win rate, all trades",wa==null?"—":Math.round(wa)+"%")+'</div>'+
  '<div>'+tpRing(nf/na,"#FF6B5E","Firing on the last close",nf+"/"+A.length)+'</div></div></section>';
 const pr=T.invested_premium_rs||0,mg=T.margin_blocked_rs||0,cu=pr+mg;
 if(cu>0){const r=52,c=2*Math.PI*r,f1=pr/cu;
  h+='<section class="tp-c"><h2 class="tp-h">Capital in use<small>open trades</small></h2><div class="tp-dn"><div class="tp-ring" style="width:128px;height:128px"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="'+r+'" fill="none" stroke="#FFAE1F" stroke-width="16"/><circle class="tp-arc" style="--full:'+c.toFixed(1)+'" cx="60" cy="60" r="'+r+'" fill="none" stroke="#2FA7F2" stroke-width="16" stroke-dasharray="'+c.toFixed(1)+'" stroke-dashoffset="'+(c*(1-f1)).toFixed(1)+'"/></svg><div class="tp-v tpn">'+inr(cu)+'<small>in use</small></div></div>'+
   '<div class="tp-lgd"><div><i style="background:#2FA7F2"></i><span>Premium paid (bought options)<b>'+inr(pr)+'</b></span></div><div><i style="background:#FFAE1F"></i><span>Margin blocked (sold options)<b>'+inr(mg)+'</b></span></div></div></div></section>'}
 if(C.length){const L=C.slice(-14),mx=Math.max(1,...L.map(c=>Math.abs(c.exit.pnl_rs||0))),pal=["#5B4BF5","#2FA7F2","#12B39A","#FFAE1F","#9B5CF6"];
  h+='<section class="tp-c"><h2 class="tp-h">Every closed trade<small>last '+L.length+', oldest first</small></h2><svg class="tp-bars" viewBox="0 0 300 130" role="img" aria-label="Result of each closed paper trade: bars above the line are profits, below are losses"><line x1="0" y1="65" x2="300" y2="65" stroke="#D9DCEB" stroke-width="1.5" stroke-dasharray="4 4"/>'+
   L.map((c,i)=>{const v=c.exit.pnl_rs||0,bw=300/L.length,ht=Math.max(3,Math.abs(v)/mx*60),x=i*bw+bw*0.15,w=bw*0.7;return '<rect x="'+x.toFixed(1)+'" y="'+(v>0?65-ht:65).toFixed(1)+'" width="'+w.toFixed(1)+'" height="'+ht.toFixed(1)+'" rx="'+Math.min(6,w/2).toFixed(1)+'" fill="'+(v>0?pal[i%pal.length]:"#FF6B5E")+'"><title>'+esc(c.id)+' '+pnl(v)+'</title></rect>'}).join("")+
   '</svg><div class="tp-bk"><span>Above the line: profit</span><span>Below: loss</span></div></section>'}
 const O=(P.open||[]).slice().sort((a,b)=>(b.open_pnl_rs||0)-(a.open_pnl_rs||0)),pal2=["#5B4BF5","#2FA7F2","#12B39A","#FFAE1F","#FF6B5E","#9B5CF6"];
 if(O.length)h+='<section class="tp-c"><h2 class="tp-h">Open trades<small>live, paper</small></h2><table class="tp-tbl2"><tr><th>Trade</th><th>Now</th></tr>'+O.map((o,i)=>'<tr data-go="paper#p-open" tabindex="0" role="link"><td><span class="tp-id" style="background:'+pal2[i%pal2.length]+'">'+esc(String(o.id).indexOf("S-")===0?"Stock":o.id)+'</span><span style="display:inline-block;vertical-align:middle">'+esc(String(o.symbol||"").split(" ")[0])+'<span class="tp-sy">'+esc(String(o.symbol||"").split(" ").slice(1).join(" "))+'</span></span></td><td><b class="'+((o.open_pnl_rs||0)>=0?"tp-up":"tp-dw")+'">'+pnl(o.open_pnl_rs)+'</b></td></tr>').join("")+'</table></section>';
 return h+'</div>'}
function tpBreak(P,A){const T=P.totals||{},byId={};(A||[]).forEach(a=>byId[a.id]=a);
 const C=(P.closed||[]).filter(c=>!c.exit.void),O=P.open||[],tm=x=>new Date(String(x).replace(" ","T"));
 const seg=t=>/ EQ$/.test(String(t.symbol||""))?"Swing equity (shares)":(t.segment==="Index"||/^(NIFTY|BANKNIFTY|SENSEX|FINNIFTY)/.test(String(t.symbol||"")))?"Index options":"Stock options";
 const rate=t=>{const a=byId[t.parent||t.id];if(!a)return String(t.id).indexOf("S-")===0?"Stock 1:2 plans (testing)":"Other (not rated)";const r=relyOf(a);return r[0]?"RELY (3 stars or more)":r[1]==="TESTING"?"Testing":(r[1]==="NOT TRADABLE"?"Not tradable":"High crash risk")};
 const cnt=t=>t.manual||t.reconstructed?"Not counted (manual or rebuilt)":"Counted rule trades";
 const side=t=>t.side==="SELL"?"Sold options (collect premium)":t.legs?"Spreads (bought + sold leg)":"Bought (options and shares)";
 const mon=x=>{const d=tm(x);return isNaN(d)?"—":d.toLocaleString("en-IN",{month:"short",year:"numeric"})};
 const grp=(f)=>{const G={};C.forEach(c=>{const k=f(c,"c");G[k]=G[k]||{b:0,o:0,n:0,w:0,on:0};G[k].b+=c.exit.pnl_rs||0;G[k].n++;if((c.exit.pnl_rs||0)>0)G[k].w++});
  O.forEach(o=>{const k=f(o,"o");G[k]=G[k]||{b:0,o:0,n:0,w:0,on:0};G[k].o+=o.open_pnl_rs||0;G[k].on++});return G};
 const tbl=(title,G,note)=>{const ks=Object.keys(G).sort((a,b)=>(G[b].b+G[b].o)-(G[a].b+G[a].o));if(!ks.length)return "";
  return '<section class="tp-c"><h2 class="tp-h">'+title+'</h2><table class="tp-tbl2"><tr><th></th><th>Booked</th><th>Open</th><th>Total</th></tr>'+ks.map(k=>{const g=G[k],t=g.b+g.o;return '<tr><td>'+esc(k)+'<span class="tp-sy">'+g.n+' closed, '+g.w+' won'+(g.on?', '+g.on+' open':'')+'</span></td><td class="'+pc(g.b)+'">'+pnl(g.b)+'</td><td class="'+pc(g.o)+'">'+pnl(g.o)+'</td><td><b class="'+(t>=0?"tp-up":"tp-dw")+'">'+pnl(t)+'</b></td></tr>'}).join("")+'</table>'+(note?'<div class="tp-bk"><span>'+note+'</span></div>':'')+'</section>'};
 const S_=C.slice().sort((a,b)=>tm(a.exit.exit_time)-tm(b.exit.exit_time));let run=0,pk=0,dd=0,pkAt="start";S_.forEach(c=>{run+=c.exit.pnl_rs||0;if(run>pk){pk=run;pkAt=String(c.exit.exit_time).slice(0,10)}dd=Math.min(dd,run-pk)});
 const W=C.filter(c=>(c.exit.pnl_rs||0)>0).map(c=>c.exit.pnl_rs),L=C.filter(c=>(c.exit.pnl_rs||0)<=0).map(c=>c.exit.pnl_rs),sm=a=>a.reduce((x,y)=>x+y,0);
 const aw=W.length?sm(W)/W.length:null,al=L.length?sm(L)/L.length:null,pf=L.length&&sm(L)!==0?sm(W)/Math.abs(sm(L)):null,ex=C.length?sm(C.map(c=>c.exit.pnl_rs||0))/C.length:null;
 const cost=sm(C.map(c=>c.cost_rs||200)),costO=sm(O.map(o=>o.cost_rs||200)),bk=T.realised_pnl_rs||0,op=T.open_pnl_rs||0,tot=bk+op;
 const pct=(a,b)=>b?(a/b*100).toFixed(2)+"%":"—";
 let h='<div class="shd"><button class="x" id="cx" aria-label="Close">✕</button><div><div class="k">Net P&amp;L, paper</div><b class="sym">How the '+pnl(tot)+' is made up</b></div></div><div class="tp" style="margin-top:10px">';
 h+='<section class="tp-c"><h2 class="tp-h">Booked, open and total</h2><table class="tp-tbl2"><tr><td>Booked (closed trades)</td><td><b class="'+(bk>=0?"tp-up":"tp-dw")+'">'+pnl(bk)+'</b></td></tr><tr><td>Open (marked to the latest price)</td><td><b class="'+(op>=0?"tp-up":"tp-dw")+'">'+pnl(op)+'</b></td></tr><tr><td><b>Total</b></td><td><b class="'+(tot>=0?"tp-up":"tp-dw")+'">'+pnl(tot)+'</b></td></tr></table></section>';
 const AN=P.analysis||{};if((AN.lessons||[]).length)h+='<section class="tp-c"><h2 class="tp-h">What the paper trades teach</h2><ul class="tp-ls">'+AN.lessons.map(l=>'<li>'+esc(l)+'</li>').join("")+'</ul><div class="tp-bk"><span>'+esc(AN.note||'')+'</span></div></section>';
 if((AN.readiness||[]).length)h+='<section class="tp-c"><h2 class="tp-h">Ready for real money? (paper check only)</h2><table class="tp-tbl2 tp-rd"><tr><th>Strategy</th><th>Trades</th><th>Win %</th><th>P&amp;L</th></tr>'+AN.readiness.map(r=>'<tr><td>'+esc(r.id)+'<span class="tp-sy">'+esc(r.status)+'</span><span class="tp-pg"><i style="width:'+Math.min(100,Math.round(r.trades/30*100))+'%"></i></span></td><td>'+r.trades+'/30'+(r.open?'<span class="tp-sy">+'+r.open+' open</span>':'')+'</td><td>'+(r.win_pct==null?'—':Math.round(r.win_pct)+'%')+'<span class="tp-sy">hist '+(r.history_win==null?'—':Math.round(r.history_win)+'%')+'</span>'+(r.win_ci95&&r.win_ci95[0]!=null?'<span class="tp-sy">range '+Math.round(r.win_ci95[0])+'-'+Math.round(r.win_ci95[1])+'%</span>':'')+'</td><td class="'+pc(r.pnl_rs)+'">'+pnl(r.pnl_rs)+'</td></tr>').join("")+'</table><div class="tp-bk"><span>Paper only: nothing is approved for real money. A strategy is judged after 30 forward rule trades: its history win % must fall inside the 95% range of the forward win %, the total must be a profit and no loss may exceed the '+rs(AN.risk_budget_rs)+' risk budget. Manual and rebuilt trades are not counted.</span></div></section>';
 const SX=P.shadow_exec||{},SM=(SX.summary||{}).all,SC=(SX.summary||{}).counted,RU=(SX.summary||{}).rules||{};
 if(SM&&SM.trades){const rw=(n,a,b,t)=>'<tr><td>'+n+'<span class="tp-sy">'+t+'</span></td><td class="'+pc(a)+'">'+pnl(a)+'</td><td class="'+pc(a-b)+'">'+pnl(a-b)+'</td></tr>';
  h+='<section class="tp-c"><h2 class="tp-h">Shadow: the same trades, executed 4 other ways</h2><table class="tp-tbl2 tp-rd"><tr><th>Way</th><th>P&amp;L</th><th>vs paper</th></tr>'+
  '<tr><td>Paper (1 lot at bid/ask)<span class="tp-sy">'+SM.trades+' rule trades</span></td><td class="'+pc(SM.paper_rs)+'">'+pnl(SM.paper_rs)+'</td><td>—</td></tr>'+
  rw("1. Daily risk limit",SM.daily_limit.rs,SM.paper_rs,'new risk per day max '+rs(RU.daily_cap_rs)+'; '+SM.daily_limit.skipped+' skipped')+
  rw("2. Equal-risk sizing",SM.equal_risk.rs,SM.paper_rs,rs(RU.equal_risk_rs)+' at the stop per trade')+
  rw("3. Limit order near the signal",SM.limit.rs,SM.limit.paper_rs,'signal ±'+RU.limit_pct+'%, '+RU.limit_minutes+' min; '+SM.limit.not_filled+' not filled'+(SM.limit.undecidable?', '+SM.limit.undecidable+' no data':'')+(SM.limit.pending?', '+SM.limit.pending+' pending':''))+
  (SM.group_cap?rw("4. Same-direction cap",SM.group_cap.rs,SM.paper_rs,'trades that win from the same market move = one bet: max '+rs(RU.group_cap_rs)+' risk per day; '+SM.group_cap.scaled+' scaled down'):'')+
  '</table><div class="tp-bk"><span>Shadow only: no paper or real order changes. Counted from '+esc(((SX.summary||{}).counted_from)||'')+' ('+((SC&&SC.trades)||0)+' trades so far); earlier trades are an illustration. Judged after 30 counted trades.</span></div></section>';}
 h+=tbl("By segment",grp(seg));
 h+=tbl("By rating of the strategy",grp(rate),"RELY = 3 stars or more in the 20-year test. Testing and high-risk trades are tracked on paper only.");
 h+=tbl("Counted vs not counted",grp(cnt),"Manual and rebuilt entries are kept out of the forward win rate.");
 h+=tbl("Bought vs sold",grp(side));
 h+=tbl("By expiry month",grp(t=>t.expiry?mon(t.expiry+" 12:00"):"No expiry (shares)"));
 h+=tbl("By month closed",grp((t,k)=>k==="c"?mon(t.exit.exit_time):"Still open"));
 h+='<section class="tp-c"><h2 class="tp-h">Running total of booked P&amp;L</h2><table class="tp-tbl2"><tr><td>Highest point</td><td>'+pnl(pk)+' <span class="tp-sy">('+esc(pkAt)+')</span></td></tr><tr><td>Largest fall from a high (drawdown)</td><td><b class="tp-dw">'+pnl(dd)+'</b></td></tr><tr><td>Now</td><td>'+pnl(run)+'</td></tr></table></section>';
 const MB=T.min_profit_book;if(MB)h+='<section class="tp-c"><h2 class="tp-h">With the '+rs(MB.min_rs)+' minimum-profit rule</h2><table class="tp-tbl2"><tr><th></th><th>Booked</th><th>Open</th><th>Total</th></tr><tr><td>Would execute<span class="tp-sy">probable profit '+rs(MB.min_rs)+' or more: '+MB.closed+' closed, '+MB.wins+' won, '+MB.open+' open</span></td><td class="'+pc(MB.realised_pnl_rs)+'">'+pnl(MB.realised_pnl_rs)+'</td><td class="'+pc(MB.open_pnl_rs)+'">'+pnl(MB.open_pnl_rs)+'</td><td><b class="'+((MB.realised_pnl_rs+MB.open_pnl_rs)>=0?"tp-up":"tp-dw")+'">'+pnl(MB.realised_pnl_rs+MB.open_pnl_rs)+'</b></td></tr><tr><td>Below the minimum<span class="tp-sy">paper only: '+MB.below_closed+' closed, '+MB.below_open+' open</span></td><td class="'+pc(MB.below_realised_pnl_rs)+'">'+pnl(MB.below_realised_pnl_rs)+'</td><td class="'+pc(MB.below_open_pnl_rs)+'">'+pnl(MB.below_open_pnl_rs)+'</td><td><b class="'+((MB.below_realised_pnl_rs+MB.below_open_pnl_rs)>=0?"tp-up":"tp-dw")+'">'+pnl(MB.below_realised_pnl_rs+MB.below_open_pnl_rs)+'</b></td></tr></table><div class="tp-bk"><span>'+esc(MB.note||'')+'</span></div></section>';
 h+='<section class="tp-c"><h2 class="tp-h">Return, with what it is measured on</h2><table class="tp-tbl2"><tr><td>Booked P&amp;L on the money the closed trades used<span class="tp-sy">'+inr(T.closed_capital_rs)+'</span></td><td><b>'+pct(bk,T.closed_capital_rs)+'</b></td></tr><tr><td>Open P&amp;L on the money the open trades use<span class="tp-sy">'+inr(T.capital_in_use_rs)+' (premium '+inr(T.invested_premium_rs)+' + margin '+inr(T.margin_blocked_rs)+')</span></td><td><b>'+pct(op,T.capital_in_use_rs)+'</b></td></tr><tr><td>Total P&amp;L on all money used, closed + open<span class="tp-sy">'+inr((T.closed_capital_rs||0)+(T.capital_in_use_rs||0))+'</span></td><td><b>'+pct(tot,(T.closed_capital_rs||0)+(T.capital_in_use_rs||0))+'</b></td></tr></table><div class="tp-bk"><span>The headline return uses the first line.</span></div></section>';
 h+='<section class="tp-c"><h2 class="tp-h">Per trade (closed)</h2><table class="tp-tbl2"><tr><td>Average win<span class="tp-sy">'+W.length+' trades</span></td><td class="pos">'+pnl(aw)+'</td></tr><tr><td>Average loss<span class="tp-sy">'+L.length+' trades</span></td><td class="neg">'+pnl(al)+'</td></tr><tr><td>Profit factor<span class="tp-sy">total won / total lost</span></td><td>'+(pf==null?"—":pf.toFixed(2))+'</td></tr><tr><td>Expectancy<span class="tp-sy">average result per closed trade</span></td><td>'+pnl(ex)+'</td></tr></table><div class="tp-bk"><span>'+C.length+' closed trades is far too few to judge a strategy; about 30 per strategy are needed.</span></div></section>';
 h+='<section class="tp-c"><h2 class="tp-h">Costs</h2><table class="tp-tbl2"><tr><td>Booked before costs</td><td>'+pnl(bk+cost)+'</td></tr><tr><td>Costs on closed trades<span class="tp-sy">Rs 200 per trade, Rs 400 per spread</span></td><td class="neg">'+pnl(-cost)+'</td></tr><tr><td><b>Booked after costs</b></td><td><b>'+pnl(bk)+'</b></td></tr><tr><td>Costs already inside the open P&amp;L</td><td class="neg">'+pnl(-costO)+'</td></tr></table></section>';
 const ow=O.filter(o=>o.why);if(ow.length)h+='<section class="tp-c"><h2 class="tp-h">Why each open option moved</h2><table class="tp-tbl2"><tr><th>Trade</th><th>Market</th><th>Time</th><th>Volatility</th></tr>'+ow.map(o=>'<tr><td>'+esc(o.id)+'</td><td class="'+pc(o.why.move_rs)+'">'+pnl(o.why.move_rs)+'</td><td class="'+pc(o.why.time_rs)+'">'+pnl(o.why.time_rs)+'</td><td class="'+pc(o.why.iv_rs)+'">'+pnl(o.why.iv_rs)+'</td></tr>').join("")+'</table><div class="tp-bk"><span>Approximate Black-Scholes split, before the Rs 200 cost. Spreads and shares are not split.</span></div></section>';
 return h+'<div class="mut" style="font-size:12px">Paper money only; no order reaches a broker.</div></div>'}
function openBreak(){const sh=openSheet();sh.innerHTML=tpBreak(window._TPP||{},((S.signals||{}).all_strategies)||[]);$("#cx").onclick=closeSheet}
async function homeTab(){const g=S.signals||{},A=g.all_strategies||[],P=(await api("/api/paper"))||{},T=P.totals||{};
 const rd=(P.reports||[]).filter(x=>/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)&&new Date(x+"T12:00:00").getDay()%6!==0&&!HOL.includes(x)).slice(-1)[0];let RP=null;if(rd){try{RP=await api("/api/report?d="+encodeURIComponent(rd))}catch(e){RP=null}}
 const fires=A.filter(a=>a.status==="FIRES"),fT=fires.filter(a=>relyOf(a)[0]),M=(g.market_meter||{}).NIFTY||{};
 const todo=fT.length?'<b>'+fT.length+' RELY strateg'+(fT.length===1?"y":"ies")+' signalled today</b><span class="mut">Contract, target and stop are on the Trade tab. Place orders after the official close, around 3:40 pm.</span>':(fires.length?'<b>Today: '+esc(fires.map(a=>a.id).join(", "))+'</b><span class="mut">Testing or high-risk strategies only. Tracked on paper; nothing to place.</span>':'<b>No signal today</b><span class="mut">Nothing to place. Most days look like this.</span>');
 const tot=(T.realised_pnl_rs||0)+(T.open_pnl_rs||0);
 let h=tpDash(P,T,A,fires,tot,g);
 h+='<section class="todo go" data-go="signals?f=now" tabindex="0" role="link">'+todo+'</section>'+sumCard(RP,T);
 h+='<h2 class="sec">Index and stock trades</h2>'+segTables(P);
 h+='<h2 class="sec">Booked P&amp;L over time</h2><section class="card">'+pnlLine(P)+'<div class="mut" style="font-size:13px">Capital in use now: '+inr(T.capital_in_use_rs)+'. Tap a point to see that trade.</div></section>';
 const sb=stratBars(P);if(sb)h+='<h2 class="sec">P&amp;L by strategy</h2><section class="card">'+sb+'</section>';
 h+=meterBox(g.market_meter);
 h+='<h2 class="sec">Strategies by rating</h2><section class="card">'+starBars(A)+'</section>';
 h+='<div class="notes"><h2 class="sec">Notes</h2>'+freshChip(g)+trustBox()+casBanner()+'<div class="mut" style="font-size:12px">NIFTY '+(g.nifty?Math.round(g.nifty).toLocaleString("en-IN"):"—")+', real-market move '+(M.future_chg_pct==null?"—":(M.future_chg_pct>0?"+":"")+M.future_chg_pct+"%")+'</div></div>';
 return h}
function sumCard(R,NT){if(!R||R.error||!R.date)return "";const T=R.totals||{},ent=R.entries||[],ex=R.exits||[],f=R.fired_today||[];const pl=ex.filter(e=>!e.void).reduce((a,e)=>a+(e.pnl_rs||0),0);
 const iss=(R.issues||[]).filter(x=>x&&x!=="none");
 return '<section class="card sumc"><div class="row"><b>'+(LANG==="hi"?"पिछले कारोबारी दिन का सारांश":"Last trading day summary")+'</b><span class="mut">'+esc(dlab(R.date))+(R.final?", final":", so far")+'</span></div>'+
  '<div class="sumg"><div><span class="k">'+(LANG==="hi"?"क्लोज़ पर सिग्नल":"Fired on the close")+'</span><b>'+(f.length?esc(f.join(", ")):(LANG==="hi"?"कोई नहीं":"none"))+'</b></div>'+
  '<div><span class="k">'+(LANG==="hi"?"नई पेपर ट्रेड":"New paper trades")+'</span><b>'+[...new Set(ent.map(t=>t.id))].length+(ent.length?' ('+esc([...new Set(ent.map(t=>t.id))].join(", "))+')':'')+'</b></div>'+
  '<div><span class="k">'+(LANG==="hi"?"बंद हुई":"Closed")+'</span><b>'+ex.filter(e=>!e.void).length+(ex.length?', <span class="'+pc(pl)+'">'+pnl(pl)+'</span>':'')+'</b></div>'+
  '<div><span class="k">'+(LANG==="hi"?"उस दिन बंद होते समय खुली":"Open at that day&#39;s close")+'</span><b>'+(T.open||0)+', <span class="'+pc(T.open_pnl_rs)+'">'+pnl(T.open_pnl_rs)+'</span></b></div></div>'+
  (NT&&NT.open!=null?'<div class="mut go" data-go="paper#p-open" role="link" tabindex="0">'+(LANG==="hi"?"अभी (लाइव): ":"Now (live): ")+NT.open+(LANG==="hi"?" खुली, ":" open, ")+'<span class="'+pc(NT.open_pnl_rs)+'">'+pnl(NT.open_pnl_rs)+'</span></div>':'')+'<div class="mut">'+(iss.length?'Issues: '+esc(iss.join("; ")):'')+(iss.length?'':(LANG==="hi"?"ऑडिट में कोई समस्या नहीं":"Audit: no issues"))+', <button class="lnk2" data-rep="'+esc(R.date)+'">'+(LANG==="hi"?"पूरी रिपोर्ट":"Full report")+'</button></div></section>'}
document.addEventListener("click",e=>{const b=e.target.closest("[data-rep]");if(b){e.preventDefault();openReport(b.dataset.rep)}});
function bindHome(){const tb=$("#tpbal");if(tb){tb.onclick=e=>{if(e.target.closest("[data-go]"))return;openBreak()};tb.onkeydown=e=>{if((e.key==="Enter"||e.key===" ")&&e.target===tb){e.preventDefault();openBreak()}}}
document.querySelectorAll("[data-sf]").forEach(b=>b.onclick=()=>{flt=b.dataset.sf;setTab("signals")});
 const f=$("#fulld");if(f)f.onclick=()=>{$("#m").innerHTML='<div class="dbar"><button class="btn ghost" id="backh" style="width:auto;background:var(--surface)">‹ Home</button><span class="mut">Full dashboard</span></div><iframe id="dashf" class="dashf dashf2" src="/dash" title="Full dashboard"></iframe>';$("#backh").onclick=()=>render()};bindLine()}
function sigTab(){const g=S.signals||{},A=g.all_strategies||[],O=g.signals||[];window._L=O;
 const fires=A.filter(a=>a.status==="FIRES").length;
 let h='<section class="hero"><div class="mut" style="font-size:15px">Today</div><button class="heroRow herotap" id="heroFire" aria-label="Show the strategies firing now"><div class="heroN num cu" data-v="'+fires+'">'+fires+'</div><div class="heroT">'+(fires===1?"strategy":"strategies")+'<br>firing on the close of '+esc(dlab(((g.freshness||{}).data_date)||""))+'<span class="tapme">'+(fires?"tap to see":"none right now")+'</span></div></button>'+
  '<div class="heroTiles"><div class="strip" data-go="signals?f=all#chips" tabindex="0" role="link"><div class="num cu stripN" data-v="'+A.length+'">'+A.length+'</div><div class="mut">being watched</div></div><div class="strip" data-go="signals#trust" tabindex="0" role="link"><div class="num cu stripN" style="color:var(--amber)" data-v="0">0</div><div class="mut">approved for real money</div></div></div>'+'<div class="mut" style="font-size:13px;margin-top:8px">'+A.length+' watched: '+Object.entries(A.reduce((m,a)=>(m[a.family]=(m[a.family]||0)+1,m),{})).map(x=>esc(x[0])+' '+x[1]).join(', ')+'</div>'+'</section>';
 h+=freshChip(g)+trustBox()+casBanner()+meterBox(g.market_meter);
 h+='<div class="chips" id="chips"><span class="chipbg" id="chipbg" aria-hidden="true"></span>'+FAM.map(f=>{const n=f[0]==="all"?A.length:f[0]==="now"?fires:f[0].startsWith("s")?A.filter(a=>(a.rating||{}).stars===+f[0].slice(1)).length:A.filter(a=>a.family===f[0]).length;return '<button class="chip'+(flt===f[0]?" on":"")+'" data-f="'+f[0]+'">'+f[1]+' <span>'+n+'</span></button>'}).join("")+'</div>';
 if(!A.length)return h+'<div class="card">No data yet. The cloud update uploads it on market days.</div>';
 return h+'<div id="lst" class="lst">'+cards()+'</div>'}
function moveChip(anim){const on=document.querySelector(".chip.on"),bg=$("#chipbg");if(!on||!bg)return;bg.style.transition=anim?"":"none";bg.style.width=on.offsetWidth+"px";bg.style.transform="translateX("+on.offsetLeft+"px)";if(anim)on.scrollIntoView({block:"nearest",inline:"center",behavior:"smooth"})}
function bindList(){document.querySelectorAll("[data-o]").forEach(b=>b.onclick=()=>{buzz();ord(+b.dataset.o)});rings()}
function bindSig(){const hf=$("#heroFire");if(hf)hf.onclick=()=>{buzz();flt="now";document.querySelectorAll(".chip").forEach(c=>c.classList.toggle("on",c.dataset.f==="now"));moveChip(true);$("#lst").innerHTML=cards();bindList();$("#chips").scrollIntoView({behavior:RM?"auto":"smooth",block:"start"})};document.querySelectorAll(".chip").forEach(b=>b.onclick=()=>{flt=b.dataset.f;document.querySelectorAll(".chip").forEach(c=>c.classList.toggle("on",c===b));moveChip(true);$("#lst").innerHTML=cards();bindList()});
 requestAnimationFrame(()=>moveChip(false));bindList();if(firstSig){countUps();firstSig=false}}
const RM=matchMedia("(prefers-reduced-motion: reduce)").matches;
function buzz(){try{navigator.vibrate&&navigator.vibrate(10)}catch(e){}}
function countUps(){document.querySelectorAll(".cu").forEach(el=>{const to=+el.dataset.v||0;if(true){el.textContent=to;return}const t0=performance.now(),d=700;const f=t=>{const k=Math.min(1,(t-t0)/d),e=1-Math.pow(1-k,3);el.textContent=Math.round(to*e);if(k<1)requestAnimationFrame(f)};requestAnimationFrame(f)})}
let ringIO=null;function rings(){const R=[...document.querySelectorAll(".ring:not(.done)")];if(RM||!("IntersectionObserver" in window)){R.forEach(r=>{r.style.setProperty("--p",r.dataset.p);r.classList.add("done")});return}
 ringIO=ringIO||new IntersectionObserver(es=>{let k=0;es.forEach(en=>{if(en.isIntersecting){const r=en.target;ringIO.unobserve(r);setTimeout(()=>{r.style.setProperty("--p",r.dataset.p);r.classList.add("done")},60*(k++))}})},{threshold:.3});R.forEach(r=>ringIO.observe(r))}
function moveBub(){const on=document.querySelector("nav.bn button.on"),b=$("#bub");if(!on||!b)return;b.style.width=on.offsetWidth+"px";b.style.transform="translateX("+on.offsetLeft+"px)";on.classList.remove("pop");void on.offsetWidth;on.classList.add("pop")}
const LANG="en";try{localStorage.removeItem("hti_lang")}catch(e){}
const HI={"Home":"होम","Trade":"ट्रेड","Paper":"पेपर","Orders":"ऑर्डर","Settings":"सेटिंग्स",
 "Strategies by star":"स्टार के हिसाब से रणनीतियाँ","Paper trading - profit / loss over time":"पेपर ट्रेडिंग - समय के साथ मुनाफ़ा / नुकसान","Profit / loss by strategy":"रणनीति के हिसाब से मुनाफ़ा / नुकसान",
 "Profit / loss over time":"समय के साथ मुनाफ़ा / नुकसान","Open paper trades":"खुली पेपर ट्रेड","Closed paper trades":"बंद पेपर ट्रेड","Forward scorecard vs history":"पेपर नतीजे बनाम इतिहास (Forward scorecard)",
 "Daily audit reports":"रोज़ की ऑडिट रिपोर्ट","Waiting to enter":"एंट्री का इंतज़ार","Real market meter":"असली बाज़ार मीटर",
 "What to do:":"क्या करना है:","Target:":"लक्ष्य (Target):","Stop-loss:":"स्टॉप-लॉस (नुकसान की सीमा):","Risk:":"जोखिम (Risk):","Hold:":"कब तक रखें:","Risk : reward:":"जोखिम : इनाम:","Max loss:":"अधिकतम नुकसान (Max loss):",
 "Waiting":"इंतज़ार","SIGNAL NOW":"अभी सिग्नल","Signal (provisional)":"सिग्नल (अस्थायी)","Not tradable":"ट्रेड नहीं हो सकता",
 "✓ RELY":"✓ भरोसा करें (RELY)","TESTING":"जाँच जारी (TESTING)","⚠ HIGH CRASH RISK":"⚠ बड़ा क्रैश जोखिम (HIGH CRASH RISK)","⚠ NOT TRADABLE":"⚠ ट्रेड नहीं हो सकता",
 "More: rating, today, full plan & proof":"और जानकारी: रेटिंग, आज, पूरा प्लान, सबूत","Full truth":"पूरा सच","Show as a table":"टेबल में देखें","Why?":"क्यों?","What do the words mean?":"इन शब्दों का मतलब?",
 "✅ Rely only on cards that say RELY (3★ and above).":"✅ सिर्फ़ उन्हीं कार्ड पर भरोसा करें जिन पर RELY लिखा हो (3★ और ऊपर)।",
 "Baaki sab abhi testing ya high-risk hain - sirf dekhein.":"बाकी सब अभी जाँच में हैं या बहुत जोखिम वाले हैं - सिर्फ़ देखें।",
 "No strategy fires today. / Aaj koi signal nahi.":"आज कोई सिग्नल नहीं।","Nothing to do - kuch mat kijiye. That is normal: good strategies are rare.":"कुछ मत कीजिए। यह सामान्य है: अच्छी रणनीतियाँ कभी-कभी ही आती हैं।",
 "RELY signals today":"आज के RELY सिग्नल","paper P&L (booked)":"पेपर मुनाफ़ा/नुकसान (बुक)","Paper trading, since start":"पेपर ट्रेडिंग, शुरू से","booked":"बुक","profit / loss":"मुनाफ़ा / नुकसान",
 "tap for closed trades":"बंद ट्रेड देखें","open trades":"खुली ट्रेड","closed":"बंद","won, rule trades":"जीते, नियम वाली ट्रेड","being watched":"नज़र में","approved for real money":"असली पैसे के लिए मंज़ूर",
 "Today":"आज","strategies":"रणनीतियाँ","strategy":"रणनीति","firing now":"अभी सिग्नल","none right now":"अभी कोई नहीं","tap to see":"देखने के लिए दबाएँ",
 "Not investment advice.":"निवेश सलाह नहीं।","Terms":"शर्तें","Privacy":"गोपनीयता","Contact":"संपर्क",
 "Open":"खुली","Closed":"बंद","Void":"रद्द","Explain each index":"हर इंडेक्स समझें","Index":"इंडेक्स","Futures (real)":"फ्यूचर्स (असली)","Auction jump pts":"ऑक्शन उछाल (अंक)",
 "WAITING":"इंतज़ार","NOT TRADABLE":"ट्रेड नहीं हो सकता","FIRES":"सिग्नल","INSUFFICIENT":"कम डेटा","CONDITIONAL":"शर्त के साथ","HIGH CRASH RISK":"बड़ा क्रैश जोखिम (HIGH CRASH RISK)",
 "Waits for":"शर्त पूरी","condition":"होने का इंतज़ार","Crash risk:":"क्रैश जोखिम:","paper only":"सिर्फ़ पेपर","Audit failed:":"ऑडिट फ़ेल (Audit failed):",
 "Only TESTING or high-risk strategies fire today.":"आज सिर्फ़ जाँच वाली या जोखिम वाली रणनीतियों का सिग्नल है।","Watch them in Paper. Nothing to do.":"पेपर में देखें। कुछ मत कीजिए।",
 "Paper only: 1 lot per signal at the live bid/ask, ₹200 cost. No real order is placed. A forward win % means something after about 30 closed trades per strategy.":"सिर्फ़ पेपर: हर सिग्नल पर 1 लॉट, लाइव भाव पर, ₹200 खर्च। कोई असली ऑर्डर नहीं जाता। जीत % का मतलब तब बनता है जब हर रणनीति की करीब 30 ट्रेड बंद हो जाएँ।",
 "📈 Trade":"📈 ट्रेड","🧪 Paper":"🧪 पेपर","🧾 Orders":"🧾 ऑर्डर","📊 Full dashboard":"📊 पूरा डैशबोर्ड","Language":"भाषा"};
function trNode(root){if(LANG!=="hi"||!root)return;const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let n;while((n=w.nextNode())){const v=n.nodeValue,k=v.trim();if(k&&HI[k])n.nodeValue=v.replace(k,HI[k])}}
const MO=new MutationObserver(ms=>{if(LANG!=="hi")return;MO.disconnect();ms.forEach(m=>m.addedNodes.forEach(x=>{if(x.nodeType===1)trNode(x);else if(x.nodeType===3&&HI[x.nodeValue.trim()])x.nodeValue=x.nodeValue.replace(x.nodeValue.trim(),HI[x.nodeValue.trim()])}));MO.observe(document.body,{childList:true,subtree:true})});
function setLang(l){try{localStorage.setItem("hti_lang",l)}catch(e){}location.reload()}
document.addEventListener("click",e=>{const b=e.target.closest("[data-lang]");if(!b)return;e.preventDefault();const v=b.dataset.lang;setLang(v==="toggle"?(LANG==="hi"?"en":"hi"):v)});
if(LANG==="hi"){document.documentElement.lang="hi";trNode(document.body);MO.observe(document.body,{childList:true,subtree:true})}
const TABS=["home","signals","paper","orders","settings"],ALIAS={trade:"signals",signal:"signals",order:"orders",setting:"settings"};
function tabFromHash(){const h=(location.hash||"#home").slice(1).toLowerCase(),t=ALIAS[h]||h;return TABS.includes(t)?t:"home"}
let S=null, tab=tabFromHash(), timer=null;
const $=s=>document.querySelector(s), esc=x=>String(x??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])), rs=x=>x==null?"—":"₹"+Number(x).toLocaleString("en-IN",{maximumFractionDigits:2});
async function api(p,b){const r=await fetch(p,b?{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify(b)}:{});const d=await r.json().catch(()=>({error:"Network error"}));if(r.status===401&&p.startsWith("/api/"))location.reload();return d}
let lastN=null;async function load(){S=await api("/api/state");$("#mode").textContent=S.relay?(S.settings.mode==="LIVE"?"Live orders":"Paper"):"Manual orders";$("#mode").className="mode "+(S.relay&&S.settings.mode==="LIVE"?"LIVE":"PAPER");const g=S.signals||{};$("#sub").textContent=(g.generated_at?"Signals "+g.generated_at:"No signals uploaded yet");
 const n=g.nifty?Math.round(g.nifty):null,hN=$("#hN");hN.textContent=n?n.toLocaleString("en-IN"):"—";if(lastN!=null&&n!=null&&n!==lastN){const up=n>lastN;hN.innerHTML=hN.textContent+'<span class="arr">'+(up?"▲":"▼")+'</span>';hN.classList.add(up?"fl-g":"fl-r");setTimeout(()=>hN.classList.remove("fl-g","fl-r"),300)}lastN=n;
 $("#hV").textContent=g.vix??"—";$("#hU").textContent=g.generated_at?String(g.generated_at).slice(11,16):"—";render()}
function setTab(t){if(t!==tab)buzz();tab=t;const hv=t==="signals"?"trade":t;if(location.hash.slice(1)!==hv)history.pushState(null,"","#"+hv);document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("on",b.dataset.t===t));moveBub();clearInterval(timer);const _r=render();if(t==="orders")timer=setInterval(()=>tab==="orders"&&render(),15000);return _r}
const slug=x=>String(x||"").replace(/[^A-Za-z0-9]+/g,"-");
async function go(spec){buzz();const [p,a]=String(spec).split("#"),[t,q]=p.split("?");const f=new URLSearchParams(q||"").get("f");if(f)flt=f;
 if(t!==tab||f)await setTab(t);else window.scrollTo({top:0});if(!a)return;let el=null;for(let i=0;i<20&&!(el=document.getElementById(a));i++)await new Promise(r=>setTimeout(r,100));if(!el)return;
 el.querySelectorAll("details").forEach(d=>d.open=true);if(el.tagName==="DETAILS")el.open=true;const pd=el.closest("details");if(pd)pd.open=true;
 el.scrollIntoView({behavior:RM?"auto":"smooth",block:"start"});el.classList.add("flash");setTimeout(()=>el.classList.remove("flash"),1400)}
document.addEventListener("click",e=>{const g=e.target.closest("[data-go]");if(!g)return;e.preventDefault();go(g.dataset.go)});
document.addEventListener("keydown",e=>{if(e.key!=="Enter"&&e.key!==" ")return;const g=e.target.closest&&e.target.closest("[data-go]");if(g&&g.tagName!=="BUTTON"){e.preventDefault();go(g.dataset.go)}});
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>setTab(b.dataset.t));
window.addEventListener("hashchange",()=>{const t=tabFromHash();if(t!==tab&&S)setTab(t)});document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("on",b.dataset.t===tab));
function brokers(){let h="";
 if(S.upstox_setup)h+=S.upstox.connected?'<div class="ok">Upstox connected (tracking)</div>':'<a class="btn prim" style="display:block;text-align:center;text-decoration:none" href="/upstox/login">Login with Upstox (daily, for tracking)</a>';
 if(S.kotak.setup)h+=S.kotak.connected?'<div class="ok">Kotak Neo connected (tracking)</div>':'<div class="card"><b>Kotak Neo login (daily)</b><label class="k" for="kt">TOTP from authenticator</label><input id="kt" inputmode="numeric" autocomplete="one-time-code"><label class="k" for="km">MPIN</label><input id="km" type="password" inputmode="numeric"><button class="btn prim" onclick="kLogin()">Login to Kotak</button><div id="ke"></div></div>';
 return h}
async function kLogin(){const d=await api("/kotak/login",{totp:$("#kt").value.trim(),mpin:$("#km").value.trim()});if(d.error){$("#ke").innerHTML='<div class="err">'+esc(d.error)+'</div>';return}load()}
function ordText(s,lots,px){return s.side+" "+s.symbol+" | "+lots+" lot ("+lots*s.lot+" qty) | LIMIT "+px+" | Target "+(s.target==null?"hold to expiry":s.target===0?"let it expire":s.target)+" | Stop "+(s.stop==null?"none":s.stop)+" | "+s.id}
const FOOT='<footer class="ft" role="contentinfo"><b>Not investment advice.</b> Past results do not predict future returns. Options selling can lose more than shown. <a href="/terms">Terms</a>, <a href="/privacy">Privacy</a>, <a href="https://harshgangradefinance.harshgangrade100.workers.dev/" target="_blank" rel="noopener">Contact</a></footer>';
async function render(){const m=$("#m");
 $("header").hidden=false;document.body.dataset.tab=tab;m.classList.toggle("homem",tab==="home");
 if(tab==="home"){m.innerHTML='<div class="skel"></div>';m.innerHTML=await homeTab()+FOOT;bindHome();window.scrollTo(0,0)}
 if(tab==="signals"){m.innerHTML=sigTab()+FOOT;bindSig()}
 if(tab==="paper"){m.innerHTML='<div class="skel"></div>';const P=await api("/api/paper");m.innerHTML=paperTab(P||{})+FOOT;bindPaper()}
 if(tab==="orders"){m.innerHTML=brokers()+'<div class="card mut">Loading orders…</div>';
  const [u,k,j]=await Promise.all([S.upstox.connected?api("/api/orders"):Promise.resolve(null),S.kotak.connected?api("/api/kotak/orders"):Promise.resolve(null),api("/api/orders")]);
  const card=(o,br)=>'<div class="card" onclick="track(\\''+esc(o.order_id)+'\\',\\''+br+'\\')"><div class="row"><span class="sym">'+esc(o.side)+' '+esc(o.symbol)+'</span><span class="pill '+(/complete|traded/i.test(o.status)?"FIRES":"WAITING")+'">'+esc(o.status)+'</span></div><div class="mut">'+br.toUpperCase()+', qty '+esc(o.qty)+', filled '+esc(o.filled)+', price '+rs(o.price)+', avg '+rs(o.avg)+', '+esc(o.time)+'</div>'+(o.msg?'<div class="mut">'+esc(o.msg)+'</div>':"")+'<div class="mut">Tap to track</div></div>';
  let h=brokers();
  if(S.relay){const br=await api("/api/live/brackets");h+='<b>Live orders with target / stop (server)</b>'+(br.error?'<div class="mut">'+esc(br.error)+'</div>':((br.brackets||[]).map(x=>'<div class="card"><div class="row"><span class="sym">'+esc(x.side)+' '+esc(x.symbol)+'</span><span class="pill '+(x.state==="done"?"FIRES":"WAITING")+'">'+esc({entry_open:"ENTRY WAITING",exits_open:"IN TRADE",done:"CLOSED"+(x.exit?" ("+x.exit+")":""),cancelled:"CANCELLED"}[x.state]||x.state)+'</span></div><div class="mut">qty '+x.qty+' @ ₹'+x.price+', '+esc(x.created)+', '+esc(x.strategy||"")+'</div>'+
   (x.state==="entry_open"||x.state==="exits_open"?'<div class="g3" style="grid-template-columns:1fr 1fr"><div><label class="k">Target</label><input id="bt'+x.id+'" inputmode="decimal" value="'+(x.target??"")+'"></div><div><label class="k">Stop</label><input id="bs'+x.id+'" inputmode="decimal" value="'+(x.stop??"")+'"></div></div><button class="btn prim" onclick="bUpd(\\''+x.id+'\\')">Update target / stop</button>'+(x.state==="entry_open"?'<button class="btn sell" onclick="bCan(\\''+esc(x.entry_id)+'\\')">Cancel entry order</button>':''):'')+((x.errors||[]).length?'<div class="err">'+esc(x.errors.slice(-1)[0])+'</div>':'')+'</div>').join("")||'<div class="card mut">No live orders yet.</div>'))}
  if(u)h+='<b>Upstox orders today</b>'+(u.live_error?'<div class="mut">'+esc(u.live_error)+'</div>':((u.live||[]).map(o=>card(o,"upstox")).join("")||'<div class="card mut">No Upstox orders today.</div>'));
  if(k)h+='<b>Kotak Neo orders today</b>'+(k.error?'<div class="mut">'+esc(k.error)+'</div>':((k.orders||[]).map(o=>card(o,"kotak")).join("")||'<div class="card mut">No Kotak orders today.</div>'));
  if(!u&&!k)h+='<div class="card mut">Log in to Upstox or Kotak above to track your real orders here.</div>';
  h+='<div class="row"><b>My notes (this app never sends orders)</b><button class="btn ghost" style="width:auto;padding:6px 12px" onclick="render()">Refresh</button></div>'+((j.paper||[]).map(o=>'<div class="card"><div class="row"><span class="sym">'+esc(o.side)+' '+esc(o.symbol)+'</span><span class="pill WAITING">'+(/Paper|PAPER/.test(o.status)?"PAPER":"MY NOTE")+'</span></div><div class="mut">'+esc(o.date)+' '+esc(o.time)+', '+o.lots+' lot(s) = '+o.qty+', '+rs(o.price)+', '+esc(o.strategy)+'</div><div class="mut">'+esc(o.status)+', target '+(o.target==null?"expiry":rs(o.target))+', stop '+(o.stop==null?"none":rs(o.stop))+'</div><button class="btn ghost" style="padding:6px" onclick="delJ(\\''+esc(o.id)+'\\')">Delete note</button></div>').join("")||'<div class="card mut">Nothing yet.</div>');
  m.innerHTML=h}
 if(tab==="settings"){const s=S.settings;m.innerHTML='<a class="card lnk" href="https://harshgangradefinance.harshgangrade100.workers.dev/" target="_blank" rel="noopener"><div><b>Harsh Gangrade Finance</b><div class="mut">My other site (Signals Lab) - opens in a new tab</div></div><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg></a>'+brokers()+(S.relay?'<div class="card"><b>Direct orders: '+s.mode+'</b><span class="mut">LIVE sends real Upstox orders through your static-IP server, with target and stop managed automatically. PAPER sends nothing.</span>'+(s.mode!=="LIVE"?'<label class="k" for="cf">Type LIVE</label><input id="cf" autocomplete="off"><label class="k" for="pn">PIN</label><input id="pn" type="password" inputmode="numeric"><button class="btn sell" onclick="setMode(\\'LIVE\\')">Switch to LIVE</button>':'<button class="btn prim" onclick="setMode(\\'PAPER\\')">Back to PAPER</button>')+'<div id="se"></div></div>':'<div class="card"><b>How orders work</b><span class="mut">Since 1 April 2026 SEBI requires API orders to come from a registered static IP. Until your static-IP server is set up, copy the order and place it in the Upstox or Kotak app; this app tracks it.</span></div>')+'<div class="card"><label class="k" for="mo">Max live orders per day</label><input id="mo" type="number" min="1" max="20" value="'+s.max_orders_per_day+'"></div>'+
  '<div class="card"><label class="k" for="ml">Max lots per order (journal check)</label><input id="ml" type="number" min="1" max="10" value="'+s.max_lots+'"><button class="btn prim" onclick="saveLim()">Save</button></div>'+
  (S.upstox.connected?'<button class="btn ghost" onclick="api(\\'/upstox/logout\\',{}).then(load)">Log out of Upstox</button>':"")+(S.kotak.connected?'<button class="btn ghost" onclick="api(\\'/kotak/logout\\',{}).then(load)">Log out of Kotak</button>':"")+
  '<div class="card mut">Research results are history, not a promise. Selling options needs margin and can lose more than shown. Nothing here is personalised advice.</div>'}
}
function confirmLive(s,lots,px,tg,sl){if(window._cf===s.symbol+px+lots)return true;window._cf=s.symbol+px+lots;$("#res").innerHTML='<div class="err">REAL ORDER: '+esc(s.side)+' '+lots*s.lot+' x '+esc(s.symbol)+' @ ₹'+esc(px)+', target '+(tg||"none")+', stop '+(sl||"none")+'. Tap the red/green button again to confirm.</div>';return false}
async function bUpd(id){const d=await api("/api/live/bracket",{bracket_id:id,target:$("#bt"+id).value===""?null:parseFloat($("#bt"+id).value),stop:$("#bs"+id).value===""?null:parseFloat($("#bs"+id).value)});alert2(d.error||"Target / stop updated")}
async function bCan(oid){const d=await api("/api/live/cancel",{order_id:oid});alert2(d.error||"Cancel sent");render()}
function alert2(t){const x=document.createElement("div");x.className="ok";x.style.cssText="position:fixed;left:16px;right:16px;bottom:20px;z-index:20";x.textContent=t;document.body.appendChild(x);setTimeout(()=>x.remove(),2500)}
async function delJ(id){await api("/api/journal/delete",{id});render()}
async function saveLim(){await api("/api/settings",{max_lots:$("#ml").value,max_orders_per_day:($("#mo")||{}).value});load()}
async function setMode(md){const b={mode:md};if(md==="LIVE"){b.confirm=$("#cf").value.trim();b.pin=$("#pn").value}const d=await api("/api/settings",b);if(d.error){$("#se").innerHTML='<div class="err">'+esc(d.error)+'</div>';return}load()}
function okFlash(b){if(!b)return;const t=b.innerHTML;b.innerHTML='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-label="Done"><path d="M5 12l5 5 9-10"/></svg>';setTimeout(()=>{b.innerHTML=t},600)}
function hideSheet(){$("#sheet").hidden=true;$("#dim").hidden=true;document.body.style.overflow=""}
function closeSheet(){if(history.state&&history.state.sheet)history.back();else hideSheet()}
function openSheet(){const sh=$("#sheet");$("#dim").hidden=false;sh.hidden=false;sh.scrollTop=0;document.body.style.overflow="hidden";if(!(history.state&&history.state.sheet))history.pushState({sheet:1},"");return sh}
window.addEventListener("popstate",()=>{if(!$("#sheet").hidden)hideSheet()});$("#dim").onclick=closeSheet;
function casLockC(sym){const d=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000),wd=d.getDay(),m=d.getHours()*60+d.getMinutes();if(wd===0||wd===6||["NIFTY","BANKNIFTY","SENSEX","FINNIFTY","MIDCPNIFTY","BANKEX"].includes(String(sym||"").split(" ")[0]))return null;const ds=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");const [a,b]=ds>="2026-12-07"?[930,940]:[915,930];return m>=a&&m<b?"Closing auction running: the stock price is hidden and its option can jump (ADANIENT 30-Nov: ₹119 → ₹88 in 7 minutes). Stock-option orders unlock when the official close is out.":null}
async function ord(i){const s=window._L[i];if(s.status!=="FIRES"){alert2("Condition not met today - order locked");return}const sa=((S.signals||{}).all_strategies||[]).find(a=>a.id===s.id);if(sa&&!relyOf(sa)[0]&&relyOf(sa)[1]!=="TESTING"){alert2("Passed history, but the crash risk is too high for real money - paper tracking only");return}if(!epOk(s.exp_profit)){alert2(!s.exp_profit||s.exp_profit.rs==null?'Probable profit not known - not executed under the minimum-profit rule (paper tracking continues)':'Probable profit '+rs(s.exp_profit.rs)+' per lot is below the '+rs(((S.signals||{}).min_profit_rs)||1400)+' minimum - not executed (paper tracking continues)');return}if(casLockC(s.symbol)){alert2(casLockC(s.symbol));return}const sh=openSheet();let lots=1;const live=!!(S.relay&&S.settings.mode==="LIVE");const B=s.side==="BUY";
 sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Cancel">✕</button><div><div class="k">'+(B?"BUY":"SELL")+', '+esc(s.family)+'</div><b class="sym">'+esc(s.symbol)+'</b></div></div>'+
 '<div class="today">'+esc(s.prob||"")+(s.evidence?', <span class="ev '+(EVC[s.evidence]||"gry")+'">'+esc(s.evidence)+'</span>':'')+'</div>'+
 (s.evidence==="REJECTED"?'<div class="err"><b>HIGH CRASH RISK - paper only</b>: passed history, but the risk is beyond your ₹25,000 risk budget (or the edge is not proven). Orders are blocked; read Full plan first.</div>':'')+
 '<label class="k">Lots (1 lot = '+esc(s.lot)+' qty)</label><div class="step"><button id="mi">−</button><input id="lt" value="1" inputmode="numeric" style="text-align:center"><button id="pl">+</button></div>'+
 '<label class="k" for="px">Limit price (₹)</label><div class="step"><input id="px" inputmode="decimal" value="'+(s.price??"")+'">'+(S.upstox.connected?'<button id="rf" style="width:auto;padding:0 12px;font-size:.85rem">Live</button>':'')+'</div><div class="mut" id="lp"></div>'+
 '<div class="g3" style="grid-template-columns:1fr 1fr"><div><label class="k" for="tg">Target (₹)</label><input id="tg" inputmode="decimal" placeholder="none" value="'+(s.target==null||s.target===0?"":s.target)+'"></div><div><label class="k" for="sl">Stop-loss (₹)</label><input id="sl" inputmode="decimal" placeholder="none" value="'+(s.stop==null?"":s.stop)+'"></div></div>'+
 '<div class="card" id="sum"></div>'+
 (live?'<button class="btn '+(B?"buy":"sell")+'" id="lv">'+(B?"BUY NOW":"SELL NOW")+' on Upstox</button>':
  '<button class="btn '+(B?"buy":"sell")+'" id="lv" disabled style="opacity:.45">'+(B?"BUY NOW":"SELL NOW")+'</button><div class="note">'+(S.relay?'Direct orders are ready. Turn on <b>LIVE</b> in Settings to send real orders.':'<b>Direct buy/sell switches on after your static-IP server (VPS) is set up</b> - SEBI rule for API orders. Until then: tap <b>Copy order</b>, then place it in the Upstox/Kotak app.')+'</div>')+
 '<button class="btn prim" id="cp">Copy order</button>'+
 '<details class="tr"><summary>Save a note (optional)</summary><div style="display:grid;gap:8px;margin-top:8px"><button class="btn ghost" id="pu">I placed it in Upstox</button><button class="btn ghost" id="pk">I placed it in Kotak</button><button class="btn ghost" id="pp">Paper trade</button></div></details>'+
 '<button class="btn ghost" id="cx2">Cancel</button><div id="res"></div>';
 $("#cx").onclick=closeSheet;$("#cx2").onclick=closeSheet;
 const val=id=>$(id).value.trim()===""?null:parseFloat($(id).value);
 const upd=()=>{lots=Math.max(1,parseInt($("#lt").value)||1);const q=lots*s.lot,px=parseFloat($("#px").value)||0,tg=val("#tg"),sl=val("#sl");let w="";
  if(px&&tg!=null&&sl!=null){if(B&&!(sl<px&&px<tg))w="For a BUY: stop-loss < price < target";if(!B&&!(tg<px&&px<sl))w="For a SELL: target < price < stop-loss"}
  $("#sum").innerHTML='<div class="row"><span>Quantity</span><b>'+q+'</b></div>'+(s.exp_profit&&s.exp_profit.per_lot_rs!=null?'<div class="row"><span>Probable profit (history average)</span><b class="pos">'+rs(s.exp_profit.per_lot_rs*lots)+'</b></div>':'')+'<div class="row"><span>'+(B?"You pay":"You receive")+'</span><b>'+rs(q*px)+'</b></div>'+
  (tg!=null?'<div class="row"><span>Profit at target</span><b class="pos">'+rs(Math.abs(tg-px)*q)+'</b></div>':'')+(sl!=null?'<div class="row"><span>Loss at stop-loss</span><b style="color:var(--r)">'+rs(Math.abs(sl-px)*q)+'</b></div>':'<div class="row"><span>Loss at stop-loss</span><b style="color:var(--r)">no stop set</b></div>')+(w?'<div class="err">'+w+'</div>':'');return !w};
 $("#mi").onclick=()=>{$("#lt").value=Math.max(1,lots-1);window._cf=null;upd()};$("#pl").onclick=()=>{$("#lt").value=lots+1;window._cf=null;upd()};["#lt","#px","#tg","#sl"].forEach(x=>$(x).oninput=()=>{window._cf=null;upd()});upd();
 if($("#rf"))$("#rf").onclick=async()=>{const d=await api("/api/ltp?key="+encodeURIComponent(s.instrument_key));if(d.ltp!=null){$("#px").value=d.ltp;upd();$("#lp").textContent="Live price: ₹"+d.ltp}else $("#lp").textContent=d.error||"Live price unavailable"};
 $("#cp").onclick=async()=>{buzz();okFlash($("#cp"));const t=ordText(Object.assign({},s,{target:val("#tg"),stop:val("#sl")}),lots,$("#px").value);try{await navigator.clipboard.writeText(t);$("#res").innerHTML='<div class="ok">Copied: '+esc(t)+'</div>'}catch(e){$("#res").innerHTML='<div class="card" style="user-select:all">'+esc(t)+'</div>'}};
 const rec=async(kind,broker)=>{const d=await api("/api/order",{symbol:s.symbol,side:s.side,lots,lot:s.lot,price:parseFloat($("#px").value),strategy:s.id,target:val("#tg"),stop:val("#sl"),kind,broker});
  $("#res").innerHTML=d.error?'<div class="err">'+esc(d.error)+'</div>':'<div class="ok">Saved in your journal.</div>';if(d.ok)setTimeout(()=>{closeSheet();setTimeout(()=>setTab("orders"),150)},900)};
 $("#pu").onclick=()=>rec("manual","Upstox");$("#pk").onclick=()=>rec("manual","Kotak");$("#pp").onclick=()=>rec("paper");
 if(live)$("#lv").onclick=async()=>{if(!upd())return;const tg=val("#tg"),sl=val("#sl"),px=$("#px").value;if(!confirmLive(s,lots,px,tg,sl))return;$("#lv").disabled=true;
  const d=await api("/api/live/order",{instrument_key:s.instrument_key,symbol:s.symbol,side:s.side,lots,lot:s.lot,price:parseFloat(px),target:tg??"",stop:sl??"",strategy:s.id});
  $("#res").innerHTML=d.error?'<div class="err">'+esc(d.error)+'</div>':'<div class="ok">Sent to Upstox. Order '+esc(d.order_id)+'. Target and stop-loss go live after it fills.</div>';if(d.error)$("#lv").disabled=false;else setTimeout(()=>{closeSheet();setTimeout(()=>setTab("orders"),150)},1500)}}
async function track(id,br){const sh=openSheet();sh.innerHTML='<b>Tracking '+esc(id)+'</b><div class="mut">Loading…</div>';
 const d=await api((br==="kotak"?"/api/kotak/history?id=":"/api/order/history?id=")+encodeURIComponent(id));
 sh.innerHTML='<b>'+br.toUpperCase()+' order '+esc(id)+'</b>'+(d.error?'<div class="err">'+esc(d.error)+'</div>':'<div class="tl">'+(d.steps||[]).map(x=>'<div><b>'+esc(x.status)+'</b> <span class="mut">'+esc(x.time)+(x.filled?', filled '+x.filled+' @ '+rs(x.avg):'')+'</span>'+(x.msg?'<div class="mut">'+esc(x.msg)+'</div>':'')+'</div>').join("")+'</div>')+
 '<div class="mut">To modify or cancel, use the '+(br==="kotak"?"Kotak Neo":"Upstox")+' app.</div><button class="btn ghost" onclick="track(\\''+esc(id)+'\\',\\''+br+'\\')">Refresh</button><button class="btn ghost" onclick="closeSheet()">Close</button>'}
(function(){const x=$("#splash");let seen=false;try{seen=sessionStorage.getItem("hti_splash")==="1";sessionStorage.setItem("hti_splash","1")}catch(e){}
 if(seen||RM){x.remove();return}x.hidden=false;setTimeout(()=>{x.classList.add("gone");setTimeout(()=>x.remove(),220)},1300)})();
window.addEventListener("resize",()=>{moveBub();moveChip(false)});
let lastY=0;window.addEventListener("scroll",()=>{const y=scrollY;$("#bn").classList.toggle("shy",y>lastY&&y>80);lastY=y},{passive:true});
(function(){let y0=null,pull=0;const P=$("#ptr");addEventListener("touchstart",e=>{y0=(scrollY<=0&&tab!=="home"&&$("#sheet").hidden)?e.touches[0].clientY:null},{passive:true});
 addEventListener("touchmove",e=>{if(y0==null)return;pull=Math.max(0,Math.min(90,e.touches[0].clientY-y0));P.style.setProperty("--pp",Math.round(pull/70*100));P.classList.toggle("show",pull>8)},{passive:true});
 addEventListener("touchend",()=>{if(y0!=null&&pull>=70){P.classList.add("spin");load().finally(()=>setTimeout(()=>P.classList.remove("spin","show"),300))}else P.classList.remove("show");y0=null;pull=0},{passive:true})})();
load().then(()=>setTab(tab));
</script>`;

````


## `cloud_run.sh`

````bash
#!/usr/bin/env bash
# Harsh_Trading_Intelligence - cloud run (used by the scheduled task). Runs every strategy on live Upstox data, writes
# system/output/DASHBOARD.html, uploads phone-app signals, and saves the updated data + ledger to Cloudflare KV ("state")
# so the next run continues from it even when the run cannot push to GitHub.
set -e
cd "$(dirname "$0")"
CF="https://api.cloudflare.com/client/v4/accounts/da89c71e100fe04ce5634b3cf6d7c363/storage/kv/namespaces/555df17f9da04ca3b47587c045e25516/values"

# 1. pick a Python >= 3.12 that has the packages (fresh cloud machines differ)
PY=""
for c in python3.13 /usr/bin/python3 python3.12 /usr/local/bin/python3 python3; do
  command -v "$c" >/dev/null 2>&1 || continue
  "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" 2>/dev/null || continue
  if "$c" -c "import pandas, numpy, scipy, statsmodels, sklearn, pyarrow" 2>/dev/null; then PY="$c"; break; fi
  [ -z "$FALLBACK" ] && FALLBACK="$c"
done
if [ -z "$PY" ]; then
  PY="${FALLBACK:?no Python 3.12+ found}"
  "$PY" -m pip install -q -r requirements.txt || "$PY" -m pip install -q pandas numpy scipy statsmodels scikit-learn pyarrow pytest tzdata
fi
echo "python: $PY ($("$PY" -V 2>&1))"

# 2. restore the newest saved state (data + ledger) if it is newer than the repo copy
if curl -s -f "$CF/state" -o /tmp/hti_state.tgz && [ -s /tmp/hti_state.tgz ]; then
  "$PY" system/ledger_fork_guard.py save || true
  tar xzf /tmp/hti_state.tgz && echo "state restored from KV"
  "$PY" system/ledger_fork_guard.py check || true     # keeps any repo-only ledger line (SA 240, 6-Dec-2026)
fi

# 3. run
"$PY" -c "
import sys, pandas as pd; sys.path.insert(0, 'system')
now = pd.Timestamp.now(tz='UTC').tz_convert('Asia/Kolkata')
import run
import common
final = (now.hour, now.minute) >= common.cas(now.date())['close_known']    # CAS-aware (phase 2 from 7-Dec-2026: 15:40)
run.main(live=True, refresh=True, record=final)
print('run done', now)
"
"$PY" system/paper.py || echo "paper trading step failed"
"$PY" system/audit_system.py > /dev/null 2>&1 || true; sed -n 3p system/output/SYSTEM_AUDIT.md

# 4. phone-app signals + saved state to Cloudflare KV (credential injected by the cloud proxy)
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/signals.json "$CF/signals" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('phone app signals uploaded:',d.get('success'))" || true
curl -s -X PUT -H "Content-Type: text/html" --data-binary @system/output/DASHBOARD.html "$CF/dashboard" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('phone app dashboard uploaded:',d.get('success'))" || true
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/paper_state.json "$CF/paper" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('paper trades uploaded:',d.get('success'))" || true
for f in $(ls -t system/output/reports/*.json 2>/dev/null | head -3); do d=$(basename "$f" .json)
  curl -s -X PUT -H "Content-Type: application/json" --data-binary @"$f" "$CF/report_$d" > /dev/null || true; done
curl -s -X PUT -H "Content-Type: application/json" --data-binary @system/output/LEDGER_ANCHOR.json "$CF/ledger_anchor" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('ledger anchor uploaded:',d.get('success'))" || true
tar czf /tmp/hti_state.tgz data/*.csv data/stk data/fx data/fo ledger ledger_orphans system/output/reports system/output/paper_capital.json system/output/shadow_spreads.json system/output/shadow_exec.json 2>/dev/null || true
curl -s -X PUT -H "Content-Type: application/octet-stream" --data-binary @/tmp/hti_state.tgz "$CF/state" \
  | "$PY" -c "import sys,json;d=json.load(sys.stdin);print('state saved:',d.get('success'))" || true

````


## `system/config.json`

````json
{
 "version": "SYS-4.46",
 "underlyings": {
  "NIFTY": {
   "spot_csv": "NIFTY",
   "upstox_key": "NSE_INDEX|Nifty 50",
   "weekly_options": true
  },
  "BANKNIFTY": {
   "spot_csv": "BANK",
   "upstox_key": "NSE_INDEX|Nifty Bank",
   "weekly_options": false
  }
 },
 "capital_rs": 2500000,
 "risk": {
  "risk_per_trade_pct": 1.0,
  "max_capital_at_risk_pct": 5.0,
  "max_futures_notional_x": 1.0,
  "margin_pct_notional": 0.12,
  "portfolio_dd_halve_pct": -8.0,
  "portfolio_dd_stop_pct": -15.0,
  "max_loss_per_options_trade_pct": 2.5,
  "_note": "risk_per_trade_pct applies to stop-based trades (futures); options trades are limited by their full max loss",
  "f7_sleeve_pct": 100,
  "_f7_note": "F7 was tested at 1x capital notional exposure, halved in R7"
 },
 "frozen_models": {
  "vol": "C2 log-linear HAR on rv5/rv20/rv60/EWMA(alpha 0.06), fit on history up to as-of date",
  "big_move": "C3a HistGradientBoosting depth 3 lr 0.03, feature set B, target |20d return| > 1 x 60d vol x sqrt(20)",
  "tail": "vol-only logistic (C3b classifier not used: no proven gain)",
  "evt": "POT on daily losses, threshold 95th pct, trailing 1500 days",
  "touch": "block-bootstrap Monte Carlo of standardised returns scaled by C2 forecast (Category B, calibration study I4 pending)",
  "overlay": "EXPERIMENTAL: trend state F1 x ATR3 trailing stop x vol target 18% (prospective forward test only; ATR2xVT10 failed)"
 },
 "costs": {
  "brokerage_per_order": 35,
  "flat_per_trade": 200
 },
 "selector": {
  "min_ev_to_maxloss": 0.05,
  "require_positive_ev_both_cost_models": true,
  "max_spread_pct_of_premium": 3.0,
  "h02_ratio_threshold": 1.1,
  "h02_bigmove_tercile": 0.6667
 },
 "status_note": "Nothing is approved for live money. All trades are PAPER until forward tests pass (IMPLEMENTATION_DECISIONS.md).",
 "overlay": {
  "k_atr": 2.5,
  "vol_target": 0.18,
  "source": "H-2026-11-26-10 pre-declared frontier rule on development data; forward candidate only"
 },
 "min_expected_profit_rs": 1400
}
````


## `system/common.py`

````python
"""Shared layer: paths, config, data loaders, option maths, costs, evidence tags, guard."""
import os as _os
_SLR = (_os.environ.get("STRATEGY_LAB_ROOT") or _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))).replace("\\", "/").rstrip("/") + "/"
import json, os, subprocess, sys, urllib.parse, numpy as np, pandas as pd
from scipy.stats import norm
ROOT = _SLR + ""; DATA = ROOT + "data/"; SYS = ROOT + "system/"
CFG = json.load(open(SYS + "config.json"))
sys.path.insert(0, ROOT + "research/code")
import guard  # noqa: E402  (blocked-method enforcement)
R = 0.065
UA = "Mozilla/5.0 (compatible; strategy-research/1.0)"

def tag(value, category, evidence, note=None):
    """Every output carries its evidence category so the decision layer knows what it may rely on."""
    d = {"value": value, "evidence_category": category, "evidence": evidence}
    if note: d["note"] = note
    return d

def upstox_token():
    """On a home PC there is no session proxy: read the Upstox access token from the environment or secrets/upstox_token.txt (never committed)."""
    t = os.environ.get("UPSTOX_ACCESS_TOKEN")
    p = ROOT + "secrets/upstox_token.txt"
    if not t and os.path.exists(p): t = open(p).read().strip()
    return t
def curl(url, timeout=40, data=None):
    cmd = ["curl", "-s", "-m", str(timeout), "-A", UA, "-H", "Accept: application/json"]
    if data is not None: cmd += ["-X", "POST", "-H", "Content-Type: application/json", "--data-binary", data]
    if "api.upstox.com" in url and upstox_token(): cmd += ["-H", "Authorization: Bearer " + upstox_token()]
    return subprocess.run(cmd + [url], capture_output=True, text=True).stdout

# ---------------- NSE closing auction session (CAS)
def cas(day):
    """Closing timetable for a trading day. From 3-Aug-2026 F&O stocks stop normal trading at 3:15 PM and their close comes from the
    closing auction; NIFTY/BANKNIFTY then stay frozen at the 3:15 value until the official close is printed (seen on 30-Nov-2026:
    NIFTY 25,971.55 frozen 3:15-3:29, official close 26,150.55; ADANIENT 2,722 frozen, auction close 2,639.1). Index/stock options
    keep trading until 3:40 PM (Upstox 1-minute candles to 3:39). Reported SEBI revision from 7-Dec-2026: auction 3:30-3:40 PM,
    derivatives to 3:45 PM (one press source; not confirmed from the circular - the paper engine also checks that the option is
    still trading). close_known = first minute the official close can be used; deriv_close = last minute options trade.
    8-Dec-2026 (Kotak Neo breakdown, confirmed on Upstox 1-minute volume: the expiring NIFTY weekly had zero volume from 3:30): from 7-Dec
    the CAS is 3:30-3:31 reference price, 3:31-3:36 market+limit, 3:36 limit only, random close 3:38-3:40; stock derivatives and
    NON-expiring index derivatives trade to 3:45; EXPIRING index derivatives stop at 3:30 on expiry day (expiring_index_close = last
    minute, 3:29); expiring F&O contracts settle on the underlying's 3:00-3:30 PM VWAP, not the official close."""
    d = pd.Timestamp(str(day)[:10])
    if d >= pd.Timestamp("2026-12-07"): return dict(close_known=(15, 40), deriv_close=(15, 44), auction_start=(15, 30), expiring_index_close=(15, 29), settlement="vwap_1500_1530", rule="CAS revised (reported): auction 3:30-3:40, options to 3:45")
    if d >= pd.Timestamp("2026-08-03"): return dict(close_known=(15, 30), deriv_close=(15, 39), auction_start=(15, 15), expiring_index_close=(15, 39), settlement="close", rule="CAS: F&O stocks auction 3:15-3:30, options to 3:40")
    return dict(close_known=(15, 15), deriv_close=(15, 30), auction_start=(15, 15), expiring_index_close=(15, 30), settlement="close", rule="pre-CAS: normal trading to 3:30")

# ---------------- daily data
PROVISIONAL = {}
def load_daily(u, allow_provisional=True):
    f = DATA + CFG["underlyings"][u]["spot_csv"] + ".csv"
    df = pd.read_csv(f, parse_dates=["t"], index_col="t")[["o", "h", "l", "c"]].astype(float)
    df = df[~df.index.duplicated()].sort_index(); df = df[(df.c > 0)]
    p = DATA + f"provisional_{u}.csv"
    if allow_provisional and os.path.exists(p):
        pr = pd.read_csv(p, parse_dates=["t"], index_col="t")
        pr = pr[pr.index > df.index[-1]]
        if len(pr): df = pd.concat([df, pr[["o", "h", "l", "c"]]]); PROVISIONAL[u] = str(pr.index[-1].date())
    return df
def make_provisional(u):
    """After 15:35 IST, if today's official daily candle is missing, build it from today's 1-minute bars (marked provisional; replaced when the official candle arrives)."""
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    # from the first minute the official close is known (closing auction timetable) - was 15:35, which left the 3:31 PM entry run
    # on YESTERDAY's close (bug found 5-Dec-2026: I9, SELL-80 #4, I10 missed on 4-Dec)
    if now.weekday() >= 5 or (now.hour, now.minute) < cas(now.date())["close_known"]: return None
    df = load_daily(u, allow_provisional=False); today = pd.Timestamp(now.date())
    p = DATA + f"provisional_{u}.csv"
    if df.index[-1] >= today:
        if os.path.exists(p): os.remove(p)
        return None
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try:      # the index quote carries the official close (after the auction) and today's open/high/low
        q = list((json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + key)).get("data") or {}).values())
        q = q[0] if q else {}; o = q.get("ohlc") or {}; lt = pd.Timestamp(int(q.get("last_trade_time", 0)) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
        ck = cas(now.date())["close_known"]; lo = (ck[0], ck[1] - 1) if ck == (15, 30) else ck     # CAS phase 1: the official close is printed in the 15:29 candle (4-Dec)
        ok_time = lt.date() == now.date() and (lt.hour, lt.minute) >= lo
        # auditor 5-Dec-2026: accept only a print from the close-known minute on, and never the value frozen at 3:15 PM (a 15:29 print can
        # still be the frozen value - seen on 3-Dec: 25,613.65 vs official 25,648.5). The 1-minute fallback was removed.
        frozen = None
        try:
            m = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/intraday/{key}/minutes/1")).get("data", {}).get("candles", [])
            f14 = [x for x in m if x[0][11:16] == "15:14"]; frozen = float(f14[0][4]) if f14 else None
        except Exception: pass
        if frozen is not None and q.get("last_price") is not None and abs(float(q["last_price"]) - frozen) < 0.005 and ck == (15, 30): ok_time = False
        if q.get("last_price") and o.get("open") and ok_time:
            pd.DataFrame([[today, o["open"], o["high"], o["low"], q["last_price"]]], columns=["t", "o", "h", "l", "c"]).to_csv(p, index=False)
            return str(today.date())
    except Exception: pass
    return None

NSE_HOLIDAYS = {"2026-12-25"}      # trading holidays the checks must skip (extend each year from the NSE circular)
def is_trading_day(d): d = pd.Timestamp(str(d)[:10]); return d.weekday() < 5 and str(d.date()) not in NSE_HOLIDAYS

_EXP = {}
def option_expiries(u="NIFTY"):
    """All known option expiries for an index: history from the option file + the contracts listed now (nse.json.gz)."""
    if u in _EXP: return _EXP[u]
    ex = set()
    try: ex |= set(pd.to_datetime(pd.read_parquet(DATA + f"opt_{u}.parquet", columns=["expiry"]).expiry.unique()))
    except Exception: pass
    try:
        import gzip
        for x in json.load(gzip.open(DATA + "nse.json.gz")):
            if x.get("instrument_type") in ("CE", "PE") and str(x.get("trading_symbol", "")).startswith(u + " "):
                ex.add(pd.Timestamp(pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").date()))
    except Exception: pass
    _EXP[u] = sorted(ex); return _EXP[u]

def expected_session(now=None):
    """The session whose close the signals SHOULD be built on right now: today after the close is known, else the previous weekday."""
    now = now or pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata"); d = pd.Timestamp(now.date())
    if is_trading_day(d) and (now.hour, now.minute) >= cas(now.date())["close_known"]: return d
    d = d - pd.Timedelta(days=1)
    while not is_trading_day(d): d -= pd.Timedelta(days=1)          # skip weekends AND NSE holidays (6-Dec-2026 audit)
    return d

def data_freshness():
    """(data_date, expected_date, fresh) for NIFTY/BANKNIFTY - shown on the phone app so stale data is visible (incident 3-4 Dec-2026)."""
    try: dd = min(load_daily(u).index[-1] for u in CFG["underlyings"])
    except Exception: return dict(data_date=None, expected_date=None, fresh=False)
    ex = expected_session(); return dict(data_date=str(dd.date()), expected_date=str(ex.date()), fresh=bool(dd >= ex))

def close_confirmed(day=None):
    """True when today's official close is in the data for NIFTY and BANKNIFTY (official daily candle or a confirmed provisional one).
    Closing-price paper entries wait for this (a run without it retries at the next closing run)."""
    d = pd.Timestamp(str(day or pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").date()))
    try: return all(load_daily(u).index[-1] >= d for u in CFG["underlyings"])
    except Exception: return False

def live_vix():
    """India VIX for today when the VIX daily file has no candle yet (the quote after 3:30 PM is the day's close). None if unavailable."""
    now = pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")
    if now.weekday() >= 5 or (now.hour, now.minute) < (9, 15): return None
    try:
        q = list((json.loads(curl("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote("NSE_INDEX|India VIX", safe=""))).get("data") or {}).values())[0]
        lt = pd.Timestamp(int(q.get("last_trade_time", 0)) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata")
        return float(q["last_price"]) if lt.date() == now.date() and q.get("last_price") else None
    except Exception: return None

def refresh_vix():
    """Append missing India VIX daily candles from Upstox (it was never refreshed before SYS-3.8)."""
    f = DATA + "VIX.csv"; old = pd.read_csv(f, parse_dates=["t"]); last = old.t.max(); today = pd.Timestamp.today().normalize()
    key = urllib.parse.quote("NSE_INDEX|India VIX", safe="")
    try:
        rows = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{key}/days/1/{(today + pd.Timedelta(days=1)):%Y-%m-%d}/{last + pd.Timedelta(days=1):%Y-%m-%d}")).get("data", {}).get("candles", [])
    except Exception: return 0
    new = pd.DataFrame([[pd.Timestamp(r[0][:10]), r[1], r[2], r[3], r[4], r[5], r[6] if len(r) > 6 else 0] for r in rows], columns=old.columns[:7]); new = new[new.t > last]
    if len(new): pd.concat([old, new]).sort_values("t").to_csv(f, index=False)
    return len(new)

def refresh_daily(u):
    """Append missing daily candles from Upstox v3 (credential injected by the session proxy)."""
    f = DATA + CFG["underlyings"][u]["spot_csv"] + ".csv"; old = pd.read_csv(f, parse_dates=["t"])
    last = old.t.max(); today = pd.Timestamp.today().normalize()
    if last >= today: return 0
    key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
    try:
        d = json.loads(curl(f"https://api.upstox.com/v3/historical-candle/{key}/days/1/{(today + pd.Timedelta(days=1)):%Y-%m-%d}/{last + pd.Timedelta(days=1):%Y-%m-%d}"))
        rows = d.get("data", {}).get("candles", [])
    except Exception: return 0
    new = pd.DataFrame([[pd.Timestamp(r[0][:10]), r[1], r[2], r[3], r[4], r[5], r[6] if len(r) > 6 else 0] for r in rows], columns=old.columns[:7])
    new = new[new.t > last]
    if len(new): pd.concat([old, new]).sort_values("t").to_csv(f, index=False)
    return len(new)

# ---------------- option maths (Black-76 on the same-expiry forward)
def b76(F, K, T, s, cp):
    F, K, T, s, cp = map(np.asarray, (F, K, T, s, cp))
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T); df = np.exp(-R * T)
    return np.where(cp == 1, df * (F * norm.cdf(d1) - K * norm.cdf(d2)), df * (K * norm.cdf(-d2) - F * norm.cdf(-d1)))

def implied_vol(P, F, K, T, cp):
    P, F, K, T, cp = map(lambda x: np.asarray(x, float), (P, F, K, T, cp))
    lo = np.full(P.shape, 0.01); hi = np.full(P.shape, 3.0)
    for _ in range(60):
        mid = (lo + hi) / 2; up = b76(F, K, T, mid, cp) > P; hi = np.where(up, mid, hi); lo = np.where(up, lo, mid)
    iv = (lo + hi) / 2; intrinsic = np.exp(-R * T) * np.maximum(cp * (F - K), 0)
    return np.where((P <= intrinsic + 1e-6) | (iv > 2.95) | (iv < 0.011), np.nan, iv)

def greeks(F, K, T, s, cp):
    F, K, T, s, cp = map(lambda x: np.asarray(x, float), (F, K, T, s, cp))
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); df = np.exp(-R * T)
    return dict(delta=np.where(cp == 1, df * norm.cdf(d1), df * (norm.cdf(d1) - 1)), gamma=df * norm.pdf(d1) / (F * s * np.sqrt(T)),
                vega=df * F * norm.pdf(d1) * np.sqrt(T) / 100, theta=-df * F * norm.pdf(d1) * s / (2 * np.sqrt(T)) / 365)

# ---------------- costs (identical to research s3_options.py / backtest7.py)
LIVE_LOT = {}
def live_lot(u):
    """Current lot size from Upstox option-contract metadata (falls back to the research schedule)."""
    if u in LIVE_LOT: return LIVE_LOT[u]
    try:
        key = urllib.parse.quote(CFG["underlyings"][u]["upstox_key"], safe="")
        d = json.loads(curl(f"https://api.upstox.com/v2/option/contract?instrument_key={key}"))["data"]
        LIVE_LOT[u] = int(d[0]["lot_size"])
    except Exception: LIVE_LOT[u] = None
    return LIVE_LOT[u]
def lot(u, t):
    t = pd.Timestamp(t)
    if t >= pd.Timestamp.today().normalize() - pd.Timedelta(days=10) and live_lot(u): return live_lot(u)
    if u == "NIFTY": return 75 if t < pd.Timestamp("2021-07-01") else 50 if t < pd.Timestamp("2024-11-20") else 75
    return 40 if t < pd.Timestamp("2020-05-01") else 25 if t < pd.Timestamp("2023-07-01") else 15 if t < pd.Timestamp("2024-11-20") else 30
def stt_opt(t):
    t = pd.Timestamp(t); return 0.0005 if t < pd.Timestamp("2023-04-01") else 0.000625 if t < pd.Timestamp("2024-10-01") else 0.001 if t < pd.Timestamp("2026-04-01") else 0.0015
def slip_opt(u, prem, dlt, spread_pct=None):
    if spread_pct is not None and spread_pct == spread_pct: return max(0.05, prem * spread_pct / 100 / 2)   # observed half-spread
    a = abs(dlt) if dlt == dlt else 0.5
    pct = 0.02 if a < .05 else 0.006 if a < .15 else 0.0025 if a < .6 else 0.012
    if u == "BANKNIFTY": pct *= 2
    return max(0.05, prem * pct * 1.5)
def option_leg_cost(u, t, prem, dlt, sell, spread_pct=None, settle=False):
    """Realistic per-unit cost in index points for one side of one leg."""
    L = lot(u, t)
    if settle: return 0.00125 * prem + 35 / L if prem > 0 else 0.0
    brk = CFG["costs"]["brokerage_per_order"] / L; txn = 0.0005 * prem; gst = 0.18 * (brk + txn)
    return brk + txn + gst + (stt_opt(t) * prem if sell else 0.00003 * prem) + slip_opt(u, prem, dlt, spread_pct)
def flat_cost_pts(u, t, legs=1):
    return CFG["costs"]["flat_per_trade"] * legs / lot(u, t)
def futures_roundtrip_cost_pct():
    return 0.0007        # same as research backtests (brokerage+STT+exchange+GST+stamp+slippage)

````


## `system/export_signals.py`

````python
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
    for rid, side, tgt, stp, fam in [("I7", "BUY", 0.40, -0.20, "+0.80"), ("I8", "SELL", -0.20, 0.60, "+0.80"), ("I9", "SELL", -0.20, 0.60, "+0.80")]:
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
        add(id=rid, name=r["name"], family="RARE" if r.get("rare") else "LOST", status="FIRES" if r["active"] else "WAITING", side=side, symbol=c.get("contract"), instrument_key=c.get("instrument_key"),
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
        o["evidence"] = "INSUFFICIENT" if o["id"] in ("SELL-80 #5", "SELL-80 #6", "SELL-80 #7", "SELL-80 #8") else t.get("status", "NOT AUDITED")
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
    famof = {"I1": "RARE", "I2": "RARE", "I3": "RARE", "I4": "RARE", "I12": "RARE", "I13": "RARE", "I7": "+0.80", "I8": "+0.80", "I9": "+0.80", "I10": "LOST", "I11": "LOST", "I5": "OTHER", "I6": "OTHER"}
    for rid in ["I7", "I8", "I9", "I1", "I2", "I3", "I4", "I12", "I13", "I10", "I11", "I5", "I6"]:
        r = R.get(rid)
        if r: info(rid, r["name"], famof[rid], "FIRES" if r.get("active") else ("NOT TRADABLE" if r.get("tradable") is False else ("NOT AVAILABLE" if r.get("available") is False else "WAITING")), (r.get("probability") or "")[:140], r.get("today"))
    for x in s8.get("sell80", []) + s8.get("buy80", []):
        info(x["id"], f'{x["id"]} · {x["when"]}', "SELL-80" if x["id"].startswith("SELL") else "BUY-80", x.get("status"), f'{min(x["win_a"], x["win_b"]):.0f}%+ won · avg win : avg loss {x["rr"]} · {x.get("trades", "")} trades', x.get("today"))
    for x in ((rep.get("swing") or {}).get("value") or {}).get("swing", []):
        info(x["id"], f'{x["id"]} · {x["sym"]}: {x["pattern"]}', "SWING", x["status"], f'{min(x["win_a"], x["win_b"]):.0f}% won · R:R {x["rr"]} · {x["trades"]} trades', x.get("today"))
    import min_profit      # 10-Dec-2026 user rule: execute only when the probable (history-average) profit is >= the config minimum, Rs 1,400 (H-55)
    _ep = {}
    for o in uniq:
        o["exp_profit"] = min_profit.expected(o["id"], o.get("side"), o.get("price"), o.get("lot"), o.get("lot"), o.get("name"), o.get("symbol")); _ep.setdefault(o["id"], o["exp_profit"])
    for a in allr:
        if a["id"] in _ep: a["exp_profit"] = _ep[a["id"]]
    m1 = rep.get("module1_market", {})
    return dict(min_profit_rs=min_profit.MIN_RS(), generated_at=pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata").strftime("%Y-%m-%d %H:%M IST"), version=rep.get("version"), freshness=__import__("common").data_freshness(), holidays=sorted(__import__("common").NSE_HOLIDAYS), market_meter=((rep.get("market_meter") or {}).get("value") or {}).get("meter", {}),
                nifty=_num((m1.get("NIFTY") or {}).get("price")), banknifty=_num((m1.get("BANKNIFTY") or {}).get("price")), vix=_num(s8.get("vix")),
                firing=sum(1 for o in uniq if o["status"] == "FIRES"), signals=uniq, all_strategies=allr)

def write(rep, out_dir):
    d = build(rep); json.dump(d, open(os.path.join(out_dir, "signals.json"), "w"), indent=1, default=str); return d

````


## `system/paper.py`

````python
"""Forward paper trading (SYS-4.3). Runs after every pipeline run (hourly in market hours + 3:20 PM + end of day).
- OPEN: every strategy whose card says FIRES and that has a contract gets ONE paper trade of 1 lot, at the live Upstox ask (buy) or bid (sell).
  A firing strategy without a tradable contract is logged as a skip (with the reason) - never silently ignored.
- UPDATE: open trades are checked minute by minute with Upstox 1-minute candles since entry: target, stop-loss (both in one minute = stop,
  the same conservative rule as the backtests), the strategy's time limit, and expiry settlement at the underlying close.
- RECORD: entries, skips, exits and the daily audit report go into the hash-chained ledger (append-only). Marks (open P&L) live in paper_state.json.
- REPORT: system/output/reports/<date>.json - signals, entries, exits, open trades, per-strategy forward scorecard vs history, expiry section,
  data and ledger checks. Uploaded to the phone app by cloud_run.sh.
Nothing here places a real order."""
import os, sys, json, re, gzip, urllib.parse, hashlib, glob
import pandas as pd, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common, ledger
from common import curl
OUT = common.SYS + "output/"; REP = OUT + "reports/"; COST = 200.0
IST = lambda: pd.Timestamp.now(tz="UTC").tz_convert("Asia/Kolkata")

def _get(url):
    try: return json.loads(curl(url) or "{}")
    except Exception: return {}

def quote(key):
    d = _get("https://api.upstox.com/v2/market-quote/quotes?instrument_key=" + urllib.parse.quote(key))
    q = list((d.get("data") or {}).values())
    if not q: return {}
    q = q[0]; dp = q.get("depth") or {}
    bid = ((dp.get("buy") or [{}])[0] or {}).get("price") or None; ask = ((dp.get("sell") or [{}])[0] or {}).get("price") or None
    try: t = str(pd.Timestamp(int(q["last_trade_time"]) / 1000, unit="s", tz="UTC").tz_convert("Asia/Kolkata"))
    except Exception: t = None
    return dict(ltp=q.get("last_price"), bid=bid if bid else None, ask=ask if ask else None, ltt=t, chg=q.get("net_change"))

def candles(key, since):
    """1-minute candles from `since` (IST timestamp) to now, oldest first: DataFrame t,o,h,l,c."""
    k = urllib.parse.quote(key); today = IST().normalize()
    rows = []
    a = (since.normalize()).strftime("%Y-%m-%d"); b = (today + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    rows += (_get(f"https://api.upstox.com/v3/historical-candle/{k}/minutes/1/{b}/{a}").get("data") or {}).get("candles") or []
    rows += (_get(f"https://api.upstox.com/v3/historical-candle/intraday/{k}/minutes/1").get("data") or {}).get("candles") or []
    if not rows: return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    D = pd.DataFrame([r[:5] for r in rows], columns=["t", "o", "h", "l", "c"]); D["t"] = pd.to_datetime(D.t)
    if D.t.dt.tz is None: D["t"] = D.t.dt.tz_localize("Asia/Kolkata")
    D = D.drop_duplicates("t").sort_values("t"); return D[D.t > since]

def underlying_close(sym, day):
    u = sym.split()[0]
    try:
        if u in ("NIFTY", "BANKNIFTY"): s = common.load_daily(u, allow_provisional=False).c
        else:
            f = common.DATA + f"stk/{u}.csv"; x = pd.read_csv(f); s = pd.Series(x.c.values, index=pd.to_datetime(x.t))
        d = pd.Timestamp(day)
        if d in s.index: return float(s.loc[d])
        if len(s) and d < s.index[-1]: return float(s.asof(d))      # exchange holiday on the expiry date: last close before it
        return None                                                    # expiry close not in the data yet - settle on a later run
    except Exception: return None

def _eq_key(u):
    try: return next(x["instrument_key"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("trading_symbol") == u and x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ")
    except Exception: return None

def settlement_price(sym, day):
    """Final settlement price of the underlying for an expiring contract. From 7-Dec-2026 (revised CAS) expiring F&O contracts settle
    on the underlying's 3:00-3:30 PM VWAP instead of the official close (Kotak Neo summary of the NSE change, 8-Dec-2026). Stocks: volume-
    weighted typical price of the 1-minute candles 15:00-15:29. Indices have no traded volume, so the 15:00-15:29 average of the 1-minute
    index values is used (an approximation of the exchange figure, which is built from the constituents' VWAPs). Returns (price, basis)."""
    d = pd.Timestamp(str(day)[:10])
    if common.cas(d.date()).get("settlement") != "vwap_1500_1530":
        S = underlying_close(sym, d); return S, "underlying close %s" % ("%.2f" % S if S is not None else "?")
    u = sym.split()[0]; key = _UK.get(u) or _eq_key(u)
    if not key: return None, ""
    try:
        k = urllib.parse.quote(key, safe=""); rows = (_get(f"https://api.upstox.com/v3/historical-candle/{k}/minutes/1/{d:%Y-%m-%d}/{d:%Y-%m-%d}").get("data") or {}).get("candles") or []
        if d.date() == IST().date(): rows += (_get(f"https://api.upstox.com/v3/historical-candle/intraday/{k}/minutes/1").get("data") or {}).get("candles") or []
    except Exception: rows = []
    w = {r[0][:16]: r for r in rows if r[0][:10] == f"{d:%Y-%m-%d}" and "15:00" <= r[0][11:16] <= "15:29"}
    if len(w) < 25: return None, ""                                    # window not complete in the data yet - settle on a later run
    w = list(w.values())
    if u in _UK:
        S = sum(r[4] for r in w) / len(w); return round(S, 2), "index 3:00-3:30 PM average %.2f (approx. of the exchange VWAP settlement)" % S
    v = sum(r[5] for r in w)
    if not v: return None, ""
    S = sum((r[2] + r[3] + r[4]) / 3 * r[5] for r in w) / v; return round(S, 2), "3:00-3:30 PM VWAP %.2f (approx., 1-minute typical price x volume)" % S

def parse(sym):
    p = str(sym).split()
    try: return p[0], pd.Timestamp(p[1]), float(p[2]), ("CE" if p[3] in ("CE", "CALL") else "PE")
    except Exception: return None

def _und(sym): return str(sym).split()[0] if sym else ""

_UK = {"NIFTY": "NSE_INDEX|Nifty 50", "BANKNIFTY": "NSE_INDEX|Nifty Bank", "SENSEX": "BSE_INDEX|SENSEX", "FINNIFTY": "NSE_INDEX|Nifty Fin Service"}
def fut_key(sym):
    """Future of the same underlying and expiry month as an index option (None for stocks or if not listed)."""
    pz = parse(sym)
    if not pz or pz[0] not in _UK: return None
    if not hasattr(fut_key, "m"):
        try:
            import gzip; fut_key.m = [x for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("instrument_type") == "FUT"]
        except Exception: fut_key.m = []
    c = [x for x in fut_key.m if str(x.get("trading_symbol", "")).startswith(pz[0] + " FUT")
         and pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").strftime("%Y-%m") == pz[1].strftime("%Y-%m")]
    return c[0]["instrument_key"] if c else None

def und_key(sym):
    """Upstox key of the option's underlying (index, or the NSE stock)."""
    u = _und(sym)
    if u in _UK: return _UK[u]
    if not hasattr(und_key, "m"):
        try:
            import gzip; und_key.m = {x["trading_symbol"]: x["instrument_key"] for x in json.load(gzip.open(common.DATA + "nse.json.gz")) if x.get("segment") == "NSE_EQ" and x.get("instrument_type") == "EQ"}
        except Exception: und_key.m = {}
    return und_key.m.get(u)

def _bs(S, K, T, v, cp, r=0.065):
    from scipy.stats import norm
    if T <= 0 or v <= 0: return max(0.0, (S - K) if cp == "CE" else (K - S))
    d1 = (np.log(S / K) + (r + v * v / 2) * T) / (v * np.sqrt(T)); d2 = d1 - v * np.sqrt(T)
    return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2) if cp == "CE" else K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)
def _iv(px, S, K, T, cp):
    from scipy.optimize import brentq
    try: return brentq(lambda v: _bs(S, K, T, v, cp) - px, 0.005, 5.0)
    except Exception: return None
def why_moved(t, S0, S1, now):
    """Split an open option trade's P&L into: underlying move, time decay, volatility (IV) change - Black-Scholes, approximate.
    Returns rupees for the position (sign already applied for BUY/SELL)."""
    pz = parse(t.get("symbol")); px1 = t.get("ltp")
    if not pz or not S0 or not S1 or px1 is None: return None
    _, exp, K, cp = pz; T_ = lambda ts: max((pd.Timestamp(str(exp.date()) + " 15:30", tz="Asia/Kolkata") - pd.Timestamp(ts)).total_seconds() / 31536000, 1e-6)
    T0, T1 = T_(t["entry_time"]), T_(now); v0, v1 = _iv(t["entry"], S0, K, T0, cp), _iv(px1, S1, K, T1, cp)
    if not v0 or not v1: return None
    sg = (1 if t["side"] == "BUY" else -1) * t["qty"]
    d = (_bs(S1, K, T0, v0, cp) - _bs(S0, K, T0, v0, cp)) * sg; tm = (_bs(S1, K, T1, v0, cp) - _bs(S1, K, T0, v0, cp)) * sg; iv = (_bs(S1, K, T1, v1, cp) - _bs(S1, K, T1, v0, cp)) * sg
    return dict(underlying_entry=round(S0, 2), underlying_now=round(S1, 2), underlying_move_pct=round((S1 / S0 - 1) * 100, 2),
                move_rs=int(round(d)), time_rs=int(round(tm)), iv_rs=int(round(iv)), iv_entry=round(v0 * 100, 1), iv_now=round(v1 * 100, 1),
                note="Black-Scholes split, approximate; P&L before the Rs 200 cost")

def margin(key, qty, side, symbol=None, entry=None):
    """Money blocked for one open trade. BUY = premium paid (entry x qty). SELL = Upstox margin calculator
    (POST /v2/charges/margin: SPAN + exposure, the same number the broker blocks). If the API fails: SPAN-style estimate
    = 9% of strike x qty (close to SPAN + exposure seen on NIFTY options, Dec-2026) + premium; labelled 'estimate'."""
    if side == "BUY": return (round(float(entry or 0) * qty), "premium paid (entry x qty)")
    try:
        d = json.loads(curl("https://api.upstox.com/v2/charges/margin", data=json.dumps(dict(instruments=[dict(instrument_key=key, quantity=int(qty), transaction_type="SELL", product="D")]))) or "{}")
        m = (d.get("data") or {}).get("margins") or []
        if m and m[0].get("total_margin"): return (round(float(m[0]["total_margin"])), "Upstox margin calculator: SPAN %d + exposure %d" % (m[0].get("span_margin", 0), m[0].get("exposure_margin", 0)))
    except Exception: pass
    pz = parse(symbol)
    if pz: return (round((0.09 * pz[2] + float(entry or 0)) * qty), "estimate (API down): 9% of strike x qty + premium")
    return (None, "margin unavailable")

def void_duplicates(now):
    """Correction for the 30-Nov-2026 bug (a new strike for the same strategy opened a second trade): keep the first open trade per
    strategy + underlying + entry day; close every later duplicate as VOID at its entry price (P&L 0, excluded from all totals).
    The ledger is append-only, so the duplicate stays visible together with this correction."""
    trades, exits = state(); seen = set(); n = 0
    for t in sorted(trades, key=lambda x: x["entry_time"]):
        if t["hash"] in exits: continue
        k = (t["id"], _und(t["symbol"]), t["entry_date"])
        if k in seen:
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=t["entry"], reason="VOID - duplicate entry (system bug: same strategy, new strike); excluded from all totals",
                                              exit_time=str(now), pnl_rs=0, worst_open_rs=0, win=False, void=True)); n += 1
        else: seen.add(k)
    return n

def reconstruct_missed():
    """Entries the system SHOULD have made but did not because of a bug (listed in system/paper_reconstruct.json with the reason).
    Each is booked once from the contract's real 1-minute candles at the given time (SELL at that minute's LOW, BUY at its HIGH -
    the worse side, since no live bid/ask was recorded). Marked reconstructed and kept out of the forward win %, like manual entries."""
    try: REQ = json.load(open(common.SYS + "paper_reconstruct.json"))
    except Exception: return 0
    trades = ledger.read("paper_trades"); have = {(t["id"], t.get("entry_date"), t.get("instrument_key")) for t in trades}; n = 0
    for r in REQ:
        if (r["id"], r["date"], r["instrument_key"]) in have: continue
        at = pd.Timestamp(r["date"] + " " + r["time"], tz="Asia/Kolkata")
        if r.get("price") is not None: px = float(r["price"])            # 8-Dec-2026: an official closing-auction price (cash stocks: the 1-minute candles miss the auction print)
        else:
            C = candles(r["instrument_key"], at - pd.Timedelta(minutes=1)); C = C[C.t == at]
            if not len(C): continue
            px = float(C.l.iloc[0]) if r["side"] == "SELL" else float(C.h.iloc[0])
        ps = parse(r["symbol"])
        tg = r.get("target"); st_ = r.get("stop")
        if r.get("target_pct") is not None: tg = round(px * (1 + r["target_pct"] / 100), 2)
        if r.get("stop_pct") is not None: st_ = round(px * (1 + r["stop_pct"] / 100), 2)
        ledger.append("paper_trades", dict(id=r["id"], name=r.get("name", r["id"]), family=r.get("family", ""), side=r["side"], symbol=r["symbol"], instrument_key=r["instrument_key"], lot=r["lot"], qty=r["lot"],
                                           entry=px, entry_basis=r.get("price_basis") or "reconstructed: %s minute %s (worse side of the candle)" % (r["time"], "low" if r["side"] == "SELL" else "high"), quote={}, signal_price=None,
                                           entry_time=str(at), entry_date=r["date"], target=tg, stop=st_, hold_till=r.get("hold_till"), expiry=str(ps[1].date()) if ps else None,
                                           model_version=ledger.model_version(common.CFG), manual=True, reconstructed=True, note=r["why"]))
        n += 1
    return n

def correct_entries():
    """Entries corrected after the 6-Dec-2026 SA audit (system/paper_entry_corrections.json, user-approved). Append-only:
    - action "void": the original trade gets a VOID exit (the rule never fired on the official close) - excluded from all totals;
    - action "rebook": the original gets a VOID exit and a corrected trade is appended at the rule time (that minute's worse side), with
      target/stop re-scaled from the new fill using the rule's own percentages; update() then simulates its exit from the 1-minute candles.
    The corrected trade is a rule trade (counts in the forward win %), flagged entry_corrected with a link to the original."""
    try: REQ = json.load(open(common.SYS + "paper_entry_corrections.json"))
    except Exception: return 0
    trades = {t["hash"]: t for t in ledger.read("paper_trades")}; ex = ledger.read("paper_exits"); last = {e["trade_hash"]: e for e in ex}
    done_void = {e["trade_hash"] for e in ex if e.get("entry_correction")}; done_new = {t.get("corrects_trade") for t in trades.values() if t.get("corrects_trade")}; n = 0
    for r in REQ:
        o = trades.get(r["original_hash"])
        if not o: continue
        if r["action"] == "rebook" and r["original_hash"] not in done_new:
            at = pd.Timestamp(o["entry_date"] + " " + r["time"], tz="Asia/Kolkata")
            if r.get("price") is not None: px = float(r["price"])          # 8-Dec-2026: explicit official price (closing auction)
            else:
                C = candles(o["instrument_key"], at - pd.Timedelta(minutes=1)); C = C[C.t == at]
                if not len(C): continue          # no candle yet - retry next run, and do not void the original without its replacement
                px = float(C.h.iloc[0]) if o["side"] == "BUY" else float(C.l.iloc[0])
            base = o.get("signal_price") or o["entry"]
            tg = round(px * o["target"] / base, 2) if o.get("target") else None; st_ = round(px * o["stop"] / base, 2) if o.get("stop") else None
            keep = {k: o[k] for k in ("id", "name", "family", "side", "symbol", "instrument_key", "lot", "qty", "entry_date", "hold_till", "expiry", "stars", "evidence", "history_win",
                                      "legs", "cost_rs", "width", "max_loss_rs", "max_profit_rs", "parent", "hold_sessions", "exit_rule") if k in o}     # a re-booked spread stays a spread
            ledger.append("paper_trades", dict(keep, entry=px, entry_basis=r.get("price_basis") or "entry correction: %s minute %s (worse side of the candle)" % (r["time"], "low" if o["side"] == "SELL" else "high"), quote={},
                                               signal_price=o.get("signal_price"), entry_time=str(at), target=tg, stop=st_, model_version=ledger.model_version(common.CFG),
                                               manual=bool(o.get("manual", False)), reconstructed=bool(o.get("reconstructed", False)), entry_corrected=True, corrects_trade=o["hash"], note=r["why"])); n += 1
        if r["original_hash"] not in done_void:
            e0 = last.get(o["hash"]) or {}
            ledger.append("paper_exits", dict(trade_hash=o["hash"], id=o["id"], symbol=o["symbol"], side=o["side"], entry=o["entry"], exit=o["entry"], exit_time=e0.get("exit_time") or o["entry_time"],
                                              corrects=e0.get("hash"), entry_correction=r["action"], reason="VOID - ENTRY CORRECTION (%s): %s" % (r["action"], r["why"]),
                                              pnl_rs=0, worst_open_rs=0, win=False, void=True)); n += 1
    return n

def correct_gap_fills():
    """Stop-loss exits booked at the stop price although the minute OPENED beyond the stop (2-Dec-2026: I7 gapped down to 385.0 at
    9:15 but was booked at its stop 400.68). An appended correction exit with the open price replaces it (ledger stays append-only)."""
    trades = {t["hash"]: t for t in ledger.read("paper_trades")}; ex = ledger.read("paper_exits")
    done = {e.get("corrects") for e in ex if e.get("corrects")}; n = 0
    for e in ex:
        if e.get("corrects") or e["hash"] in done or e.get("reason") != "stop-loss": continue
        t = trades.get(e["trade_hash"]); 
        if not t or t.get("stop") is None: continue
        et = pd.Timestamp(e["exit_time"]); C = candles(t["instrument_key"], et - pd.Timedelta(minutes=1)); C = C[C.t == et]
        if not len(C): continue
        o = float(C.o.iloc[0]); sgn = 1 if t["side"] == "BUY" else -1
        if (o <= t["stop"]) if sgn > 0 else (o >= t["stop"]):
            pnl = (o - t["entry"]) * sgn * t["qty"] - COST
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=o, exit_time=e["exit_time"], corrects=e["hash"],
                                              reason="stop-loss (gapped through the stop: filled at the open) - CORRECTION of the exit above, which used the stop price %s" % t["stop"],
                                              pnl_rs=round(pnl), worst_open_rs=e.get("worst_open_rs"), win=bool(pnl > 0))); n += 1
    return n

def correct_skips():
    """Skip lines written in error (30-Nov-2026 bug: the strategy WAS entered that day, or it is a next-session stock buy) get an appended
    correction line; build_state and the report then ignore the original."""
    trades = ledger.read("paper_trades"); done = {(t["id"], t["entry_date"]) for t in trades}
    sk = ledger.read("paper_skips"); fixed = {x.get("corrects") for x in sk if x.get("corrects")}; n = 0
    sg = ledger.read("strategy_signals"); fired = {(g["id"], g["date"]) for g in sg if g.get("status") == "FIRES"}
    for x in sk:
        if x.get("corrects") or x["hash"] in fixed: continue
        wrong = (x["id"], x["date"]) in done and ("after 3:30" in x.get("reason", "") or "options stopped trading" in x.get("reason", ""))     # 5-Dec-2026: also the CAS-era text
        if wrong:
            ledger.append("paper_skips", dict(id=x["id"], date=x["date"], corrects=x["hash"], reason="CORRECTION: the skip above is superseded - a paper trade of this strategy exists for that day (entered, or reconstructed after a system bug)")); n += 1
        elif (x["id"], x["date"]) not in fired and "options stopped trading" in x.get("reason", ""):
            ledger.append("paper_skips", dict(id=x["id"], date=x["date"], corrects=x["hash"], reason="CORRECTION: the skip above is void - the strategy did NOT fire on that day's official close (every recorded run shows it waiting); the skip was written from a stale signals file (8-Dec-2026 audit)")); n += 1
    return n

def reinstate_skips():
    """1-Dec-2026: the 30-Nov correction wrongly voided after-close skips of STOCK 1:2 signals (they enter at the signal day's close, so a
    signal confirmed after 3:30 PM is a real skip). Append a reinstatement for every such correction; nothing is deleted."""
    sk = ledger.read("paper_skips"); done = {(t["id"], t["entry_date"]) for t in ledger.read("paper_trades")}
    orig = {x["hash"]: x for x in sk}; reinst = {x.get("reinstates") for x in sk if x.get("reinstates")}; n = 0
    for c in sk:
        if not c.get("corrects") or c["hash"] in reinst or "did NOT fire" in c.get("reason", ""): continue     # a no-fire void is not a next-day-buy correction (8-Dec-2026)
        o = orig.get(c["corrects"])
        if o and (o["id"], o["date"]) not in done:
            ledger.append("paper_skips", dict(id=o["id"], date=o["date"], reinstates=c["hash"], reason="REINSTATED: the correction above was itself wrong - this rule enters at the signal day's close, so a signal confirmed after 3:30 PM is a real skip")); n += 1
    return n

def _live_skips():
    sk = ledger.read("paper_skips"); nofire = {x["hash"] for x in sk if x.get("corrects") and "did NOT fire" in x.get("reason", "")}
    reinst = {x.get("reinstates") for x in sk if x.get("reinstates") and x.get("reinstates") not in nofire}     # 8-Dec-2026: a reinstatement of a no-fire void is itself void
    bad = {x.get("corrects") for x in sk if x.get("corrects") and x["hash"] not in reinst}
    return [x for x in sk if not x.get("corrects") and not x.get("reinstates") and x["hash"] not in bad]

def state():
    trades = ledger.read("paper_trades"); exits = {e["trade_hash"]: e for e in ledger.read("paper_exits")}
    return trades, exits

def open_new(sig, now):
    trades, exits = state(); n = 0
    if sig.get("generated_at") and str(sig["generated_at"])[:10] != str(now.date()):     # 8-Dec-2026 audit: a stale signals.json wrote false skips; act only on today's signals
        print("paper: signals.json is from %s, not today - no entries or skips" % str(sig.get("generated_at", "?"))[:16]); return 0
    openkey = {(t["id"], _und(t["symbol"]), t.get("expiry")) for t in trades if t["hash"] not in exits}     # + expiry (5-Dec-2026): next week's trade of the same rule is a new trade
    daykey = {(t["id"], _und(t["symbol"]), t["entry_date"]) for t in trades}
    firing = [a for a in sig.get("all_strategies", []) if a["status"] == "FIRES"]
    ords = [o for o in sig.get("signals", []) if o["status"] == "FIRES" and o.get("instrument_key")]
    have = {o["id"] for o in ords}
    hm = (now.hour, now.minute); C_ = common.cas(now.date()); market = now.weekday() < 5 and (9, 15) <= hm <= C_["deriv_close"]
    close_window = now.weekday() < 5 and C_["close_known"] <= hm <= C_["deriv_close"]
    def allowed(o):
        # rules are decided on the official CLOSING price. Since the closing auction (CAS, Aug-2026) that price is known only after the
        # auction, so paper entries are made after it, while options still trade (fixed 1-Dec-2026; before: 3:15-3:30 on frozen prices)
        _q = parse(o["symbol"])
        if _q and _und(o["symbol"]) in _UK and str(_q[1].date()) == str(now.date()) and hm > C_["expiring_index_close"]: return False   # expiring index contracts stop at 3:30 on expiry day (7-Dec-2026)
        return close_window
    try: REQ = json.load(open(common.SYS + "paper_requests.json"))      # one-off entries the user asked for (outside the rule's own entry time)
    except Exception: REQ = []
    req = {(r_["id"], r_["date"]) for r_ in REQ}
    seen0 = {(s_["id"], s_["date"]) for s_ in ledger.read("paper_skips")}
    for o in ords:
        manual = (o["id"], str(now.date())) in req and market
        if not allowed(o) and not manual:
            if (now.weekday() < 5 and hm > C_["deriv_close"] and (o["id"], str(now.date())) not in seen0
                    and (o["id"], _und(o["symbol"]), str(now.date())) not in daykey and (o["id"], _und(o["symbol"]), (lambda _q: str(_q[1].date()) if _q else None)(parse(o["symbol"]))) not in openkey):
                ledger.append("paper_skips", dict(id=o["id"], date=str(now.date()), reason="signal still firing after options stopped trading (%d:%02d PM) - no paper entry was possible" % (C_["deriv_close"][0] - 12, C_["deriv_close"][1] + 1), today=o.get("today")))
                seen0.add((o["id"], str(now.date())))
            continue
        _p = parse(o["symbol"]); k = (o["id"], _und(o["symbol"]), str(_p[1].date()) if _p else None)
        if k in openkey or (o["id"], _und(o["symbol"]), str(now.date())) in daykey: continue
        if not manual and _und(o["symbol"]) in _UK and not common.close_confirmed(now.date()): continue   # index rule: decided on today's official close only (auditor 5-Dec-2026); the next closing run retries
        q = quote(o["instrument_key"]); px, basis = (q.get("ask"), "ask") if o["side"] == "BUY" else (q.get("bid"), "bid")
        if q.get("ltt") and not manual and (now - pd.Timestamp(q["ltt"])).total_seconds() > 180: continue   # option not trading right now: no fill
        uq = quote(und_key(o["symbol"])) if und_key(o["symbol"]) else {}
        if not px: px, basis = q.get("ltp") or o.get("price"), ("last traded price (no live depth)" if q.get("ltp") else "signal price (no live quote)")
        if not px: continue
        ps = parse(o["symbol"]); r = next((a for a in sig["all_strategies"] if a["id"] == o["id"]), {})
        sp = o.get("price"); scale = (float(px) / float(sp)) if sp else 1.0          # target/stop keep the rule's % distance from the FILL (auditor 5-Dec-2026)
        _tg = o.get("target") if o.get("target") not in (0, 0.0) else None; _sl = o.get("stop")
        _tg = round(_tg * scale, 2) if _tg is not None else None; _sl = round(_sl * scale, 2) if _sl is not None else None
        ledger.append("paper_trades", dict(id=o["id"], name=o["name"], family=o["family"], side=o["side"], symbol=o["symbol"], instrument_key=o["instrument_key"], lot=o["lot"], qty=o["lot"],
                                           entry=float(px), entry_basis=basis, quote=q, signal_price=o.get("price"), entry_time=str(now), entry_date=str(now.date()),
                                           target=_tg, stop=_sl, hold_till=o.get("hold_till"),
                                           expiry=str(ps[1].date()) if ps else None, stars=(r.get("rating") or {}).get("stars"), history_win=(r.get("rating") or {}).get("win"),
                                           evidence=o.get("evidence"), model_version=ledger.model_version(common.CFG), cas=C_["rule"],
                                           underlying_at_entry=uq.get("ltp"), underlying_time=uq.get("ltt"),
                                           exp_profit_at_entry=__import__("min_profit").expected(o["id"], o["side"], px, o["lot"], o["lot"], o.get("name"), o.get("symbol"), uq.get("ltp")),
                                           manual=bool(manual and not allowed(o)), note=("user-requested morning entry; the rule itself enters at the close - kept out of the forward win %" if manual and not allowed(o) else None)))
        n += 1
        if o["id"] in SPREAD_OF:      # 8-Dec-2026 (user): the I7 spread version (H-53 C1 PASSED) is also paper-traded, as its own strategy I7S
            try: n += open_spread(o, px, basis, q, uq, ps, now, bool(manual and not allowed(o)), trades, exits)
            except Exception as e_:
                print("paper: spread entry failed:", str(e_)[:120]); ledger.append("paper_skips", dict(id=SPREAD_OF[o["id"]]["id"], date=str(now.date()), reason="spread entry failed: %s" % str(e_)[:120]))
    seen = {(s["id"], s["date"]) for s in ledger.read("paper_skips")}
    for a in firing:
        if close_window and a["id"] not in have and (a["id"], str(now.date())) not in seen:
            ledger.append("paper_skips", dict(id=a["id"], date=str(now.date()), reason="strategy fired but no tradable contract was found (no live quote for the required strike/expiry)", today=a.get("today")))
    return n

SPREAD_OF = {"I7": dict(id="I7S", typ="CE", off=0.03, W=10, tg=1.4, sl=0.8, hist_win=52.7,
                         name="+0.80 Strategy as a bull call spread (I7 + sell a call ~3% higher)",
                         evidence="H-53 C1 PASSED (2016-2026 option bhavcopies, 165 trades, 52.7% won, profit/drawdown 5.6 vs naked 1.21, 2016-2026 on closes; by period 2.33 / 3.43 vs 0.68 / 0.57); forward test H-54a")}

def open_spread(o, px, basis, q, uq, ps, now, manual, trades, exits):
    """Paper entry of the spread version next to its parent rule's entry (same minute, same expiry). BUY the parent's call at its fill,
    SELL the listed call nearest to spot x 1.03 at its live BID. Net debit = the trade's entry; target/stop/time are H-53's closes-only rules.
    I7S is its own forward record: if the parent I7 entry is later voided or re-booked, I7S is NOT changed automatically - a correction
    for it must be listed in paper_entry_corrections.json (correct_entries keeps the legs)."""
    R = SPREAD_OF[o["id"]]; S0 = uq.get("ltp")
    common.guard.check("i7_bull_call_spread")       # CLAUDE.md rule 2 (not a blocked method; raises if it ever is)
    if not ps or not S0:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but the index price at entry was not available" % o["id"])); return 0
    if any(t["id"] == R["id"] and t.get("expiry") == str(ps[1].date()) and t["hash"] not in exits for t in trades):
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="an %s spread of the same expiry is already open" % R["id"])); return 0
    import shadow_spreads as SS
    hs, hk = SS._key(_und(o["symbol"]), str(ps[1].date()), float(S0) * (1 + R["off"]), R["typ"], sys.modules[__name__])
    if not hk or hs <= ps[2]:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but no listed hedge call above the bought strike was found" % o["id"])); return 0
    hq = quote(hk); hpx, hb = hq.get("bid"), "bid"
    if not hpx: hpx, hb = hq.get("ltp"), "last traded price (no live depth)"
    if not hpx or (hq.get("ltt") and not manual and (now - pd.Timestamp(hq["ltt"])).total_seconds() > 180):
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="parent %s entered but the hedge call %s had no live price" % (o["id"], hs))); return 0
    net = round(float(px) - float(hpx), 2)
    if net <= 0:
        ledger.append("paper_skips", dict(id=R["id"], date=str(now.date()), reason="spread not priceable: sold call bid %s >= bought call %s" % (hpx, px))); return 0
    hsym = "%s %s %d %s" % (_und(o["symbol"]), ps[1].date(), hs, R["typ"])
    ledger.append("paper_trades", dict(id=R["id"], name=R["name"], family=o["family"], side="BUY", symbol=o["symbol"], instrument_key=o["instrument_key"], lot=o["lot"], qty=o["lot"],
                                       entry=net, entry_basis="net debit: bought call %s (%s) minus sold call %s (%s)" % (px, basis, hpx, hb), quote=q, signal_price=None,
                                       entry_time=str(now), entry_date=str(now.date()), target=round(net * R["tg"], 2), stop=round(net * R["sl"], 2), hold_till=None, hold_sessions=R["W"],
                                       exit_rule="spread value checked at each session close (3:30 PM 1-minute close), entry day excluded; target first if both",
                                       legs=[dict(side="BUY", symbol=o["symbol"], instrument_key=o["instrument_key"], price=float(px), basis=basis),
                                             dict(side="SELL", symbol=hsym, instrument_key=hk, price=float(hpx), basis=hb, strike=hs)],
                                       width=round(hs - ps[2], 2), max_loss_rs=round(net * o["lot"] + 2 * COST), max_profit_rs=round((hs - ps[2] - net) * o["lot"] - 2 * COST),
                                       cost_rs=2 * COST, parent=o["id"], expiry=str(ps[1].date()), stars=None, history_win=R["hist_win"], evidence=R["evidence"],
                                       model_version=ledger.model_version(common.CFG), cas=common.cas(now.date())["rule"], underlying_at_entry=uq.get("ltp"), underlying_time=uq.get("ltt"),
                                       manual=manual, note="spread version of %s; paper only" % o["id"]))
    return 1

def update_spread(t, now):
    """Two-leg trade: closes-only exit (H-53). Returns (exit dict or None, mark dict)."""
    import shadow_spreads as SS
    since = pd.Timestamp(t["entry_time"]) - pd.Timedelta(minutes=1); L = t["legs"]
    CA, CB = candles(L[0]["instrument_key"], since), candles(L[1]["instrument_key"], since)
    V = (SS._session_closes(CA) - SS._session_closes(CB)).dropna()
    ed = pd.Timestamp(t["entry_date"]).date(); done_today = (now.hour, now.minute) >= common.cas(now.date())["close_known"]      # the 3:30 close is final once the auction close is known
    V = V[[ed < d and (d < now.date() or (d == now.date() and done_today)) for d in V.index]]
    ex = None; worst = 0.0
    for i, (d, v) in enumerate(V.items()):
        worst = min(worst, (v - t["entry"]) * t["qty"]); at = str(pd.Timestamp(str(d) + " 15:30", tz="Asia/Kolkata"))
        if v >= t["target"]: ex = dict(reason="target (spread at the close)", price=round(float(v), 2), time=at); break
        if v <= t["stop"]: ex = dict(reason="stop (spread at the close)", price=round(float(v), 2), time=at); break
        if i + 1 >= t.get("hold_sessions", 10): ex = dict(reason="time limit (%d sessions)" % t.get("hold_sessions", 10), price=round(float(v), 2), time=at); break
    if ex is None and t.get("expiry"):
        e = pd.Timestamp(t["expiry"]).date()
        if now.date() > e or (now.date() == e and (now.hour, now.minute) >= common.cas(e)["close_known"]):
            ps = parse(t["symbol"]); S, sb = settlement_price(t["symbol"], e)
            if ps and S is not None:
                pay = max(S - ps[2], 0) - max(S - L[1]["strike"], 0)
                ex = dict(reason="expiry settlement (%s)" % sb, price=round(pay, 2), time=str(pd.Timestamp(e).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=15, minutes=30)))
    last = (float(CA.c.iloc[-1]) - float(CB.c.iloc[-1])) if len(CA) and len(CB) else t["entry"]
    return ex, dict(ltp=round(last, 2), open_pnl_rs=round((last - t["entry"]) * t["qty"] - t.get("cost_rs", 2 * COST)), worst_open_rs=round(worst), candles=min(len(CA), len(CB)),
                    legs_now=[float(CA.c.iloc[-1]) if len(CA) else None, float(CB.c.iloc[-1]) if len(CB) else None])

def update(now):
    trades, exits = state(); marks = {}; n = 0
    for t in trades:
        if t["hash"] in exits: continue
        if t.get("legs"):
            ex, mk = update_spread(t, now)
            if ex:
                pnl = (ex["price"] - t["entry"]) * t["qty"] - t.get("cost_rs", 2 * COST)
                ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=ex["price"], reason=ex["reason"], exit_time=ex["time"],
                                                  pnl_rs=round(pnl), worst_open_rs=mk["worst_open_rs"], win=bool(pnl > 0))); n += 1
            else: marks[t["hash"]] = mk
            continue
        since = pd.Timestamp(t["entry_time"]); C = candles(t["instrument_key"], since); sgn = 1 if t["side"] == "BUY" else -1
        ex = None; worst = 0.0
        for r in C.itertuples():
            adverse = (r.l - t["entry"]) if sgn > 0 else (t["entry"] - r.h); worst = min(worst, adverse * t["qty"])
            hit_t = t.get("target") is not None and ((r.h >= t["target"]) if sgn > 0 else (r.l <= t["target"]))
            hit_s = t.get("stop") is not None and ((r.l <= t["stop"]) if sgn > 0 else (r.h >= t["stop"]))
            if hit_s:      # a gap through the stop fills at the minute's OPEN (worse than the stop), not at the stop (fixed 2-Dec-2026)
                gap = (r.o <= t["stop"]) if sgn > 0 else (r.o >= t["stop"])
                ex = dict(reason="stop-loss" + (" (gapped through the stop: filled at the open)" if gap else ""), price=float(r.o) if gap else t["stop"], time=str(r.t)); break
            if hit_t: ex = dict(reason="target", price=t["target"], time=str(r.t)); break
            ht = t.get("hold_till")
            if ht and ht != "expiry" and r.t.date() >= pd.Timestamp(ht).date() and r.t.time() >= pd.Timestamp("15:29").time():
                ex = dict(reason="time limit (hold till %s)" % ht, price=float(r.c), time=str(r.t)); break
        if ex is None and t.get("expiry"):
            e = pd.Timestamp(t["expiry"]).date()
            if now.date() > e or (now.date() == e and (now.hour, now.minute) >= common.cas(e)["close_known"]):
                ps = parse(t["symbol"]); S, sb = settlement_price(t["symbol"], e)     # 3:00-3:30 PM VWAP from 7-Dec-2026, official close before
                if ps and S is not None:
                    pay = max(S - ps[2], 0) if ps[3] == "CE" else max(ps[2] - S, 0)
                    ex = dict(reason="expiry settlement (%s)" % sb, price=round(pay, 2), time=str(pd.Timestamp(e).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=15, minutes=30)))
        if ex:
            pnl = (ex["price"] - t["entry"]) * sgn * t["qty"] - COST
            ledger.append("paper_exits", dict(trade_hash=t["hash"], id=t["id"], symbol=t["symbol"], side=t["side"], entry=t["entry"], exit=ex["price"], reason=ex["reason"], exit_time=ex["time"],
                                              pnl_rs=round(pnl), worst_open_rs=round(worst), win=bool(pnl > 0))); n += 1
        else:
            last = float(C.c.iloc[-1]) if len(C) else (quote(t["instrument_key"]).get("ltp") or t["entry"])
            marks[t["hash"]] = dict(ltp=last, open_pnl_rs=round((last - t["entry"]) * sgn * t["qty"] - COST), worst_open_rs=round(worst), candles=len(C))
    return n, marks

def pending_entries(sig, now):
    """Firing signals that are NOT yet a paper trade, with the reason (shown in the app so nothing looks missing)."""
    trades, exits = state(); hm = (now.hour, now.minute)
    openkey = {(t["id"], _und(t["symbol"]), t.get("expiry")) for t in trades if t["hash"] not in exits}     # + expiry (5-Dec-2026): next week's trade of the same rule is a new trade
    today = {(t["id"], t["entry_date"]) for t in trades}
    out = []
    for o in sig.get("signals", []):
        if o["status"] != "FIRES" or not o.get("instrument_key"): continue
        _p = parse(o["symbol"])
        if (o["id"], _und(o["symbol"]), str(_p[1].date()) if _p else None) in openkey or (o["id"], str(now.date())) in today: continue
        if now.weekday() >= 5: why = "market closed"
        elif hm < common.cas(now.date())["close_known"]: why = "closing-price rule: paper entry right after the official close (closing auction), in the 3:33 PM run, if the signal is still true on the close"
        elif hm <= common.cas(now.date())["deriv_close"]: why = "entering now: official close known, options still trading"
        else: why = "signal still firing after options stopped trading - not traded"
        out.append(dict(id=o["id"], name=o["name"], family=o["family"], side=o["side"], symbol=o["symbol"], price=o.get("price"), reason=why))
    return out

def _disclosures():
    """Audit findings the user must see next to the P&L (SA 450 uncorrected misstatements, from the latest SA audit)."""
    import glob as _g
    f = sorted(_g.glob(common.ROOT + "research/results/audit_sa_full_*.json"))
    try: d = json.load(open(f[-1])) if f else {}
    except Exception: d = {}
    m = (d.get("SA450") or {})
    items = [dict(item=x["item"], rs=x["rs"], range_rs=x.get("range_rs")) for x in m.get("misstatements", []) if x.get("rs")]
    out = []
    ex = ledger.read("paper_exits"); tr = {t["hash"]: t for t in ledger.read("paper_trades")}
    cor = [dict(id=e["id"], action=e["entry_correction"], old_pnl_rs=next((x["pnl_rs"] for x in ex if x["hash"] == e.get("corrects")), None),     # the booked exit the VOID replaced (I7: the gap-corrected -7,909)
                new=next((dict(entry=t["entry"], time=t["entry_time"][11:16]) for t in tr.values() if t.get("corrects_trade") == e["trade_hash"]), None)) for e in ex if e.get("entry_correction")]
    if cor:
        old_tot = sum(c["old_pnl_rs"] or 0 for c in cor) + sum(x["pnl_rs"] for t_, x in {x["trade_hash"]: x for x in ex}.items() if not x.get("void") and t_ not in {e["trade_hash"] for e in ex if e.get("entry_correction")} and not tr.get(t_, {}).get("corrects_trade"))
        new_tot = sum(x["pnl_rs"] for x in {x["trade_hash"]: x for x in ex}.values() if not x.get("void"))
        out.append(dict(kind="corrections", items=cor, old_total_rs=old_tot, new_total_rs=new_tot, date="2026-12-06", why="SA audit: entries taken before the official close (30-Nov). Re-booked at the rule time and exits re-simulated; S-ADANIENT voided because its signal did not fire on the official close. Original lines stay in the ledger as VOID."))
    if not items: return out
    return out + [dict(items=items, gross_rs=m.get("gross_rs"), net_rs=m.get("net_rs"), overall_rs=m.get("overall"), restated_realised_rs=m.get("restated_realised_rs"),
                 opinion=(d.get("SA700") or {}).get("opinion", "").split(" - ")[0], limitation=d.get("SA450_limitation", ""), audit=os.path.basename(f[-1]))]

def _method_meta(t, sig):
    """8-Dec-2026 (user): show every paper trade with its segment (index / stock), the method used and the historical probability."""
    u = _und(t.get("symbol")); kind = "Index" if u in _UK else "Stock"
    a = next((x for x in (sig or {}).get("all_strategies", []) if x.get("id") == t.get("id")), None)
    if a:
        r = a.get("rating") or {}
        return dict(segment=kind, method=a.get("name") or t.get("name"), prob_pct=r.get("win"), prob_basis="historical win rate, %s trades (%s)" % (r.get("trades", "?"), r.get("basis", "")))
    if str(t.get("id", "")).startswith("S-"):
        pat = str(t.get("name", "")).split(" · ")[-1]
        try:
            import m9_pattern_scanner as m9; pl = m9.RRPLAN.get(pat)
        except Exception: pl = None
        if pl:
            return dict(segment=kind, method="Stock call option, 1:2 target/stop, after a '%s' candle" % pat, prob_pct=round(min(pl["win_dev"], pl["win_rec"]), 1),
                        prob_basis="historical TARGET-HIT rate of the 1:2 plan, weaker of 2016-24 (%d trades) and Jul-2024+ (%d trades). Trades that hit neither target nor stop exit at the %d-session limit, so the 1:2 breakeven of 33%% does not apply: history average per trade %+.1f%% / %+.1f%%" % (pl["n_dev"], pl["n_rec"], pl.get("hold", 20), pl["ev_dev"], pl["ev_rec"]))
        return dict(segment=kind, method="Stock call option after a '%s' candle" % pat, prob_pct=None, prob_basis="")
    return dict(segment=kind, method=t.get("name"), prob_pct=t.get("history_win"), prob_basis="")

def build_state(sig, marks, now):
    trades, exits = state(); ex = exits
    op = [dict(t, **marks.get(t["hash"], {})) for t in trades if t["hash"] not in ex]
    cl_all = [dict(t, exit=ex[t["hash"]]) for t in trades if t["hash"] in ex]
    cl = [c for c in cl_all if not c["exit"].get("void")]
    for x in op + cl_all: x.update(_method_meta(x, sig))
    import min_profit       # 10-Dec-2026 user rule (H-55): execute only if the probable profit is >= the config minimum (Rs 1,400); every rule trade stays in the ledger (forward test)
    for x in op + cl_all:
        x["exp_profit"] = x.get("exp_profit_at_entry") or min_profit.expected(x["id"], x.get("side"), x.get("entry"), x.get("qty"), x.get("lot"), x.get("name"), x.get("symbol"), x.get("underlying_at_entry"))
    cf = OUT + "paper_capital.json"   # capital at entry: measured the first time a trade is seen, then kept (return % uses it)
    try: cap = json.load(open(cf))
    except Exception: cap = {}
    for o in op:
        o["capital_rs"], o["capital_basis"] = margin(o["instrument_key"], o["qty"], o["side"], o.get("symbol"), o.get("entry"))
        if o["capital_rs"] and o["hash"] not in cap: cap[o["hash"]] = dict(rs=o["capital_rs"], basis=o["capital_basis"], measured=str(now)[:16])
        if o["hash"] in cap: o["capital_at_entry_rs"] = cap[o["hash"]]["rs"]
    for c in cl_all:
        if c["exit"].get("void"): continue
        if c["hash"] not in cap:
            r, b = margin(c["instrument_key"], c["qty"], c["side"], c.get("symbol"), c.get("entry"))
            cap[c["hash"]] = dict(rs=r, basis=b + " (measured after the trade closed)", measured=str(now)[:16])
        c["capital_rs"] = cap[c["hash"]]["rs"]; c["capital_basis"] = cap[c["hash"]]["basis"]
        c["return_pct"] = round(c["exit"]["pnl_rs"] / c["capital_rs"] * 100, 2) if c["capital_rs"] else None
    json.dump(cap, open(cf, "w"), indent=1)
    for o in op:          # why did it move? (underlying / time decay / IV) + today's underlying move
        uk = und_key(o.get("symbol")); uq = quote(uk) if uk else {}
        if o.get("legs"):       # two-leg spread: the one-option Black-Scholes split does not apply
            if uq.get("ltp") and uq.get("chg") is not None and uq["ltp"] != uq["chg"]: o["underlying_today_pct"] = round(uq["chg"] / (uq["ltp"] - uq["chg"]) * 100, 2)
            o["why"] = None; continue
        if uq.get("ltp") and uq.get("chg") is not None:
            o["underlying_today_pct"] = round(uq["chg"] / (uq["ltp"] - uq["chg"]) * 100, 2) if uq["ltp"] != uq["chg"] else None
        fk = fut_key(o.get("symbol"))       # index options: use the same-expiry FUTURE (trades continuously; the index freezes in the auction)
        if fk:
            fq = quote(fk); pz = parse(o["symbol"])
            if fq.get("ltp") and fq.get("chg") is not None: o["future_today_pct"] = round(fq["chg"] / (fq["ltp"] - fq["chg"]) * 100, 2)
            try:
                c0 = candles(fk, pd.Timestamp(o["entry_time"])); F0 = float(c0.c.iloc[0]) if len(c0) else None
                T_ = lambda ts: max((pd.Timestamp(str(pz[1].date()) + " 15:30", tz="Asia/Kolkata") - pd.Timestamp(ts)).total_seconds() / 31536000, 0)
                S0 = F0 * np.exp(-0.065 * T_(o["entry_time"])) if F0 else None; S1 = fq["ltp"] * np.exp(-0.065 * T_(now)) if fq.get("ltp") else None
                o["why"] = why_moved(o, S0, S1, now)
                if o["why"]: o["why"]["basis"] = "futures (continuous market, carry removed)"; o["why"]["future_entry"] = F0; o["why"]["future_now"] = fq.get("ltp")
                continue
            except Exception: pass
        S0 = o.get("underlying_at_entry")
        if not S0 and uk:
            try: c0 = candles(uk, pd.Timestamp(o["entry_time"])); S0 = float(c0.c.iloc[0]) if len(c0) else None
            except Exception: S0 = None
        try: o["why"] = why_moved(o, S0, uq.get("ltp"), now)
        except Exception: o["why"] = None
    prem = sum(o["capital_rs"] or 0 for o in op if o["side"] == "BUY"); mrg = sum(o["capital_rs"] or 0 for o in op if o["side"] == "SELL")
    rat = {a["id"]: a for a in sig.get("all_strategies", [])}
    sc = {}
    _sp = [dict(id=R["id"], name=R["name"], family="+0.80", rating=dict(win=R["hist_win"], stars=None)) for R in SPREAD_OF.values()]
    for a in sig.get("all_strategies", []) + [x for x in _sp if x["id"] not in rat]:
        mine = [c for c in cl if c["id"] == a["id"] and not c.get("manual")]; o_ = [o for o in op if o["id"] == a["id"]]
        pn = [c["exit"]["pnl_rs"] for c in mine]; w = [p for p in pn if p > 0]; l = [p for p in pn if p <= 0]
        sl = [c["entry"] - c["signal_price"] for c in mine + o_ if c.get("signal_price")]
        sc[a["id"]] = dict(name=a["name"], family=a["family"], stars=(a.get("rating") or {}).get("stars"), history_win=(a.get("rating") or {}).get("win"),
                           signals=sum(1 for s in ledger.read("strategy_signals") if s.get("id") == a["id"] and s.get("status") == "FIRES"),
                           closed=len(mine), open=len(o_), wins=len(w), win_pct=round(len(w) / len(mine) * 100, 1) if mine else None,
                           total_pnl_rs=int(sum(pn)), capital_used_rs=int(sum(c.get("capital_rs") or 0 for c in mine)),
                           return_on_capital_pct=round(sum(pn) / sum(c.get("capital_rs") or 0 for c in mine) * 100, 2) if sum(c.get("capital_rs") or 0 for c in mine) else None, avg_win_rs=round(np.mean(w)) if w else None, avg_loss_rs=round(np.mean(l)) if l else None,
                           avg_entry_vs_signal=round(float(np.mean(sl)), 2) if sl else None,
                           verdict=("no forward trades yet" if not mine else "too few trades to judge (%d of 30)" % len(mine) if len(mine) < 30 else
                                    ("in line with history" if abs(len(w) / len(mine) * 100 - ((a.get("rating") or {}).get("win") or 0)) <= 10 else "differs from history by more than 10 points")))
    allp = [c["exit"]["pnl_rs"] for c in cl]
    _g = lambda x: (x.get("exp_profit") or {}).get("gate") == "EXECUTE"
    gate = dict(min_rs=min_profit.MIN_RS(), closed=sum(1 for c in cl if _g(c)), wins=sum(1 for c in cl if _g(c) and c["exit"]["pnl_rs"] > 0), realised_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl if _g(c))),
                open=sum(1 for o in op if _g(o)), open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op if _g(o))),
                below_closed=sum(1 for c in cl if not _g(c)), below_realised_pnl_rs=int(sum(c["exit"]["pnl_rs"] for c in cl if not _g(c))),
                below_open=sum(1 for o in op if not _g(o)), below_open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op if not _g(o))),
                note="Every rule trade is still paper-traded and kept in the ledger (the forward test needs all of them). This view counts only the trades whose probable profit at entry (history average x size) was at least the minimum. Trades before 10-Dec-2026 are labelled the same way, from their entry price.")
    reps = sorted(os.path.basename(f)[:-5] for f in glob.glob(REP + "*.json"))
    st = dict(updated=str(now)[:16], open=op, closed=sorted(cl_all, key=lambda c: c["exit"]["exit_time"], reverse=True)[:200], scorecard=sc,
              totals=dict(open=len(op), closed=len(cl), wins=sum(1 for p in allp if p > 0), win_pct=(lambda R_: round(sum(1 for p in R_ if p > 0) / len(R_) * 100, 1) if R_ else None)([c["exit"]["pnl_rs"] for c in cl if not c.get("manual")]),
                          win_pct_all=round(sum(1 for p in allp if p > 0) / len(allp) * 100, 1) if allp else None, rule_closed=sum(1 for c in cl if not c.get("manual")),
                          realised_pnl_rs=int(sum(allp)), open_pnl_rs=int(sum(o.get("open_pnl_rs", 0) for o in op)),
                          invested_premium_rs=int(prem), margin_blocked_rs=int(mrg), capital_in_use_rs=int(prem + mrg),
                          premium_received_rs=int(sum(o["entry"] * o["qty"] for o in op if o["side"] == "SELL")),
                          closed_capital_rs=int(sum(c.get("capital_rs") or 0 for c in cl)),
                          return_on_capital_pct=round(sum(allp) / sum(c.get("capital_rs") or 0 for c in cl) * 100, 2) if sum(c.get("capital_rs") or 0 for c in cl) else None, min_profit_book=gate),
              skips=_live_skips()[-50:], reports=reps[-120:], pending=pending_entries(sig, now), disclosures=_disclosures(), note="Paper trading only - 1 lot per signal at the live bid/ask. No real order is placed.")
    if not os.environ.get("SL_TEST_MODE"):     # H-54 shadow spreads next to the +0.80 paper trades (no ledger change; see shadow_spreads.py)
        try:
            import shadow_spreads as SS
            rows = SS.compute(op + cl_all, sys.modules[__name__], now); st["shadow_spreads"] = dict(rows=rows, summary=SS.summary(rows, op + cl_all),
                note="Shadow only: the spread version of each +0.80 trade (H-53/H-54), never a real or paper order. Counted for H-54 from 9-Dec-2026.")
        except Exception as e_: st["shadow_spreads"] = dict(rows=[], error=str(e_)[:200])
    try:          # H-56 shadow execution rules (user 10-Dec-2026 "1 2 3 shadow me banao"): daily risk limit, equal-risk sizing, limit order; no ledger change
        import shadow_exec as SE
        rows = SE.compute(op + cl_all, None if os.environ.get("SL_TEST_MODE") else sys.modules[__name__]); st["shadow_exec"] = dict(rows=rows, summary=SE.summary(rows),
            note="Shadow only: the same paper trades executed four other ways (H-56, H-57). Never a real or paper order. Counted from 11-Dec-2026.")
    except Exception as e_: st["shadow_exec"] = dict(rows=[], error=str(e_)[:200])
    try:          # 10-Dec-2026 (user): detailed result analysis for the app (read-only view of the same numbers)
        import paper_analysis; st["analysis"] = paper_analysis.analyse(st)
    except Exception as e_: st["analysis"] = dict(error=str(e_)[:200])
    json.dump(st, open(OUT + "paper_state.json", "w"), indent=1, default=str); return st

def daily_report(sig, st, now, final):
    d = str(now.date()); os.makedirs(REP, exist_ok=True)
    runs = [m for m in ledger.read("strategy_runs") if m["date"] == sig.get("generated_at", "")[:10] or str(m.get("data_snapshot", {}).get("generated_at", ""))[:10] == d]
    v = ledger.verify(); vc = ledger.verify_completeness()
    ist_day = lambda u: str(pd.Timestamp(u).tz_convert("Asia/Kolkata").date()) if u else ""
    _ck = common.cas(d)["close_known"]
    _at = lambda u: pd.Timestamp(u).tz_convert("Asia/Kolkata") if u else None
    _close_runs = [m for m in ledger.read("strategy_runs") if ist_day(m.get("recorded_at_utc")) == d and (lambda t: (t.hour, t.minute) >= _ck)(_at(m.get("recorded_at_utc")))
                   and str((m.get("data_snapshot") or {}).get("data_date", d)) == d]          # only runs on TODAY's close (auditor 5-Dec-2026)
    fires = sorted({x.split("=")[0] for m in _close_runs for x in (m.get("statuses") or []) if x.endswith("=FIRES")})   # FIRES on the official close (runs after close-known; auditor 5-Dec-2026)
    intraday = sorted({s["id"] for s in ledger.read("strategy_signals") if s.get("status") == "FIRES" and ist_day(s.get("recorded_at_utc")) == d} - set(fires))
    entries = [t for t in ledger.read("paper_trades") if t["entry_date"] == d]
    fires = sorted(set(fires) | {t["id"] for t in entries if not t.get("reconstructed")})     # stock 1:2 entries count as fired (5-Dec-2026)
    exits = [e for e in ledger.read("paper_exits") if str(e["exit_time"])[:10] == d]
    expiring = [c for c in st["closed"] if c.get("expiry") == d] + [o for o in st["open"] if o.get("expiry") == d]
    issues = []
    if not all(x["chain_intact"] for x in v.values()): issues.append("ledger hash chain broken")
    if not vc["complete"]: issues.append("strategy record incomplete: %d missing lines" % len(vc["missing"]))
    if now.weekday() < 5 and final and len(runs) < 3: issues.append("only %d system runs recorded today (expected about 7)" % len(runs))
    if final:      # closing auction check: was each closing-rule entry made on the official close?
        for t in entries:
            if t.get("underlying_at_entry") and not t.get("manual"):
                c_ = underlying_close(t["symbol"], d)
                if c_ and abs(t["underlying_at_entry"] / c_ - 1) > 0.0015:
                    issues.append(f"{t['id']} entered with {_und(t['symbol'])} at {t['underlying_at_entry']} but the official close was {c_} - entry was not on the closing price")
    for o in st["open"]:
        if o.get("candles", 1) == 0 and pd.Timestamp(o["entry_time"]).date() < now.date(): issues.append(f"no minute data for open trade {o['symbol']}")
    rep = dict(date=d, final=final, generated=str(now)[:16], version=sig.get("version"), nifty=sig.get("nifty"), vix=sig.get("vix"), runs_today=len(runs),
               fired_today=fires, fired_intraday_only=intraday, entries=entries, exits=exits, open=st["open"], expiry=expiring, totals=st["totals"],
               scorecard={k: v_ for k, v_ in st["scorecard"].items() if v_["closed"] or v_["open"] or k in fires},
               ledger=dict(chains={k: x["chain_intact"] for k, x in v.items()}, complete=vc["complete"]), issues=issues or ["none"],
               note="Paper trading, 1 lot per signal at the live bid/ask. History win % comes from the backtests; forward win % needs about 30 closed trades per strategy before it means much.")
    json.dump(rep, open(REP + d + ".json", "w"), indent=1, default=str)
    if final and not any(r.get("date") == d for r in ledger.read("audit_reports")):
        ledger.append("audit_reports", dict(date=d, sha256=hashlib.sha256(json.dumps(rep, sort_keys=True, default=str).encode()).hexdigest(), entries=len(entries), exits=len(exits), issues=rep["issues"]))
    return rep

def main():
    if os.environ.get("SL_TEST_MODE"): return
    now = IST(); sig = json.load(open(OUT + "signals.json"))
    v = void_duplicates(now); reconstruct_missed(); correct_entries(); correct_gap_fills(); correct_skips(); reinstate_skips(); a = open_new(sig, now); b, marks = update(now); st = build_state(sig, marks, now)
    final = (now.hour, now.minute) >= common.cas(now.date())["close_known"] or now.weekday() >= 5
    if common.is_trading_day(now.date()): rep = daily_report(sig, st, now, final)     # no report on weekends / NSE holidays (6-Dec-2026)
    else: rep = dict(date=str(now.date()), issues=["non-trading day - no report"])
    st = build_state(sig, marks, now)
    ledger.anchor(OUT + "LEDGER_ANCHOR.json")
    print(f"paper: {a} new, {b} closed, {st['totals']['open']} open, {st['totals']['closed']} closed in total; report {rep['date']} ({'final' if final else 'so far'}); issues: {rep['issues']}")

if __name__ == "__main__": main()

````


## `system/min_profit.py`

````python
"""User rule (10-Dec-2026): a trade is executed only if its PROBABLE (expected) profit is at least the minimum in config.json (min_expected_profit_rs: Rs 3,000 from 10-Dec-2026, Rs 1,400 from the user's change the same day).
Expected profit = the strategy's historical average result per trade (research/results/results_h55_expected_profit.json, H-55)
x this trade's size, minus the Rs 200 cost where the history excludes it. Stock 1:2 plans use the weaker period's average from the
pattern scanner (m9 RRPLAN). No number -> "not confirmed" (never a pass). History only: not a promise; nothing is approved for live money."""
import json, re
import common

COST = 200
def MIN_RS(): return int((common.CFG or {}).get("min_expected_profit_rs", 1400))
_T = None
def _table():
    global _T
    if _T is None:
        try: _T = json.load(open(common.ROOT + "research/results/results_h55_expected_profit.json"))["strategies"]
        except Exception: _T = {}
    return _T

def _pattern(name):
    return str(name or "").split(" · ")[-1]

def expected(sid, side, price, qty, lot, name=None, symbol=None, spot=None):
    """-> dict(rs, per_lot_rs, basis, gate) for a trade of `qty` units at `price`. gate: EXECUTE / BELOW / NOT CONFIRMED."""
    sid = str(sid or ""); m = None
    try: price = float(price); qty = int(qty); lot = int(lot or qty or 1)
    except (TypeError, ValueError): price = None
    if price is None or price <= 0 or not qty: return dict(rs=None, per_lot_rs=None, basis="no price or size", gate="NOT CONFIRMED", min_rs=MIN_RS())
    lots = max(1, round(qty / lot)) if lot else 1
    if sid.startswith("S-"):
        try:
            import m9_pattern_scanner as m9; pl = m9.RRPLAN.get(_pattern(name))
        except Exception: pl = None
        if pl:
            pct = min(pl["ev_dev"], pl["ev_rec"])
            m = dict(kind="pct_premium", value=pct, trades=min(pl["n_dev"], pl["n_rec"]), basis="history average %+.1f%% of premium per trade (weaker of 2016-24 / Jul-2024+), 1:2 plan '%s'" % (pct, _pattern(name)))
    else:
        t = _table().get(sid)
        if t: m = dict(t)
    if not m: return dict(rs=None, per_lot_rs=None, basis="no historical average per trade for this strategy in the repo", gate="NOT CONFIRMED", min_rs=MIN_RS())
    if m["kind"] == "rs_lot": rs = m["value"] * lots
    elif m["kind"] == "pct_spot":
        if not spot:
            k = re.search(r" (\d+(?:\.\d+)?) (CE|PE)$", str(symbol or ""))      # spot from the strike and the rule's OTM distance
            if k: o = m.get("otm", 10) / 100; spot = float(k.group(1)) / (1 - o) if k.group(2) == "PE" else float(k.group(1)) / (1 + o)
        if not spot: return dict(rs=None, per_lot_rs=None, basis="share price unknown", gate="NOT CONFIRMED", min_rs=MIN_RS())
        rs = m["value"] / 100 * float(spot) * qty - (0 if m.get("net") else COST)
    else: rs = m["value"] / 100 * price * qty - (0 if m.get("net") else COST)     # "net": the history average is already after costs
    rs = int(round(rs)); g = "EXECUTE" if rs >= MIN_RS() else "BELOW"
    return dict(rs=rs, per_lot_rs=int(round(rs / lots)), lots=lots, basis=m.get("basis", ""), gate=g, min_rs=MIN_RS(), trades=m.get("trades") or m.get("n"))

def label(e):
    if not e or e.get("rs") is None: return "probable profit not known - not executed under the Rs %s rule" % format(MIN_RS(), ",")
    return ("probable profit Rs %s (history average) - %s the Rs %s minimum" % (format(e["rs"], ","), "meets" if e["gate"] == "EXECUTE" else "BELOW", format(e["min_rs"], ",")))

````


## `system/paper_analysis.py`

````python
"""Detailed paper-trading result analysis (user request 10-Dec-2026: "detailed result analysis ... how our site can work better and implement
strategy in real life better using paper trading"). Pure read of paper_state (no ledger change). Recomputed on every paper run and shown in the
app's Net P&L breakdown. Forward-only evidence: trades from the forward start (guard.FORWARD_START) count; manual / reconstructed / void trades
are shown but kept out of the readiness numbers."""
import math, os, json
import numpy as np, pandas as pd
import common

RISK_BUDGET_PCT = (common.CFG.get("risk") or {}).get("risk_per_trade_pct", 1)
CAPITAL = common.CFG.get("capital_rs", 2500000)

def wilson(k, n, z=1.96):
    if not n: return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - h) / d * 100, 1), round((c + h) / d * 100, 1))

def _paper_only(a):
    """Why a strategy stays paper-only whatever its paper record (labels from the strategy card and the H-55 Rs 1,400 rule)."""
    if not a: return None
    ev = str(a.get("evidence") or "").upper(); r = []
    if ev == "REJECTED": r.append("high crash risk")
    if ev == "NOT TRADABLE" or a.get("status") == "NOT TRADABLE": r.append("cannot be traded on NSE")
    g = (a.get("exp_profit") or {}).get("gate")
    if g and g != "EXECUTE": r.append("below the minimum probable profit" if g == "BELOW" else "probable profit not confirmed")
    return ", ".join(r) or None

def _sgn(t): return 1 if t.get("side") == "BUY" else -1

def analyse(st):
    F = common.guard.FORWARD_START
    common.guard.assert_forward_only(F, "paper readiness")          # CLAUDE.md rule 9: forward ledger only
    C = [c for c in st.get("closed", []) if not c["exit"].get("void") and str(c.get("entry_date", "")) >= F]
    O = [o for o in st.get("open", []) if str(o.get("entry_date", "")) >= F]
    try: SIG = {a["id"]: a for a in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", "signals.json"))).get("all_strategies", [])}
    except Exception: SIG = {}
    rule = [c for c in C if not c.get("manual") and not c.get("reconstructed")]
    budget = CAPITAL * RISK_BUDGET_PCT / 100
    # 1. exit reasons
    er = {}
    for c in C:
        r = c["exit"]["reason"]; k = "target" if r.startswith("target") else "stop-loss" if r.startswith("stop") else "expiry" if r.startswith("expiry") else "time limit" if r.startswith("time") else "other"
        g = er.setdefault(k, dict(n=0, pnl_rs=0)); g["n"] += 1; g["pnl_rs"] += c["exit"]["pnl_rs"]
    # 2. same-day (correlated) entries
    days = {}
    for t in C + O:
        d = days.setdefault(t["entry_date"], dict(n=0, pnl_rs=0, ids=[])); d["n"] += 1; d["pnl_rs"] += (t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs", 0)); d["ids"].append(t["id"])
    worst_day = min(days.items(), key=lambda kv: kv[1]["pnl_rs"]) if days else None
    # 3. entry slippage vs the signal price (Rs, + = paid worse than the signal)
    sl = []
    for t in C + O:
        if t.get("signal_price") and t.get("entry") and not t.get("legs"):
            sl.append(dict(id=t["id"], rs=round((t["entry"] - t["signal_price"]) * _sgn(t) * t["qty"]), pct=round((t["entry"] / t["signal_price"] - 1) * 100 * _sgn(t), 2)))
    # 4. risk per trade at the stop (sizing)
    risk = []
    for t in C + O:
        if t.get("stop") and not t.get("legs"): risk.append(dict(id=t["id"], rs=round(abs(t["entry"] - t["stop"]) * t["qty"])))
        elif t.get("side") == "SELL" and not t.get("stop"): risk.append(dict(id=t["id"], rs=None, note="no stop (sold option)"))
    rr = [r["rs"] for r in risk if r.get("rs")]
    # 5. how deep winners went before winning (MAE) - stop placement check
    mae = [dict(id=c["id"], pnl_rs=c["exit"]["pnl_rs"], worst_rs=c["exit"].get("worst_open_rs")) for c in C if c["exit"]["pnl_rs"] > 0 and c["exit"].get("worst_open_rs") is not None]
    # 6. why open options moved (sum of the Black-Scholes split)
    why = dict(move_rs=0, time_rs=0, iv_rs=0)
    for o in O:
        w = o.get("why") or {}
        for k in why: why[k] += w.get(k) or 0
    # 7. capital use by segment
    seg = {}
    for o in O:
        k = "Swing shares" if str(o.get("symbol", "")).endswith(" EQ") else (o.get("segment") or "?") + (" sold options" if o["side"] == "SELL" else " bought options")
        g = seg.setdefault(k, dict(n=0, capital_rs=0, open_pnl_rs=0)); g["n"] += 1; g["capital_rs"] += o.get("capital_rs") or 0; g["open_pnl_rs"] += o.get("open_pnl_rs", 0)
    capt = sum(g["capital_rs"] for g in seg.values()) or 1
    # 8. missed signals
    sk = st.get("skips") or []; miss = {}
    for s in sk:
        r = s.get("reason", ""); k = ("signal confirmed after options stopped trading" if "after" in r and ("3:30" in r or "stopped trading" in r) else "no live quote / contract" if "quote" in r or "contract" in r or "price" in r else "spread leg not placed" if "spread" in r or "parent" in r else "other")
        miss[k] = miss.get(k, 0) + 1
    # 9. readiness per strategy (forward rule trades only)
    ready = []
    for sid, v in (st.get("scorecard") or {}).items():
        mine = [c for c in rule if c["id"] == sid]
        if not mine and not v.get("open"): continue
        n = len(mine); w = sum(1 for c in mine if c["exit"]["pnl_rs"] > 0); lo, hi = wilson(w, n); hw = v.get("history_win")
        worst = min([c["exit"]["pnl_rs"] for c in mine] or [0]); pnl = sum(c["exit"]["pnl_rs"] for c in mine)
        checks = dict(trades=n >= 30, history_in_range=(hw is not None and lo is not None and lo <= hw <= hi), profit=pnl > 0, worst_within_budget=worst >= -budget)
        po = _paper_only(SIG.get(sid))
        status = ("collecting data (%d of 30 trades)" % n) if n < 30 else (("meets the paper checks" if po else "on track") if all(checks.values()) else "off track: " + ", ".join(k for k, ok in checks.items() if not ok))
        if po: status += "; paper only: " + po
        ready.append(dict(id=sid, paper_only=po, trades=n, open=v.get("open", 0), wins=w, win_pct=round(w / n * 100, 1) if n else None, win_ci95=[lo, hi], history_win=hw, pnl_rs=int(pnl), worst_rs=int(worst), checks=checks, status=status))
    sm = [c for c in rule if str(c["id"]).startswith("S-")]; so = [o for o in O if str(o["id"]).startswith("S-")]
    if sm or so:        # stock 1:2 plans are one method across many stocks: judged together
        n = len(sm); w = sum(1 for c in sm if c["exit"]["pnl_rs"] > 0); lo, hi = wilson(w, n); hp = [c.get("prob_pct") for c in sm + so if c.get("prob_pct") is not None]
        hw = round(float(np.mean(hp)), 1) if hp else None; worst = min([c["exit"]["pnl_rs"] for c in sm] or [0]); pnl = sum(c["exit"]["pnl_rs"] for c in sm)
        checks = dict(trades=n >= 30, history_in_range=(hw is not None and lo is not None and lo <= hw <= hi), profit=pnl > 0, worst_within_budget=worst >= -budget)
        ready.append(dict(id="Stock 1:2 plans", trades=n, open=len(so), wins=w, win_pct=round(w / n * 100, 1) if n else None, win_ci95=[lo, hi], history_win=hw, pnl_rs=int(pnl), worst_rs=int(worst), checks=checks,
                          status=("collecting data (%d of 30 trades)" % n) if n < 30 else ("on track" if all(checks.values()) else "off track: " + ", ".join(k for k, ok in checks.items() if not ok))))
    ready.sort(key=lambda r: (-r["trades"], r["id"]))
    # 10. plain-language lessons (each one is computed from the numbers above, never typed by hand)
    L = []
    if er.get("stop-loss") and er.get("target"):
        L.append("Stops: %d trades hit the stop-loss for %s; %d hit the target for %s." % (er["stop-loss"]["n"], f'{er["stop-loss"]["pnl_rs"]:+,}', er["target"]["n"], f'{er["target"]["pnl_rs"]:+,}'))
    if worst_day and worst_day[1]["n"] >= 2 and worst_day[1]["pnl_rs"] < 0:
        L.append("Correlation: %d trades entered on %s (%s) lost %s together. One market move hits every rule that fires on the same day; a daily risk limit across rules would cap this." % (worst_day[1]["n"], worst_day[0], ", ".join(sorted(set(worst_day[1]["ids"]))), f'{worst_day[1]["pnl_rs"]:+,}'))
    if sl:
        tot = sum(s["rs"] for s in sl); L.append("Entry price vs signal price: %s in total over %d trades (%s per trade). %s" % (f'{tot:+,}', len(sl), f'{round(tot / len(sl)):+,}', "Fills were worse than the signal: use limit orders near the signal price." if tot > 0 else "Fills were on average not worse than the signal."))
    if len(rr) >= 2 and max(rr) > 2 * min(rr):
        a = max(risk, key=lambda r: r.get("rs") or 0); b = min((r for r in risk if r.get("rs")), key=lambda r: r["rs"])
        L.append("Sizing: risk at the stop ranges from %s (%s) to %s (%s) per trade because the size is fixed (1 lot, or a fixed number of shares). Equal-risk sizing (same rupees at the stop) would stop one trade from dominating." % (f'{b["rs"]:,}', b["id"], f'{a["rs"]:,}', a["id"]))
    over = [r for r in risk if r.get("rs") and r["rs"] > budget]
    if over: L.append("Risk budget (%s%% of %s = %s per trade) is exceeded by: %s." % (RISK_BUDGET_PCT, f"{CAPITAL:,}", f"{round(budget):,}", ", ".join("%s %s" % (r["id"], f'{r["rs"]:,}') for r in over)))
    if mae:
        m = min(mae, key=lambda x: x["worst_rs"]); L.append("Winners also went against us first: %s was at %s at its worst before closing at %s. A stop tighter than that would have turned this winner into a loss, so check these numbers before tightening any stop." % (m["id"], f'{m["worst_rs"]:,}', f'{m["pnl_rs"]:+,}'))
    if O and (why["iv_rs"] + why["time_rs"]) < 0 and abs(why["iv_rs"] + why["time_rs"]) > abs(why["move_rs"]):
        L.append("Open options: time decay (%s) and volatility (%s) moved them more than the market did (%s). Bought options need a quick move." % (f'{round(why["time_rs"]):+,}', f'{round(why["iv_rs"]):+,}', f'{round(why["move_rs"]):+,}'))
    big = max(seg.items(), key=lambda kv: kv[1]["capital_rs"]) if seg else None
    if big and big[1]["capital_rs"] / capt > 0.5:
        L.append("Capital: %s use %d%% of the money in use (%s), so the return %% of the whole book mostly measures them." % (big[0], round(big[1]["capital_rs"] / capt * 100), f'{int(big[1]["capital_rs"]):,}'))
    ss = (st.get("shadow_spreads") or {}).get("summary") or {}
    if ss.get("trades"): L.append("Spreads: the +0.80 trades as spreads would have made %s vs %s as single options (%d trades, shadow)." % (f'{ss.get("spread_rs", 0):+,}', f'{ss.get("naked_rs", 0):+,}', ss["trades"]))
    if miss: L.append("Missed: %d signals were not paper-traded (%s)." % (sum(miss.values()), ", ".join("%s %d" % kv for kv in miss.items())))
    n30 = sum(1 for r in ready if r["trades"] >= 30)
    L.append("Readiness: %d of %d strategies have 30 forward trades; no strategy can be judged yet. Paper only, nothing is approved for real money." % (n30, len(ready)) if not n30 else "Readiness: %d strategies have 30+ forward trades. Paper only, nothing is approved for real money." % n30)
    return dict(exit_reasons=er, days=dict(sorted(days.items())), worst_day=dict(date=worst_day[0], **worst_day[1]) if worst_day else None, slippage=sl, risk=risk, risk_budget_rs=round(budget),
                mae=mae, why_open=why, capital=seg, missed=miss, readiness=ready, lessons=L,
                note="Computed from the paper ledger on every run. Small samples: these are observations to check, not proven rules.")

````


## `system/shadow_exec.py`

````python
"""Shadow execution rules (H-2026-12-10-56). User, 10-Dec-2026: "haan 1 2 3 shadow me banao" (after the paper-trade analysis).
Three ways to EXECUTE the same paper trades, tracked next to them. NOTHING here touches the ledger or the paper trades.
 1. Daily risk limit: the new risk at the stop entered on one day, all rules together, may not exceed 2% of capital (Rs 50,000).
    Trades are taken in entry-time order (same time: smaller risk first, then hash); a trade that would push the day over the cap is skipped. A trade with no stop counts as the
    full 1% per-trade budget (Rs 25,000); a spread counts its maximum loss.
 2. Equal-risk sizing: every trade with a stop is sized so the loss at the stop is Rs 10,000: lots = round(10,000 / loss per lot),
    0 lots = not taken. Trades with no stop and spreads keep the paper size. Rs 200 cost per trade, as in the paper engine.
 3. Limit order near the signal: limit = signal price +0.5% (buy) / -0.5% (sell). Paper fill inside the limit -> same fill. Otherwise
    filled at the limit if the 1-minute price reached it within 15 minutes of the paper entry (same day); else not filled (no trade).
The numbers are round values taken from the existing risk rule (1% per trade), fixed before any forward trade is counted, not fitted.
Counted for H-56 from 2026-12-11 (the next session); earlier trades are shown as illustration only (they were seen when the idea came up).
Limit-order results need minute data that disappears when a contract expires, so each decided result is frozen in
system/output/shadow_exec.json (kept in the cloud state)."""
import os, json
import pandas as pd
import common

OUT = common.SYS + "output/"; FILE = OUT + "shadow_exec.json"; COST = 200.0; H56_START = "2026-12-11"
CAPITAL = common.CFG.get("capital_rs", 2500000)
PER_TRADE = CAPITAL * (common.CFG.get("risk") or {}).get("risk_per_trade_pct", 1) / 100      # Rs 25,000
DAY_CAP = 2 * PER_TRADE                                                                     # Rs 50,000 (2% of capital)
EQ_RISK = 10000.0; LIM_PCT = 0.5; LIM_MIN = 15

def _sgn(t): return 1 if t.get("side") == "BUY" else -1
def _pnl(t): return t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs", 0) or 0
def _cost(t): return t.get("cost_rs", COST)

def risk_rs(t):
    """Loss at the stop for the paper size (None = no stop)."""
    if t.get("legs"): return t.get("max_loss_rs")
    if not t.get("stop"): return None
    return abs(t["entry"] - t["stop"]) * t["qty"]

def _order(t):
    """Entry time; trades entered at the same time take the smaller risk first (fits more trades under the cap), then the trade hash -
    fixed in advance so the result never depends on the open/closed list order (auditor, 10-Dec-2026)."""
    r = risk_rs(t); return (str(t.get("entry_time")), PER_TRADE if r is None else r, t.get("hash", ""))

GROUP_CAP = PER_TRADE          # H-57 is counted from the same date as H-56 (H56_START)

def direction(t):
    """+1 = gains if the market rises (bought call, sold put, bought shares), -1 = gains if it falls."""
    sym = str(t.get("symbol", "")).split(); typ = sym[-1] if sym else ""; buy = t.get("side") == "BUY"
    if typ == "CE": return 1 if buy else -1
    if typ == "PE": return -1 if buy else 1
    return 1 if buy else -1

def group_cap(T):
    """H-57 (user 10-Dec-2026, "ek market move sab rules ko ek saath maarta hai"): all trades entered on one day that win from the SAME market
    direction are one bet. Their combined risk at the stop (no stop = Rs 25,000) is capped at Rs 25,000 (the 1% budget of one trade); if the
    group is over the cap every trade in it is scaled down by the same factor (fractional size in the shadow; real orders would round lots)."""
    G = {}
    for t in T:
        r = risk_rs(t); G.setdefault((t["entry_date"], direction(t)), []).append((t, PER_TRADE if r is None else r))
    out = {}
    for (d, s), L in G.items():
        tot = sum(r for _, r in L); f = min(1.0, GROUP_CAP / tot) if tot else 1.0
        for t, r in L: out[t["hash"]] = dict(group="%s %s" % (d, "market up" if s > 0 else "market down"), group_trades=len(L), group_risk_rs=round(tot), scale=round(f, 3), rs=round(_pnl(t) * f))
    return out

def daily_limit(T):
    out = {}; used = {}
    for t in sorted(T, key=_order):
        d = t["entry_date"]; r = risk_rs(t); r = PER_TRADE if r is None else r
        ok = used.get(d, 0) + r <= DAY_CAP
        if ok: used[d] = used.get(d, 0) + r
        out[t["hash"]] = dict(taken=ok, risk_rs=round(r), day_risk_before_rs=round(used.get(d, 0) - (r if ok else 0)), rs=round(_pnl(t)) if ok else 0)
    return out

def equal_risk(t):
    r = risk_rs(t)
    if t.get("legs") or r is None: return dict(lots=None, qty=t["qty"], rs=round(_pnl(t)), note="no stop or spread: paper size kept")
    lot = t.get("lot") or 1; per_lot = r / t["qty"] * lot
    lots = int(round(EQ_RISK / per_lot)) if per_lot else 0
    if lots < 1: return dict(lots=0, qty=0, rs=0, risk_per_lot_rs=round(per_lot), note="one lot risks more than 2 x Rs 10,000: not taken")
    gross_unit = (_pnl(t) + _cost(t)) / t["qty"]; q = lots * lot
    return dict(lots=lots, qty=q, risk_per_lot_rs=round(per_lot), rs=round(gross_unit * q - _cost(t)))

def limit_order(t, P, cache):
    """Decided once per trade and frozen (candles of expired contracts disappear)."""
    h = t["hash"]
    if h in cache: d = dict(cache[h])
    elif t.get("legs") or not t.get("signal_price"): d = dict(status="no signal price: paper fill kept", filled=True, fill=t["entry"])
    else:
        s = _sgn(t); lim = round(t["signal_price"] * (1 + s * LIM_PCT / 100), 2)
        if (t["entry"] - lim) * s <= 0: d = dict(status="paper fill inside the limit", filled=True, fill=t["entry"], limit=lim)
        else:
            t0 = pd.Timestamp(t["entry_time"]); t0 = t0.tz_convert("Asia/Kolkata") if t0.tzinfo else t0.tz_localize("Asia/Kolkata")
            if P is None: return None
            C = P.candles(t["instrument_key"], t0 - pd.Timedelta(minutes=1))
            if C is None: C = pd.DataFrame(columns=["t", "o", "h", "l", "c"])
            if not len(C) and (pd.Timestamp.now(tz="Asia/Kolkata") - t0) < pd.Timedelta(days=2): return None   # no data yet (or a failed call): decide later
            C = C[(C.t >= t0.floor("min")) & (C.t <= t0 + pd.Timedelta(minutes=LIM_MIN))]
            if not len(C) and (pd.Timestamp.now(tz="Asia/Kolkata") - t0) < pd.Timedelta(minutes=LIM_MIN + 5): return None
            if not len(C): d = dict(status="no 1-minute data after the paper entry (market closed): cannot be decided, paper result shown", filled=None, fill=t["entry"], limit=lim)
            else:
                hit = bool(((C.l <= lim) if s > 0 else (C.h >= lim)).any())
                d = dict(status=("filled at the limit within %d min" % LIM_MIN) if hit else ("not filled within %d min: no trade" % LIM_MIN), filled=hit, fill=lim if hit else None, limit=lim)
        cache[h] = dict(d)
    if d["filled"] is False: d["rs"] = 0
    else: d["rs"] = round(_pnl(t) + (t["entry"] - d["fill"]) * _sgn(t) * t["qty"])
    return d

def compute(T, P=None):
    """T = paper trades (open + closed). Rule trades only; manual and void trades are left out."""
    common.guard.check("shadow_execution_rules"); common.guard.assert_forward_only(H56_START, "H-56 shadow execution rules")
    T = [t for t in T if not t.get("manual") and not (t.get("exit") or {}).get("void") and t.get("hash")]
    try: cache = json.load(open(FILE))
    except Exception: cache = {}
    n0 = len(cache); D = daily_limit(T); GC = group_cap(T); rows = []
    for t in sorted(T, key=_order):
        try: L = limit_order(t, P, cache)
        except Exception as e_: L = dict(status="error: " + str(e_)[:80], filled=None, rs=None)
        rows.append(dict(id=t["id"], hash=t["hash"], date=t["entry_date"], open=not t.get("exit"), counted=t["entry_date"] >= H56_START,
                         paper_rs=round(_pnl(t)), daily=D[t["hash"]], group=GC[t["hash"]], equal_risk=equal_risk(t), limit=L))
    if len(cache) != n0 and P is not None:
        try: json.dump(cache, open(FILE, "w"), indent=1)
        except Exception: pass
    return rows

def summary(rows):
    def one(R):
        s = dict(trades=len(R), paper_rs=sum(r["paper_rs"] for r in R))
        s["daily_limit"] = dict(rs=sum(r["daily"]["rs"] for r in R), skipped=sum(1 for r in R if not r["daily"]["taken"]))
        s["equal_risk"] = dict(rs=sum(r["equal_risk"]["rs"] for r in R), not_taken=sum(1 for r in R if r["equal_risk"]["lots"] == 0))
        L = [r for r in R if r["limit"] and r["limit"].get("rs") is not None]
        s["group_cap"] = dict(rs=sum(r["group"]["rs"] for r in R if r.get("group")), scaled=sum(1 for r in R if r.get("group") and r["group"]["scale"] < 1))
        s["limit"] = dict(rs=sum(r["limit"]["rs"] for r in L), paper_rs=sum(r["paper_rs"] for r in L), decided=len(L),
                          not_filled=sum(1 for r in L if r["limit"]["filled"] is False), undecidable=sum(1 for r in L if r["limit"]["filled"] is None),
                          pending=len(R) - len(L))
        return s
    return dict(all=one(rows), counted=one([r for r in rows if r["counted"]]), counted_from=H56_START,
                rules=dict(daily_cap_rs=round(DAY_CAP), group_cap_rs=round(GROUP_CAP), no_stop_counts_rs=round(PER_TRADE), equal_risk_rs=round(EQ_RISK), limit_pct=LIM_PCT, limit_minutes=LIM_MIN))

````


## `system/shadow_spreads.py`

````python
"""Shadow spreads (H-2026-12-08-54): next to every +0.80 paper trade (I7, I8, I9) track the SPREAD version found by H-53.
  I7 buy ATM call  -> bull call spread: also SELL a call ~3% above the index at entry, same expiry.
  I8 sell ATM put  -> bull put spread:  also BUY a put ~3% below (NIFTY).
  I9 sell ATM put  -> bull put spread:  also BUY a put ~4% below (BANKNIFTY).
Rules exactly as tested in H-53 (closes only): the spread value is checked at each session close; target +40% of the debit (I7) or
spread down 20% of the credit (I8/I9); stop -20% of the debit (I7) or spread up 60% of the credit (I8/I9); time limit 10 (I7) / 5 sessions.
The main leg uses the paper trade's own fill; the hedge leg uses the 1-minute price at the paper entry minute. Rs 200 per leg.
NOTHING here touches the ledger or the paper trades. Results are recomputed from market data each run; finished spreads are frozen in
system/output/shadow_spreads.json (kept in the cloud state) because expired contracts have no candles any more.
Counted for H-54 only from 2026-12-09 (the forward window); earlier ones are shown as illustration."""
import os, sys, json, gzip, urllib.parse
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
OUT = common.SYS + "output/"; FILE = OUT + "shadow_spreads.json"; COST = 200.0; H54_START = "2026-12-09"
RULES = {"I7": dict(typ="CE", off=0.03, W=10, seller=False, tg=1.4, sl=0.8), "I8": dict(typ="PE", off=-0.03, W=5, seller=True, tg=0.8, sl=1.6),
         "I9": dict(typ="PE", off=-0.04, W=5, seller=True, tg=0.8, sl=1.6)}

def _key(sym, expiry, strike_target, typ, P):
    """Instrument key of the listed strike nearest to strike_target (option chain first, instrument file as fallback)."""
    d = P._get("https://api.upstox.com/v2/option/chain?instrument_key=%s&expiry_date=%s" % (urllib.parse.quote(P._UK[sym]), expiry))
    rows = [(r["strike_price"], (r.get("call_options" if typ == "CE" else "put_options") or {}).get("instrument_key")) for r in (d.get("data") or [])]
    rows = [r for r in rows if r[1]]
    if not rows:
        try:
            ms = pd.Timestamp(expiry).date()
            rows = [(x["strike_price"], x["instrument_key"]) for x in json.load(gzip.open(common.DATA + "nse.json.gz"))
                    if x.get("segment") == "NSE_FO" and x.get("underlying_symbol") == sym and x.get("instrument_type") == typ
                    and pd.Timestamp(int(x["expiry"]), unit="ms", tz="UTC").tz_convert("Asia/Kolkata").date() == ms]
        except Exception: rows = []
    if not rows: return None, None
    k = min(rows, key=lambda r: abs(r[0] - strike_target)); return float(k[0]), k[1]

def _session_closes(C):
    """Last 1-minute close of each session up to and including the 3:30 PM candle (the official close is set by the auction; options trade on, this is the
    closest 1-minute equivalent of the bhavcopy close H-53 used)."""
    if C is None or not len(C): return pd.Series(dtype=float)
    C = C[C.t.dt.time <= pd.Timestamp("15:30").time()]
    return C.groupby(C.t.dt.date).c.last()

def compute(trades, P, now):
    try: done = json.load(open(FILE))
    except Exception: done = {}
    out = []
    for t in trades:
        try:
            r = RULES.get(t.get("id")); ps = P.parse(t.get("symbol"))
            if not r or not ps or (t.get("exit") or {}).get("void") or t.get("hash") is None: continue
            if t["hash"] in done and done[t["hash"]].get("status") == "closed": out.append(done[t["hash"]]); continue
            out.append(_one(t, r, ps, P, now))
        except Exception as e:      # one bad trade must not blank the whole section
            if t.get("hash") is not None and t.get("id") in RULES:
                out.append(dict(hash=t["hash"], id=t["id"], paper_symbol=t.get("symbol"), entry_date=t.get("entry_date"), counted_h54=False,
                                manual=bool(t.get("manual") or t.get("reconstructed")), status="error: %s" % str(e)[:80]))
    for x in out:
        if x.get("status") == "closed": done[x["hash"]] = x
    json.dump(done, open(FILE, "w"), indent=1, default=str)
    return out

def _one(t, r, ps, P, now):
    """One paper trade -> its spread row (status explains when no spread could be built)."""
    sym, e, K, _ = ps; S0 = t.get("underlying_at_entry") or P.underlying_close(t["symbol"], t["entry_date"])
    row = dict(hash=t["hash"], id=t["id"], paper_symbol=t["symbol"], entry_date=t["entry_date"], entry_time=t["entry_time"],
               counted_h54=str(t["entry_date"]) >= H54_START and not (t.get("manual") or t.get("reconstructed")), manual=bool(t.get("manual") or t.get("reconstructed")), qty=t["qty"], main_entry=t["entry"], status="no data")
    if not S0: return row
    hk_strike, hk = _key(sym, str(e.date()), float(S0) * (1 + r["off"]), r["typ"], P)
    if not hk or (r["typ"] == "PE" and hk_strike >= K) or (r["typ"] == "CE" and hk_strike <= K):
        row["status"] = "no hedge strike found"; return row
    since = pd.Timestamp(t["entry_time"]) - pd.Timedelta(minutes=1)
    CH = P.candles(hk, since); CM = P.candles(t["instrument_key"], since)
    if not len(CH): row["status"] = "no hedge price"; return row
    if CH.t.iloc[0] > pd.Timestamp(t["entry_time"]) + pd.Timedelta(minutes=5): row["status"] = "no hedge price within 5 min of entry"; return row
    h0 = float(CH.c.iloc[0]); v0 = (t["entry"] - h0) if r["seller"] else (t["entry"] - h0)
    width = abs(K - hk_strike)
    row.update(hedge=f"{sym} {e.date()} {hk_strike:.0f} {r['typ']}", hedge_side="BUY" if r["seller"] else "SELL", hedge_entry=round(h0, 2),
               net=round(v0, 2), net_kind="credit" if r["seller"] else "debit",
               max_loss_rs=round(((width - v0) if r["seller"] else v0) * t["qty"] + 2 * COST),
               max_profit_rs=round((v0 if r["seller"] else (width - v0)) * t["qty"] - 2 * COST))
    if v0 <= 0: row["status"] = "spread not priceable (net <= 0)"; return row
    A, B = _session_closes(CM), _session_closes(CH); V = (A - B).dropna()
    V = V[[d > pd.Timestamp(t["entry_date"]).date() for d in V.index]]
    ex = None
    for i, (d, v) in enumerate(V.items()):
        if r["seller"] and v >= v0 * r["sl"] or (not r["seller"]) and v <= v0 * r["sl"]: ex = (d, v, "stop (spread at the close)"); break
        if r["seller"] and v <= v0 * r["tg"] or (not r["seller"]) and v >= v0 * r["tg"]: ex = (d, v, "target (spread at the close)"); break
        if i + 1 >= r["W"]: ex = (d, v, "time limit (%d sessions)" % r["W"]); break
    if ex is None and now.date() > e.date() and len(V): ex = (V.index[-1], V.iloc[-1], "expiry")
    last = (float(CM.c.iloc[-1]) - float(CH.c.iloc[-1])) if len(CM) and len(CH) else None
    sgn = -1 if r["seller"] else 1
    if ex:
        pnl = (ex[1] - v0) * sgn * t["qty"] - 2 * COST
        row.update(status="closed", exit_date=str(ex[0]), exit_value=round(float(ex[1]), 2), reason=ex[2], pnl_rs=round(pnl))
    elif last is not None:
        row.update(status="open", now_value=round(last, 2), open_pnl_rs=round((last - v0) * sgn * t["qty"] - 2 * COST))
    return row

def summary(rows, trades):
    """Spread vs naked, same trades. Naked = the paper result (booked or open)."""
    nk = {}
    for t in trades:
        if (t.get("exit") or {}).get("void"): continue
        nk[t["hash"]] = (t["exit"]["pnl_rs"] if t.get("exit") else t.get("open_pnl_rs"))
    S = dict(trades=0, spread_rs=0, naked_rs=0, counted_h54=0)
    for x in rows:
        v = x.get("pnl_rs", x.get("open_pnl_rs"))
        if v is None or nk.get(x["hash"]) is None: continue
        x["naked_rs"] = nk[x["hash"]]; S["trades"] += 1; S["spread_rs"] += v; S["naked_rs"] += nk[x["hash"]]; S["counted_h54"] += int(x["counted_h54"])
    return S

````


## `system/run.py`

````python
"""One integrated daily run: refresh data -> M1..M4 -> M5 decision -> report + paper log.
Usage: python run.py [--live] [--asof YYYY-MM-DD]"""
import argparse, json, os, numpy as np, pandas as pd
import common, data_fo, data_quality, m7_horizons, m8_crash_watch, m9_pattern_scanner, m10_rulebook, m11_fx, m12_predict, m13_s80b80, m14_swing, m15_market_meter, m1_market, m2_options, m3_futures, m4_risk, m5_selector, card, card_html, m6_ranking, ledger, scorecard
from common import CFG, SYS
LOG = SYS + "output/paper_log.csv"
COLS = ["entry_date", "id", "underlying", "kind", "expiry", "legs", "entry_pts", "lots", "lot", "max_loss_rs", "status", "exit_date", "exit_pts", "pnl_rs", "note"]

def settle(spot):
    if not os.path.exists(LOG): return 0
    L = pd.read_csv(LOG); n = 0
    for i, r in L[L.status == "OPEN"].iterrows():
        if r.kind != "straddle": continue
        e = pd.Timestamp(r.expiry); s = spot[r.underlying]
        if e not in s.index: continue
        ST = float(s.c.loc[e]); legs = json.loads(r.legs); K = legs[0]["strike"]; val = abs(ST - K)
        cost = 0.00125 * val + 35 / r.lot
        L.loc[i, ["status", "exit_date", "exit_pts"]] = ["CLOSED", str(e.date()), round(val, 2)]
        L.loc[i, "pnl_rs"] = round((val - r.entry_pts - cost) * r.lot * r.lots, 0); n += 1
    L.to_csv(LOG, index=False); return n

def log_entries(dec, asof):
    rows = []
    for d in dec["decisions"]:
        for c in d["candidates"]:
            if c["decision"].startswith("PAPER") and c["lots"] > 0 and c["family"] != "futures_f7":
                x = c["detail"]; rows.append([asof, c["id"], d["underlying"], "straddle", c["expiry"], json.dumps(x["legs"]), x["premium_pts"] + 0, c["lots"], x["lot"], x["max_loss_rs_per_lot"] * c["lots"], "OPEN", "", "", "", "Category B controlled"])
    for f in dec["forward_tests"]:
        if f["id"].startswith("H-") and f["rule_met"]:
            x = f["detail"]; rows.append([asof, f["id"], f["id"].split()[1], "straddle", f["expiry"], json.dumps(x["legs"]), x["premium_pts"], 1, x["lot"], x["max_loss_rs_per_lot"], "OPEN", "", "", "", "H-02 forward test"])
    if not rows: return 0
    new = pd.DataFrame(rows, columns=COLS)
    if os.path.exists(LOG):
        old = pd.read_csv(LOG); new = new[~new.set_index(["entry_date", "id"]).index.isin(old.set_index(["entry_date", "id"]).index)]; new = pd.concat([old, new])
    new.to_csv(LOG, index=False); return len(rows)

def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, list): return [clean(v) for v in o]
    if isinstance(o, (np.floating,)): return float(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o

def main(live=False, asof=None, refresh=True, record=None):
    record = live if record is None else record
    U = list(CFG["underlyings"])
    if refresh:
        for u in U: common.refresh_daily(u); common.make_provisional(u)
        try: common.refresh_vix()
        except Exception: pass
    spot = {u: common.load_daily(u) for u in U}
    added = data_fo.update(spot) if refresh else []
    asof = pd.Timestamp(asof) if asof else min(spot[u].index[-1] for u in U)
    P = {u: pd.read_parquet(common.DATA + f"opt_{u}.parquet") for u in U}; futs = pd.read_parquet(common.DATA + "futs.parquet")
    m1s, m2s, m3s = {}, {}, {}; chain_time = None; all_chains = {}
    for u in U:
        m1s[u] = m1_market.analyse(u, spot[u], asof)
        if live:
            allx = data_fo.live_expiries(u); mset = {str(x.date()) for x in m1s[u]['_monthly_expiries']}; exps = allx[:2] + [x for x in allx if x in mset][:2]; exps = sorted(set(exps)); chains = {e: data_fo.live_chain(u, e) for e in exps}; chains = {e: c for e, c in chains.items() if len(c)}
            t_eval = pd.Timestamp.today().normalize(); chain_time = str(pd.Timestamp.now().floor('s'))
        else:
            day = P[u][P[u].date == P[u].date[P[u].date <= asof].max()]; chains = {e: g for e, g in day.groupby("expiry")}; t_eval = day.date.iloc[0]
        import regime_flags as RG
        m2s.setdefault(u, None)
        all_chains[u] = chains if live else {}
        m2s[u] = m2_options.analyse(u, chains, P[u][P[u].date <= asof], m1s[u], t_eval, live=live)
        m3s[u] = m3_futures.analyse(u, spot[u], futs, m1s[u], asof, CFG["capital_rs"])
        iv30 = (m2s[u]['implied_vol']['value']['iv30_pct'] or 0) / 100
        m1s[u]['_regimes'] = RG.flags(spot[u][spot[u].index <= asof], m1s[u]['_fc20'], iv30); m1s[u]['regimes'] = dict(value={k: v for k, v in m1s[u]['_regimes'].items()}, evidence_category='B', evidence='H-2026-11-26-04 definitions'); m1s[u]['regime_matrix'] = RG.matrix(u, m1s[u]['_regimes'])
    now_ist = pd.Timestamp.now(tz='UTC').tz_convert('Asia/Kolkata'); in_session = now_ist.weekday() < 5 and (9, 15) <= (now_ist.hour, now_ist.minute) < common.cas(now_ist.date())["close_known"]
    horizons = {u: m7_horizons.horizons(u, spot[u], asof, m1s[u], live and in_session) for u in U}
    patterns = m9_pattern_scanner.scan(live=live, refresh=refresh)
    crash = m8_crash_watch.status(spot['NIFTY'][spot['NIFTY'].index <= asof], live)
    dq = data_quality.check(spot, all_chains, live, futs)
    risk_extra = {}
    for u in U:
        Z = m1s[u]['_unit'][:, :20]; P = np.exp(np.cumsum(Z * m1s[u]['_sigma'][20] / np.sqrt(252), axis=1)); P = np.concatenate([np.ones((len(P), 1)), P], axis=1)
        dd = (P / np.maximum.accumulate(P, axis=1) - 1).min(axis=1) * 100
        risk_extra[u] = dict(long_1x_20d_drawdown_median_pct=round(float(np.median(dd)), 2), worst_5pct_pct=round(float(np.percentile(dd, 5)), 2), p_dd_worse_than_5pct=round(float((dd < -5).mean()) * 100, 1), p_dd_worse_than_10pct=round(float((dd < -10).mean()) * 100, 1))
    m4 = m4_risk.analyse(m1s, m2s, m3s, CFG["capital_rs"])
    dec = m5_selector.select(m1s, m2s, m3s, m4, t_eval)
    rulebook = m10_rulebook.build(spot, m1s, crash, patterns, dec, live)
    try: s80 = m13_s80b80.build(spot, live)
    except Exception as e_: s80 = common.tag(dict(sell80=[], buy80=[], error=str(e_)[:160]), "INSUFFICIENT DATA", "sell80/buy80")
    try: meter = m15_market_meter.build(live and not os.environ.get("SL_TEST_MODE"))
    except Exception as e: meter = dict(value=dict(meter={}, error=str(e)[:150]))
    try: swing = m14_swing.build(live and not os.environ.get("SL_TEST_MODE"))
    except Exception as e: swing = dict(value=dict(swing=[], error=str(e)[:150]))
    try: pred95 = m12_predict.build(spot)
    except Exception as e_: pred95 = common.tag(dict(predictions=[], error=str(e_)[:120]), "INSUFFICIENT DATA", "predict95")
    try: fx = m11_fx.scan(refresh_data=refresh)
    except Exception as e_: fx = common.tag(dict(firing=[], watch=[], error=str(e_)[:120]), "INSUFFICIENT DATA", "forex")
    cards = card.build_cards(m1s, m2s, m3s, m4, dec, t_eval, live, chain_time)
    ranking = m6_ranking.rank(cards, m3s, CFG['capital_rs'])
    test_mode = bool(os.environ.get("SL_TEST_MODE"))
    settled = 0 if test_mode else settle(spot); logged = 0 if test_mode else log_entries(dec, str(pd.Timestamp(t_eval).date()))
    resolved = ledger.resolve({u: common.load_daily(u, allow_provisional=False) for u in U}) if record and not test_mode else 0   # outcomes only from official candles
    wrote = ledger.record_run(dict(module3_futures=m3s, crash_watch=crash), m1s, cards, CFG, live) if record and not test_mode else []
    sc = scorecard.build()
    rep = clean(dict(version=CFG["version"], run_at=str(pd.Timestamp.now()), as_of=str(asof.date()), live_chain=live, data_added=added,
                     module1_market=m1s, module2_options=m2s, module3_futures=m3s, module4_risk=m4, module5_decision=dec, decision_cards=cards, opportunity_ranking=ranking, forecast_horizons=horizons, crash_watch=crash, pattern_scanner=patterns, rulebook=rulebook, forex=fx, predict95=pred95, s80b80=s80, swing=swing, market_meter=meter, data_quality=dq, risk_extra=risk_extra, provisional_daily=dict(common.PROVISIONAL), paper_log=dict(settled=settled, logged=logged), ledger=dict(new_records=len(wrote), outcomes_resolved=resolved), forward_scorecard=sc))
    if os.environ.get("SL_TEST_MODE"): return rep          # tests never overwrite the real outputs
    d = SYS + f"output/{pd.Timestamp(t_eval).date()}/"; os.makedirs(d, exist_ok=True)
    json.dump(rep, open(d + "decision.json", "w"), indent=1, default=str)
    open(d + "report.md", "w").write(render(rep)); open(d + "DATA_QUALITY_REPORT.md", "w").write(data_quality.to_markdown(dq)); open(SYS + "output/DATA_QUALITY_REPORT.md", "w").write(data_quality.to_markdown(dq))
    import dashboard; html = dashboard.render(rep); open(d + "dashboard.html", "w").write(html); open(SYS + "output/DASHBOARD.html", "w").write(html)
    try:
        import export_signals; _sg = export_signals.write(rep, SYS + "output/")
        if not test_mode:   # forward record for every strategy, every run (status changes intraday are evidence too; dedup by date+id+status) (SYS-4.0): one hash-chained line per signal per day, outcomes resolved later
            import ledger as _lg
            _lg.record_strategies(_sg, common.CFG, rep["as_of"])          # SYS-4.1: all strategies + run manifest
            try: _lg.resolve_strategies({u: common.load_daily(u) for u in ("NIFTY", "BANKNIFTY")})
            except Exception as e2: print("strategy outcomes:", str(e2)[:120])
            _lg.anchor(SYS + "output/LEDGER_ANCHOR.json")
    except Exception as e_: print("signals export failed:", str(e_)[:150])
    open(d + "cards.html", "w").write(card_html.render(rep)); open(SYS + "output/latest_cards.html", "w").write(card_html.render(rep)); return rep

def render(r):
    L = [f"# Daily analysis — {r['as_of']} ({'live chain' if r['live_chain'] else 'bhavcopy'}) · {r['version']}", "", "**Live money: NOT APPROVED — all entries are paper.**", ""]
    for d in r["module5_decision"]["decisions"]:
        u = d["underlying"]; m1 = r["module1_market"][u]; v = m1["volatility"]["value"]; lm = m1["large_move"]["value"]; rg = m1["expected_range"]["value"]["20d"]["price"]
        L += [f"## {u}: **{d['final']}**", f"- Price {m1['price']} · vol forecast 20d {v['forecast_annual_pct'][20]}% ({v['regime']}, realised {v['realised_20d_pct']}%) [A]",
              f"- 20d range 5–95%: {rg['q05']} – {rg['q95']} [B; calibration gate pass={m1['calibration_gate'] and m1['calibration_gate']['gate_pass']}]",
              f"- P(big move 20d) observed-on-holdout {lm['holdout_observed_rate_for_this_prediction_level_pct']}% (raw model {lm['p_big_move_20d_pct_raw_model']}%, uncalibrated), top tercile={lm['in_top_tercile']} [B, no direction]",
              f"- Downside: EVT 99% 1-day VaR {m1['downside']['value']['evt_var99_1d_pct']}% · P(>1.5σ drawdown 20d) {m1['downside']['value']['p_drawdown_beyond_1_5sigma_20d_pct']}% [B]",
              f"- IV30 {r['module2_options'][u]['implied_vol']['value']['iv30_pct']}% vs forecast {r['module2_options'][u]['implied_vol']['value']['system_forecast_20d_pct']}% · IV rank {r['module2_options'][u]['implied_vol']['value']['iv_rank_1y']}"]
        for c in d["candidates"]:
            x = c["detail"]
            if c["family"] == "futures_f7":
                L.append(f"- Candidate {c['id']}: {x['lots']} lot(s) (full {x['full_lots']}, R7 active={x['r7_active']}) → **{c['decision']}** [{x['evidence']}]"); continue
            L.append(f"- Candidate {c['id']} ({c['expiry']}): premium {x['premium_pts']} vs system E|move| {x['system_expected_abs_move_pts']} → EV {x['ev_pts_realistic']} pts (flat ₹200: {x['ev_pts_flat200']}) → **{c['decision']}**" + (f" — {'; '.join(c['reasons'])}" if c["reasons"] else ""))
        if d["why_no_trade"]: L.append(f"- Why NO TRADE: {'; '.join(d['why_no_trade'])}")
        L.append("")
    L.append("## Forward tests (pre-registered, not recommendations)")
    for f in r["module5_decision"]["forward_tests"]: L.append(f"- {f['id']}: {f['action']}" + (f" (forecast move / straddle = {f.get('forecast_move_over_straddle')})" if "forecast_move_over_straddle" in f else ""))
    L += ["", "## Blocked / not offered", ", ".join(f"{k}: {v}" for k, v in r["module5_decision"]["decisions"][0]["blocked_or_not_offered"].items())]
    return "\n".join(L)

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--live", action="store_true"); a.add_argument("--asof"); a.add_argument("--no-refresh", action="store_true"); x = a.parse_args()
    r = main(live=x.live, asof=x.asof, refresh=not x.no_refresh); print(render(r))

````


## `system/ledger.py`

````python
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

````
