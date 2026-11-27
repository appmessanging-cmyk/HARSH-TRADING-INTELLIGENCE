# Harsh_Trading_Intelligence phone app
Live at https://hti.harshti.workers.dev (Cloudflare Worker `hti`, KV namespace `HTI`).
- Signals: `cloud_run.sh` uploads `system/output/signals.json` to KV key `signals` every hourly cloud run.
- Orders: Upstox OAuth login once a day; orders go to `https://api-hft.upstox.com/v2/order/place` as LIMIT, product D. Default mode PAPER (nothing sent).
- Secrets (owner sets in Cloudflare dashboard, never in code): APP_PIN, UPSTOX_API_KEY, UPSTOX_API_SECRET.
- Upstox developer app redirect URL: https://hti.harshti.workers.dev/upstox/callback
- Deploy: `./phone_app/deploy.sh` (needs the Cloudflare API credential).
