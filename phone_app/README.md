# Harsh_Trading_Intelligence phone app
Live at https://hti.harshti.workers.dev (Cloudflare Worker `hti`, KV namespace `HTI`).
- Signals: `cloud_run.sh` uploads `system/output/signals.json` to KV key `signals` every hourly cloud run.
- Orders: the app never sends orders (SEBI static-IP rule since 1-Apr-2026). It shows the order, copies it, and keeps a journal (paper / placed by you).
- Tracking: Upstox (daily OAuth login, read-only order book and history) and Kotak Neo (daily TOTP + MPIN; mis.kotaksecurities.com tradeApiLogin/tradeApiValidate, then {baseUrl}/quick/user/orders and /quick/order/history).
- Secrets (owner sets in Cloudflare dashboard, never in code): APP_PIN (required); UPSTOX_API_KEY, UPSTOX_API_SECRET; KOTAK_CONSUMER_KEY, KOTAK_MOBILE, KOTAK_UCC.
- Upstox developer app redirect URL: https://hti.harshti.workers.dev/upstox/callback
- Deploy: `./phone_app/deploy.sh` (needs the Cloudflare API credential).
