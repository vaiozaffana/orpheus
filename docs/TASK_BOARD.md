# Orpheus — Task Board

> INITIAL PROPOSED BOARD. No implementation has been verified. Only the designated integrator updates this file. READY means dependency eligibility, not permission to start; an active assignment is mandatory.

Total tasks: 44 (including six milestone gates). Current milestone: M0. Default live calls: OFF. M6–M8 excluded until P0 decision.

Statuses: BLOCKED / READY / IN_PROGRESS / REVIEW / CHANGES_REQUESTED / INTEGRATED / DONE / BLOCKED_EXTERNAL. See coordination rules for transitions.

## M0

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M0-001 — Backend baseline audit](tasks/M0-001.md) | Codex | — | READY | — |
| [M0-002 — Frontend baseline audit](tasks/M0-002.md) | Antigravity | — | READY | — |
| [M0-003 — Baseline reconciliation and shared dependency preparation](tasks/M0-003.md) | Integrator | M0-001, M0-002 | BLOCKED | — |
| [M0-004 — Backend and auth foundation gaps](tasks/M0-004.md) | Codex | M0-003 | BLOCKED | — |
| [M0-005 — Offline storage and R2 configuration boundary](tasks/M0-005.md) | Codex | M0-004 | BLOCKED | — |
| [M0-006 — Axios transport migration](tasks/M0-006.md) | Antigravity | M0-003 | BLOCKED | — |
| [M0-007 — TanStack foundation and proxy behavior](tasks/M0-007.md) | Antigravity | M0-006 | BLOCKED | — |
| [M0-008 — M0 foundation gate](tasks/M0-008.md) | Integrator | M0-005, M0-007 | BLOCKED | — |

**Gate from plan:** clean checkout boots locally; health endpoints and UI load; migrations repeat safely; tests pass; no external keys required. Vite production build and TypeScript checks pass; generated routes work, direct route reload succeeds, and same-origin API proxy is verified. Axios transport and TanStack Query integration tests pass; no direct component-level REST requests.

## M1

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M1-001 — Freeze project, script, USS and renderer contracts](tasks/M1-001.md) | Codex | M0-008 | BLOCKED | — |
| [M1-002 — Project and script persistence/API](tasks/M1-002.md) | Codex | M1-001 | BLOCKED | — |
| [M1-003 — Project and manual script UI](tasks/M1-003.md) | Antigravity | M1-001 | BLOCKED | — |
| [M1-004 — Trusted renderer CLI and three templates](tasks/M1-004.md) | Antigravity | M1-003 | BLOCKED | — |
| [M1-005 — Render invocation and authorized asset delivery](tasks/M1-005.md) | Codex | M1-002, M1-004 | BLOCKED | — |
| [M1-006 — M1 real-render vertical slice gate](tasks/M1-006.md) | Integrator | M1-005 | BLOCKED | — |

**Gate from plan:** actual playable 30s MP4 produced locally, no AI or paid services; another user cannot download it. Do not count a placeholder MP4 or static image as animation.

## M2

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M2-001 — Freeze run, event, task and protocol contracts](tasks/M2-001.md) | Codex | M1-006 | BLOCKED | — |
| [M2-002 — Durable ledger, outbox, leases and state machine](tasks/M2-002.md) | Codex | M2-001 | BLOCKED | — |
| [M2-003 — Run progress and recovery UI](tasks/M2-003.md) | Antigravity | M2-001 | BLOCKED | — |
| [M2-004 — Durable run API and SSE replay](tasks/M2-004.md) | Codex | M2-002 | BLOCKED | — |
| [M2-005 — Fixture LangGraph and render jobs](tasks/M2-005.md) | Codex | M2-004 | BLOCKED | — |
| [M2-006 — Real internal A2A and MCP transport](tasks/M2-006.md) | Codex | M2-005 | BLOCKED | — |
| [M2-007 — Live local fixture UI integration tests](tasks/M2-007.md) | Antigravity | M2-003, M2-006 | BLOCKED | — |
| [M2-008 — M2 durable orchestration and protocol gate](tasks/M2-008.md) | Integrator | M2-007 | BLOCKED | — |

