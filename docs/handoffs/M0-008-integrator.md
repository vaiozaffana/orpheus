# M0-008 — Integrator handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M0-008 — M0 foundation gate](../tasks/M0-008.md)
- Owner: Integrator
- Branch (planned): `milestone/m0`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M0-005, M0-007
- Next candidates (integrator must confirm): M1-001

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Integrate exact commits, reconcile docs and root configuration, run clean-checkout gate with offline fixture resources; update canonical status and runbook.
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

Expected: clean checkout boots locally; health endpoints and UI load; migrations repeat safely; tests pass; no external keys required. Vite production build and TypeScript checks pass; generated routes work, direct route reload succeeds, and same-origin API proxy is verified. Axios transport and TanStack Query integration tests pass; no direct component-level REST requests.

Required verification: Clean boot, health/UI, repeat migration, pnpm check/typecheck/test/build and verified focused checks.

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
