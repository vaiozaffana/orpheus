# Orpheus — Agent coordination protocol

This is a proposed development workflow, not Orpheus product runtime architecture. The original implementation plan remains the product contract. The two development agents are Codex and Antigravity; the runtime harnesses in P0 remain Fixture, Codex and Claude as specified. Herdr is a control/monitoring surface, not a source of truth, merge authority or security boundary.

## 1. Roles and ownership

| Area | Default writer | Notes |
|---|---|---|
| apps/api, apps/worker, packages/db, packages/queue, packages/ai | Codex | Paths verified in M0; new package only where reuse justifies it |
| packages/contracts | Codex | Antigravity read-only review; aligned Pydantic/Zod and canonical USS |
| apps/web, packages/api-client, packages/ui, apps/renderer | Antigravity | Renderer new in M1, verify actual tree |
| packages/storage | Assigned per task | TS package exists per plan; Python boundary needs approved ADR |
| Root config, locks, CI, Docker lifecycle, canonical status, assignments, task board | Integrator | Explicit serialized leases only |
| docs/decision, guides | Per assigned filename | No concurrent edits to same document |
| Task-specific handoff | Assigned owner | Other agents read only |

Integrator = human or separately authorized agent session. With only two coding agents, use Codex in a distinct integration session only after its implementation session stops or use a human terminal. Do not run a third uncontrolled coding process. Human owns material architecture changes, paid/live approvals and main merge decisions.

## 2. State machine and assignment

- BLOCKED: prerequisites not DONE, no execution. READY: prerequisites DONE and milestone allowed, but not yet assigned.
- IN_PROGRESS: integrator commits an active assignment and resource leases, records base/contract SHA, creates isolated worktree; only then agent starts.
- REVIEW: owner submits exact final HEAD and handoff; changes not yet integrated. CHANGES_REQUESTED: owner repairs within same approved scope, new review required.
- INTEGRATED: reviewed exact HEAD merged serially, integration checks pending. DONE: all required task checks pass on integrated revision and integrator records evidence. Only DONE unblocks dependencies.
- BLOCKED_EXTERNAL: specific missing auth/license/dependency with evidence, not DONE. Conditional milestone decision only if plan explicitly allows a blocker (e.g. M3 Claude smoke) and human approves. For an optional blocked subtask required by downstream DAG, integrator must document approved exception, fixture contract evidence and explicit dependency resolution before releasing it; never silently flip status to DONE.
- Gate tasks require human decision. On FAIL remain in milestone. No M6–M8 until P0 decision.

Assignments are committed centrally in docs/agent-operations/ASSIGNMENTS.md, using template. Initial board has two READY audits only, both still unassigned. Each agent reads assignment snapshot and task from its starting commit. A worktree never receives central edits automatically: integrator communicates updated scope or cancel through Herdr and explicit commit SHA; agent must stop on revocation, no continuous self-claim polling. If a new assignment revision is needed, pause, preserve work and restart from approved updated base, or merge/rebase only the agent's own branch under integrator direction; no rewriting shared history.

## 3. Contract-first handshake

1. Codex proposes the minimal versioned contract in its assigned task branch: endpoints/errors, Pydantic/Zod, USS/event/tool schemas and deterministic fixtures as applicable. Do not introduce hypothetical APIs beyond current milestone.
2. Antigravity reviews the exact proposal HEAD read-only from Git or an isolated checkout, reports consumer issues, not edits. Owner fixes. Integrator validates and integrates approved contract commit. Record contract SHA and example fixtures.
3. Both agents start implementation tasks from milestone commits containing that freeze. Consumer may build on fixture API and provider may implement real API independently; no mock is accepted as real integration.
4. A contract change request identifies impacted paths and tasks. Pause affected tasks, human approves material changes, owner updates schema/fixtures, reviewer rechecks, integrator refreezes and issues new assignments. No silent drift.

## 4. Shared resource leases and dependency changes

An exact allowed-path list is mandatory even when task spec lists broad maximum scopes. Integrator checks active assignments for overlap before dispatch; serialize paths, migrations and shared file updates. No two writers to the same path even in different worktrees; split task if necessary. Include tracked generated routes, tests, docs and ADR filename.

For dependency additions, agent proposes package/version/manifest and reason before install. Integrator either prepares an integrated manifest+lockfile commit first or gives one task an exclusive manifest+lockfile lease and pauses other dependency writers. Review matching manifest/lock diff and frozen install. Never discard or regenerate another task's lockfile changes. Migration author holds exclusive migration lease; review parent revision, test upgrade/repeat on disposable Postgres, no reset or destructive shared downgrade.

Runtime: use separate disposable test DB names, queue/key isolation verified by repository, storage roots and ports; otherwise serialize tests or separate instances. Only integrator manages Docker start/stop; compose project name alone does not prevent port or external-volume collision. No `down -v`. One render/full E2E slot at a time on constrained laptop. Agent-specific `.env` untracked, sanitized, never copy live secrets or auth cache. Use fixture planning/harness/search/storage and disable live flags. Shared infrastructure is read-only unless leased. Worktrees share Git refs/objects, so prohibit force changes and shared branch writes.

## 5. Review, integration and handoff

Owner commits implementation first, then task handoff. Report final HEAD in terminal/PR rather than embedding its own SHA. Review exact HEAD from assigned base; compare path list including rename/deletion, inspect untracked files, verify dependency ancestry and freeze. Reviewer uses REVIEW template and only reports findings. Integrator merges one approved HEAD at a time on milestone branch; review actual combined diff and rerun appropriate checks. If merge fails, abort safely or resolve only after an explicit owner-approved scope; no both-agent conflict fixes. Record source/integration SHAs and tests centrally, release leases, mark DONE only after checks. Integrated predecessor handoffs become visible to newly assigned agents via their base commit; do not assume live shared files.

If a check is flaky or unavailable: report FAIL/NOT_RUN/BLOCKED with command, error and reason. Fix or request documented conditional exception where the product plan permits it. Stop for critical security issues. Never fabricate a render, live integration or test result.

## 6. Milestone and release policy

Follow M0–M5 in order. Each gate uses original section 10 plus relevant section 6A/11 checks, verified integration SHA and human approval. M0 audits only, then fill gaps; no scaffolding. M1 actual playable local 30s MP4; M2 real A2A/MCP HTTP fixture path and durable recovery; M3 authorized live only with verified permissions and explicit approval; M4 both search adapters and real offline creator flow; M5 security, fault injection, licensing and release review. Public SaaS not implied. Keep paid flags off by default and no P1/P2 early.

## 7. Communication channel

Herdr pane messages are ephemeral notifications; Git commits + assignment + task-specific handoff are durable evidence. Recommended notification: `TASK | STATUS | BRANCH | HEAD | HANDOFF PATH | BLOCKER`. The integrator sends revised assignment IDs explicitly. Do not place tokens or private provider data in any prompt or terminal report. Keep cross-agent review read-only.

**SHA convention:** base SHA is the immutable reviewed baseline ancestor; launch SHA is the actual starting HEAD after assignment metadata is committed, reported externally to avoid a self-referential SHA. Use launch SHA for task diff and verify baseline ancestry. Record both in handoff and review; a subsequent approved scope revision has a new assignment ID.
