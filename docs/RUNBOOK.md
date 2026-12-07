# Orpheus — Development Runbook

> Development supplement. Preserve existing application operations and recovery instructions. Add actual operational procedures as milestones are implemented.

## Start or resume

Read `AGENTS.md`, the implementation plan, current status and relevant guides. Inspect `git status`, `git branch --show-current`, `git worktree list` and existing commits. Use a single active Codex development session on the appropriate milestone branch. Preserve dirty files and any previous multi-agent commits. Never reset or force-remove a worktree. Resume an existing milestone branch when appropriate.

## Local checks

Verify actual Moon tasks, dependency pins, local ports, database and Redis isolation, and fixture storage before running tests. Use existing project tooling. Candidate commands from the plan include `moon setup`, `pnpm install`, `uv sync --frozen --all-packages --all-groups`, `pnpm db:migrate`, `pnpm check`, `pnpm typecheck`, `pnpm test`, and `pnpm build`. Run migrations only against an approved database. Do not delete volumes or expose credentials. Use fixtures without external paid calls.

For M0, apply `pnpm db:migrate` twice against a fresh isolated PostgreSQL database and confirm `moon run db:migration-check` reports one head. Send a validated example job via `repo_queue.enqueue_example_job` using the isolated Redis worker and check its result. Verify `/api/health/live` and `/api/health/ready` through Vite and the built SPA's Caddy proxy. In a fresh browser profile, open `/profile` directly, register through the normal auth form, save a profile update, reload the route, sign out and switch accounts. An untrusted Origin should receive a 403 on an unsafe request and the browser's active session should remain valid.

## Render a local project

Set `NODE_ENV=development` and `STORAGE_BACKEND=fixture`. Start FastAPI and the operator shell with the same isolated `DATABASE_URL` and absolute `STORAGE_FIXTURE_DIR`. Apply migrations with `pnpm db:migrate`. Keep the fixture directory writable only by the local operator. Install Chromium or Chrome and set `ORPHEUS_CHROME_EXECUTABLE` to its absolute path. Put FFmpeg and FFprobe on `PATH` or supply their paths through `ORPHEUS_FFMPEG` and `ORPHEUS_FFPROBE`.

Create a project at `/projects`, save a manual script revision, and copy the project UUID from the URL. Keep the fixture script short enough to fit 16 short scenes.

```sh
cd apps/api
uv run --all-packages --all-groups python scripts/render_project_fixture.py <project-uuid>
```

The command prints an asset UUID after the video passes media checks and is attached to the saved revision. Refresh the project to download it. Caption timings are estimated by dividing the selected duration across the script segments.

For the M1 gate, set `M1_SMOKE_DATABASE_URL` to a disposable migrated PostgreSQL database. Run `uv run --all-packages --all-groups python scripts/smoke_m1.py /tmp/<new-evidence-dir>` from the repository root. It creates two test accounts, renders a 30-second project and writes `verified.mp4` after checking ownership and download headers. The renderer also validates stream metadata, full decode, and animated sample frames before publishing.

## Run M2 fixture production

Use disposable PostgreSQL and Redis instances and an isolated absolute `STORAGE_FIXTURE_DIR`. Configure `NODE_ENV=development`, `STORAGE_BACKEND=fixture`, a random `ORPHEUS_INTERNAL_SECRET` of at least 32 bytes, and the same loopback `ORPHEUS_INTERNAL_URL` in the API and worker. Keep the Chromium and FFmpeg settings from the local rendering section. Apply migrations, then use `pnpm dev`. The development Celery worker runs Beat and two worker processes.

Save a script, open **Prepare fixture video**, and confirm **Start production**. The API returns 202. The project reads the latest run after reload and resumes its SSE cursor. Use **Cancel production** to stop additional work or **Resume production** when a recoverable failure is shown. A successful run links the private MP4.

