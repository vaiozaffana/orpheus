# Deployment

The API and Celery worker run from the same Python image. PostgreSQL stores application/auth data; Redis is the Celery broker/result backend. The React app deploys separately to Cloudflare.

## API and worker

```sh
cp .env.example .env
docker compose up --build
```

Compose applies Alembic migrations before starting Uvicorn, then starts Celery after Redis is healthy. The API is exposed on port 8000 by default.

- Set `DOCKER_DATABASE_URL` and `DOCKER_REDIS_URL` for external managed services.
- Set `CLIENT_ORIGINS` to comma-separated frontend origins without paths.
- `SESSION_COOKIE_SECURE` defaults to false in local Compose. Set it to true behind production HTTPS.
- Review migrations before deployment and back up persistent databases.

## Same-origin web app

Build the SPA and run the included Caddy configuration from the repository root:

```sh
pnpm --filter @repo/web build
caddy run --config apps/web/Caddyfile --adapter caddyfile
```

The default build uses `VITE_API_URL=/api`. Caddy listens on port 3000 by default and proxies `/api/*` to `127.0.0.1:8000`, stripping one `/api` prefix. The forwarded path for sign-in remains `/api/auth/sign-in/email`. Only frontend routes fall back to `index.html`. Vite uses the same path mapping in development.

Set `WEB_ADDRESS` to the production hostname and `API_UPSTREAM` to the API address. Set `WEB_ROOT` to the absolute static build directory when Caddy runs elsewhere. Set `CLIENT_ORIGINS` to the externally visible HTTPS origin and enable `SESSION_COOKIE_SECURE`.

## Cloudflare web app with an explicit API origin

```sh
pnpm --filter @repo/web exec wrangler login
moon run web:bundle-check
VITE_API_URL="https://api.example.com" pnpm deploy:web
```

`VITE_API_URL` is embedded at build time. For this existing separate-host setup, use a same-site API origin for the Lax session cookie and allow the web origin in `CLIENT_ORIGINS`. A static host using `/api` requires an equivalent reverse proxy.

CI installs pinned Moon toolchains, checks both languages, applies migrations to PostgreSQL, validates the Cloudflare bundle, and builds the Python container. The CD job remains an explicit placeholder.
