# Master prompt: combine my 4 sites into one

> How to use: start a NEW Claude project. Upload this file first, then upload:
> 1. `HTI_HANDOVER.pdf` + `HTI_CODE_BUNDLE.md` (site 1, Harsh Trading Intelligence)
> 2. The `worker.js` (or Pages code) of each other site, copied from the Cloudflare dashboard
>    (Workers & Pages -> the site -> Edit code -> copy all). Name them `SITE2_worker.js`, `SITE3_worker.js` ...
> 3. The PDF that describes the 4th site.
>
> Then paste the prompt below as your first message and fill in the [brackets].

---

## The prompt (copy from here)

You are a senior full-stack engineer. I own 4 separate websites and I want ONE combined website. An earlier attempt failed because of a GitHub error and the automatic deploy never ran, so this time we work step by step and we deploy straight to Cloudflare (GitHub is only a backup copy, never the deploy path).

### The 4 sites
| # | Name | What it does | Source I uploaded | Where it runs today |
|---|---|---|---|---|
| 1 | Harsh Trading Intelligence (HTI) | Paper-trading desk for Indian index/stock options: strategy signals, paper P&L, order journal, broker tracking (Upstox, Kotak) | `HTI_HANDOVER.pdf`, `HTI_CODE_BUNDLE.md` | Cloudflare Worker `hti` + KV namespace `HTI`, fed by a Python system |
| 2 | [name] | [one line] | `SITE2_worker.js` | [Cloudflare Worker / Pages name, URL] |
| 3 | [name] | [one line] | `SITE3_worker.js` | [...] |
| 4 | [name] | [one line] | `[file].pdf` (description only, no code) | [...] |

### What "combined" means for me
- One URL and one login (one PIN), with a home page that links to every part.
- Each old site becomes a section with its own path: `/hti`, `/[site2]`, `/[site3]`, `/[site4]`.
- One look: light theme, English only, mobile first (360 px wide phone, no sideways scroll).
- Nothing is lost: every page, feature, number and text of each site must still exist after the merge. Moving or relabelling is fine; deleting is not.
- [anything else you want: shared navigation bar, one dashboard that shows the key number of each site, ...]

### Hard rules (do not break)
1. **Never put secrets in code or chat.** API keys, PINs, tokens, MPIN, TOTP: they stay as Cloudflare secrets (`env.NAME`). List the names each site needs; I will set the values myself in the dashboard.
2. **Do not change HTI's trading logic.** HTI is paper trading only; nothing is approved for real money. Keep all its order blocks exactly as they are (PIN, "condition met today", minimum probable profit Rs 1,400, high-crash-risk block, CAS time lock). HTI's KV keys (`signals`, `paper`, `state`, `dashboard`, `report_*`) are written by its Python cloud runs; the merged site must read them with the SAME names and must never write them.
3. **Keep data separate.** Each site keeps its own KV namespace binding (e.g. `KV_HTI`, `KV_SITE2`) or, if one namespace is shared, every key gets a prefix (`site2:...`). No site may overwrite another site's keys.
4. **No content removal**, no silent behaviour change. If two sites conflict (same route, same key, same function name), stop and show me the conflict with options.
5. **One change at a time, tested before the next.** After every step: syntax check (`node --check`), a local run (`wrangler dev`), and a phone-width screenshot or a list of routes that return 200.
6. HTI's `worker.js` builds the app HTML inside a JavaScript template literal: do not add `${` or single backslashes inside that block.

### How to work (in this order; wait for my OK after steps 1 and 2)
1. **Inventory.** For every site list: routes, pages, KV keys read/written, secrets used, external APIs called, cron triggers, and size. Then a **conflict table** (routes, keys, function names, CSS class names, global variables).
2. **Architecture proposal.** Recommend ONE of these and say why, with trade-offs:
   - A. One Worker with a small router that imports each site as a module (`/hti/*` -> hti.fetch, ...). Simplest to run, one deploy.
   - B. Keep 4 Workers and put one "gateway" Worker in front (Service Bindings) that does login + routing. Safest: each site stays untouched and can be rolled back alone.
   - C. Cloudflare Pages with Functions. Only if most of the content is static.
   I lean to **B first** (lowest risk), moving to A later only if you show it is worth it.
3. **Build the shell**: home page, shared login (one PIN, HMAC-signed cookie, 5 wrong tries = 15-minute lock), shared nav bar, routing. Test.
4. **Add the sites one by one** (HTI first, then 2, 3, 4). After each: all its old routes still work under the new path, data shows, no JS errors.
5. **Deploy** with `wrangler deploy` (give me the exact `wrangler.toml` with bindings and routes, and the exact commands). Keep the old Workers running until I confirm the new one; give me a rollback command.
6. **Backup to GitHub** only after the deploy works. If git push fails, give me the error and the fix (usually: wrong remote, missing token/permission, file > 100 MB, or a protected branch), but do not block the deploy on it.

### What I want back from you
- Short answers in Hinglish for explanations; code and file names in English.
- Full files, not fragments, for anything I must paste.
- At the end: a checklist of every route of every old site and whether it works in the new site.

---

## Why GitHub/automatic deploy failed before (likely causes to check first)
- Cloudflare's GitHub integration needs the Cloudflare GitHub App installed on that repo; without it the build never starts.
- A Worker with KV/secrets needs `wrangler.toml` bindings; Git builds fail if the file is missing or names do not match.
- Files over 100 MB, or `node_modules` committed, make the push fail.
- Pushing to a protected branch, or a token without `repo` permission, gives "permission denied / 403".
Deploying with `wrangler deploy` from your computer avoids all of these.