For the M2 fault gate, set `M2_SMOKE_DATABASE_URL` and `M2_SMOKE_REDIS_URL` to the isolated runtime URLs and create a new evidence directory. Start the API and launch the fault worker in place of the ordinary worker with `uv run --all-packages --all-groups python scripts/smoke_m2.py <evidence-dir> --fault-worker`. Run the same command without `--fault-worker` in a separate shell. The script creates disposable accounts, exercises duplicate delivery and worker loss, checks resumed scenes and cancel, and saves the verified download.

Inspect the run ID and event sequence when debugging progress. Correlate job operations with the agent inbox, provider task ID, MCP invocation key, and outbox attempts. Expired leases become eligible for dispatch. Keep the database and artifact directory available when restarting the worker.

## Failure or interruption

Inspect Git and application state before restarting. Preserve changes and commits; update status with actual evidence and blockers. Resume the same milestone branch. Fix regressions without rewriting shared history; do not mark a failed or untested gate passed. Report missing credentials, licenses or unsupported integrations; never bypass safety controls. For exposed credentials or unexpected live calls, stop affected work, notify the operator and follow approved rotation/recovery procedures.

## Completion

Review the milestone diff, run the acceptance gate, update status, and commit scoped changes. Run `changes-verification` in strict mode on the final SHA, then use `create-pr` to push and open or update the milestone pull request for review. Ask for user approval before merging, removing old branches/worktrees, or starting the next milestone.

## Run M3 private production

Private production adds an operator-bound Codex runner and a separately configured planning gateway. Fixture production still uses the M2 setup.

