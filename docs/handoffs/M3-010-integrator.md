# M3-010 — Integrator handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M3-010 — M3 hybrid AI gate and authorization review](../tasks/M3-010.md)
- Owner: Integrator
- Branch (planned): `milestone/m3`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M3-009
- Next candidates (integrator must confirm): M4-001

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Run fixture gate; separately record explicit operator authorization, auth policy and sandbox review before any permitted live smoke. Distinguish fixture verification from live verification; keep live off unless approved.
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

Expected: fixture and authorized standalone planning model produce a validated plan; authorized Codex executes approved scene tasks into valid USS and real motion graphics; Claude adapter passes contract tests and an authorized smoke test or is explicitly reported blocked. Missing auth/quota gives actionable options; unsupported styles disabled; stale preflight rejected; call caps enforced; sandbox escape, cross-user binding, secret leakage, malformed output, cancellation and uncertain execution tests pass. Live smoke tests require explicit authorization; report skipped otherwise.

Required verification: Fixture valid MP4; authorized standalone planning/Codex tests and Claude contract/smoke or explicit blocker; quotas/security/recovery checks.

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
