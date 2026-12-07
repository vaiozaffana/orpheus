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
- The Compose API binds to loopback and requires HTTPS for session cookies. Use the development services and `pnpm dev` for plain HTTP on a workstation.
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

## Run the private release candidate

Use a single private Linux host for the API, Celery worker, Beat, and renderer. The Compose Python image provides the foundation API and worker. For the full pipeline, install the pinned workspace and renderer dependencies on the private host. Install Chromium, FFmpeg, FFprobe and GNU `timeout`, and put the pinned Node executable on the worker's `PATH`. Use the same dedicated service account for the API and render worker and a dedicated `0700` artifact directory outside the web root. Keep PostgreSQL and Redis on a private network.

Configure `NODE_ENV=production`, `ORPHEUS_PIPELINE_ENABLED=true`, `STORAGE_BACKEND=fixture`, and an absolute `STORAGE_FIXTURE_DIR` for both processes. Supply a generated internal secret of at least 32 bytes in both processes. Keep the same `ORPHEUS_INTERNAL_URL` over loopback. Leave `ORPHEUS_PRIVATE_AI_ENABLED=false` and `ORPHEUS_LIVE_SEARCH_ENABLED=false` for the offline acceptance run. The private release uses local artifacts. Application-backed R2 and a hosted production environment still require separate verification.

Build the web bundle, apply the migration to the approved database and start the processes from the checkout. Configure Caddy with the HTTPS hostname, `CLIENT_ORIGINS` with that same origin, and the API upstream on loopback. The API binds to loopback, and the public proxy denies the internal protocol mount. Trust forwarded client addresses only from the local Caddy process. Keep direct port access restricted to trusted local processes. Use Caddy for login and browser API requests.

```sh
moon run db:migration-check db:migrate
pnpm --filter @repo/web build
uv run --frozen uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log
uv run --frozen celery -A worker.app:celery_app worker --loglevel=INFO --concurrency=2 --beat
```

Apply host or service-manager CPU, memory, disk, and process limits. Start with two workers at most and a dedicated artifact filesystem or quota. Each render captures frames in one browser tab and runs encoding afterward to reduce peak memory. Validate limits on the target hardware with both 30- and 60-second output. `/health/live` verifies API process availability. `/health/ready` checks database and Redis, and checks the schema and artifact directory when the private production pipeline is enabled. Check queue age separately to verify that Beat and the worker are delivering work. See the [release operations runbook](RUNBOOK.md#m5-release-operations).
