# Linkvora — Vercel deployment checklist

This is the list of everything that must exist before Linkvora runs in
production. It separates what the repository already does from what only you
can do in the Vercel, Supabase and Brevo dashboards.

Nothing here is a secret. Put real values only in `.env` (local) and in
**Vercel → Project → Settings → Environment Variables** (production/preview).

---

## 1. What the repository already does

| Item | Status |
| --- | --- |
| Django entrypoint for Vercel | `api/index.py` exports the WSGI `app` |
| Routing | Every path goes to `api/index.py` (`vercel.json` → `routes`) |
| Function runtime | `@vercel/python`, 30 s max duration, 1024 MB |
| Function region | `"regions": ["hnd1"]` (Tokyo, same region as Supabase) |
| Static assets | WhiteNoise; `staticfiles/`, `templates/` and `static/` are bundled |
| Static fallback | If `staticfiles/` was not uploaded, it is built once into `/tmp` |
| Database engine | Supabase PostgreSQL through the pooled URI (`DATABASE_URL`) |
| SQLite guard | A Vercel runtime refuses to start when `DATABASE_URL` is missing or `USE_LOCAL_DB=True` |
| Session storage | Database-backed (survives deploys, works across instances) |
| HTTPS handling | `SECURE_PROXY_SSL_HEADER`, secure cookies, HSTS, forced redirect on Vercel |
| Health endpoint | `GET /healthz/` → database, cache and email state |
| Email transport | Brevo transactional API only; console locally |
| Secret hygiene | `.env`, `.venv`, `db.sqlite3`, `staticfiles/` are ignored by Git and by Vercel |

---

## 2. Environment variables to enter in Vercel

Add each name under **Settings → Environment Variables** for **Production**
(and **Preview** if you use preview deployments). Copy the *names* from
`.env.example`; the values are yours.

| Variable | Required | Value to use |
| --- | --- | --- |
| `SECRET_KEY` | yes | 50+ random characters, generated fresh (never the local dev key) |
| `DEBUG` | yes | `False` |
| `DATABASE_URL` | yes | Supabase **pooled** URI, port `6543` |
| `USE_LOCAL_DB` | yes | `False` (or leave unset) |
| `DB_SSL_REQUIRE` | yes | `True` |
| `DB_CONN_MAX_AGE` | optional | `0` (already the default on Vercel) |
| `ALLOWED_HOSTS` | yes | `your-project.vercel.app,your-domain.com` |
| `CSRF_TRUSTED_ORIGINS` | yes | `https://your-project.vercel.app,https://your-domain.com` |
| `SITE_URL` | yes | `https://your-project.vercel.app` (change after adding a domain) |
| `CANONICAL_URL` | optional | Defaults to `SITE_URL` |
| `BREVO_API_KEY` | yes for email | Brevo transactional API key |
| `BREVO_SENDER_EMAIL` | yes for email | The exact address verified in Brevo → Senders |
| `BREVO_SENDER_NAME` | yes for email | `Linkvora` |
| `EMAIL_REPLY_TO` | recommended | Inbox that should receive replies |
| `SUPPORT_EMAIL` | recommended | Support address, also the abuse-report inbox |
| `HEALTH_CHECK_TOKEN` | optional | Long random string; enables `/healthz/?token=…` detail |
| `REDIS_URL` | optional | Shared cache so rate limits are global, not per instance |
| `SECURE_HSTS_SECONDS` | optional | Defaults to `3600`; raise only after HTTPS is stable |
| `LOG_LEVEL` | optional | `INFO` |

`RATE_LIMIT_*`, `RATE_WINDOW_SECONDS` and `ANALYTICS_RETENTION_DAYS` have safe
defaults and only need setting if you want different limits.

---

## 3. Steps only you can do

1. **Rotate the Django `SECRET_KEY`.** A key was exposed earlier. Generate a new
   one (`python -c "import secrets; print(secrets.token_urlsafe(64))"`), put it
   in Vercel and in your local `.env`. Rotating signs everyone out; nothing else
   breaks.
2. **Supabase**: confirm the project is in `ap-northeast-1` (Tokyo) and copy the
   **connection pooling** URI (port 6543). Keep TLS on.
3. **Run migrations** from your machine against the production URI:
   `DATABASE_URL="postgresql://…" python manage.py migrate`.
4. **Brevo**: add and verify `BREVO_SENDER_EMAIL` under
   *Senders, Domains & Dedicated IPs → Senders*. A free Gmail address works;
   Brevo relays it through its own domain. Until the sender is verified, the API
   accepts the message but delivery is blocked.
5. **Vercel function region**: no action is needed when `vercel.json` holds
   `"regions": ["hnd1"]`, because that field overrides *Settings → Functions →
   Function Region*. You may still set Tokyo (`hnd1`) in the dashboard as a
   fallback. After the first deploy, check that the `x-vercel-id` response
   header contains `hnd1`.
6. **Collect static assets** before a CLI deploy:
   `DEBUG=False SECRET_KEY=build-only python manage.py collectstatic --noinput`.
7. **Create the first staff user** after migrating:
   `DATABASE_URL="postgresql://…" python manage.py createsuperuser`.
8. **Deploy**: `vercel --prod` (or import the repository in the Vercel UI).

---

## 4. After the first deploy

| Check | Expected |
| --- | --- |
| `GET /healthz/` | `200` with `"database": "ok"`, `"cache": "ok"`, `"email": "configured"` |
| Response header `x-vercel-id` | Ends with `hnd1` |
| Landing page | Loads, CSS and JS from `/static/…` return `200` |
| Guest shortening | Creates a link and redirects through `/{alias}/` |
| Registration | Creates the account and sends welcome + verification mail |
| Login | Works, session cookie is `Secure` and `HttpOnly` |
| Theme toggle | Lightning transition runs, choice persists |
| Error page | `/this-does-not-exist` shows the styled 404 page |
| `python manage.py check --deploy` with the production env | No warnings |

If `/healthz/` returns `503` with `"database": "unavailable"`, the pooled URI,
the password or the Supabase project state is wrong. The function log shows
`Health check database failure`.
