# M3-007 — Codex handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M3-007 — Capability, budget, preflight and live graph integration](../tasks/M3-007.md)
- Owner: Codex
- Branch (planned): `agent/codex/m3-007`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M3-005
- Next candidates (integrator must confirm): M3-008

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Implement deterministic binding resolution, frozen plan and quotas, atomic reservation, standalone director and approved per-scene handoff/repair via existing A2A/MCP; separate credentials and no automatic provider fallback.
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

Expected: Stale/revoked plans blocked; aggregate caps and scoped tool permissions enforced; fixture and authorized planner/harness paths validated; unknown billing surfaced.

Required verification: Budget concurrency, auth/quota, schema/repair, stale revision, unknown charge and protocol integration tests.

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
