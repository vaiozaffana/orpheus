# M3-006 — Antigravity handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M3-006 — Creative settings and preflight review UX](../tasks/M3-006.md)
- Owner: Antigravity
- Branch (planned): `agent/antigravity/m3-006`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M3-003
- Next candidates (integrator must confirm): M3-009

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Implement compatible mode cards, binding selection, 30/60s, language and captions/upload narration controls, budget/call caps and explicit approval; show ready/needs_action/unsupported and unknown cost.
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

Expected: Unsupported features disabled with alternatives and consent; no silent fallback; no auto retry of paid mutations; frozen plan confirmation; explicit narration choice.

Required verification: Mock preflight forms, stale/error/unknown cost, idempotency retry and consent tests.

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
