# Orpheus — Implementation Status

Current milestone is M0. Live paid calls remain disabled.

| Milestone | Branch                             | Gate status  | Evidence / blockers                                                                        |
| --------- | ---------------------------------- | ------------ | ------------------------------------------------------------------------------------------ |
| M0        | `m0/repository-and-infrastructure` | PASSED       | Workspace checks, isolated migrations and worker delivery, and browser proxy smoke passed. |
| M1        | `m1/<what-do-you-do>`              | NOT_VERIFIED | —                                                                                          |
| M2        | `m2/<what-do-you-do>`              | NOT_VERIFIED | —                                                                                          |
| M3        | `m3/<what-do-you-do>`              | NOT_VERIFIED | —                                                                                          |
| M4        | `m4/<what-do-you-do>`              | NOT_VERIFIED | —                                                                                          |
| M5        | `m5/<what-do-you-do>`              | NOT_VERIFIED | —                                                                                          |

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
- PR publication is blocked because the installed `create-pr` skill requires `changes-verification` on the final commit and that skill was missing from the repository and installed skill paths. The local M0 gate passed.

## Next step

Review M0 at its milestone gate before merging or starting M1. The custom OpenAI-compatible planning gateway and bounded Codex/Claude execution remain mandatory P0 requirements. A2A delegation and MCP Streamable HTTP fixture boundaries belong to M2. PostgreSQL will own durable progress and ambiguous paid outcomes must be reconciled before a retry.
