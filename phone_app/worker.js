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
    if (p === "/api/psych") return J(await getJSON(env, "psych_guard", {}));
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
    // Push notification subscription management
    if (p === "/api/push/subscribe" && req.method === "POST") {
      const sub = await req.json();
      if (!sub || !sub.endpoint) return J({ error: "Invalid subscription" }, 400);
      const subs = await getJSON(env, "push_subs", []);
      if (!subs.find(s => s.endpoint === sub.endpoint)) { subs.push(sub); await env.KV.put("push_subs", JSON.stringify(subs)); }
      return J({ ok: true, count: subs.length });
    }
    if (p === "/api/push/unsubscribe" && req.method === "POST") {
      const sub = await req.json();
      const subs = await getJSON(env, "push_subs", []);
      await env.KV.put("push_subs", JSON.stringify(subs.filter(s => s.endpoint !== sub.endpoint)));
      return J({ ok: true });
    }
    if (p === "/api/push/vapid") {
      return J({ publicKey: env.VAPID_PUBLIC_KEY || "" });
    }
    if (p === "/sw.js") {
      return new Response(SERVICE_WORKER, { headers: { "content-type": "application/javascript", "cache-control": "no-cache", "service-worker-allowed": "/" } });
    }
    if (p === "/") return new Response(page(APP), { headers: { "content-type": "text/html; charset=utf-8" } });
    return new Response("Not found", { status: 404 });
  },
  async scheduled(event, env, ctx) {
    const paper = await getJSON(env, "paper", {});
    const alerts = (paper.alerts || []).filter(a => a.severity === "critical" || a.severity === "warning");
    if (!alerts.length) return;
    const subs = await getJSON(env, "push_subs", []);
    if (!subs.length) return;
    const payload = JSON.stringify({
      title: "HTI Alert",
      body: alerts.slice(0, 3).map(a => a.title).join(" | "),
      url: "/",
      count: alerts.length
    });
    const sent = [];
    for (const sub of subs) {
      try {
        const r = await sendPush(env, sub, payload);
        if (r.status === 410 || r.status === 404) sent.push(sub.endpoint);
      } catch {}
    }
    if (sent.length) {
      const remaining = subs.filter(s => !sent.includes(s.endpoint));
      await env.KV.put("push_subs", JSON.stringify(remaining));
    }
    await env.KV.put("last_cron", JSON.stringify({ at: new Date().toISOString(), alerts: alerts.length, subs: subs.length }));
  }
};

async function sendPush(env, sub, payload) {
  if (!env.VAPID_PRIVATE_KEY || !env.VAPID_PUBLIC_KEY) return { status: 500 };
  const jwt = await createVapidJwt(env, sub.endpoint);
  return fetch(sub.endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream", Authorization: "vapid t=" + jwt + ",k=" + env.VAPID_PUBLIC_KEY, TTL: "86400", "Content-Encoding": "aes128gcm" },
    body: new TextEncoder().encode(payload)
  });
}

async function createVapidJwt(env, endpoint) {
  const aud = new URL(endpoint).origin;
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const header = btoa(JSON.stringify({ typ: "JWT", alg: "ES256" })).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  const body = btoa(JSON.stringify({ aud, exp, sub: "mailto:noreply@hti.app" })).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  const raw = header + "." + body;
  const keyData = Uint8Array.from(atob(env.VAPID_PRIVATE_KEY.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
  const key = await crypto.subtle.importKey("pkcs8", keyData, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, new TextEncoder().encode(raw));
  const sigB64 = btoa(String.fromCharCode(...new Uint8Array(sig))).replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  return raw + "." + sigB64;
}

const SERVICE_WORKER = `self.addEventListener("push",e=>{const d=e.data?e.data.json():{};e.waitUntil(self.registration.showNotification(d.title||"HTI",{body:d.body||"",icon:"/icon.svg",badge:"/icon.svg",data:{url:d.url||"/"},vibrate:[200,100,200]}))});
self.addEventListener("notificationclick",e=>{e.notification.close();e.waitUntil(clients.openWindow(e.notification.data.url||"/"))});`;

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
const FAM=[["all","All"],["now","Signal now"],["s5","★★★★★"],["s4","★★★★"],["s3","★★★"],["s2","★★"],["s1","★"],["INDEX-OPT","Index Option"],["SELL-80","Option Sell"],["BUY-80","Option Buy"],["CRASH-BUY","Crash / Fear Buy"],["SWING","Stock Swing"],["REV-SIG","Reverse Signal"],["OTHER","Other"]];
const FCOL={"INDEX-OPT":"#e07b00","SELL-80":"#5a46d8","BUY-80":"#0a9b6b","CRASH-BUY":"#d8433a","REV-SIG":"#14213d","OTHER":"#2b7bd8"};
const EVC={"NEEDS CONDITION":"amb","HIGH CRASH RISK":"red","TOO FEW TRADES":"gry","NOT TRADABLE":"gry","NOT AUDITED":"gry",APPROVED:"grn",CONDITIONAL:"amb",REJECTED:"red",INSUFFICIENT:"gry"};
function istHM(){const d=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000);return d.getHours()*60+d.getMinutes()}
function provisional(a){const m=istHM(),wd=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000).getDay();return a&&a.status==="FIRES"&&wd>0&&wd<6&&m>=555&&m<930}
function stLabel(x,a){return x==="FIRES"?(provisional(a)?"Signal (provisional)":"SIGNAL TODAY"):x==="WAITING"?"No signal":x}
function stCls(x){return x==="FIRES"?"FIRES":(x==="WAITING"?"WAITING":"OFF")}
function gateRow(g){if(!g)return "";const ic=v=>v==="PASS"?'<span style="color:var(--green)">✓</span>':v==="BLOCK"?'<span style="color:var(--red)">✕</span>':v==="WARN"?'<span style="color:var(--amber)">⚠</span>':'<span style="color:var(--amber)">—</span>';const lbl={"magic":"Market filter","min_profit":"Min profit","entry_risk":"Entry risk","portfolio_heat":"Portfolio heat"};return '<div class="gate" style="display:flex;gap:8px;flex-wrap:wrap;padding:4px 12px;font-size:12px;border-top:1px solid var(--line)">'+Object.keys(lbl).map(k=>ic(g[k])+' <span class="mut">'+lbl[k]+'</span>').join('<span class="mut" style="opacity:.3">|</span>')+'</div>'}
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
 const isBad=a=>!relyOf(a)[0]&&relyOf(a)[1]!=="PAPER ONLY",good=L.filter(a=>!isBad(a)),badL=L.filter(isBad);
 return one(good)+(badL.length?'<details class="card" style="margin-top:8px"><summary><b>Passed history - but not for real money yet ('+badL.length+')</b><div class="mut">High crash risk (no stop-loss protects it) or cannot be traded on NSE. Kept so nothing is hidden and tracked in paper; orders are blocked. Tap to see why.</div></summary>'+one(badL)+'</details>':'');
 function one(L){return L.map((a,k)=>{const ord=(byId[a.id]||[]);
  const sv=(a.rating||{}).stars||1,rl=relyOf(a),dem=!rl[0]&&rl[1]!=="PAPER ONLY";
  return '<article id="c-'+slug(a.id)+'" class="sc'+(dem?' dem':'')+(firstSig?' rise':'')+'" data-s="'+(dem?"x":sv)+'" style="animation-delay:'+(k*40)+'ms"><div class="row"><span class="stx st-'+(rl[0]?"rely":dem?"risk":"test")+'">'+(rl[0]?"✓ ":dem?"⚠ ":"")+rl[1]+'</span>'+(dem?'':'<span class="sb"><i></i>'+sv+'★</span>')+'<span class="fam">'+esc(a.family)+'</span><span class="pill '+stCls(a.status)+'">'+esc(stLabel(a.status,a))+'</span></div>'+(provisional(a)?'<div class="note" style="padding:8px 12px">'+ICW+'<div>Closing-price rule: the signal must still be true on the official close. Since the closing auction (CAS) prices freeze from 3:15 PM; the close is known about 3:30 PM and options trade till about 3:40 PM. Paper trade (and any real order) only then.</div></div>':'')+
  '<div class="scTop"><div class="nm">'+esc(a.name)+'</div>'+(a.win!=null&&!dem?'<div class="ring" data-p="'+Math.round(a.win)+'" style="--p:0"><div class="ring-in">'+Math.round(a.win)+'%</div></div>':'')+'</div>'+
  ess(a.plan||{})+gateRow(a.gate)+
  ord.map(i=>{const o=O[i],bad=!relyOf(a)[0]&&relyOf(a)[1]!=="PAPER ONLY",on=a.status==="FIRES"&&!bad;return '<div class="ct'+(on?'':' off')+'"><div style="min-width:0"><div class="k">'+(on?esc(o.side)+' now':'Contract if it fires ('+esc(o.side)+')')+'</div><div class="v num">'+esc(o.symbol)+'</div><div class="mut num">'+rs(o.price)+', lot '+esc(o.lot)+'</div>'+epLine(o.exp_profit)+'</div>'+(on&&epOk(o.exp_profit)?'<button class="btn sm '+(o.side==="BUY"?"buy":"sell")+'" data-o="'+i+'">'+(o.side==="BUY"?"Buy":"Sell")+'</button>':'<span class="lock">'+ICL+'<span>'+(bad?'Crash risk:<br>paper only':on?'Below '+rs(((S.signals||{}).min_profit_rs)||1400)+'<br>probable profit':'Waits for<br>condition')+'</span></span>')+'</div>'}).join("")+
  '<details class="fp"><summary>More: rating, today, full plan &amp; proof</summary>'+(dem?'<div class="mut">History rating '+sv+'★ (win '+Math.round((a.rating||{}).win||0)+'% before a stop-loss) - not shown as a rating because one crash can wipe out years of profit. Read why below.</div>':starH(a.rating))+(a.today?'<div class="today"><b>Today:</b> '+esc(a.today)+'</div>':'')+keyLine(a.plan||{})+planH(a.plan||{})+'</details>'+
  '<details class="tr"><summary><span class="ev '+(EVC[a.evidence]||"gry")+'">'+esc(a.evidence)+'</span> Full truth</summary><ul>'+(a.truth||[]).map(t=>'<li>'+esc(t)+'</li>').join("")+'</ul>'+((a.never||[]).length?'<div class="mut"><b>Never tested:</b> '+esc(a.never.join(", "))+'</div>':'')+'</details></article>'}).join("")}}