**Gate from plan:** clicking start returns 202; refresh/reconnect preserves progress; worker restart does not redo valid assets; final video validated; cancel prevents new paid jobs (fixture equivalent).

## M3

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M3-001 — Freeze AI connections, capability, narration and preflight contracts](tasks/M3-001.md) | Codex | M2-008 | BLOCKED | — |
| [M3-002 — Planning gateway and owner-scoped connections](tasks/M3-002.md) | Codex | M3-001 | BLOCKED | — |
| [M3-003 — Connection settings and health UX](tasks/M3-003.md) | Antigravity | M3-001 | BLOCKED | — |
| [M3-004 — Fixture and Codex execution harness](tasks/M3-004.md) | Codex | M3-002 | BLOCKED | — |
| [M3-005 — Claude execution adapter](tasks/M3-005.md) | Codex | M3-004 | BLOCKED | — |
| [M3-006 — Creative settings and preflight review UX](tasks/M3-006.md) | Antigravity | M3-003 | BLOCKED | — |
| [M3-007 — Capability, budget, preflight and live graph integration](tasks/M3-007.md) | Codex | M3-005 | BLOCKED | — |
| [M3-008 — Uploaded narration and captions timing](tasks/M3-008.md) | Codex | M3-007 | BLOCKED | — |
| [M3-009 — Narration renderer and connection/preflight integration QA](tasks/M3-009.md) | Antigravity | M3-006, M3-008 | BLOCKED | — |
| [M3-010 — M3 hybrid AI gate and authorization review](tasks/M3-010.md) | Integrator | M3-009 | BLOCKED | — |

**Gate from plan:** fixture and authorized standalone planning model produce a validated plan; authorized Codex executes approved scene tasks into valid USS and real motion graphics; Claude adapter passes contract tests and an authorized smoke test or is explicitly reported blocked. Missing auth/quota gives actionable options; unsupported styles disabled; stale preflight rejected; call caps enforced; sandbox escape, cross-user binding, secret leakage, malformed output, cancellation and uncertain execution tests pass. Live smoke tests require explicit authorization; report skipped otherwise.

## M4

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M4-001 — Freeze discovery and script contracts](tasks/M4-001.md) | Codex | M3-010 | BLOCKED | — |
| [M4-002 — Fixture, Tavily and Exa search adapters](tasks/M4-002.md) | Codex | M4-001 | BLOCKED | — |
| [M4-003 — Discover and script editor UX](tasks/M4-003.md) | Antigravity | M4-001 | BLOCKED | — |
| [M4-004 — MCP research tools and research/script graphs](tasks/M4-004.md) | Codex | M4-002 | BLOCKED | — |
| [M4-005 — Full creator flow browser E2E](tasks/M4-005.md) | Antigravity | M4-003, M4-004 | BLOCKED | — |
| [M4-006 — M4 discovery and full demo gate](tasks/M4-006.md) | Integrator | M4-005 | BLOCKED | — |

**Gate from plan:** full creator workflow works without paid calls in demo mode; Tavily and Exa adapter contract tests pass, including bounded fallback and provenance. Configured live adapters can be tested separately. No research data is presented as current unless obtained live.

## M5

| Task | Owner | Depends on | Status | Assignment / evidence |
|---|---|---|---|---|
| [M5-001 — Security, auth and limits hardening](tasks/M5-001.md) | Codex | M4-006 | BLOCKED | — |
| [M5-002 — Frontend, accessibility and renderer hardening](tasks/M5-002.md) | Antigravity | M4-006 | BLOCKED | — |
| [M5-003 — Durability and protocol fault injection](tasks/M5-003.md) | Codex | M5-001 | BLOCKED | — |
| [M5-004 — Operational readiness and recovery drill](tasks/M5-004.md) | Integrator | M5-002, M5-003 | BLOCKED | — |
| [M5-005 — License, provider policy and release decision](tasks/M5-005.md) | Integrator | M5-004 | BLOCKED | — |
| [M5-006 — M5 MVP release candidate gate](tasks/M5-006.md) | Integrator | M5-005 | BLOCKED | — |

**Gate from plan:** all P0 acceptance criteria pass or are explicitly reported as blocked; no unresolved critical security issue; public deployment is not implied by a passing local demo.
