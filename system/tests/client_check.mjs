// Renders the logged-in app page from phone_app/worker.js with a mock KV and syntax-checks the browser script inside it.
// (node --check on worker.js cannot see errors inside the HTML template string - found 6-Dec-2026.)
import fs from "fs"; import path from "path"; import { fileURLToPath, pathToFileURL } from "url"; import { execFileSync } from "child_process"; import os from "os";
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, "../../phone_app/worker.js");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "hti-")); fs.copyFileSync(src, path.join(tmp, "worker.mjs"));
const W = (await import(pathToFileURL(path.join(tmp, "worker.mjs")).href)).default;
const store = {}; const env = { APP_PIN: "123456", KV: { get: async (k, t) => store[k] ?? null, put: async (k, v) => { store[k] = v }, delete: async k => { delete store[k] } } };
const r1 = await W.fetch(new Request("http://x/pin", { method: "POST", body: new URLSearchParams({ pin: "123456" }) }), env, {});
const ck = (r1.headers.get("set-cookie") || "").split(";")[0];
const html = await (await W.fetch(new Request("http://x/", { headers: { cookie: ck } }), env, {})).text();
const m = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x => x[1]).sort((a, b) => b.length - a.length)[0];
if (!m) { console.error("no script found"); process.exit(1) }
fs.writeFileSync(path.join(tmp, "client.js"), m);
try { execFileSync(process.execPath, ["--check", path.join(tmp, "client.js")], { stdio: "pipe" }); console.log("client script OK", m.length) }
catch (e) { console.error(String(e.stderr).slice(0, 600)); process.exit(1) }
