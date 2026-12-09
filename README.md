<!--
  Linkvora — GitHub README
  Visual language: deep navy, electric blue, violet.
  All motion is GitHub-compatible (animated SVG services, Mermaid diagram).
  No JavaScript, no inline CSS, no iframe.
-->

<div align="center">

<img src="static/img/icon-512.png" width="112" alt="Linkvora logo" />

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:05070F,45:0B1224,75:3B2A8C,100:6D28D9&height=200&section=header&text=Linkvora&fontSize=72&fontColor=E8EBFF&fontAlignY=42&animation=fadeIn" width="100%" alt="Linkvora" />

<img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=20&pause=1400&color=8FA2FF&center=true&vCenter=true&width=760&height=60&lines=Long+Links.+Short+Stories.;URL+shortening+with+analytics+and+QR+codes.;Django+6.1+%2B+Supabase+PostgreSQL+%2B+Vercel" width="760" alt="Long Links. Short Stories." />

<a href="#what-is-implemented"><img src="https://img.shields.io/badge/Features-0B1224?style=for-the-badge&labelColor=05070F" alt="Features" /></a>
<a href="#architecture"><img src="https://img.shields.io/badge/Architecture-0B1224?style=for-the-badge&labelColor=05070F" alt="Architecture" /></a>
<a href="#local-setup"><img src="https://img.shields.io/badge/Quick_start-0B1224?style=for-the-badge&labelColor=05070F" alt="Quick start" /></a>
<a href="#api-quick-reference"><img src="https://img.shields.io/badge/API-0B1224?style=for-the-badge&labelColor=05070F" alt="API" /></a>
<a href="#deploying-to-vercel--supabase"><img src="https://img.shields.io/badge/Deploy-0B1224?style=for-the-badge&labelColor=05070F" alt="Deploy" /></a>

<br />

<img src="https://img.shields.io/badge/Django_6.1-0B1224?style=for-the-badge&logo=django&logoColor=8FA2FF" alt="Django 6.1" />
<img src="https://img.shields.io/badge/DRF_3.18-0B1224?style=for-the-badge&logo=django&logoColor=8FA2FF" alt="Django REST Framework 3.18" />
<img src="https://img.shields.io/badge/Supabase_PostgreSQL-0B1224?style=for-the-badge&logo=supabase&logoColor=3ECF8E" alt="Supabase PostgreSQL" />
<img src="https://img.shields.io/badge/Vercel_hnd1-0B1224?style=for-the-badge&logo=vercel&logoColor=FFFFFF" alt="Vercel hnd1" />
<img src="https://img.shields.io/badge/Brevo_Email-0B1224?style=for-the-badge&logo=brevo&logoColor=0B996E" alt="Brevo email" />
<img src="https://img.shields.io/badge/Python_3.12+-0B1224?style=for-the-badge&logo=python&logoColor=FFD43B" alt="Python 3.12+" />

</div>

Linkvora is a full-stack URL shortening and link management platform built with Django, Django REST Framework, Django templates and vanilla JavaScript. It shortens links without an account, adds analytics, QR codes, folders, campaigns, UTM building, link-in-bio pages, an API and webhooks on top.

> **No React, no Next.js, no payment code, no geographic analytics.**

<details>
<summary><b>Table of contents</b></summary>

<br />

