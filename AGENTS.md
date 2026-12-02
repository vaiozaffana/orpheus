# Orpheus — Shared multi-agent instructions

> Merge this section into existing AGENTS.md; preserve all original repository instructions. These coordination rules supplement the product plan. If a conflict exists, stop and ask the integrator; never silently change the product contract.

## Before touching files

Read README.md, docs/README.md, docs/IMPLEMENTATION_PLAN.md, docs/IMPLEMENTATION_STATUS.md, docs/AGENT_COORDINATION.md, docs/TASK_BOARD.md, your task and assignment, integrated predecessor handoffs, applicable guides and accepted ADRs. Use existing Moonrepo; inspect actual files and dependencies before changes. No replacement scaffold.

One active task per implementation agent; one writer per path or exclusive resource. A task marked READY is not authorization. Verify owner, branch, physical worktree, assigned base, contract revision and allowed paths. Never edit another worktree or shared integration branch. If no current explicit assignment, stop.

## Development rules

- Implement only the assigned milestone/task and smallest useful slice. No later milestone work, implicit architecture changes or arbitrary scope expansion.
- Codex owns core/backend and contract implementation; Antigravity owns frontend/creative/renderer; integrator alone owns central coordination, merges and shared leases. Exceptions require an explicit assignment revision.
- Shared contracts are frozen and integrated before consumers start. Read-only cross-review; fixes by the assigned owner. Do not invent an endpoint or schema. Changes require a change request and new freeze.
- No root config, lockfile, manifest, migration, CI or other shared path writes unless specifically leased. Generated tracked files must be included in assigned scope.
- Preserve user changes, never force-push, reset shared branches, delete volumes, run destructive migrations or stage unrelated changes. Do not spawn agents or self-merge. Use safe isolated tests.
- Default to offline fixtures, no external paid calls or provisioning without human authorization. No secrets in commits, reports, browser storage or agent context. No arbitrary generated executable code in Orpheus runtime. Never invent provider functionality; verify installed versions.
- Worktree is not a security sandbox. Use tool permissions and filesystem/runtime isolation; do not bypass them.

## Completion protocol

Run applicable checks, record exact commands and actual results, inspect full diff including untracked files, commit scoped changes, fill your task-specific handoff and commit it. Include code commit SHA in report, final HEAD outside report. Report REVIEW or BLOCKED; stop. Never claim test success without execution. Only integrator records integration/DONE, updates TASK_BOARD and IMPLEMENTATION_STATUS, and releases leases. Human approval is required for material changes, milestone advancement and any live calls.
