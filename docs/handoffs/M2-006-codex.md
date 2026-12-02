# M2-006 — Codex handoff

> UNSTARTED TEMPLATE. No implementation, test or approval is represented by this file.

- Task: [M2-006 — Real internal A2A and MCP transport](../tasks/M2-006.md)
- Owner: Codex
- Branch (planned): `agent/codex/m2-006`
- Attempt / assignment ID: NOT_ASSIGNED
- Status: NOT_STARTED
- Assigned base SHA: NOT_ASSIGNED
- Launch SHA: NOT_ASSIGNED
- Frozen contract SHA: N/A until assigned
- Code commit(s): NOT_AVAILABLE
- Dependencies: M2-005
- Next candidates (integrator must confirm): M2-007

## Implementation summary

- Actual work: NOT_STARTED
- Expected scope: Implement real internal HTTP A2A cards/send/get/cancel and streaming if supported; MCP Streamable HTTP negotiation and scoped tools; single internal ASGI boundary with correct lifespan; durable inbox, result validation and tool dedupe. Use verified SDKs.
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

Expected: Protocol requests use negotiated versions; only scoped roles/tools; duplicate hash semantics, lost acceptance recovery, no arbitrary tool/code or browser access; fixture graph works via real HTTP.

Required verification: HTTP protocol contract tests, unauthorized calls, duplicate message/tool, lost stream/acceptance, artifact validation.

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
