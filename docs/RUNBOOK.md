# Orpheus — Development Runbook

> Development supplement. Preserve existing application operations and recovery instructions. Add actual operational procedures as milestones are implemented.

## Start or resume

Read `AGENTS.md`, the implementation plan, current status and relevant guides. Inspect `git status`, `git branch --show-current`, `git worktree list` and existing commits. Use a single active Codex development session on the appropriate milestone branch. Preserve dirty files and any previous multi-agent commits. Never reset or force-remove a worktree. Resume an existing milestone branch when appropriate.

## Local checks

Verify actual Moon tasks, dependency pins, local ports, database and Redis isolation, and fixture storage before running tests. Use existing project tooling. Candidate commands from the plan include `moon setup`, `pnpm install`, `uv sync --frozen --all-packages --all-groups`, `pnpm db:migrate`, `pnpm check`, `pnpm typecheck`, `pnpm test`, and `pnpm build`. Run migrations only against an approved database. Do not delete volumes or expose credentials. Use fixtures without external paid calls.

## Failure or interruption

Inspect Git and application state before restarting. Preserve changes and commits; update status with actual evidence and blockers. Resume the same milestone branch. Fix regressions without rewriting shared history; do not mark a failed or untested gate passed. Report missing credentials, licenses or unsupported integrations; never bypass safety controls. For exposed credentials or unexpected live calls, stop affected work, notify the operator and follow approved rotation/recovery procedures.

## Completion

Review the milestone diff, run the required acceptance gate, update status, commit scoped changes and report the final SHA. Ask for user approval before merging, pushing, removing old branches/worktrees or starting the next milestone.