function starH(r){if(!r)return "";const rr=r.rr==null?"no loss":"1:"+(+r.rr).toFixed(1),pf=r.pf==null?"no loss":(r.pf>=10?Math.round(r.pf):(+r.pf).toFixed(1))+"×";
 return '<div class="srow"><span class="st" aria-label="'+r.stars+' of 5 stars">'+"★".repeat(r.stars)+'<span class="st0">'+"★".repeat(5-r.stars)+'</span></span><span class="mut">#'+r.rank+' of '+(((S.signals||{}).all_strategies||[]).length||"")+'</span></div>'+
 '<div class="sm3"><div class="strip"><div class="num stripN">'+Math.round(r.win)+'%</div><div class="mut">win (weaker period)</div></div><div class="strip"><div class="num stripN">'+rr+'</div><div class="mut">risk : reward</div></div><div class="strip"><div class="num stripN">'+pf+'</div><div class="mut">profit ÷ loss</div></div></div>'}
function pnl(x){return x==null?"—":(x>0?"+":x<0?"−":"")+"₹"+Math.abs(Math.round(x)).toLocaleString("en-IN")}
function inr(x){return x==null?"—":(x<0?"−":"")+"₹"+Math.abs(Math.round(x)).toLocaleString("en-IN")}
function pc(x){return x==null?"":(x>0?"pos":x<0?"neg":"")}
function fearBox(fp){if(!fp||fp.error||fp.composite_score==null)return "";
 const s=fp.composite_score,lbl=fp.composite_label||"",clr=s>=70?"var(--green)":s>=55?"var(--amber)":s>=35?"var(--fg)":"var(--red)";
 const ds=fp.deploy_score||0,dl=fp.deploy_label||"",dc=ds>=80?"var(--green)":ds>=60?"var(--amber)":ds>=40?"var(--fg)":"var(--red)";
 let gc=fp.golden_combo?'<div class="note" style="border-color:var(--green);margin-top:8px;padding:8px 12px"><b style="color:var(--green)">⚡ GOLDEN COMBO ACTIVE</b><div class="mut">VRP>10 + DD>5% + VIX>25 — historically fwd20d +4.94%, 81% WR (n=59). Rare signal (~3x/year). Consider max capital deployment.</div></div>':"";
 return '<section class="card"><div class="row"><b style="font-size:15px">Market opportunity score</b><span class="tg" style="background:'+clr+'22;color:'+clr+'">'+s+'/100 '+esc(lbl)+'</span></div>'+
  '<div class="sm3"><div class="strip"><div class="num stripN">'+esc(String(fp.fear_premium))+' pp</div><div class="mut">fear premium<br>(VIX−realized vol)</div></div><div class="strip"><div class="num stripN">'+esc(String(fp.vix))+'</div><div class="mut">VIX ('+esc(fp.vix_regime||"")+')</div></div><div class="strip"><div class="num stripN '+(fp.mom3_pct>0?"pos":"neg")+'">'+((fp.mom3_pct>0?"+":"")+fp.mom3_pct)+'%</div><div class="mut">3-month<br>momentum</div></div></div>'+
  '<div class="mut" style="margin-top:4px">Drawdown: '+fp.drawdown_pct+'%'+(fp.tom_bonus?' · <b>Turn-of-month boost</b>':'')+
  (fp.fear_rank_1y!=null?' · Fear rank: '+Math.round(fp.fear_rank_1y*100)+'th pctile (1yr)':'')+'</div>'+
  '<div class="row" style="margin-top:8px"><b>Capital deployment</b><span class="tg" style="background:'+dc+'22;color:'+dc+'">'+ds+'/100 '+esc(dl)+'</span></div>'+
  '<div class="mut">Theta edge for option sellers: <b>'+esc(fp.theta_edge||"—")+'</b></div>'+
  gc+
  '<details><summary class="mut">What is this?</summary><div class="mut" style="margin-top:6px"><b>Opportunity score</b> (0-100): fear premium, VIX regime, momentum (inverted), calendar. Top 10%: fwd20d +1.71%, 66% WR.<br><b>Deployment score</b> (0-100): VRP, drawdown depth, VIX level, mean-reversion. Q5 (>80): fwd20d +2.80%, 71% WR. Q1 (<20): +0.47%.<br><b>Golden combo</b>: VRP>10 + DD>5% + VIX>25. Fires ~3x/year. fwd20d +4.94%, 81% WR.<br><b>Theta edge</b>: option sellers win 75.6% of weeks; edge widens with VIX.</div></details></section>'}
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
 if(T.blocked_trades){h+='<section class="card" style="border-left:3px solid var(--red)"><div class="row"><b>Entry Risk Filter</b><span class="tg" style="background:var(--red-bg);color:var(--red)">'+T.blocked_trades+' blocked</span></div><div class="sm3"><div class="strip"><div class="num stripN neg">'+pnl(T.blocked_pnl_rs)+'</div><div class="mut">blocked trades P&amp;L</div></div><div class="strip"><div class="num stripN">'+pnl(T.original_pnl_rs)+'</div><div class="mut">without filter</div></div><div class="strip"><div class="num stripN '+pc(T.pnl_saved_rs)+'">'+pnl(T.pnl_saved_rs)+'</div><div class="mut">saved by filter</div></div></div><div class="mut">Trades with R:R below 1:2 or history-tested bad stops are excluded from totals. Data kept for comparison.</div></section>'}
 if((P.blocked_by_risk||[]).length){h+='<details class="card tr" id="p-blocked"><summary>Blocked trades detail ('+P.blocked_by_risk.length+')</summary>';P.blocked_by_risk.forEach(b=>{const er=b.entry_risk||{},bd=er.breakdown||{};h+='<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+esc(b.id)+'</b>, '+esc(b.side)+' '+esc(b.symbol)+'<div class="mut">Entry '+esc(b.entry)+', result <b class="'+pc(b.pnl_rs)+'">'+pnl(b.pnl_rs)+'</b>, '+esc(b.exit_reason||"")+'</div>'+(bd.rr_ratio!=null?'<div class="mut" style="font-size:12px">R:R 1:'+bd.rr_ratio.toFixed(2)+', stop: '+esc(bd.stop_type||"—")+', score '+er.risk_score+'/100</div>':'')+'</div><span class="tg" style="background:var(--red-bg);color:var(--red)">BLOCKED</span></div>'});h+='</details>'}
 h+='<h2 class="sec">P&amp;L by segment</h2>'+segTables(P)+spreadBox(P);
 h+=meterBox((S.signals||{}).market_meter)+fearBox((S.signals||{}).fear_premium);
 h+='<div class="note">'+ICW+'<div>Paper only: 1 lot per signal at the live bid/ask, ₹200 cost. No real order is placed. A forward win % means something after about 30 closed trades per strategy.</div></div>';
 if((P.pending||[]).length)h+='<h2 class="sec">Waiting to enter</h2><div class="card">'+P.pending.map(x=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+esc(x.id)+'</b>, '+esc(x.side)+' '+esc(x.symbol)+'<div class="mut">'+esc(x.reason)+'</div></div><span class="pill WAITING">Pending</span></div>').join("")+'</div>';
 h+='<h2 class="sec">Profit / loss over time</h2><section class="card">'+pnlLine(P)+'</section>'+byStrat(P);
 h+='<h2 class="sec" id="p-open">Open paper trades</h2>'+((P.open||[]).length?(P.open.map(o=>'<article class="sc"><div class="row"><span class="fam">'+esc(o.family)+'</span><span class="pill WAITING">'+(o.reconstructed?"Open, reconstructed":o.manual?"Open, manual":"Open")+'</span>'+epTag(o.exp_profit)+raTag(o.hash,P)+erTag(o)+'</div>'+(o.reconstructed?'<div class="note" style="padding:8px 12px">'+ICW+'<div>'+esc(o.note||"Booked after a system bug from real 1-minute prices")+'</div></div>':o.manual?'<div class="mut">Manual entry at your request (the rule enters at the close) - not counted in the forward win %</div>':'')+'<div class="nm go" data-go="signals?f=all#c-'+slug(o.parent||o.id)+'" tabindex="0" role="link" style="padding-right:18px">'+esc(o.id)+', '+esc(o.side)+' '+esc(o.symbol)+(o.legs?' (spread)':'')+'</div>'+legsLine(o)+
  '<div class="sm3"><div class="strip"><div class="num stripN">'+esc(o.entry)+'</div><div class="mut">entry ('+esc(o.entry_basis)+')</div></div><div class="strip"><div class="num stripN">'+esc(o.ltp??"—")+'</div><div class="mut">now</div></div><div class="strip"><div class="num stripN '+pc(o.open_pnl_rs)+'">'+pnl(o.open_pnl_rs)+'</div><div class="mut">open P&amp;L</div></div></div>'+
  '<div class="pg"><div class="pc"><div class="k">Target'+(o.legs?' (spread value)':'')+'</div><div class="pv g">'+esc(o.target??"expiry")+'</div></div><div class="pc"><div class="k">Stop-loss'+(o.legs?' (spread value)':'')+'</div><div class="pv r">'+esc(o.stop??"none")+'</div></div><div class="pc"><div class="k">Worst so far</div><div class="pv r">'+inr(o.worst_open_rs)+'</div></div><div class="pc"><div class="k">Entered</div><div class="pv">'+esc(String(o.entry_time).slice(0,16))+'</div></div></div>'+erLine(o)+(o.side==="SELL"&&o.stop==null?'<div class="note" style="padding:8px 12px">'+ICW+'<div><b>No stop-loss on this sold option.</b> The rule was tested holding to expiry (adding a stop did not help in the stop test, H-50), but a sold option can lose many times its premium in a big move. Money blocked: '+inr(o.capital_rs)+'.</div></div>':'')+whyBox(o)+(o.capital_rs!=null?'<div class="today">'+(o.side==="BUY"?"Investment":"Margin blocked")+': <b>'+inr(o.capital_rs)+'</b> <span class="mut">('+esc(o.capital_basis||"")+')</span></div>':'')+'</article>').join("")):'<div class="card mut">No open paper trade.</div>');
 (P.disclosures||[]).filter(d=>d&&d.kind==="corrections").forEach(d=>{h+='<div class="note" id="p-corr">'+ICW+'<div><b>Corrected '+esc(d.date)+' (you approved):</b> '+esc(d.why)+' '+d.items.map(x=>'<b>'+esc(x.id)+'</b> '+(x.action==="void"?'voided (was '+pnl(x.old_pnl_rs)+')':'re-booked at '+(x.new?esc(x.new.time)+' @ '+x.new.entry:'rule time')+' (was '+pnl(x.old_pnl_rs)+')')).join(", ")+'. Booked P&amp;L: '+pnl(d.old_total_rs)+' → <b>'+pnl(d.new_total_rs)+'</b>. New results are in the list below.</div></div>'});
 (P.disclosures||[]).filter(d=>d&&d.items&&d.kind!=="corrections").forEach(d=>{h+='<div class="note" id="p-disc">'+ICW+'<div><b>Audit note (SA 450) - '+esc(d.opinion||"")+':</b> some 30-Nov entries were taken before the official close. Effect on booked P&amp;L vs a rule-perfect entry (+ = shown better than it should be, − = shown worse): '+
 d.items.map(x=>'<b>'+esc(String(x.item).split(" ")[0])+'</b> '+pnl(x.rs)+(x.range_rs?' <span class="mut">('+pnl(x.range_rs[0])+' to '+pnl(x.range_rs[1])+')</span>':'')).join(", ")+'. Net '+pnl(d.net_rs)+', gross '+cmp(d.gross_rs).replace("+","")+' vs audit materiality '+cmp(d.overall_rs).replace("+","")+'. Rule-perfect booked P&amp;L would be <b>about '+pnl(d.restated_realised_rs)+'</b> (estimate: '+esc(d.limitation||"exits not re-simulated")+'). The ledger is append-only, so trades stay as booked.</div></div>'});
 h+='<h2 class="sec" id="p-closed">Closed paper trades</h2>'+((P.closed||[]).length?'<div class="card">'+P.closed.slice(0,40).map(c=>'<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0"><div style="min-width:0"><b>'+esc(c.id)+'</b>, '+esc(c.symbol)+(c.legs?' (spread)':'')+legsLine(c)+'<div class="mut">'+esc(c.exit.reason)+', '+esc(String(c.exit.exit_time).slice(0,10))+', entry '+esc(c.entry)+' → '+esc(c.exit.exit)+(c.capital_rs?'<br>'+(c.side==="BUY"?"invested ":"margin ")+inr(c.capital_rs)+' → return <b class="'+pc(c.return_pct)+'">'+c.return_pct+'%</b>':'')+'</div></div>'+(c.exit.void?'<span class="pill OFF">Void</span>':'<b class="num '+pc(c.exit.pnl_rs)+'">'+pnl(c.exit.pnl_rs)+'</b>')+'</div>').join("")+'</div>':'<div class="card mut">No closed paper trade yet.</div>');
 const SC=Object.entries(P.scorecard||{}).sort((a,b)=>((b[1].stars||0)-(a[1].stars||0))||(b[1].closed-a[1].closed));const act=SC.filter(x=>x[1].closed||x[1].open),idle=SC.filter(x=>!(x[1].closed||x[1].open));
 h+='<h2 class="sec" id="p-score">Forward scorecard vs history</h2>'+(act.length?act.map(([k,v])=>'<div class="card go" data-go="signals?f=all#c-'+slug(k==="I7S"?"I7":k)+'" tabindex="0" role="link" aria-label="'+esc(k)+' - open the strategy card"><div class="row"><b>'+esc(k)+'</b><span class="st">'+"★".repeat(v.stars||0)+'</span></div><div class="sm3"><div class="strip"><div class="num stripN">'+(v.win_pct==null?"—":v.win_pct+"%")+'</div><div class="mut">forward win ('+v.closed+')</div></div><div class="strip"><div class="num stripN">'+(v.history_win==null?"—":Math.round(v.history_win)+"%")+'</div><div class="mut">history win</div></div><div class="strip"><div class="num stripN '+pc(v.total_pnl_rs)+'">'+pnl(v.total_pnl_rs)+'</div><div class="mut">P&amp;L</div></div></div>'+(v.capital_used_rs?'<div class="today">Money used '+inr(v.capital_used_rs)+' → earned <b class="'+pc(v.total_pnl_rs)+'">'+pnl(v.total_pnl_rs)+'</b> = <b class="'+pc(v.return_on_capital_pct)+'">'+v.return_on_capital_pct+'%</b> return</div>':'')+'<div class="mut">'+esc(v.verdict)+(v.avg_entry_vs_signal!=null?', fill vs signal price '+v.avg_entry_vs_signal:'')+'</div></div>').join(""):'<div class="card mut">No strategy has a forward trade yet.</div>')+
  (idle.length?'<details class="card tr"><summary>'+idle.length+' strategies waiting for their first signal</summary><ul>'+idle.map(([k,v])=>'<li>'+esc(k)+' '+"★".repeat(v.stars||0)+', history win '+(v.history_win==null?"—":Math.round(v.history_win)+"%")+'</li>').join("")+'</ul></details>':'');
 h+='<h2 class="sec">Daily audit reports</h2>'+((P.reports||[]).length?'<div class="chips" style="flex-wrap:wrap;margin:0;padding:0">'+P.reports.slice().reverse().map(d=>'<button class="chip rep" data-d="'+esc(d)+'">'+esc(d)+'</button>').join("")+'</div>':'<div class="card mut">The first report appears after today’s close.</div>');
 const erBlocked=(P.skips||[]).filter(x=>/ENTRY RISK/.test(x.reason)),otherSkips=(P.skips||[]).filter(x=>!/ENTRY RISK/.test(x.reason));
 if(erBlocked.length)h+='<h2 class="sec">Entry risk blocked ('+erBlocked.length+')</h2><div class="card">'+erBlocked.slice().reverse().map(x=>{const er=x.entry_risk||{};return '<div class="row" style="border-bottom:1px solid var(--line);padding:8px 0;align-items:flex-start"><div style="min-width:0"><b>'+esc(x.id)+'</b> <span class="tg" style="background:var(--red-bg);color:var(--red)">BLOCKED '+(er.risk_score||"—")+'/100</span><div class="mut">'+esc(x.date)+' — '+esc(x.reason).replace(/ENTRY RISK BLOCKED \([^)]+\): /,"")+'</div>'+(er.breakdown?'<div class="mut" style="font-size:12px">R:R 1:'+(er.breakdown.rr_ratio||0).toFixed(2)+', stop type: '+esc(er.breakdown.stop_type||"—")+'</div>':'')+'</div></div>'}).join("")+'</div><div class="mut" style="font-size:13px;margin-top:4px">These trades were automatically blocked before entry because their risk:reward ratio was below 1:2 or history-tested data showed the stop-loss makes performance worse. This saves money on bad trades.</div>';
 if(otherSkips.length)h+='<details class="card tr"><summary>Signals with no tradable contract ('+otherSkips.length+')</summary><ul>'+otherSkips.slice().reverse().map(x=>'<li>'+esc(x.date)+', '+esc(x.id)+' – '+esc(x.reason)+'</li>').join("")+'</ul></details>';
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
const SNAME={5:"Best",4:"Very good",3:"Good - tradeable",2:"Paper only",1:"Paper only"};
function relyOf(a){const sv=(a.rating||{}).stars||1,ev=String(a.evidence||"").toUpperCase();if(ev==="REJECTED"||ev==="HIGH CRASH RISK")return [false,"HIGH CRASH RISK"];if(ev==="NOT TRADABLE"||a.status==="NOT TRADABLE")return [false,"NOT TRADABLE"];if(a.testing)return [false,"PAPER ONLY"];return sv>=3?[true,"TRADEABLE"]:[false,"PAPER ONLY"]}
function cmp(x){if(x==null)return "—";const a=Math.abs(x),sg=x>0?"+":x<0?"−":"";return sg+"₹"+(a>=1e5?(a/1e5).toFixed(a>=1e6?1:2)+"L":a>=1e3?(a/1e3).toFixed(1)+"k":Math.round(a))}
const DOW=["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];function dlab(d){if(!d)return "—";const x=new Date(d+"T12:00:00");return DOW[x.getDay()]+" "+x.getDate()+" "+["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][x.getMonth()]}
let HOL=["2026-12-25"];   // replaced by the server's NSE holiday list (signals.json "holidays") - one source
function expSession(){const n=new Date(Date.now()+(330+new Date().getTimezoneOffset())*60000),ymd=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
 const ck=ymd(n)>="2026-12-07"?940:930,tr=d=>d.getDay()>0&&d.getDay()<6&&!HOL.includes(ymd(d));let d=new Date(n);
 if(!(tr(d)&&n.getHours()*60+n.getMinutes()>=ck)){do{d.setDate(d.getDate()-1)}while(!tr(d))}return ymd(d)}
function freshChip(g){const f=(g||{}).freshness;if(!f||!f.data_date)return "";if(Array.isArray((g||{}).holidays))HOL=g.holidays;const ex=expSession();
 if(f.data_date<ex)return '<span class="fresh bad" role="alert">⚠ Old data: close of '+dlab(f.data_date)+' (expected '+dlab(ex)+') - the system has not updated after the last close; do not act</span>';
 return '<span class="fresh ok" title="Signals are built on this official close; index levels, prices and open P&amp;L are live">✓ Signals: close of '+dlab(f.data_date)+'. Prices and open P&amp;L: live</span>'}
const GLOSS=[["Call (CE)","Gains when the market goes UP. / Market upar jaaye to fayda."],["Put (PE)","Gains when the market goes DOWN. / Market neeche jaaye to fayda."],["BUY an option","You pay a small amount (premium); the most you can lose is that amount. / Sirf diya hua premium hi doob sakta hai."],["SELL an option","You receive the premium now but can lose much more if the market moves against you; needs margin. / Premium milta hai, par nuksaan bahut bada ho sakta hai."],["Premium","The price of one option. / Option ki keemat."],["Strike","The price level written in the option name (e.g. NIFTY 24400 PE). / Option ka level."],["Expiry","The last day of the option. / Option ka aakhri din."],["Lot","The fixed quantity you must trade (NIFTY 65, BANKNIFTY 30). / Kam se kam itni quantity."],["Target","Price where the trade books profit. / Yahan munafa le lo."],["Stop-loss","Price where the trade exits to stop a bigger loss; a gap at the open can fill worse. / Yahan nuksaan rok do."],["India VIX","The market's fear meter: higher = bigger expected moves. / Darr ka meter."],["Paper trade","A practice trade with no real money, to test a rule. / Bina asli paise ki trade."],["TRADEABLE / PAPER ONLY / HIGH CRASH RISK","TRADEABLE: 3★+, tradable, risk inside the budget. PAPER ONLY: still being checked. HIGH CRASH RISK: passed history but one crash can wipe out years of profit - paper only."],["Closing auction (CAS)","From 3:15/3:30 PM NSE sets the official closing price in an auction; the signals use that close. / Official close auction se banta hai."]];
function openGloss(){const sh=openSheet();sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Close">✕</button><div><div class="k">Simple words</div><b class="sym">What do these words mean?</b></div></div>'+GLOSS.map(g=>'<div class="card" style="margin-top:8px"><b>'+esc(g[0])+'</b><span class="mut">'+esc(LANG==="hi"?g[1]:String(g[1]).split(" / ")[0])+'</span></div>').join("");$("#cx").onclick=closeSheet}
document.addEventListener("click",e=>{if(e.target.closest("[data-gloss]")){e.preventDefault();openGloss()}});
function trustBox(){return '<section class="trust" id="trust"><b>Only cards marked TRADEABLE (3 stars and above) are meant to be acted on.</b><div class="t2" style="font-size:14px">Everything else is paper only or high-risk - watch only. <button class="lnk2" data-gloss>What do the words mean?</button></div><details><summary class="mut">Why?</summary><div class="t2">1 and 2 star strategies are still being tested - watch them, do not act on them. A 3-5 star card marked HIGH CRASH RISK (passed history, but one crash can wipe out years of profit and no stop-loss protects it) or NOT TRADABLE is not for real money. Nothing is approved for real money yet; every number comes from history and from paper trading.</div></details></section>'}
function starBars(A){const isBad=a=>!relyOf(a)[0]&&relyOf(a)[1]!=="PAPER ONLY";const c=[5,4,3,2,1].map(x=>{const all=A.filter(a=>((a.rating||{}).stars||1)===x),vis=all.filter(a=>!isBad(a));return [x,all.length,vis.length]}),mx=Math.max(1,...c.map(x=>x[1]));
 return '<div class="sbars">'+c.map(([x,n,v])=>'<button class="sbar" data-sf="s'+x+'" style="--sc:var(--s'+x+')" aria-label="'+x+' star: '+v+' strategies - open the list"><span class="lb"><i></i>'+x+'★</span><span class="tr"><span class="fl" style="display:block;width:'+Math.round(n/mx*100)+'%"></span></span><span class="cn">'+v+(n>v?' <span class="mut" style="font-size:10px">+' +(n-v)+' risk</span>':'')+'</span></button>').join("")+'</div><div class="mut" style="font-size:13px"><b style="color:var(--s3)">'+A.filter(a=>relyOf(a)[0]).length+' tradeable.</b> Tap a bar to open those strategies.</div><details><summary class="mut">Show as a table</summary><table class="tbl"><tr><th>Rating</th><th class="n">Tradeable</th><th class="n">High risk</th><th class="n">Total</th></tr>'+[5,4,3,2,1].map(x=>{const all=A.filter(a=>((a.rating||{}).stars||1)===x),vis=all.filter(a=>!isBad(a));return '<tr><td>'+x+'★</td><td class="n">'+vis.length+'</td><td class="n">'+(all.length-vis.length)+'</td><td class="n">'+all.length+'</td></tr>'}).join("")+'</table></details>'}
function starOverview(A){const SCOL={5:'var(--s5)',4:'var(--s4)',3:'var(--s3)',2:'var(--s2)',1:'var(--s1)'};
 const SLAB={5:'Tradeable - Strongest',4:'Tradeable - Strong',3:'Tradeable - Solid',2:'Paper only',1:'Paper only'};
 let h='';
 [5,4,3,2,1].forEach(s=>{
  const grp=A.filter(a=>((a.rating||{}).stars||1)===s);if(!grp.length)return;
  const col=SCOL[s];const isBad=a=>!relyOf(a)[0]&&relyOf(a)[1]!=="PAPER ONLY";const vis=grp.filter(a=>!isBad(a)),hid=grp.length-vis.length;
  h+='<div style="margin-top:16px"><div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:'+col+'"></span><b style="font-size:15px">'+"★".repeat(s)+' <span style="color:'+col+'">'+esc(SLAB[s])+'</span></b><span class="mut" style="font-size:12px">'+vis.length+' strateg'+(vis.length===1?'y':'ies')+(hid?' <span style="color:var(--red)">+'+hid+' high risk</span>':'')+'</span></div>';
  grp.sort((a,b)=>((a.rating||{}).rank||99)-((b.rating||{}).rank||99));
  grp.forEach(a=>{
   const p=a.plan||{},r=a.rating||{};
   const tgt=p.target?String(p.target).split(' (')[0].split(' - ')[0].slice(0,50):'—';
   const stp=p.stop||'—';
   const ml=p.max_loss||'—';
   const rr=r.rr!=null?'1:'+Number(r.rr).toFixed(1):(p.rr||'—');
   const w=r.win!=null?Math.round(r.win)+'%':'—';
   const pf=r.pf!=null?(r.pf>=10?Math.round(r.pf):Number(r.pf).toFixed(1))+'×':'—';
   const side=a.family==='+0.80'?'BUY':(a.family==='SWING'?'SWING':'SELL');
   const sideCl=side==='BUY'?'background:#0a9b6b;color:#fff':(side==='SELL'?'background:#5a46d8;color:#fff':'background:#e07b00;color:#fff');
   const st=a.status==='FIRES';
   h+='<div class="go" data-go="signals?f=s'+s+'#c-'+slug(a.id)+'" tabindex="0" role="link" style="background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin-bottom:6px;border-left:3px solid '+col+'">';
   h+='<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px"><b style="font-size:13px">'+esc(a.id)+'</b><div style="display:flex;gap:4px;align-items:center"><span style="'+sideCl+';font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700">'+side+'</span>'+(st?'<span style="background:var(--gain);color:#fff;font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700">FIRING</span>':'')+'</div></div>';
   h+='<div class="mut" style="font-size:12px;margin-bottom:6px">'+esc(a.name)+'</div>';
   h+='<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:4px;font-size:12px">';
   h+='<div><span class="mut">Win</span><br><b>'+w+'</b></div>';
   h+='<div><span class="mut">R:R</span><br><b>'+esc(rr)+'</b></div>';
   h+='<div><span class="mut">PF</span><br><b>'+pf+'</b></div>';
   h+='</div>';
   h+='<div style="display:grid;grid-template-columns:1fr 1fr;gap:4px;font-size:11px;margin-top:6px;padding-top:6px;border-top:1px solid var(--line)">';
   h+='<div><span class="mut">Target</span><br>'+esc(tgt)+'</div>';
   h+='<div><span class="mut">Risk</span><br><span style="color:var(--red)">'+esc(stp)+'</span></div>';
   h+='</div>';
   if(ml!=='—')h+='<div style="font-size:11px;margin-top:4px"><span class="mut">Max loss:</span> <span style="color:var(--red)">'+esc(ml)+'</span></div>';
   h+='</div>';
  });
  h+='</div>';
 });
 return h}
function advisorySections(g){
 const RB=g.rule_book_all||[],NP=g.novel_patterns_all||[],CP=g.conditional_patterns_all||[];
 const A=g.all_strategies||[];
 const RBA=g.rule_book_active||[],NPA=g.novel_patterns_active||[],CPA=g.conditional_patterns_active||[];
 const activeIds=new Set([...RBA.map(r=>r.id),...NPA.map(r=>r.id),...CPA.map(r=>r.id)]);
 let h='';
 // Portfolio Heat
 const PH=g.portfolio_heat||{};
 h+='<h2 class="sec">Portfolio Heat</h2><section class="card"><div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><span style="font-size:20px">🌡️</span><b>Max '+(PH.max_per_direction||2)+' same-direction trades per day</b></div>';
 const dirs=PH.directions_at_limit||[];
 h+=dirs.length?'<div style="color:var(--red);font-size:13px;font-weight:600">⚠ At limit: '+esc(dirs.join(', '))+'</div>':'<div style="color:var(--gain);font-size:13px">✓ No direction at limit today</div>';
 h+='<div class="mut" style="font-size:12px;margin-top:6px">Advisory only — does not block paper trades.</div></section>';
 // Magic Filters (from strategy data — live pass/fail)
 const mfMap={};A.forEach(a=>{if(a.magic&&a.magic.rule){const fam=a.family;if(!mfMap[fam])mfMap[fam]=a.magic}});
 const mfKeys=Object.keys(mfMap);
 if(mfKeys.length){
  h+='<h2 class="sec">Magic Filters (H-67)</h2><section class="card"><div class="mut" style="margin-bottom:8px">Loss-reduction filters from 10yr data for 1-2★ strategies</div>';
  mfKeys.forEach(fam=>{
   const mf=mfMap[fam];
   h+='<div style="border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin-bottom:6px"><div style="display:flex;justify-content:space-between;align-items:center"><b style="font-size:13px">'+esc(fam)+'</b><span style="font-size:11px;padding:2px 6px;border-radius:4px;background:'+(mf.pass?'var(--gain)':'var(--red)')+';color:#fff;font-weight:700">'+(mf.pass?'PASS':'BLOCKED')+'</span></div>';
   h+='<div class="mut" style="font-size:12px;margin-top:4px">'+esc(mf.rule)+'</div>';
   if(mf.effect)h+='<div style="font-size:11px;margin-top:2px;color:var(--s3)">'+esc(mf.effect)+'</div>';
   h+='</div>';
  });
  h+='</section>';
 }
 // Rule Book (15 rules)
 if(RB.length){
  h+='<h2 class="sec">Rule Book ('+RB.length+' rules)</h2><section class="card"><div class="mut" style="margin-bottom:8px">Advisory rules from 15yr historical data — NEVER block trades</div>';
  RB.forEach(r=>{
   const active=activeIds.has(r.id);
   h+='<div style="border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin-bottom:6px;border-left:3px solid '+(active?'var(--gain)':'var(--line)')+'"><div style="display:flex;justify-content:space-between;align-items:center"><b style="font-size:13px">'+esc(r.id)+' '+esc(r.name)+'</b><span style="font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700;background:'+(active?'var(--gain);color:#fff':'color-mix(in srgb,var(--fg) 10%,transparent);color:var(--fg)')+';">'+(active?'ACTIVE':'WAITING')+'</span></div>';
   h+='<div class="mut" style="font-size:12px;margin-top:4px">'+esc(r.edge||r.rule||'')+'</div>';
   if(active){const ar=RBA.find(x=>x.id===r.id);if(ar&&ar.signal)h+='<div style="font-size:12px;margin-top:2px;color:var(--s5);font-weight:600">→ '+esc(ar.signal)+'</div>';}
   if(r.applies_to)h+='<div style="font-size:11px;margin-top:2px;display:flex;gap:4px;flex-wrap:wrap">'+r.applies_to.map(x=>'<span style="background:color-mix(in srgb,var(--fg) 8%,transparent);padding:1px 6px;border-radius:4px;font-size:10px">'+esc(x)+'</span>').join('')+'</div>';
   h+='</div>';
  });
  h+='</section>';
 }
 // Novel Patterns (7)
 if(NP.length){
  h+='<h2 class="sec">Novel Patterns ('+NP.length+')</h2><section class="card"><div class="mut" style="margin-bottom:8px">Patterns from 13yr data mining — advisory, not strategies</div>';
  NP.forEach(r=>{
   const active=activeIds.has(r.id);
   const isBuy=r.type==='BUY';
   h+='<div style="border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin-bottom:6px;border-left:3px solid '+(active?'var(--gain)':'var(--line)')+'"><div style="display:flex;justify-content:space-between;align-items:center;gap:6px"><b style="font-size:13px">'+esc(r.id)+' '+esc(r.name)+'</b><div style="display:flex;gap:4px"><span style="font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700;'+(isBuy?'background:#0a9b6b;color:#fff':'background:#5a46d8;color:#fff')+'">'+esc(r.type||'')+'</span><span style="font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700;background:'+(active?'var(--gain);color:#fff':'color-mix(in srgb,var(--fg) 10%,transparent);color:var(--fg)')+';">'+(active?'FIRING':'WAITING')+'</span></div></div>';
   h+='<div style="font-size:12px;margin-top:4px"><span class="mut">Condition:</span> '+esc(r.condition||'')+'</div>';
   h+='<div style="font-size:12px;margin-top:2px;color:var(--s3)">'+esc(r.edge||'')+'</div>';
   if(r.note)h+='<div class="mut" style="font-size:11px;margin-top:2px">'+esc(r.note)+'</div>';
   h+='</div>';
  });
  h+='</section>';
 }
 // Conditional Patterns (12)
 if(CP.length){
  const TCOL={S:'#ff6b35',A:'#4ecdc4',OPT:'#8b5cf6'};
  const TLAB={S:'S-TIER',A:'A-TIER',OPT:'OPTION SELLING'};
  h+='<h2 class="sec">Conditional Patterns ('+CP.length+')</h2><section class="card"><div class="mut" style="margin-bottom:8px">Multi-condition patterns from 17yr brute-force search — advisory</div>';
  ['S','A','OPT'].forEach(tier=>{
   const grp=CP.filter(c=>c.tier===tier);if(!grp.length)return;
   h+='<div style="display:flex;align-items:center;gap:6px;margin:10px 0 6px"><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:'+TCOL[tier]+'"></span><b style="font-size:13px;color:'+TCOL[tier]+'">'+TLAB[tier]+'</b><span class="mut" style="font-size:11px">'+grp.length+'</span></div>';
   grp.forEach(c=>{
    const active=activeIds.has(c.id);
    const isBuy=c.type==='BUY';
    h+='<div style="border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin-bottom:6px;border-left:3px solid '+TCOL[tier]+'"><div style="display:flex;justify-content:space-between;align-items:center;gap:6px"><b style="font-size:13px">'+esc(c.id)+'</b><div style="display:flex;gap:4px"><span style="font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700;'+(isBuy?'background:#0a9b6b;color:#fff':'background:#5a46d8;color:#fff')+'">'+esc(c.type||'')+'</span><span style="font-size:10px;padding:2px 6px;border-radius:4px;font-weight:700;background:'+(active?'var(--gain);color:#fff':'color-mix(in srgb,var(--fg) 10%,transparent);color:var(--fg)')+';">'+(active?'FIRING':'WAITING')+'</span></div></div>';
    h+='<div class="mut" style="font-size:12px;margin-top:4px">'+esc(c.name||'')+'</div>';
    if(c.conditions)h+='<div style="display:flex;flex-wrap:wrap;gap:3px;margin-top:4px">'+c.conditions.map(x=>'<span style="background:color-mix(in srgb,'+TCOL[tier]+' 15%,transparent);padding:2px 6px;border-radius:4px;font-size:10px">'+esc(x)+'</span>').join('')+'</div>';
    h+='<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:4px;font-size:11px;margin-top:6px"><div><span class="mut">Win</span><br><b>'+Math.round(c.win_rate||0)+'%</b></div><div><span class="mut">Avg</span><br><b>'+(c.avg_return_pct||0).toFixed(1)+'%</b></div><div><span class="mut">Trades</span><br><b>'+(c.n||0)+'</b></div></div>';
    h+='</div>';
   });
  });
  h+='</section>';
 }
 return h}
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
function erTag(t){const e=t.entry_risk;if(!e)return '';const v=e.verdict,sc=e.risk_score;if(v==="BLOCK")return '<span class="tg" style="background:var(--red-bg);color:var(--red)" title="'+esc((e.flags||[]).map(f=>f.msg).join("; "))+'">Entry BLOCKED '+sc+'/100</span>';if(v==="WARN")return '<span class="tg" style="background:var(--yel-bg);color:var(--yel)" title="'+esc((e.flags||[]).map(f=>f.msg).join("; "))+'">Entry ⚠ '+sc+'/100</span>';return '<span class="tg ok" title="R:R '+(e.breakdown||{}).rr_ratio+'">Entry ✓ '+sc+'/100</span>'}
function erLine(t){const e=t.entry_risk;if(!e)return '';const bd=e.breakdown||{};let h='<div class="pg" style="margin-top:4px"><div class="pc"><div class="k">Entry risk score</div><div class="pv '+(e.verdict==="PASS"?"g":e.verdict==="WARN"?"y":"r")+'">'+e.risk_score+'/100 '+e.verdict+'</div></div>';if(bd.rr_ratio!=null)h+='<div class="pc"><div class="k">R:R ratio</div><div class="pv '+(bd.rr_ratio>=2?"g":"r")+'">1:'+bd.rr_ratio.toFixed(2)+'</div></div>';if(bd.stop_type)h+='<div class="pc"><div class="k">Stop type</div><div class="pv">'+esc(bd.stop_type)+'</div></div>';h+='</div>';if((e.flags||[]).length)h+='<div class="mut" style="font-size:12px;margin-top:2px">'+e.flags.map(f=>'<span style="color:'+(f.severity==="BLOCK"?"var(--red)":f.severity==="WARN"?"var(--yel)":"inherit")+'">'+esc(f.msg)+'</span>').join(' · ')+'</div>';return h}
function epOk(e){return !!(e&&e.gate==="EXECUTE")}
function raTag(h,data){const RA=(data||{}).risk_assessment;if(!RA||!RA.trades)return '';const a=RA.trades[h];if(!a)return '';const v=a.verdict;if(v==="ACCEPT")return '<span class="tg ok" title="Risk '+rs(a.risk_rs)+', ratio '+(a.ratio||0).toFixed(2)+'">Risk OK</span>';if(v==="REJECT")return '<span class="tg" style="background:var(--red-bg);color:var(--red)" title="'+(a.reasons||[]).join("; ")+'">High risk '+rs(a.risk_rs)+(a.ratio!=null?', ratio '+a.ratio.toFixed(2):'')+'</span>';return '<span class="tg" style="background:var(--yel-bg);color:var(--yel)" title="'+(a.reasons||[]).join("; ")+'">Caution '+rs(a.risk_rs)+'</span>'}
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
 const rate=t=>{const a=byId[t.parent||t.id];if(!a)return String(t.id).indexOf("S-")===0?"Stock 1:2 plans (paper only)":"Other (not rated)";const r=relyOf(a);return r[0]?"Tradeable (3 stars or more)":r[1]==="PAPER ONLY"?"Paper only":(r[1]==="NOT TRADABLE"?"Not tradable":"High crash risk")};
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
 h+=tbl("By rating of the strategy",grp(rate),"Tradeable = 3 stars or more in the 20-year test. Paper only and high-risk trades are tracked on paper only.");
 h+=tbl("Counted vs not counted",grp(cnt),"Manual and rebuilt entries are kept out of the forward win rate.");
 h+=tbl("Bought vs sold",grp(side));
 h+=tbl("By expiry month",grp(t=>t.expiry?mon(t.expiry+" 12:00"):"No expiry (shares)"));
 h+=tbl("By month closed",grp((t,k)=>k==="c"?mon(t.exit.exit_time):"Still open"));
 h+='<section class="tp-c"><h2 class="tp-h">Running total of booked P&amp;L</h2><table class="tp-tbl2"><tr><td>Highest point</td><td>'+pnl(pk)+' <span class="tp-sy">('+esc(pkAt)+')</span></td></tr><tr><td>Largest fall from a high (drawdown)</td><td><b class="tp-dw">'+pnl(dd)+'</b></td></tr><tr><td>Now</td><td>'+pnl(run)+'</td></tr></table></section>';
 const MB=T.min_profit_book;if(MB)h+='<section class="tp-c"><h2 class="tp-h">With the '+rs(MB.min_rs)+' minimum-profit rule</h2><table class="tp-tbl2"><tr><th></th><th>Booked</th><th>Open</th><th>Total</th></tr><tr><td>Would execute<span class="tp-sy">probable profit '+rs(MB.min_rs)+' or more: '+MB.closed+' closed, '+MB.wins+' won, '+MB.open+' open</span></td><td class="'+pc(MB.realised_pnl_rs)+'">'+pnl(MB.realised_pnl_rs)+'</td><td class="'+pc(MB.open_pnl_rs)+'">'+pnl(MB.open_pnl_rs)+'</td><td><b class="'+((MB.realised_pnl_rs+MB.open_pnl_rs)>=0?"tp-up":"tp-dw")+'">'+pnl(MB.realised_pnl_rs+MB.open_pnl_rs)+'</b></td></tr><tr><td>Below the minimum<span class="tp-sy">paper only: '+MB.below_closed+' closed, '+MB.below_open+' open</span></td><td class="'+pc(MB.below_realised_pnl_rs)+'">'+pnl(MB.below_realised_pnl_rs)+'</td><td class="'+pc(MB.below_open_pnl_rs)+'">'+pnl(MB.below_open_pnl_rs)+'</td><td><b class="'+((MB.below_realised_pnl_rs+MB.below_open_pnl_rs)>=0?"tp-up":"tp-dw")+'">'+pnl(MB.below_realised_pnl_rs+MB.below_open_pnl_rs)+'</b></td></tr></table><div class="tp-bk"><span>'+esc(MB.note||'')+'</span></div></section>';
 const RA=P.risk_assessment||{},RAS=RA.summary||{},RAT=RA.trades||{};
 if(RAS.trades){const rt=Object.entries(RAT).filter(([,v])=>v.ratio!=null).sort((a,b)=>a[1].ratio-b[1].ratio);
  const raTbl=rt.slice(0,12).map(([h,v])=>{const t=(P.open||[]).concat(P.closed||[]).find(x=>x.hash===h);return '<tr><td>'+esc(t?t.id:"?")+' <span class="tp-sy">'+esc(v.risk_basis.split(",")[0])+'</span></td><td>'+rs(v.risk_rs)+'</td><td>'+(v.probable_profit_rs!=null?rs(v.probable_profit_rs):'—')+'</td><td class="'+(v.ratio>=0.35?'pos':'neg')+'"><b>'+v.ratio.toFixed(2)+'</b></td><td>'+(v.verdict==="ACCEPT"?'<span class="pos">OK</span>':'<span class="neg">'+esc(v.verdict)+'</span>')+'</td></tr>'}).join("");
  h+='<section class="tp-c"><h2 class="tp-h">Risk assessment (H-58/H-59)</h2><table class="tp-tbl2"><tr><td>Trades assessed</td><td>'+RAS.trades+'</td></tr><tr><td>Accept / Reject / Caution</td><td class="'+(RAS.reject?'neg':'pos')+'">'+RAS.accept+' / '+RAS.reject+' / '+RAS.caution+'</td></tr><tr><td>Total open risk<span class="tp-sy">all open trades combined</span></td><td>'+rs(RAS.total_risk_rs)+' ('+RAS.total_risk_pct+'% of capital)</td></tr><tr><td>Average profit-to-risk ratio<span class="tp-sy">minimum '+RAS.thresholds.min_ratio+'</span></td><td class="'+(RAS.avg_ratio>=0.35?'pos':'neg')+'"><b>'+(RAS.avg_ratio||0).toFixed(2)+'</b></td></tr><tr><td>Worst single-trade risk<span class="tp-sy">max '+rs(RAS.thresholds.max_risk_rs)+'</span></td><td>'+rs(RAS.max_risk_rs)+'</td></tr><tr><td>Est. total slippage<span class="tp-sy">'+(RAS.thresholds.slippage_pct||0.5)+'% per trade</span></td><td>'+rs(RAS.total_slippage_rs||0)+'</td></tr></table>'+
  (rt.length?'<details class="card tr"><summary>Per-trade risk (worst ratio first)</summary><table class="tp-tbl2"><tr><th>Trade</th><th>Risk</th><th>Prob profit</th><th>Ratio</th><th>Verdict</th></tr>'+raTbl+'</table></details>':'')+
  '<div class="tp-bk"><span>13 gates: ratio >= '+RAS.thresholds.min_ratio+', max risk '+rs(RAS.thresholds.max_risk_rs)+', sizing, concentration (max '+(RAS.thresholds.max_concentration||3)+'), DD breaker ('+(RAS.thresholds.dd_halt_pct||3)+'%25), kill switch ('+(RAS.thresholds.consec_loss_kill||3)+' losses), max '+(RAS.thresholds.max_open||8)+' open, theta, slippage, probability check. Read-only: paper trades still run. Paper only.</span></div></section>';}
 const SH=P.strategy_health||{};if(SH.strategies&&SH.strategies.length){const shRows=SH.strategies.map(s=>'<tr><td>'+esc(s.id)+'<span class="tp-sy">'+esc(s.name||"")+'</span></td><td>'+s.trades+'</td><td>'+s.wins+'/'+s.losses+'</td><td class="'+(s.win_pct>=50?'pos':'neg')+'">'+s.win_pct+'%</td><td>'+(s.history_win_pct||'—')+'%</td><td class="'+(s.drift_pp!=null&&Math.abs(s.drift_pp)>20?'neg':'')+'">'+((s.drift_pp!=null?(s.drift_pp>0?'+':'')+s.drift_pp+'pp':'—'))+'</td><td>'+pnl(s.total_pnl)+'</td><td class="'+(s.status==='DEMOTE'?'neg':s.status==='REVIEW'?'neg':'pos')+'"><b>'+esc(s.status)+'</b></td></tr>').join('');
 const calNote=(SH.calibration||{}).note||'';const calInv=(SH.calibration||{}).inverted_count||0;
 const geRows=((SH.gate_effectiveness||[]).filter(g=>g.would_reject>0).slice(0,5)).map(g=>'<tr><td>'+esc(g.gate)+'</td><td>'+g.would_reject+'</td><td class="pos">'+rs(g.saved_rs)+'</td><td class="neg">'+rs(g.missed_profit_rs)+'</td><td class="'+(g.net_value_rs>0?'pos':'neg')+'"><b>'+rs(g.net_value_rs)+'</b></td></tr>').join('');
 h+='<section class="tp-c"><h2 class="tp-h">Strategy health (H-60)</h2><table class="tp-tbl2"><tr><th>Strategy</th><th>Trades</th><th>W/L</th><th>Win%</th><th>Hist%</th><th>Drift</th><th>Net</th><th>Status</th></tr>'+shRows+'</table>'+(calInv?'<div class="tp-bk" style="color:var(--red)"><span>Probability model suspect: '+calInv+' strategies show inverted calibration (actual win rate far below claimed). '+esc(calNote)+'</span></div>':'')+(geRows?'<details class="card tr"><summary>Gate effectiveness (which gates save money)</summary><table class="tp-tbl2"><tr><th>Gate</th><th>Rejects</th><th>Saved</th><th>Missed</th><th>Net value</th></tr>'+geRows+'</table></details>':'')+'<div class="tp-bk"><span>DEMOTE = 3 consec losses, 0% win rate, or probability drift >20pp. REVIEW = heavy loss. Paper only.</span></div></section>';}
 h+='<section class="tp-c"><h2 class="tp-h">Return, with what it is measured on</h2><table class="tp-tbl2"><tr><td>Booked P&amp;L on the money the closed trades used<span class="tp-sy">'+inr(T.closed_capital_rs)+'</span></td><td><b>'+pct(bk,T.closed_capital_rs)+'</b></td></tr><tr><td>Open P&amp;L on the money the open trades use<span class="tp-sy">'+inr(T.capital_in_use_rs)+' (premium '+inr(T.invested_premium_rs)+' + margin '+inr(T.margin_blocked_rs)+')</span></td><td><b>'+pct(op,T.capital_in_use_rs)+'</b></td></tr><tr><td>Total P&amp;L on all money used, closed + open<span class="tp-sy">'+inr((T.closed_capital_rs||0)+(T.capital_in_use_rs||0))+'</span></td><td><b>'+pct(tot,(T.closed_capital_rs||0)+(T.capital_in_use_rs||0))+'</b></td></tr></table><div class="tp-bk"><span>The headline return uses the first line.</span></div></section>';
 h+='<section class="tp-c"><h2 class="tp-h">Per trade (closed)</h2><table class="tp-tbl2"><tr><td>Average win<span class="tp-sy">'+W.length+' trades</span></td><td class="pos">'+pnl(aw)+'</td></tr><tr><td>Average loss<span class="tp-sy">'+L.length+' trades</span></td><td class="neg">'+pnl(al)+'</td></tr><tr><td>Profit factor<span class="tp-sy">total won / total lost</span></td><td>'+(pf==null?"—":pf.toFixed(2))+'</td></tr><tr><td>Expectancy<span class="tp-sy">average result per closed trade</span></td><td>'+pnl(ex)+'</td></tr></table><div class="tp-bk"><span>'+C.length+' closed trades is far too few to judge a strategy; about 30 per strategy are needed.</span></div></section>';
 h+='<section class="tp-c"><h2 class="tp-h">Costs</h2><table class="tp-tbl2"><tr><td>Booked before costs</td><td>'+pnl(bk+cost)+'</td></tr><tr><td>Costs on closed trades<span class="tp-sy">Rs 200 per trade, Rs 400 per spread</span></td><td class="neg">'+pnl(-cost)+'</td></tr><tr><td><b>Booked after costs</b></td><td><b>'+pnl(bk)+'</b></td></tr><tr><td>Costs already inside the open P&amp;L</td><td class="neg">'+pnl(-costO)+'</td></tr></table></section>';
 const ow=O.filter(o=>o.why);if(ow.length)h+='<section class="tp-c"><h2 class="tp-h">Why each open option moved</h2><table class="tp-tbl2"><tr><th>Trade</th><th>Market</th><th>Time</th><th>Volatility</th></tr>'+ow.map(o=>'<tr><td>'+esc(o.id)+'</td><td class="'+pc(o.why.move_rs)+'">'+pnl(o.why.move_rs)+'</td><td class="'+pc(o.why.time_rs)+'">'+pnl(o.why.time_rs)+'</td><td class="'+pc(o.why.iv_rs)+'">'+pnl(o.why.iv_rs)+'</td></tr>').join("")+'</table><div class="tp-bk"><span>Approximate Black-Scholes split, before the Rs 200 cost. Spreads and shares are not split.</span></div></section>';
 return h+'<div class="mut" style="font-size:12px">Paper money only; no order reaches a broker.</div></div>'}
function openBreak(){const sh=openSheet();sh.innerHTML=tpBreak(window._TPP||{},((S.signals||{}).all_strategies)||[]);$("#cx").onclick=closeSheet}
async function psychGuard(){
 const pg=await api("/api/psych");if(!pg||pg.fear_greed==null)return "";
 const s=pg.fear_greed,z=pg.zone||"",w=pg.warnings||[],d=pg.details||{};
 const col=s<=20?"var(--loss)":s<=40?"#FF9800":s<=60?"var(--muted)":s<=80?"#4CAF50":"var(--gain)";
 const lbl=z.replace(/_/g," ").replace(/\b\w/g,c=>c.toUpperCase());
 const gaugeW=240,gh=24,gr=gh/2,cx=gaugeW/2,cy=gh+10,r=gaugeW/2-10;
 const ang=Math.PI+s/100*Math.PI,ax=cx+r*Math.cos(ang),ay=cy+r*Math.sin(ang);
 const svg='<svg viewBox="0 0 '+gaugeW+' '+(gh+22)+'" style="max-width:280px;margin:0 auto;display:block" aria-label="Fear-Greed gauge: '+s+'">'+
  '<defs><linearGradient id="fgg" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="var(--loss)"/><stop offset="25%" stop-color="#FF9800"/><stop offset="50%" stop-color="var(--muted)"/><stop offset="75%" stop-color="#4CAF50"/><stop offset="100%" stop-color="var(--gain)"/></linearGradient></defs>'+
  '<path d="M10 '+cy+' A'+r+' '+r+' 0 0 1 '+(gaugeW-10)+' '+cy+'" fill="none" stroke="url(#fgg)" stroke-width="'+gh+'" stroke-linecap="round"/>'+
  '<circle cx="'+ax.toFixed(1)+'" cy="'+ay.toFixed(1)+'" r="8" fill="'+col+'" stroke="var(--surface)" stroke-width="3"/>'+
  '<text x="10" y="'+(cy+gh+4)+'" fill="var(--muted)" font-size="11" font-family="var(--font)">Fear</text>'+
  '<text x="'+(gaugeW-10)+'" y="'+(cy+gh+4)+'" fill="var(--muted)" font-size="11" font-family="var(--font)" text-anchor="end">Greed</text></svg>';
 let h='<details class="card" style="border-left:4px solid '+col+'"><summary style="cursor:pointer;display:flex;align-items:center;gap:10px;min-height:44px"><b style="flex:1">Psychology Guard</b><span style="font-weight:700;font-size:20px;color:'+col+'">'+s+'</span><span class="mut" style="font-size:13px">'+lbl+'</span></summary>';
 h+='<div style="padding:8px 0">'+svg+'</div>';
 h+='<div class="sm3" style="margin:8px 0"><div class="strip"><div class="num stripN">'+esc(d.vix||"—")+'</div><div class="mut">VIX</div></div><div class="strip"><div class="num stripN">'+(d.momentum_20d_pct!=null?d.momentum_20d_pct+"%":"—")+'</div><div class="mut">20d momentum</div></div><div class="strip"><div class="num stripN">'+(d.realised_vol_20d||"—")+'</div><div class="mut">vol 20d</div></div></div>';
 if(w.length){h+='<div style="display:grid;gap:6px;margin-top:8px">';w.forEach(x=>{const ic=x.severity==="warning"?ICW:'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></svg>';h+='<div style="display:flex;gap:8px;align-items:flex-start;background:'+(x.severity==="warning"?"#2E1714":"var(--bg)")+';border-radius:12px;padding:10px 12px;font-size:13px"><span style="flex:none;margin-top:1px;color:'+(x.severity==="warning"?"var(--loss)":"var(--muted)")+'">'+ic+'</span><div><b>'+esc(x.title)+'</b><div class="mut">'+esc(x.detail)+'</div>'+(x.action?'<div style="margin-top:4px;font-weight:600;color:var(--amber)">'+esc(x.action)+'</div>':'')+'</div></div>'});h+='</div>'}
 const tr=pg.trade_risk||[];if(tr.length){h+='<div style="margin-top:10px"><b style="font-size:13px">Per-trade risk rules</b><table style="width:100%;font-size:12px;margin-top:4px;border-collapse:collapse"><tr style="color:var(--muted)"><th style="text-align:left;padding:4px">Trade</th><th style="text-align:left;padding:4px">Stop</th><th style="text-align:right;padding:4px">P&amp;L</th><th style="text-align:right;padding:4px">Max loss</th></tr>';tr.forEach(t=>{const pn=t.current_pnl_rs||0;const mx=t.max_loss_rs||0;const breach=pn<0&&Math.abs(pn)>mx;h+='<tr style="border-top:1px solid var(--border)"><td style="padding:4px;font-weight:600">'+esc(t.id)+'</td><td style="padding:4px;font-size:11px;color:var(--muted)">'+esc(t.stop||"hold to expiry")+'</td><td style="padding:4px;text-align:right" class="'+pc(pn)+'">'+pnl(pn)+'</td><td style="padding:4px;text-align:right;color:'+(breach?"var(--loss)":"var(--muted)")+'">'+inr(mx)+'</td></tr>'});h+='</table></div>'}
 h+='<div class="mut" style="margin-top:8px;font-size:12px">Display only: does not affect paper trading or signals. Research basis: H-50, H-64, H-65, H-66.</div></details>';
 return h}
async function homeTab(){const g=S.signals||{},A=g.all_strategies||[],P=(await api("/api/paper"))||{},T=P.totals||{};
 const rd=(P.reports||[]).filter(x=>/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(x)&&new Date(x+"T12:00:00").getDay()%6!==0&&!HOL.includes(x)).slice(-1)[0];let RP=null;if(rd){try{RP=await api("/api/report?d="+encodeURIComponent(rd))}catch(e){RP=null}}
 const fires=A.filter(a=>a.status==="FIRES"),fT=fires.filter(a=>relyOf(a)[0]),M=(g.market_meter||{}).NIFTY||{};
 const todo=fT.length?'<b>'+fT.length+' tradeable strateg'+(fT.length===1?"y":"ies")+' signalled today</b><span class="mut">Contract, target and stop are on the Trade tab. Place orders after the official close, around 3:40 pm.</span>':(fires.length?'<b>Today: '+esc(fires.map(a=>a.id).join(", "))+'</b><span class="mut">Testing or high-risk strategies only. Tracked on paper; nothing to place.</span>':'<b>No signal today</b><span class="mut">Nothing to place. Most days look like this.</span>');
 const tot=(T.realised_pnl_rs||0)+(T.open_pnl_rs||0);
 let h=tpDash(P,T,A,fires,tot,g);
 const alts=(P.alerts||[]).filter(a=>a.severity!=='info');if(alts.length){h+='<section class="card" style="border-left:3px solid '+(alts[0].severity==='critical'?'var(--red)':'var(--yel)')+';padding:10px 12px"><div style="font-weight:600;font-size:14px;margin-bottom:4px">'+(alts.filter(a=>a.severity==='critical').length?'<span style="color:var(--red)">'+alts.filter(a=>a.severity==='critical').length+' critical</span>':'')+(alts.filter(a=>a.severity==='warning').length?' <span style="color:var(--yel)">'+alts.filter(a=>a.severity==='warning').length+' warning</span>':'')+'</div>'+alts.slice(0,4).map(a=>'<div style="font-size:13px;margin:3px 0;color:'+(a.severity==='critical'?'var(--red)':'var(--fg)')+'"><b>'+esc(a.title)+'</b> <span class="mut">'+esc(a.action)+'</span></div>').join('')+(alts.length>4?'<div class="mut" style="font-size:12px">+' +(alts.length-4)+' more in the breakdown</div>':'')+'</section>';}
 h+='<section class="todo go" data-go="signals?f=now" tabindex="0" role="link">'+todo+'</section>'+sumCard(RP,T);
 h+=await psychGuard();
 h+='<h2 class="sec">Index and stock trades</h2>'+segTables(P);
 h+='<h2 class="sec">Booked P&amp;L over time</h2><section class="card">'+pnlLine(P)+'<div class="mut" style="font-size:13px">Capital in use now: '+inr(T.capital_in_use_rs)+'. Tap a point to see that trade.</div></section>';
 const sb=stratBars(P);if(sb)h+='<h2 class="sec">P&amp;L by strategy</h2><section class="card">'+sb+'</section>';
 h+=meterBox(g.market_meter);
 h+='<h2 class="sec">Strategies by rating</h2><section class="card">'+starBars(A)+'</section>';
 h+='<section class="card" style="padding-bottom:4px">'+starOverview(A)+'</section>';
 h+=advisorySections(g);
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
 h+=freshChip(g)+trustBox()+casBanner()+meterBox(g.market_meter)+fearBox(g.fear_premium);
 const _isBad=a=>!relyOf(a)[0]&&relyOf(a)[1]!=="PAPER ONLY";
 h+='<div class="chips" id="chips"><span class="chipbg" id="chipbg" aria-hidden="true"></span>'+FAM.map(f=>{const n=f[0]==="all"?A.length:f[0]==="now"?fires:f[0].startsWith("s")?A.filter(a=>(a.rating||{}).stars===+f[0].slice(1)&&!_isBad(a)).length:A.filter(a=>a.family===f[0]).length;return '<button class="chip'+(flt===f[0]?" on":"")+'" data-f="'+f[0]+'">'+f[1]+' <span>'+n+'</span></button>'}).join("")+'</div>';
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
 "No signal":"कोई सिग्नल नहीं","SIGNAL TODAY":"आज सिग्नल","Signal (provisional)":"सिग्नल (अस्थायी)","Not tradable":"ट्रेड नहीं हो सकता",
 "✓ TRADEABLE":"✓ ट्रेड योग्य","PAPER ONLY":"सिर्फ़ पेपर","⚠ HIGH CRASH RISK":"⚠ बड़ा क्रैश जोखिम","⚠ NOT TRADABLE":"⚠ ट्रेड नहीं हो सकता",
 "More: rating, today, full plan & proof":"और जानकारी: रेटिंग, आज, पूरा प्लान, सबूत","Full truth":"पूरा सच","Show as a table":"टेबल में देखें","Why?":"क्यों?","What do the words mean?":"इन शब्दों का मतलब?",
 "✅ Only act on TRADEABLE cards (3★ and above).":"✅ सिर्फ़ TRADEABLE कार्ड पर भरोसा करें (3★ और ऊपर)।",
 "Rest are paper only or high-risk - just watch.":"बाकी सब पेपर या बहुत जोखिम वाले हैं - सिर्फ़ देखें।",
 "No strategy fires today. / Aaj koi signal nahi.":"आज कोई सिग्नल नहीं।","Nothing to do - kuch mat kijiye. That is normal: good strategies are rare.":"कुछ मत कीजिए। यह सामान्य है: अच्छी रणनीतियाँ कभी-कभी ही आती हैं।",
 "Tradeable signals today":"आज के ट्रेड योग्य सिग्नल","paper P&L (booked)":"पेपर मुनाफ़ा/नुकसान (बुक)","Paper trading, since start":"पेपर ट्रेडिंग, शुरू से","booked":"बुक","profit / loss":"मुनाफ़ा / नुकसान",
 "tap for closed trades":"बंद ट्रेड देखें","open trades":"खुली ट्रेड","closed":"बंद","won, rule trades":"जीते, नियम वाली ट्रेड","being watched":"नज़र में","approved for real money":"असली पैसे के लिए मंज़ूर",
 "Today":"आज","strategies":"रणनीतियाँ","strategy":"रणनीति","firing now":"अभी सिग्नल","none right now":"अभी कोई नहीं","tap to see":"देखने के लिए दबाएँ",
 "Not investment advice.":"निवेश सलाह नहीं।","Terms":"शर्तें","Privacy":"गोपनीयता","Contact":"संपर्क",
 "Open":"खुली","Closed":"बंद","Void":"रद्द","Explain each index":"हर इंडेक्स समझें","Index":"इंडेक्स","Futures (real)":"फ्यूचर्स (असली)","Auction jump pts":"ऑक्शन उछाल (अंक)",
 "WAITING":"कोई सिग्नल नहीं","NOT TRADABLE":"ट्रेड नहीं हो सकता","FIRES":"आज सिग्नल","TOO FEW TRADES":"कम ट्रेड","NEEDS CONDITION":"शर्त चाहिए","HIGH CRASH RISK":"बड़ा क्रैश जोखिम",
 "Waits for":"शर्त पूरी","condition":"होने का इंतज़ार","Market filter":"बाज़ार फ़िल्टर","Min profit":"कम से कम मुनाफ़ा","Entry risk":"एंट्री जोखिम","Portfolio heat":"पोर्टफोलियो भार","Crash risk:":"क्रैश जोखिम:","paper only":"सिर्फ़ पेपर","Audit failed:":"ऑडिट फ़ेल (Audit failed):",
 "Only paper-only or high-risk strategies fire today.":"आज सिर्फ़ पेपर या जोखिम वाली रणनीतियों का सिग्नल है।","Watch them in Paper. Nothing to do.":"पेपर में देखें। कुछ मत कीजिए।",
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
async function ord(i){const s=window._L[i];if(s.status!=="FIRES"){alert2("Condition not met today - order locked");return}const sa=((S.signals||{}).all_strategies||[]).find(a=>a.id===s.id);if(sa&&!relyOf(sa)[0]&&relyOf(sa)[1]!=="PAPER ONLY"){alert2("Passed history, but the crash risk is too high for real money - paper tracking only");return}if(!epOk(s.exp_profit)){alert2(!s.exp_profit||s.exp_profit.rs==null?'Probable profit not known - not executed under the minimum-profit rule (paper tracking continues)':'Probable profit '+rs(s.exp_profit.rs)+' per lot is below the '+rs(((S.signals||{}).min_profit_rs)||1400)+' minimum - not executed (paper tracking continues)');return}if(casLockC(s.symbol)){alert2(casLockC(s.symbol));return}const sh=openSheet();let lots=1;const live=!!(S.relay&&S.settings.mode==="LIVE");const B=s.side==="BUY";
 sh.innerHTML='<div class="shd"><button class="x" id="cx" aria-label="Cancel">✕</button><div><div class="k">'+(B?"BUY":"SELL")+', '+esc(s.family)+'</div><b class="sym">'+esc(s.symbol)+'</b></div></div>'+
 '<div class="today">'+esc(s.prob||"")+(s.evidence?', <span class="ev '+(EVC[s.evidence]||"gry")+'">'+esc(s.evidence)+'</span>':'')+'</div>'+
 (s.evidence==="REJECTED"||s.evidence==="HIGH CRASH RISK"?'<div class="err"><b>HIGH CRASH RISK - paper only</b>: passed history, but the risk is beyond your ₹25,000 risk budget (or the edge is not proven). Orders are blocked; read Full plan first.</div>':'')+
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

// Push notification registration
async function initPush(){
  if(!("serviceWorker" in navigator)||!("PushManager" in window))return;
  try{
    const reg=await navigator.serviceWorker.register("/sw.js");
    const vapid=await api("/api/push/vapid");
    if(!vapid.publicKey)return;
    let sub=await reg.pushManager.getSubscription();
    if(!sub){
      const k=Uint8Array.from(atob(vapid.publicKey.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0));
      sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:k});
      await api("/api/push/subscribe",sub.toJSON());
    }
  }catch(e){console.log("Push init:",e)}
}
initPush();
</script>`;
