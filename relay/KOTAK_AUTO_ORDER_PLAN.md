# Plan: automatic closing-time option orders in Kotak Neo (static-IP server)
Written 2-Dec-2026. Status: PLAN ONLY - nothing is approved for real money (IMPLEMENTATION_DECISIONS.md). Auto-orders stay OFF until you switch them on.

## Why a server is needed
- SEBI retail-algo rules (from 1-Apr-2026): broker order APIs accept orders only from a whitelisted static IP, and the API session must be
  created from that same IP (Kotak Neo static-IP page). Cloudflare (our phone app) and the cloud runs have no fixed IP.
- Kotak limits for retail API: up to 10 orders/second, 10,000/day; market orders are not allowed for retail algo orders -> LIMIT only.

## What it will do (every market day)
1. Morning (any time 9:00 AM-3:00 PM): you open the phone app -> Settings -> "Kotak login" -> type TOTP + MPIN. The app sends them over
   HTTPS (signed) to the server, which creates the Kotak session from the static IP. MPIN is never stored; the session lives in memory for
   that day only. If you forget, no auto order happens and you get an alert.
2. Close: right after the official close (3:31 PM now; 3:41 PM from 7-Dec-2026) the server reads the day's signals from the app.
   For each strategy that FIRES and that you put on the auto list:
   - places a LIMIT BUY/SELL at the live ask/bid (+ max 1% buffer) for your set lots;
   - if not filled by 3:38 PM (3:43 PM from 7-Dec) it cancels it - never chases the price;
   - after the fill it places the stop-loss (SL-LIMIT) and target (LIMIT) orders; when one fills, it cancels the other.
   Stock options are never sent during the closing auction (CAS lock).
3. Every order and fill goes to the hash-chained ledger and the daily audit report; the phone shows it in the Orders tab.

## Safety switches (all in the app)
- OFF by default; LIVE needs PIN + typing LIVE.  - Auto list: only the strategies you tick.
- Max lots per order, max orders per day, max money per day (premium + margin, using the margin calculator).
- One-tap KILL switch: cancels all open HTI orders and stops auto-orders.  - Dry-run mode: sends nothing, logs what it would have sent.

## Steps
| # | Who | What | Time |
|---|-----|------|------|
| 1 | You | Buy AWS Lightsail Mumbai, Ubuntu 24.04, smallest plan (about USD 5, ~Rs 450/month), attach a static IP (free while attached), open HTTPS 443 | 10 min |
| 2 | You | Kotak Neo -> Trade API: create API app (consumer key), register the static IP as PRIMARY | 10 min |
| 3 | You | Upstox developer app: add the same static IP (for live quotes/orders via Upstox too) | 5 min |
| 4 | Claude | Extend relay/relay.py: Kotak login/session, LIMIT order, cancel, SL/target legs, scheduled closing job, dry-run, kill switch; tests with a mock Kotak | 1 session |
| 5 | You | One paste in the server's browser SSH (install.sh) -> it prints RELAY_URL / RELAY_KEY; add them as Cloudflare secrets (dashboard, not chat) | 10 min |
| 6 | Both | 2 weeks DRY-RUN: server logs what it would send at 3:31; we compare with the paper trades | 2 weeks |
| 7 | You | First live test: 1 lot, far-away limit price, then cancel. Then decide strategy by strategy | your call |

## Costs and risks
- About Rs 450-1,000 a month for the server. Kotak API itself: check current charges on your account.
- Risks: missed fills (limit not reached), server down at 3:31 PM (you get an alert; place it by hand), wrong contract (the server only
  sends the exact contract the card shows, and refuses if the strategy is not FIRES), Kotak session expired (alert).
- Credentials: never pasted in chat. Secrets go to Cloudflare / the server via their own screens.