- [What is implemented](#what-is-implemented)
- [Stack](#stack)
- [Architecture](#architecture)
- [Local setup](#local-setup)
- [Environment variables](#environment-variables)
- [API quick reference](#api-quick-reference)
- [Deploying to Vercel + Supabase](#deploying-to-vercel--supabase)
- [Project layout](#project-layout)
- [Accessibility and motion](#accessibility-and-motion)

</details>

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:05070F,35:4C6FFF,70:8B5CF6,100:05070F" width="100%" alt="" />

## What is implemented

<div align="center">
<img src="https://readme-typing-svg.demolab.com?font=Inter&weight=500&size=17&pause=1600&color=9AA8D8&center=true&vCenter=true&width=720&height=45&lines=Twelve+Django+apps+under+one+settings+module.;Templates,+vanilla+JS+and+a+DRF+JSON+API.;No+React.+No+Next.js." width="720" alt="Feature summary" />
</div>

<table>
<tr>
<td valign="top" width="50%">
<b>URL shortening</b><br />
Shorten a link without an account. Random or custom aliases with live availability checks.
</td>
<td valign="top" width="50%">
<b>Link management</b><br />
Expiration, password protection, disabled and archived states, filters and five sort orders.
</td>
</tr>
<tr>
<td valign="top">
<b>Authentication</b><br />
Register, log in with email or username, verify the email and reset the password.
</td>
<td valign="top">
<b>Dashboard</b><br />
Real aggregates, range-filtered charts, top links, recent activity and expiring links.
</td>
</tr>
<tr>
<td valign="top">
<b>Analytics</b><br />
Click trends, devices, browsers, referrers, hourly distribution and CSV export.
</td>
<td valign="top">
<b>QR codes</b><br />
Colours, size, error correction, live preview, saved codes and PNG/SVG download.
</td>
</tr>
<tr>
<td valign="top">
<b>Folders and campaigns</b><br />
Folders keep links on rename or delete. Campaigns add dates, status and performance.
</td>
<td valign="top">
<b>UTM builder</b><br />
Compose campaign URLs, keep existing query parameters and shorten in one step.
</td>
</tr>
<tr>
<td valign="top">
<b>Link-in-Bio</b><br />
Themes, button styles, ordering, per-link click counts and a live iframe preview.
</td>
<td valign="top">
<b>Developer API</b><br />
Hashed keys shown once, revocable, with request counters.
</td>
</tr>
<tr>
<td valign="top">
<b>Webhooks</b><br />
HMAC-SHA256 signatures, delivery history, test sends and manual retries.
</td>
<td valign="top">
<b>Notifications</b><br />
Unread state, mark-all-read, delete and preference controls.
</td>
</tr>
<tr>
<td valign="top">
<b>Email system</b><br />
Brevo transactional API for verification, welcome, reset, alerts and preferences.
</td>
<td valign="top">
<b>Security</b><br />
Reserved aliases, hashed passwords and keys, salted visitor hashes, SSRF checks, rate limits and a cross-account isolation suite.
</td>
</tr>
</table>

### Public site

- Landing page with a working shorten form (guest, no account), animated hero, scroll reveals, features, FAQ, security section and footer.
- Free tools page: shortener, QR generator with live preview and PNG/SVG download, UTM builder.
- About, privacy, terms, contact and abuse-report pages.
- Polished 400/403/404/405/429/500 pages with theme support.
- Signature lightning theme transition (SVG bolt + diagonal wipe via GSAP), with instant fallback for reduced motion or if GSAP fails to load.

### Links

- Random or custom aliases with live availability checks, reserved-name blocking and friendly duplicate errors.
- Expiration (410 after expiry), password protection (hashed, session unlock), disabled and archived states.
- Redirect engine that records device, browser, OS, referrer and a salted, non-reversible visitor hash. Bots are recorded but excluded from counts.
- Desktop table and mobile cards, debounced search, status/folder/campaign/date filters, five sort orders, pagination, copy, open, edit, QR, analytics, duplicate, archive and delete-with-undo.

### Accounts and guest migration

- Registration, login with email or username, logout, password reset (Django's audited flow), email verification when email is configured.
- Guest links are migrated to a new account using the server-side guest session — never client-supplied ids.
- Profile, preferences (theme, animations, notification toggles) and security (password, active sessions, permanent account deletion).

### Workspace

- Dashboard with real aggregates (no fabricated numbers), range-filtered charts, top links, recent activity and expiring links.
- Analytics overview and per-link analytics: click trends, devices, browsers, referrers, hourly distribution, top links, CSV export, estimated unique visitors and a documented bot filter.
- Folders (rename/delete keeps links), campaigns (dates, status, performance comparison).
- QR studio: colours, size, error correction, live preview, saved codes, rename, delete, PNG/SVG download.
- Link-in-bio editor with themes, button styles, ordering, per-link click counts and a live iframe preview.
- Notifications centre with unread state, mark-all-read, delete and preference controls.
- API keys (hashed, shown once, revocable, request counters), webhook endpoints with HMAC-SHA256 signatures, delivery history, test sends and manual retries.
- Custom staff-only admin panel: users, links, abuse reports, domains, API usage, activity and audit log. Django admin is also configured.

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:8B5CF6,30:4C6FFF,65:1E2A78,100:05070F" width="100%" alt="" />

## Stack

<div align="center">
<img src="https://skillicons.dev/icons?i=django,py,postgres,vercel,js,html,css,git" alt="Django, Python, PostgreSQL, Vercel, JavaScript, HTML, CSS, Git" />
</div>

| Layer | Choice |
| --- | --- |
| Backend | Django 6.1, Django REST Framework 3.18 |
| Frontend | Django templates, HTML5, CSS3, vanilla ES6+, Chart.js, Lucide |
| Animation | GSAP + ScrollTrigger, Three.js on the landing hero, CSS transitions |
| QR | `segno` (pure Python, PNG + SVG) |
| Database | PostgreSQL (Supabase) in production, SQLite locally |
| Static | WhiteNoise + `collectstatic` |
| Deploy | Vercel Python function + Supabase Postgres |

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:05070F,35:4C6FFF,70:8B5CF6,100:05070F" width="100%" alt="" />

## Architecture

Every request enters one WSGI entry point on Vercel. `config/urls.py` routes it to a page view or to the DRF JSON API. The apps talk to Supabase PostgreSQL and to Brevo. No worker, no queue and no extra service is required.

```mermaid
flowchart LR
    subgraph C["Browser"]
        direction TB
        T["Django templates"]
        J["Vanilla JS · Chart.js · GSAP"]
    end

    subgraph V["Vercel · hnd1 (Tokyo)"]
        direction TB
        E["api/index.py<br/>WSGI entrypoint"]
        S["WhiteNoise<br/>collected static"]
    end

    subgraph D["Django 6.1 application"]
        direction TB
        R["config/urls.py<br/>router + redirect catch-all"]
        A["Page views · DRF JSON API"]
        P["core · accounts · links · analytics · qrcodes<br/>folders · campaigns · utm · biopages<br/>developers · notifications"]
        R --> A --> P
    end

    subgraph X["Managed services"]
        direction TB
        DB[("Supabase PostgreSQL<br/>pooler :6543")]
        M["Brevo transactional API"]
        K["Cache · LocMem or optional Redis"]
    end

    T --> E
    J --> E
    E --> R
    S -.->|serves| T
    P --> DB
    P --> M
    P --> K

    classDef edge fill:#0B1224,stroke:#4C6FFF,stroke-width:1.5px,color:#E8EBFF
    classDef store fill:#141B3A,stroke:#6D28D9,stroke-width:1.5px,color:#E8EBFF
    class E,S,R,A,P edge
    class DB,M,K store
```

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:8B5CF6,30:4C6FFF,65:1E2A78,100:05070F" width="100%" alt="" />

## Local setup

```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash; use .venv/bin/activate on macOS/Linux
pip install -r requirements.txt

cp .env.example .env                 # then edit values
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

Open <http://127.0.0.1:8000>.

With no `DATABASE_URL`, Linkvora uses SQLite (`db.sqlite3`) so the project runs immediately. With `DEBUG=False` a real `SECRET_KEY` is required — the app refuses to boot with the development placeholder.

Email: set `BREVO_API_KEY` (plus `BREVO_SENDER_EMAIL` / `BREVO_SENDER_NAME`) to send through the Brevo transactional API. Without a key, messages are rendered and printed by Django's console backend, and the UI says email is not configured instead of pretending it sent something.

Local development runs on SQLite even when `DATABASE_URL` is set: `USE_LOCAL_DB=True` in `.env` skips the remote pooler, which otherwise adds ~130 ms per query (and ~830 ms per new connection) to every page.

### Tests

```bash
python manage.py test
```

The suite covers registration, guest link migration, login, password reset, preferences, guest and authenticated shortening, unsafe URL rejection, duplicate aliases, API-key auth and revocation, archive/restore, duplicate, redirects, bot filtering, expiry, disabled/archived links, password gates, analytics aggregates, CSV export ownership, QR access control and ownership, folders, campaigns, webhook SSRF validation, rate limiting, email delivery, the health endpoint, and a dedicated cross-account isolation suite (`apps/core/tests_isolation.py`) that tries every resource with another user's id.

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:05070F,35:4C6FFF,70:8B5CF6,100:05070F" width="100%" alt="" />

## Environment variables

See `.env.example`. The important ones:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Required, long random string in production |
| `DEBUG` | `False` in production |
| `ALLOWED_HOSTS` | Comma-separated hostnames |
| `SITE_URL` | Public origin used for absolute short links |
| `DATABASE_URL` | Supabase PostgreSQL URI (use the pooled 6543 URI on Vercel) |
| `CSRF_TRUSTED_ORIGINS` | Origins allowed to post |
| `REDIS_URL` | Optional shared cache for rate limits |
| `BREVO_API_KEY` | Brevo transactional email (the only production transport) |
| `BREVO_SENDER_EMAIL`, `BREVO_SENDER_NAME`, `EMAIL_REPLY_TO`, `SUPPORT_EMAIL` | Sender identity; the address must be verified in Brevo. `EMAIL_SENDER_ADDRESS` / `EMAIL_SENDER_NAME` are still read as fallbacks |
| `CANONICAL_URL` | Optional override for canonical URLs (defaults to `SITE_URL`) |
| `HEALTH_CHECK_TOKEN` | Optional detailed `/healthz/` output for uptime monitors |
| `DB_SSL_REQUIRE`, `DB_CONN_MAX_AGE` | PostgreSQL TLS and connection reuse (0 on serverless) |
| `RATE_LIMIT_*`, `RATE_WINDOW_SECONDS` | Abuse limits |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `LOG_LEVEL` | Production hardening |

> **Never commit a real `.env`.**

### Production integrations

Email (Brevo) and Supabase PostgreSQL are wired through environment variables, and the project ships Vercel serverless configuration (`vercel.json`, `api/index.py`). See [`docs/production.md`](docs/production.md) for the runbook: Supabase pooling and migrations, Brevo DNS records (SPF/DKIM/DMARC), Vercel environment variables, static asset collection, the demo-data policy, isolation verification and the `/healthz/` contract.

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:8B5CF6,30:4C6FFF,65:1E2A78,100:05070F" width="100%" alt="" />

## API quick reference

<div align="center">
<img src="https://readme-typing-svg.demolab.com?font=Inter&weight=500&size=17&pause=1600&color=9AA8D8&center=true&vCenter=true&width=720&height=45&lines=One+envelope+for+every+JSON+response.;Session+cookies+or+Bearer+API+keys." width="720" alt="API summary" />
</div>

All JSON responses use one envelope: `{ "success": bool, "message": "...", "data": ..., "errors": {...}, "code": "..." }`.

```bash
# Create a link (session or API key)
curl -X POST http://127.0.0.1:8000/api/links/ \
  -H "Authorization: Bearer lv_live_..." \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com/launch","alias":"launch"}'

# List your links (session only)
curl "http://127.0.0.1:8000/api/links/?status=active&sort=clicks_desc"

# Analytics
curl "http://127.0.0.1:8000/api/analytics/overview/?range=30d" -H "Authorization: Bearer lv_live_..."
```

| Resource | Endpoints |
| --- | --- |
| Links | `/api/links/<id>/` (GET/PATCH/DELETE) · `/api/links/<id>/restore/` · `/api/links/<id>/duplicate/` · `/api/links/availability/` |
| QR | `/api/qr/` · `/api/qr/preview/` |
| Folders | `/api/folders/` |
| Campaigns | `/api/campaigns/` |
| Link-in-Bio | `/api/bio/` |
| Notifications | `/api/notifications/` |
| Developer | `/api/keys/` · `/api/webhooks/` · `/api/webhooks/<id>/deliveries/` · `/api/webhook-deliveries/<id>/retry/` |
| Accounts | `/api/accounts/preferences/` |

Full documentation lives at `/developers/docs/` inside the app.

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:05070F,35:4C6FFF,70:8B5CF6,100:05070F" width="100%" alt="" />

## Deploying to Vercel + Supabase

1. Create a Supabase project and copy the **pooled** connection string (port 6543) into `DATABASE_URL`. Set `DB_SSL_REQUIRE=True`.
2. Set `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS` (include `.vercel.app` and your domain), `SITE_URL`, `CSRF_TRUSTED_ORIGINS`.
3. Run migrations from a machine with the production env: `python manage.py migrate`.
4. Collect static files before deploying: `python manage.py collectstatic --noinput`. `vercel.json` includes `staticfiles/**` and `templates/**` for the Python function; WhiteNoise serves them.
5. Deploy with the Vercel CLI (`vercel --prod`). The `api/index.py` entrypoint exports the WSGI app; routes send everything to it. `vercel.json` sets `"regions": ["hnd1"]` (Tokyo) to match the Supabase region; confirm Project Settings → Functions → Function Region also shows Tokyo.
6. Check `/healthz/` — it returns `{"status":"ok","database":"ok"}` or HTTP 503 if the DB is unreachable.

### Honest serverless limitations

- **Static files:** because `staticfiles/` is generated and gitignored, a Git-integration deploy does not run `collectstatic`. Use a CLI deploy after collecting, add a build step, or commit the collected assets. The included `vercel.json` targets the CLI workflow.
- **Webhooks on clicks:** click webhooks run in a short-lived daemon thread so a redirect is never delayed. On serverless this thread may be frozen after the response; send-when-possible is best-effort. All other events (create/update/delete) are delivered synchronously and can be retried from the UI. No Celery/Redis worker is required or assumed.
- **Rate limiting:** cache-backed. Without `REDIS_URL`, limits are per warm instance, not global.
- **Expiry notifications:** generated lazily when the dashboard or notification page loads — no scheduled worker.
- **Email:** only functional when `BREVO_API_KEY` is set; otherwise the UI states it is not configured. Brevo's API accepts a message before SMTP delivery is attempted, so an accepted message is not proof of delivery — check the Brevo transactional log.
- **Unique visitors:** an estimate from distinct salted hashes (IP + user agent), described as such in the UI. Bot filtering is heuristic and imperfect.
- **Django on Vercel:** `@vercel/python` accepts WSGI apps, but pin a Python runtime compatible with Django 6 (3.12+). If the runtime is older, deploy on a container host instead; nothing else in the code assumes Vercel.
- **No geographic analytics** is implemented or collected, by design.

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:8B5CF6,30:4C6FFF,65:1E2A78,100:05070F" width="100%" alt="" />

## Project layout

```
config/            settings, urls, wsgi/asgi
apps/
  core/            landing, tools, health, errors, guest sessions, rate limits, admin panel
  accounts/        custom user, auth, profile, preferences, security
  links/           model, API, redirect engine, dashboard and link pages
  analytics/       click events, aggregations, CSV export
  qrcodes/         segno helpers, API, QR studio
  folders/         folders
  campaigns/       campaigns
  utm/             UTM builder page
  biopages/        public bio pages and editor
  developers/      API keys, webhook services, docs
  notifications/   in-app notifications and preferences
templates/         base, landing, accounts, dashboard, links, analytics, tools, settings, developers, adminpanel, errors
static/css         base tokens, landing, app shell, components
static/js          core, landing, hero-scene, charts, dashboard, links, analytics, qr, utm, bio, developers, settings
```

<img src="https://capsule-render.vercel.app/api?type=rect&height=3&color=0:05070F,35:4C6FFF,70:8B5CF6,100:05070F" width="100%" alt="" />

## Accessibility and motion

- Skip link, visible focus states, labelled controls, ARIA on tabs, modals and the sidebar drawer.
- Escape closes modals, dropdowns and the mobile drawer; focus returns to the trigger.
- `prefers-reduced-motion` disables reveals, counters, chart animation and the lightning wipe.
- Animations use transform/opacity, 3D is lazy and capped on mobile, and every feature works if GSAP or Three.js fails to load.

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:6D28D9,55:1E2A78,100:05070F&height=110&section=footer" width="100%" alt="" />

<div align="center">
<sub>Linkvora — Django templates, one WSGI entry point, Supabase PostgreSQL, Brevo email.</sub>
</div>
