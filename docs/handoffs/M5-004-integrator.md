# M5-004 — Integrator handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M5-004 — Operational readiness and recovery drill](../tasks/M5-004.md)
- Owner: Integrator
- Branch (planned): `milestone/m5`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M5-002, M5-003
- Next candidates (integrator must confirm): M5-005

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Verify observability/correlation IDs, readiness, backups/restore on disposable resources, resource limits, deployment proxy and runbook; reconcile root config, CI, docs and license notices; verify no secret CI requirement.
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

Expected: Deterministic CI and real-render test configured; restore drill recorded; recovery instructions actionable; no destructive shared data operation.

Required verification: Clean checkout gate, isolated restore, CI config validation, real-render E2E, resource checks.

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
