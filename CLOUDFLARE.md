# Los Intocables FC · Cloudflare Premium

## What this branch does
- Deploys the Vite/React website to Cloudflare Pages, with a new responsive homepage and player carousel.
- Keeps all existing match, roster, lineup, Season Reveal, Media Hub, video and Twitch components.
- Sends the existing API and authentication routes to the fixed Render origin via a Pages Function. Existing database records are not deleted or transferred.
- Public match/roster/competition requests use cached public responses and the verified repository archive if the origin is asleep or unavailable. The frontend identifies saved match data. The bundled roster is the original 16-player fallback, NOT a verified current roster. Live account functions and Twitch still depend on Render.
- No paid Cloudflare products are required for this stage; free-tier quotas apply. No guaranteed uptime or automatic live data during origin outages.

## Deploy using the Cloudflare dashboard
1. Open Workers & Pages > Create > Pages > Connect to Git. Authorize GitHub and select WEB1.
2. Select production branch `cloudflare-premium`. Project name `losintocablesfc` (subject to availability).
3. Framework preset: Vite (or React/Vite). Build command: `npm run build`. Build output directory: `dist`. Root directory: leave blank (repository root). Set NODE_VERSION to 22 if needed.
4. Save and deploy. Cloudflare will build the functions directory automatically and route only the URLs listed in public/_routes.json.
5. Check the URL Cloudflare assigns (usually project-name.pages.dev). Test /api/edge/status, /api/matches/detailed, /api/competitions, /api/roster and login/admin; compare with the current Render instance.
6. Keep the existing Render service alive as the origin. Do not delete it or its database. Secrets stay in Render.

## Optional D1 cache (recommended)
In Cloudflare > D1, create a free database called intocables-public. Open its console and execute cloudflare/schema.sql. In the Pages project settings > Bindings, add a D1 database binding named CLUB_DB, selecting that database. Redeploy. Check /api/edge/status for persistent_cache: true. This stores public JSON snapshots across locations, not the accounts database. Cache entries refresh on demand and are not guaranteed to be current.

## Local testing
`npm install` then `npm run build`. Run `npx wrangler pages dev dist` for the Cloudflare gateway. The origin is deliberately fixed to https://los-intocables.onrender.com. /api/edge/status reports the hybrid mode.
Test protected routes on a real HTTPS deployment; secure cookies may behave differently on local HTTP.
Never put access tokens, passwords, or Twitch secrets in Git or frontend variables.

## Second stage: retire Render
This is not yet a full server migration. To retire Render safely, export and validate the SQLite matches, users (password hashes only), roster and manual league assignments; move them to a private D1 database; port FastAPI routes and secure sessions, plus the FC27/competition importer to scheduled execution; configure Twitch secrets; and verify all flows against the original. Existing account sessions will need to be recreated on the new domain. The local browser lineup settings are origin-specific and will not automatically follow to the new domain. Keep a backup and do not cut over until checks pass.
