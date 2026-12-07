# Orpheus — Implementation Status

Current milestone is M5. The private fixture release gate passed. Live acceptance requires the authorized private runtime.

| Milestone | Branch                             | Gate status | Evidence / blockers                                                                                    |
| --------- | ---------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------ |
| M0        | `m0/repository-and-infrastructure` | PASSED      | Workspace checks, isolated migrations and worker delivery, and browser proxy smoke passed.             |
| M1        | `m1/projects-and-renderer`         | PASSED      | Local 30-second H.264 MP4 rendered, decoded and downloaded by owner. Second account got 404.           |
| M2        | `m2/durable-orchestration`         | PASSED      | Fixture MP4, worker recovery, HTTP protocol handoffs, SSE replay, and cancellation verified.           |
| M3        | `m3/codex-private-harness`         | PASSED      | Local production and verification passed. The live planner and Codex smoke is deferred until after M5. |
| M4        | `m4/discovery-and-script`          | PASSED      | Offline Chromium workflow to private MP4 and Tavily/Exa adapter contract tests passed.                 |
| M5        | `m5/mvp-release-hardening`         | PASSED      | Private fixture release and restore passed. Live providers and hosted production remain unverified.    |

Branch names are suggested defaults; record actual branch names if different.

## M0 baseline and changes

- Baseline `be0cfa11d85c48633dc9ef7430f93a60483d02eb` was clean and matched `origin/main`. The checked-in plan specifies single-agent development. There was one registered worktree and no pending milestone branch.
- Moon 2.6.5 selected Node 24.11.0, pnpm 10.30.3, Python 3.12.13, and uv 0.12.17. TypeScript workspace packages are web, contracts, API client, storage, and UI, plus the root tooling project. Web imports API client, contracts, and UI through workspace exports. uv includes API, worker, database, and queue. API owns authentication and imports `repo_db`. Worker imports `repo_queue`, which owns the Celery transport contract. PostgreSQL stores auth/session data and Redis carries Celery jobs and results.
- Existing `pnpm typecheck`, `pnpm test`, and `pnpm build` passed on the baseline. `pnpm check` initially lacked installed dependencies, then found pre-existing formatting drift in this status file and the implementation plan. The plan's changes in this milestone are formatting only.
- Added the shared Axios transport, typed health and session reads, transient retry and cancellation handling, cache clearing on successful session transitions, and same-origin development and production proxies. Existing endpoint exports, Zod profile parsing, cookie settings and Origin protection remain compatible. See [Decision 0002](decision/0002-axios-rest-transport.md).
- Added liveness and database readiness probes, production rejection of demo mode, and offline filesystem storage and R2 configuration through the existing storage package. Registration against an isolated development database provided fixture users. The existing example job's `processedAt` result now validates when read back from Celery.

## M0 verification

