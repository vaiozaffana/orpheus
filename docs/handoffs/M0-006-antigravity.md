# M0-006 — Antigravity handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M0-006 — Axios transport migration](../tasks/M0-006.md)
- Owner: Antigravity
- Branch (planned): `agent/antigravity/m0-006`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M0-003
- Next candidates (integrator must confirm): M0-007

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Replace existing credentialed fetch inside @repo/api-client with Axios, preserve public endpoint exports/Zod parsing/base URL/cookies/origin behavior; normalize errors, forward AbortSignal, bounded timeout; no blanket retry/redirect/cache interceptors.
- Files changed / reasons: NOT_AVAILABLE
- Deviations from task: NONE_RECORDED
- Decisions / ADRs: NOT_AVAILABLE

## Contract, runtime and safety impact

- Contract/schema version or changes: NOT_REVIEWED
- Migration / dependencies / lockfile impact: NOT_REVIEWED
- Runtime resources and cleanup: NOT_REVIEWED
- Credential, authorization, external paid calls: NOT_REVIEWED (do not include secrets)
- Fixture/live verification distinction: NOT_RUN

## Acceptance and test evidence

Expected: Existing consumers compatible; status/validation/cancel/network errors preserved; Axios only in client package; no duplicate app-local REST client.

Required verification: Client contract tests for error, credentials, cancellation, CSRF/origin and timeout.

| Check | Exact command | Exit code | Result | Evidence / reason |
|---|---|---|---|---|
| Assigned acceptance checks | — | — | NOT_RUN | Task has not started |

## Artifacts for the next agent

- Commit/ref and relevant paths: NOT_AVAILABLE
- Contract fixture / API / manifest examples: NOT_AVAILABLE
- Migration or setup steps: NOT_AVAILABLE
- Known issues and severity: NOT_REVIEWED

## Blockers / change requests

- NONE_RECORDED (not evidence that no blocker exists)
- If blocked: describe dependency, failing evidence, proposed change, affected paths/owners, risk and required approval.

## Review disposition (integrator records centrally)

- Review: PENDING
- Integration: PENDING
- Gate / approval: PENDING

Owner must replace template values with actual evidence; report final branch HEAD outside this file to avoid a self-referential commit SHA. Do not mark DONE yourself.
