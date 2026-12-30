# Lucent/Aether to Midnight: changes

## Branding
- Bot name "Midnight Carry Bot", short code `ACB` to `MCB`, assistant "Midnight Assistant", bio, logs, user agents, class name.
- Bot messages, slash command descriptions, transcript DM, update banner, changelog, AI and card-designer texts.
- "Aether Loyalists", "Aether tag" and similar server texts now say Midnight.
- Chest collection "Aether" is now "Midnight" (`assets/chest/items.json`, `utils/sets.py`, `utils/chest.py`, `cogs/chest.py`). This changes one choice of `/chest sets`.
- Claim command `aetherontop` is now `midnightontop`; the Christmas role looked up by name is now `Midnight's Christmas 2026`.
- Dashboard title, sidebar, login page, portal, previews, placeholders, browser storage keys and login cookies.
- Folder `lucent dashboard/lucent-admin` is now `midnight dashboard/midnight-admin`.

## Artwork
- `public/logo.png`, `public/favicon.png`, `logo-original.png`: Midnight logo.
- `public/lucent_luffy_banner.png` replaced by `public/midnight_banner.png`. As before, no page shows it.
- New `assets/emojis/logo.png`: small version of the logo, uploaded as the emoji `midnight`. Vouch cards, transcripts and update banners use it too.

## Database and configuration
- New `PRISMA_DATABASE_URL`; `SUPABASE_DB_URL` still works. Same `asyncpg` library, same tables.
- Default schema, storage bucket and local database file name: `midnight`.
- `main.py` stops with a clear message if the database string is pooled or not a plain Postgres string.
- `SETUP-KEYS.txt`: `TUNNEL_ENABLED=true` (blank switched the dashboard tunnel off), missing variables added, optional ones listed as comments.

## New files
- `CHANGES.md`, a rewritten `SETUP.md`, and `.gitignore` (keeps `.env` out of GitHub).
- `tools/clear_old_global_commands.py`: optional, never runs by itself.

## Kept on purpose
- Table names, API routes, colours, layout, dependency versions.
- Internal names nobody sees: `X-Aether-Proxy` and `X-Lucent-Proxy` headers, the `aether_guardians` set ID, the ticket-link signing label, and the old `lucent` cookie and storage names that the original upgrade code reads.
- Dictionary words such as "translucent" in `assets/words.txt`.

## Checks
- All 43 tests pass. All 28 modules load, and the dashboard API starts.
- Slash commands compared with the original: 137 commands and subcommands in both. Only four descriptions and the one chest choice differ.
- An empty local PostgreSQL 16 gets 63 tables with the same columns as the original. A second start works.
- Dashboard, Item Rush and the Pages functions build.
- Not tested: real Discord, Prisma Postgres, Wispbyte, Cloudflare, Gemini or Supabase.

## Still to do by hand
See `SETUP.md`: `.env` values, Discord intents and redirect, new Prisma database, Wispbyte upload, Cloudflare KV, token and Pages settings, and the optional Item Rush activity.
