# M1-005 — Codex handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M1-005 — Render invocation and authorized asset delivery](../tasks/M1-005.md)
- Owner: Codex
- Branch (planned): `agent/codex/m1-005`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M1-002, M1-004
- Next candidates (integrator must confirm): M1-006

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Invoke packaged Node CLI through bounded dedicated worker with argument arrays; temporary output, validation, private fixture storage and authorized download; no new HTTP renderer service.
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

Expected: Playable 30s fixture MP4 persisted, checksum/metadata valid, output only published after QC; cross-owner download denied.

Required verification: Real local render, ffprobe duration/streams/dimensions, nonblank frames, unauthorized download.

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