1. Apply the migrations through `0004_ai_connections` to the confirmed environment. Set an absolute private storage directory shared by the API and worker. The renderer needs local Chromium, FFmpeg, and FFprobe as in M2.
2. Run the API and worker on the same host. Configure the internal loopback URL and service secret. Set `ORPHEUS_PRIVATE_AI_ENABLED=true` and `ORPHEUS_PRIVATE_AI_OWNER_ID` to the designated Orpheus user ID. Approve exact canonical HTTPS gateway bases with `ORPHEUS_PLANNING_BASES`, a JSON array such as `["https://gateway.example/v1"]`. Set `ORPHEUS_PLANNING_KEY` to a secret-manager supplied base64-encoded 32-byte key in both processes. Keep backups of that key with the database. Save planning credentials again when replacing the encryption key.
3. Install `repo-ai` and the pinned Codex CLI 0.173.0 into the dedicated service installation under `/opt/orpheus-codex`. Use a dedicated non-root `orpheus-codex` user and `orpheus-ai` group. Give only that group and trusted Orpheus service users access to the Unix socket. Install the [unit](../deploy/private/orpheus-codex.service) and supply `/etc/orpheus-codex/runner.env` with `ORPHEUS_CODEX_EXECUTABLE`, `ORPHEUS_CODEX_BINDING`, `ORPHEUS_PRIVATE_AI_OWNER_ID` and `ORPHEUS_CODEX_PROXY`. The executable path is absolute and the binding is an operator-selected opaque identifier. Use the same binding and `ORPHEUS_CODEX_SOCKET=/run/orpheus-codex/runner.sock` in the API and worker. Change the binding when changing the Codex account.
4. Keep the unit's default egress deny. Add a systemd override allowing only the dedicated proxy IP. Use a proxy that permits TLS CONNECT only to official Codex service and ChatGPT sign-in hosts approved for your workspace, and rejects private destinations. Verify the host applies systemd's IP filtering and that direct TCP egress from the runner is denied. Keep the service's file and group isolation in place.
5. Within the dedicated runtime, create the runner's `.codex` directory with mode `0700` and sign in as the designated account using `codex login --device-auth` and the same controlled proxy. The CLI's auth directory remains privately owned by the runner. Review account and workspace permissions before enabling it. [Official device-code flow](https://learn.chatgpt.com/docs/auth#login-on-headless-devices)
6. Sign in to Orpheus as the designated operator. Add a planning connection, bind private Codex, and test both. Planning discovery is optional and can succeed independently of generation. Where a gateway lacks model discovery, enter the model ID and approve the first inference through production preflight. Select both connections and approve usage in the project after saving its script.
7. For uploaded narration, use mono or stereo 16-bit PCM WAV in the project language and within four frames of the 30- or 60-second video. Orpheus normalizes and muxes AAC locally. Caption timing uses the scene timeline and is estimated.

Provider errors are normalized in the run status. After unknown usage or cancellation, check the provider before approving a new run. Include an exact UTC timestamp, run ID, and result when recording an explicitly authorized live smoke. Leave authentication files and provider keys out of logs, screenshots, and pull requests.

Run `uv run --all-packages --all-groups python scripts/smoke_m3.py /path/to/evidence/narrated.mp4` against a disposable loopback fixture to verify uploaded WAV through owner-only MP4. Verify the resulting video with `node apps/renderer/src/verify.ts /path/to/evidence/narrated.mp4 900 uploaded`.

After M5 is complete, use the same script with `--live` for the approved live smoke. Set `ORPHEUS_SMOKE_API_URL` if operators sign in through a private HTTPS entry point. Supply `ORPHEUS_SMOKE_EMAIL` and `ORPHEUS_SMOKE_PASSWORD` securely at execution time, and select the saved bindings with `ORPHEUS_SMOKE_PLANNER_ID` and `ORPHEUS_SMOKE_CODEX_ID`. The script approves one 30-second run with at most one Codex invocation and records the run ID and output checksum. A timeout or uncertain provider result requires inspection of that run before another smoke.

## Run M4 discovery and script generation

Apply `0005_discovery` in the isolated M2 fixture setup. In a new project, run fixture research in **Discover**, select a topic, and generate an offline draft in **Script**. Load and edit the draft, then save a revision. **Settings** controls the template, language and video duration. **Review** shows the saved script and its source snapshot before the existing video preflight and confirmation. Manual topic and script entry work independently of the queued operations.

To reproduce the browser gate, point `PLAYWRIGHT_MODULE` to the locally installed Playwright entry module. Use a disposable database and storage directory, and keep private AI and live search disabled. With the Vite proxy, API, Redis and worker running, pass the web origin and an output path to `node scripts/smoke_m4.mjs http://127.0.0.1:3000 /tmp/creator.mp4`. Verify the download with `node apps/renderer/src/verify.ts /tmp/creator.mp4 900 captions_only`. The test uses two disposable accounts and checks a source citation, immutable draft provenance, owner-only download and manual entry.

For the private deployment, verify the account's provider agreements and source reuse rights before enabling search. Set `ORPHEUS_LIVE_SEARCH_ENABLED=true` and supply `TAVILY_API_KEY` and/or `EXA_API_KEY` through the API's secret configuration. Access follows `ORPHEUS_PRIVATE_AI_OWNER_ID`. The adapters use Tavily basic and Exa lite, and expose optional publication dates and domain restrictions through the research API. A retrieval timestamp records when Orpheus requested the evidence. Publication dates can be missing, and a candidate's category does not establish measurable interest or competition. [Tavily Search](https://docs.tavily.com/documentation/api-reference/endpoint/search), [Tavily terms](https://www.tavily.com/terms), [Exa Search](https://exa.ai/docs/reference/search), [Exa terms](https://exa.ai/assets/Exa_Labs_Terms_of_Service.pdf)

`POST /projects/{id}/research` and `POST /projects/{id}/scripts/generate` require an `Idempotency-Key`. Poll `GET /research/{id}`, `GET /operations/{id}`, or the project discovery view. Auto allows one request by default. A second requires explicit approval and a rate limit, an unavailable credential, or sparse evidence from the first search. The BYOK script planner allows one call and caps output tokens. The discovery row records the lease, provider attempts and final state. A completed MCP result can be reused after a delivery loss. If a call's outcome is unknown, inspect provider usage before approving a new operation. The real-provider smoke is deferred until after M5.

## M5 release operations

Use the [private deployment guide](deployment.md#run-the-private-release-candidate). The authenticated API uses owner checks and app-wide Redis rate limits. The default is 240 general requests per minute per proxy-verified client IP and 10 login or registration attempts per 15 minutes. Each owner can have one active production run and two active discovery jobs. Paid production and paid discovery share one active slot. The planner and search adapters also enforce the approved per-operation budget.

Use API `X-Request-ID` to find the route and timing in structured logs. Use the run ID, graph version, fence and recovery count in worker events to correlate a run with `agent_tasks`, `tool_invocations`, `jobs`, `run_events` and `usage_ledger`. The protocol versions remain A2A 1.0 and MCP Streamable HTTP 2025-11-25. MCP is stateless here and initializes each connection. The current graph schedules one scene at a time. Read persisted task state when a message or stream is lost. Do not submit a second paid operation after an uncertain outcome until the operator reconciles provider usage.

Run `uv run --frozen python -m worker.operations` from a private operator shell. It reports durable state counts, due deliveries, oldest active run age, expired leases, resumed runs and unknown external outcomes. Alert on persistent readiness failures, oldest active run approaching the 20-minute deadline, outbox backlog that grows across several samples, any unknown paid usage, and low disk space. Verify the worker, Beat and proxy independently. Redis is a broker and rate-limit store. PostgreSQL and artifact storage remain authoritative for recovery.

### Artifact cleanup and private retention

Deleting a project revokes access immediately. Run `uv run --frozen python -m worker.storage_cleanup` to preview eligible private local artifacts and use `--apply` after confirming the counts. The seven-day default grace period applies to deleted-project files, terminal unreferenced render jobs, abandoned uploads and temporary writes. Active and resumable runs keep their files. Use a dedicated artifact directory owned by the service user. Move legacy files from unrecognized workflows through a reviewed operator inventory. Soft deletion does not erase user records or backups. Keep access restricted and use an operator-approved schedule for database records and encrypted backups. Before public onboarding, approve account/data deletion, export, provider sharing, backup retention and jurisdiction-specific privacy obligations.

### Backup and restore

1. Drain running jobs and stop writes from the API, worker and Beat before taking a consistent snapshot. Use the approved PostgreSQL backup credentials and create a custom-format `pg_dump`. Copy the corresponding artifact directory with restrictive permissions and store both in encrypted, access-controlled backups. Keep the planner master key separately in the secret manager. Redis data is not required to read restored records and files.
2. Restore with `pg_restore --exit-on-error` into a newly created isolated database. Restore the matched artifacts into a new private directory. Leave provider calls disabled and use a fresh Redis instance for the drill. Verify checkpoint and run-event history and the stored checksum of each restored render. With a disposable URL and directory, run `uv run --frozen python scripts/smoke_m5.py --restore <database-url> <artifact-dir>`. Verify a restored owner session can get the MP4 and another account receives 404 before promoting a restore.
3. Keep the current encryption key until the restore and application validation pass. For planner key rotation, stop provider work, archive the old key securely with the matching backup, set the replacement key in both processes, and re-enter every saved gateway credential. Connection rotation increments the revision and requires new preflight approval. Rotate the internal service secret on both processes together and let the previous short-lived service tokens expire. Codex auth stays in the dedicated runtime and is reauthorized separately.

### Live approval

Keep the two provider switches off until the operator records provider account access, terms, the allowed intended use and a spending limit. For the previously authorized single BYOK and Codex smoke after M5, verify the dedicated runtime, owner binding and saved gateway first. Use the existing `scripts/smoke_m3.py --live` procedure. A separate approval is required before any live Tavily or Exa request. Never use fixture credentials for live checks. See the [release terms and costs](release-readiness.md).