- `pnpm install --frozen-lockfile` and `uv sync --frozen --all-packages --all-groups` installed the baseline dependency locks. A final `pnpm install --frozen-lockfile` passed with Axios 1.22.0 pinned in `@repo/api-client`.
- `pnpm check`, `pnpm typecheck`, `pnpm test`, `pnpm build`, and `moon run web:bundle-check` passed. The suite passed 38 tests across API, worker, client, contracts, storage, and web. The generated route tree matched the tracked tree. A source search confirmed the web components use the shared client through queries and feature services.
- `rtk proxy bash /tmp/orpheus-m0-smoke/run.sh` ran the [isolated checks in the runbook](RUNBOOK.md#local-checks) with native PostgreSQL 16, Redis, FastAPI, Celery, Vite, Caddy, and Chromium. `pnpm db:migrate` applied `0001_initial` and the second run was a no-op. `moon run db:migration-check` reported the same sole head. The worker returned a validated result from Redis. Admin bootstrap and authenticated listing passed against PostgreSQL.
- Chromium passed anonymous `/profile` redirects, registration, login, profile save, direct route reload, logout, account switches, unsafe Origin rejection, and API JSON 404s through both proxies. Browser requests used their own origin and an HttpOnly, SameSite=Lax session cookie. Database readiness passed and its failure behavior was covered by API tests.
- Live R2, paid providers, isolated harness execution, Docker image builds, and deployed hosting were outside the local gate. The Caddy smoke used HTTP on loopback. Live deployment settings remain unverified.

## M0 review and re-verification

- The `code-review-and-quality` review covered the full branch against `be0cfa1`, including correctness, readability, architecture, security, and performance. Two required findings were fixed. `API_PROXY_PORT` now configures Vite separately from the API settings, with a regression test for the Moon default and explicit overrides. Caddy now sends the two security headers used by the existing static host configuration.
- `pnpm check`, `pnpm typecheck`, `pnpm test`, `pnpm build`, and `moon run web:bundle-check` passed on the reviewed code. The suite reached 39 passing tests. An isolated mutation of the transient retry predicate caused its test to fail, and the test passed after restoring the original code.
- The isolated smoke test reran the migrations, Redis worker delivery, admin bootstrap, and Chromium flows through Vite and Caddy. It also asserted the two Caddy response headers on a direct SPA route. No required or critical review findings remain for the local M0 gate.
- `pnpm audit --json` reported the same 19 advisories on the branch and `main`, including eight high-severity advisories and zero critical advisories. The affected paths predate M0 and fall in web tooling or Zod collection validation outside the M0 response schemas. Dependency remediation remains a separate task before production exposure. Live services were outside this review.
- The missing `changes-verification` skill previously blocked PR publication. The skill is now installed, and `create-pr` requires its verification receipt to match the final commit. The local M0 gate passed.

## M1 projects and local rendering

- Started `m1/projects-and-renderer` from the merged M0 baseline `bb53bdc25eff991e05d23750759d8f3c2b35ea0c`. Added owner-scoped projects, creative settings, immutable manual script revisions, soft deletion, and private output downloads. The browser uses the existing session, shared API client and TanStack Query.
- Added the shared USS v1 schema and fixture, Python and TypeScript validation, three trusted Remotion compositions, a bundled font with its license, and the local render command. See [decision 0003](decision/0003-local-renderer.md) and the [runbook](RUNBOOK.md#render-a-local-project).
- `pnpm install --frozen-lockfile`, `pnpm check`, `pnpm typecheck`, `pnpm test`, and `moon run api:build worker:build web:build web:bundle-check` passed locally. API, worker, contracts, storage, API client and web passed 51 tests. The tests reject unsafe USS fields and verify private downloads, range support and revocation after deletion.
- A fresh PostgreSQL 16 database applied `alembic upgrade head` twice. The second run applied no revisions and `alembic heads` reported only `0002_projects`. `python scripts/smoke_m1.py <new-evidence-dir>` rendered and downloaded a 30.000-second H.264 MP4 with 900 frames at 30 fps, 720×1280 and `yuv420p`. Full decode passed, sampled frames showed animation and a separate registered account received 404 for both project and video.
- Chromium passed guarded routes, project creation, settings, two revisions, direct reload, account isolation and deletion through the web proxy. Each of the three compositions produced a distinct sample frame.
- Fixed the CI bootstrap input to run Moon toolchain setup before pnpm. GitHub Actions execution and live R2 remain unverified. The published demo path uses local fixture storage. Commercial Remotion licensing review remains part of M5.

## M2 durable orchestration

- Started from reviewed and merged M1 at `8dc0351075cceeb5fce8d2b7981c2f7cac6aaf54`. The verified M1 PR head and merge have matching file trees. The hosted M1 Validate job failed during discovery of the pinned uv executable.
- Added the run, job, usage, scene, event, and outbox schema plus owner-scoped preflight, start, status, cancel, resume, and SSE endpoints. Start creates the run, event, and outbox row in one transaction. On disposable PostgreSQL, `moon run --force db:migration-check db:migrate` reached `0003_orchestration`, a repeat applied no changes, and an existing M1 asset row was preserved.
- The fixture gate ran on `baad924a20d80605b27bc03da246ba0490579c8e` using FastAPI, Celery, Redis, PostgreSQL, and Remotion. The checkpointed graph used A2A 1.0 and MCP Streamable HTTP. Protocol tests cover discovery, negotiation, streaming and blocking sends, duplicate inputs and conflicting hashes, cross-tenant isolation, and stale fences.
- `scripts/smoke_m2.py` exercised concurrent duplicate starts, duplicate worker delivery, disconnects before and after A2A acceptance, and worker loss after scene and MP4 persistence. It verified inbox and tool deduplication, recovery of a failed scene, reuse of completed outputs, consecutive SSE events, and cancellation during execution without new scene or render jobs.
- Chromium confirmed HTTP 202 on Start, SSE progress, reopening the same run after reload, and cancellation. The owner downloaded a 30.000-second H.264 MP4 with 900 frames at 30 fps, 720×1280, and `yuv420p`. Full decode and the motion sample check passed. A second account received HTTP 404 for the run, events, and download.
- Local workspace checks covered lint, formatting, type checks, and 53 tests. The CI image built locally. The workflow explicitly installs the pinned uv version before syncing Python dependencies. Hosted validation runs on the M2 pull request. M2 used fixture providers and private local storage.

## M3 private Codex execution and standalone planning

- Branch `m3/codex-private-harness` starts from reviewed and merged M2 at `f5821cf74b54eb340b32784ab16d507c5b70faab`. The M2 Validate job passed.
- Added revisioned BYOK connections, an independently bound OAuth-backed Codex runner, native-motion preflight with usage acknowledgement, and paid operation limits and recovery. The worker bridges A2A and MCP with the same owner and fence checks and validates USS before publishing. Fixture production still uses deterministic adapters.
- Added owner-scoped WAV upload, language and duration validation, and AAC muxing. Captions remain tied to the scene timeline with estimated timing. The private runtime setup is in the [runbook](RUNBOOK.md#run-m3-private-production).
- Local workspace verification passed lint, formatting, architecture and environment checks, type checks, 75 tests, application builds, and the Cloudflare bundle dry run. Disposable PostgreSQL applied `0004_ai_connections` twice and preserved the pre-existing M1 asset. The M2 backend regression produced a private 900-frame H.264 MP4 and passed fault recovery, SSE replay, and cancellation.
- The M3 WAV smoke produced an owner-only MP4 with 900 H.264 frames and a 30-second AAC track. Full video and audio decoding passed. Chromium verified HTTP 202 start, SSE, reload, and cancellation. With fixture providers it also verified private Codex binding, BYOK key rotation, owner isolation, and live preflight review.
- A simulated-provider smoke verified that a queued `live-v1` run proceeds through the worker and that the Unix runner keeps an idle client connected while waiting for its result. `pytest -q apps/worker/tests/test_live.py` passed all seven tests. The smoke recorded one planner call and one Codex call and produced an owner-only H.264 MP4 with 900 frames at 30 seconds.
- Gate `PASSED` with fixture-backed verification. The live BYOK planner and Codex OAuth smoke is deferred until after M5 at the operator's direction. Live provider behavior remains unverified.

## M4 discovery and script workflow

- Started `m4/discovery-and-script` from the merged M3 baseline `1e04328a151822ad4f19486c8157e16119ef3228`. Added fixture, Tavily and Exa search modes, an owner-scoped MCP research tool, capped fallback and durable operation receipts. The four discovery categories show low-confidence candidates when search evidence lacks comparable interest or competition signals.
- Added separate research and script graphs, editable draft generation in English and Indonesian, source and claim snapshots, narration estimates, and immutable script revisions. The browser now guides creators through Discover, Script, Settings and Review, with manual alternatives and the existing video preflight.
- `moon run --force root:test-js api:test worker:test` passed 88 tests. The new tests exercised both HTTP adapter contracts with simulated provider responses, provenance and deduplication, missing dates, budget enforcement, MCP scope, idempotency, and owner isolation. Workspace lint, formatting, boundaries and type checks passed. The application and Cloudflare bundle builds passed locally.
- `moon run --force db:migration-check db:migrate` reached the sole `0005_discovery` head on disposable PostgreSQL. A second migration run was a no-op. A project and its manual revision created under `0004_ai_connections` remained readable.
- `node scripts/smoke_m4.mjs` passed in Chromium against the loopback API, PostgreSQL, Redis and Celery. It selected an offline topic, checked the displayed source and confidence, edited and saved the draft, reviewed it, and downloaded the owner-only MP4. A separate account received 404. `node apps/renderer/src/verify.ts` and FFprobe verified the 30.000-second animated H.264 video with 900 frames, 720×1280 resolution and `yuv420p`. The manual entry path passed in the same smoke.
- Gate `PASSED` for offline verification. Real Tavily, Exa, BYOK and Codex smoke testing is deferred until after M5. See the [M4 runbook](RUNBOOK.md#run-m4-discovery-and-script-generation).

## M5 private MVP release candidate

- Started `m5/mvp-release-hardening` from merged M4 at `8c255c29e696d16604013845ccc79ee8bda72f70`. GitHub Actions Validate passed on the M4 pull request.
- Separated private pipeline enablement from live AI approval. Hardened production cookies, origin and internal protocol checks, session revocation during SSE replay, audio upload bounds, and rate limits backed by Redis. PostgreSQL owner locks serialize production and discovery admission and protect the shared paid slot.
- Added structured request and run events, readiness for the database, broker and private storage, an operator metrics snapshot, renderer time and concurrency bounds, and a preview-first artifact cleanup tool. Corrupt videos fail QC without publishing an asset. The [release runbook](RUNBOOK.md#m5-release-operations) records restart, reconciliation and restore procedures.
- Upgraded dependencies after the advisory audit. `pnpm audit --json` and `uv audit --frozen` reported zero known advisories on the updated lockfiles on 2026-12-07.
- `pytest -q tests/test_live.py -k postgres_serializes` against dedicated PostgreSQL admitted one of two concurrent reservations and recorded only the winning call and time budget. The M5 API smoke confirmed PostgreSQL admitted one concurrent owner run and Redis admitted ten concurrent login attempts.
- `scripts/smoke_m2.py` passed actual A2A and MCP fault injection on loopback. It lost delivery before and after A2A acceptance, killed the worker after an MCP scene commit and again after writing the MP4, recovered without duplicating committed artifacts, and verified ordered SSE replay and cancellation. Corrupt bytes failed real MP4 QC and were removed. The API protocol tests deny cross-owner, wrong-role, stale-fence and stale-revision requests and reject render scheduling with an earlier scene still incomplete.
- `scripts/smoke_m4.mjs` completed the creator flow in Chromium through a 30-second owner-only MP4. `scripts/smoke_m5.py` verified the built SPA through local Caddy HTTPS with a verified test CA, secure cookies, Origin enforcement, protocol isolation, ordered SSE replay and owner-only downloads. Stopping Redis left liveness at HTTP 200 and changed readiness to HTTP 503.
- The restore drill used `pg_dump`, an artifact copy and `pg_restore` into a new database. The two restored videos matched their stored checksums. Events and LangGraph checkpoints remained readable. The restored API served the owner's MP4 and returned 404 for the other signed-in account.
- Missing live acceptance evidence includes runtime Codex OAuth, planner account costs, Tavily and Exa accounts, Remotion commercial eligibility, and hosted R2. Public rollout requires an approved privacy and retention policy and review of provider terms. Runtime access and the planner key were unavailable in this workspace. See [release readiness](release-readiness.md).
