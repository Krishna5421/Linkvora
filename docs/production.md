# Linkvora — production runbook

Stack: **Django + Supabase PostgreSQL + Brevo + Vercel**. This document covers
what is already implemented, what only needs credentials or DNS, and the exact
steps to deploy. No credential is committed, logged or sent to the browser.

| Area | Current status | Required action |
| --- | --- | --- |
| Supabase PostgreSQL | **Configured** — pooled `DATABASE_URL`, TLS, `DISABLE_SERVER_SIDE_CURSORS`, health checks, all migrations | Paste the pooled URI (port 6543), run `migrate` |
| Demo data | **Removed from the product** — no fixtures, seeds or static statistics; optional local data is never loaded on deploy | Nothing; production starts empty |
| Real data | **Configured** — every dashboard, analytics, QR, folder, campaign, bio and notification view reads the database | Nothing |
| Ownership isolation | **Enforced and tested** — `apps/core/tests_isolation.py` | Run `python manage.py test` |
| Brevo email | **Configured** — single Brevo API transport, 9 HTML/text templates, one retry for 429/5xx, masked logging | Verify a sender, set `BREVO_API_KEY` |
| Domain / HTTPS | **Configured in code** — `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, HTTPS redirect, HSTS, secure cookies | Add the domain in Vercel, set env values |
| Vercel serverless | **Configured** — `vercel.json` (functions pinned to `hnd1`, Tokyo), `api/index.py`, WhiteNoise, 30 s limit, runtime static fallback | Run `collectstatic`, set env variables, deploy |
| Health check | **Configured** — `/healthz/` with DB, cache, email and release state | Point any monitor at it (optional token) |

Deliberately **not** included: Cloudflare/Turnstile, Sentry, UptimeRobot, Neon,
Cloudinary and any payment provider.

---

## 1. Database — Supabase PostgreSQL

Django keeps using its ORM; only the connection settings change.

1. Create the project at <https://supabase.com>. Save the database password.
2. **Project settings → Database → Connection string → Connection pooling**
   (port `6543`, session/transaction pooler). This is the URI for serverless.
3. Put it in `DATABASE_URL`. `DB_SSL_REQUIRE=True` adds `sslmode=require`.
4. `DB_CONN_MAX_AGE=0` on Vercel. Serverless functions freeze between requests,
   so a persistent connection cannot be reused; the Supabase pooler holds the
   real connections. Locally `60` is fine.

   **Production cannot fall back to SQLite.** When `VERCEL` is set and either
   `DATABASE_URL` is empty or `USE_LOCAL_DB=True`, `config/settings.py` raises
   `RuntimeError: Vercel requires DATABASE_URL ... Refusing to start on an
   ephemeral SQLite database.` The deployment fails visibly instead of writing
   data to a read-only instance disk. Locally, `USE_LOCAL_DB=True` still works.
5. `settings.py` sets `DISABLE_SERVER_SIDE_CURSORS = True` automatically when
   `DATABASE_URL` exists — required by pgbouncer transaction mode. Querysets
   still work identically.
6. Run migrations once against the production database:

   ```bash
   DATABASE_URL="postgresql://..." DB_SSL_REQUIRE=True python manage.py migrate
   ```

7. Enable **daily backups / PITR** and copy the pooler host into Supabase's
   network restrictions if you use them. Keep `sslmode=require`.

With no `DATABASE_URL`, local development uses `db.sqlite3`. There is no second
production database.

### Connection failures

The app degrades instead of crashing on page loads: `/healthz/` returns HTTP 503
with `"database": "unavailable"`, and the Django error handlers render the styled
500 page. Fix the URI/host first; the log line is
`Health check database failure`.

---

## 2. Demo data policy

* No fixture files, seed commands or `RunPython` data migrations exist. Deploying
  never inserts records.
* No dashboard number, chart, QR record, notification or campaign is hardcoded:
  `apps/links/views.py`, `apps/analytics/services.py`, `apps/qrcodes/views.py`,
  `apps/folders`, `apps/campaigns`, `apps/biopages` and `apps/notifications` all
  query the ORM scoped to `request.user`.
* Empty accounts get explicit empty states with actions (see
  `templates/dashboard/overview.html` and the chart "no data" panels).
* The landing page's product mock is a decorative CSS wireframe marked
  `aria-hidden` and "Preview — you're seeing Linkvora's own UI, not sample data";
  it contains no fake statistics.
* If you ever want local demo records, create them with your own script against
  your local SQLite database. Nothing in the repository or deployment loads them.

---

## 3. Ownership isolation

Every user-owned queryset is filtered by the authenticated user:

| Resource | Scope |
| --- | --- |
| Links | `ShortLink.objects.filter(owner=request.user)` / `get_object_or_404(..., owner=request.user)` |
| Analytics | `ClickEvent.objects.filter(link__owner=request.user)`; CSV export re-checks `link=alias, owner=user` |
| Folders / campaigns | `owner=request.user` on list, patch and delete; deletes move links to Unfiled |
| QR codes | `_can_access()` checks `qr.owner_id == user.pk` or the server-side guest session |
| Bio pages | `page__owner=request.user`; the public page renders only that page's links |
| API keys / webhooks | `user=request.user` on every detail, revoke, delivery and retry call |
| Notifications | `user=request.user` on list, read and delete |
| Link relations | folder/campaign ids are re-validated against the owner, so a link can never be filed into someone else's folder |

Guest links remain owned by the `GuestSession` (server-side session key + random
token); ids supplied by the browser are never trusted.

`python manage.py test apps.core.tests_isolation` returns 404 for every attempt
to read, edit or delete another account's link, click, folder, campaign, QR,
API key, webhook, notification and bio link, and asserts the dashboard counts
only the signed-in account.

---

## 4. Email — Brevo

`apps/core/mailer.py` is the single outbound path:

* **Transport**: Brevo transactional API (`BREVO_API_KEY`, stdlib `urllib`) in
  production; Django's console backend locally. There is no SMTP configuration.
* **Templates**: `templates/emails/` — table-based, inline CSS, 600 px cap,
  mobile media query, preheader, HTML + plain text for every message.
* **Retries**: exactly one retry for temporary failures (408/425/429/5xx,
  DNS/TLS/timeouts) with a 250 ms pause; permanent 4xx failures stop at once.
  Total worst case per message is ~10 s so a web request is never held open.
* **Message IDs**: the Brevo `messageId` is logged on acceptance. Acceptance is
  not delivery — Brevo reports the final SMTP outcome in its transactional log.
* **Logging**: masked recipient plus provider status, never the body or the key.
  Delivery errors never raise into a sign-up, reset or redirect.

| Workflow | Trigger | Template |
| --- | --- | --- |
| Welcome | after registration | `welcome` |
| Email verification | sign-up, resend, email change | `verify` |
| Password reset | Django reset form via the mailer | `password_reset` |
| Password change confirmation | security settings | `password_changed` |
| New sign-in alert | sign-in from a different IP | `login_alert` |
| Account deletion | after the row is deleted | `account_deleted` |
| Abuse report | report form → `SUPPORT_EMAIL` | `report` |
| Account notifications | expiry, campaign, security | `notification` |
| Email preference change | preferences page, when the email toggle changes | `notification_preferences` |

### Brevo setup

1. **Senders, Domains & Dedicated IPs → Domains** → add your sending domain.
2. Publish the DNS records Brevo shows:

   | Type | Host | Value |
   | --- | --- | --- |
   | TXT | `@` | `v=spf1 include:spf.brevo.com ~all` |
   | TXT/CNAME | `brevo1._domainkey` … | values from Brevo's DKIM page |
   | TXT | `_dmarc` | `v=DMARC1; p=none; rua=mailto:dmarc@your-domain; adkim=r; aspf=r; pct=100` |

   Keep exactly one SPF record per domain — merge Brevo's include into an
   existing record instead of adding a second one. Raise DMARC to
   `p=quarantine` after a clean week, then `p=reject`.
3. **SMTP & API → API keys → Create a new API key** (transactional scope).
4. Set `BREVO_API_KEY`, `BREVO_SENDER_EMAIL` (must be the verified sender),
   `BREVO_SENDER_NAME`, `EMAIL_REPLY_TO`, `SUPPORT_EMAIL`. `DEFAULT_FROM_EMAIL`
   and the abuse-report inbox are derived from these in `config/settings.py`.
   The older `EMAIL_SENDER_ADDRESS` / `EMAIL_SENDER_NAME` names are still read
   when the `BREVO_SENDER_*` names are empty, so an existing deployment keeps
   working without a rename.
5. Verify: `/healthz/` returns `"email": "configured"`, and a password reset
   arrives from the verified sender.

**No custom domain?** You can ship without one. In Brevo open
**Senders, Domains & Dedicated IPs → Senders → Add a sender**, enter the exact
address in `EMAIL_SENDER_ADDRESS` (a Gmail address you own works), and click the
verification link Brevo emails to it. Brevo then sends through its own relay
domain on your behalf. Until that sender is verified, the API still *accepts*
the message (it returns a `messageId`) but delivery is blocked — which is the
usual cause of "Brevo says 201 but nothing arrives". Add a domain later to send
from `no-reply@your-domain` with SPF/DKIM alignment.

---

## 5. Vercel deployment

### Files already prepared

* `vercel.json` — builds `api/index.py` with `@vercel/python`, 30 s max duration,
  1 GB memory, bundles `staticfiles/`, `templates/` and `static/`, routes every
  path to the WSGI app, and sets `"regions": ["hnd1"]` so functions run in
  Tokyo next to the Supabase database.
* `api/index.py` — WSGI entrypoint named `app`; if `staticfiles/` was not
  uploaded it collects assets once per instance into `/tmp` (Vercel's only
  writable path) so `{% static %}` never breaks.
* `.vercelignore` — keeps `.venv`, `db.sqlite3`, `.env`, attachments and audit
  screenshots out of the upload.
* WhiteNoise middleware serves compressed static assets with long cache headers.

### Steps

1. Push the repository to GitHub (only when you choose to) and import it at
   <https://vercel.com/new>, or run `vercel` from the project root.
2. Framework preset: **Other**. Leave build/install commands empty — the Python
   builder installs `requirements.txt`.
3. Collect static assets before the first deploy (the directory is bundled, so
   this is what WhiteNoise serves):

   ```bash
   DEBUG=False SECRET_KEY=build-only python manage.py collectstatic --noinput
   ```

   The runtime fallback covers a forgotten step, at the cost of a slower cold
   start on each instance.
4. Add every variable from `.env.example` under **Settings → Environment
   Variables** (Production and Preview). Set `SITE_URL` to the real domain, and
   `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` to that domain and
   `*.vercel.app` while testing.
5. Deploy. Then run migrations from your machine against the Supabase URI (step
   1.6) — Vercel build commands do not run Django management commands.
6. Create the first admin:

   ```bash
   DATABASE_URL="postgresql://..." python manage.py createsuperuser
   ```

7. Add the custom domain in Vercel → Domains, point DNS, wait for the
   certificate, then update `SITE_URL`, `CANONICAL_URL`, `ALLOWED_HOSTS` and
   `CSRF_TRUSTED_ORIGINS` to the final origin and redeploy.
8. Open the site: `/healthz/` must return 200 with `"database": "ok"`, CSS must
   load (WhiteNoise), and `manage.py check --deploy` should be clean with
   `DEBUG=False`.

### Function region (Tokyo / `hnd1`)

Vercel Functions default to `iad1` (Washington, D.C.). The Supabase project is
in `ap-northeast-1` (Tokyo), so every query paid a cross-Pacific round trip.

* `vercel.json` now contains `"regions": ["hnd1"]`, the Vercel code for
  `ap-northeast-1` (Tokyo).
* Hobby plans may select **any single region**; multiple regions need Pro or
  Enterprise, so one region is the correct setting here.
* The `regions` field in `vercel.json` **overrides** *Project Settings →
  Functions → Function Region*: when the file sets a region, the dashboard
  setting is ignored. No dashboard change is needed. Setting Tokyo in the
  dashboard is still useful as a fallback if the field is ever removed.
* Verify after deploy: the response header `x-vercel-id` contains the region
  that ran the function, for example `hnd1::abcde-1760000000000-1234`.
  The function log shows the same value.
* Static assets are served from the CDN in every region and are unaffected.

### Serverless limits and what was done about them

| Concern | Handling |
| --- | --- |
| Cold starts | Lazy imports, one aggregate per dashboard section, compressed static assets; runtime static collection only when needed |
| 30 s limit | Redirects do one insert plus one update; QR rendering is in-process (no network); email uses a 10 s timeout and never blocks the response on failure |
| Background work | Click webhooks run in a daemon thread after the response (`dispatch_event(background=True)`). Vercel can freeze the function as soon as the response is sent, so the POST may not finish. The delivery row is now written **before** the thread starts, so an unfinished attempt stays in the delivery history with a “Queued for delivery” note and can be retried from the developers page. Link create, update and delete webhooks stay synchronous. There is no cron worker — expiry notifications are generated lazily by `ensure_expiry_notifications()` on dashboard views. |
| File uploads | Linkvora accepts no user uploads (no avatars). `MEDIA` is intentionally unconfigured, so no writable disk is needed. QR PNG/SVG downloads are generated in memory. |
| Sessions | Database-backed sessions in Supabase — works across instances. Signed-in sessions survive deploys. |
| Rate limiting | `LocMemCache` per instance by default. Set `REDIS_URL` for shared limits across instances (optional; limits are still enforced per instance without it). |
| Static files | WhiteNoise, bundled by `vercel.json`; see step 3 and the `/tmp` fallback. |
| CSRF / HTTPS | `SECURE_PROXY_SSL_HEADER`, `CSRF_TRUSTED_ORIGINS`, secure cookies, HSTS. |
| Long-running jobs | None exist. Webhook retries are manual or immediate; analytics aggregates are query-time. |

If webhook fan-out ever needs guaranteed delivery under serverless freezing, the
least disruptive fix is a scheduled Vercel Cron hitting a token-protected
management endpoint that drains a `WebhookDelivery` queue — no architecture
change, and not needed at current volumes.

---

## 6. Environment variables

Copy `.env.example`. Required in production:

| Variable | Required | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | yes | Django signing; the app refuses `DEBUG=False` without it |
| `DEBUG` | yes | `False` |
| `ALLOWED_HOSTS` | yes | Comma-separated hostnames (`linkvora.app,.vercel.app`) |
| `SITE_URL` | yes | Public origin for short links, emails and canonical tags |
| `CANONICAL_URL` | optional | Defaults to `SITE_URL` |
| `CSRF_TRUSTED_ORIGINS` | yes | `https://your-domain,https://*.vercel.app` |
| `DATABASE_URL` | yes | Supabase pooled URI (port 6543) |
| `DB_SSL_REQUIRE` | yes | `True` |
| `DB_CONN_MAX_AGE` | yes | `0` on Vercel (default is already 0 when `VERCEL=1`) |
| `BREVO_API_KEY` | yes for email | Server-side transactional key |
| `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME` | yes | Verified sender address and display name (`EMAIL_SENDER_ADDRESS` / `EMAIL_SENDER_NAME` are still honoured as fallbacks) |
| `EMAIL_REPLY_TO`, `SUPPORT_EMAIL` | recommended | Reply handling and the abuse-report inbox |
| `USE_LOCAL_DB` | local only | `True` runs local development on SQLite instead of the pooler |
| `REDIS_URL` | optional | Shared cache for rate limits |
| `HEALTH_CHECK_TOKEN` | optional | Enables `?token=` detail on `/healthz/` |
| `RELEASE` | optional | Defaults to `VERCEL_GIT_COMMIT_SHA` |
| `RATE_LIMIT_*`, `RATE_WINDOW_SECONDS` | optional | Abuse limits |
| `ANALYTICS_RETENTION_DAYS` | optional | Retention policy value |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `LOG_LEVEL` | optional | Hardening |
| `STATIC_ROOT` | optional | Override collected-asset directory |

Never commit `.env`. `.gitignore` and `.vercelignore` both exclude it.

---

## 7. Health check

`GET /healthz/` → JSON:

```json
{"status":"ok","service":"linkvora","time":"…","release":"…",
 "database":"ok","cache":"ok","email":"configured"}
```

* HTTP 503 when the database is unreachable (`status: degraded`).
* Add `?token=$HEALTH_CHECK_TOKEN` to include `detail` with `debug`,
  `email_delivery`, `database_engine`, `release` and `allowed_hosts`.
* Without a token the detail block is never returned.
