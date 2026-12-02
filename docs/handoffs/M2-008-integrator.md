# M2-008 — Integrator handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M2-008 — M2 durable orchestration and protocol gate](../tasks/M2-008.md)
- Owner: Integrator
- Branch (planned): `milestone/m2`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M2-007
- Next candidates (integrator must confirm): M3-001

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Verify real A2A/MCP HTTP full fixture flow through valid MP4; test duplicate delivery, process kill, replay and cancellation. Record selected protocol revisions and remaining faults.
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

Expected: clicking start returns 202; refresh/reconnect preserves progress; worker restart does not redo valid assets; final video validated; cancel prevents new paid jobs (fixture equivalent).

Required verification: 202, refresh/reconnect, restart reuses assets, cancel prevents new work, actual HTTP fixture E2E and valid MP4.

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
