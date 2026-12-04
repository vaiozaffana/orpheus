# Orpheus — Codex Development Rules

## Before starting

- Read `README.md`, `docs/README.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/IMPLEMENTATION_STATUS.md`, and applicable guides and accepted decisions under `docs/decision/`.
- Inspect `git status`, current branch, worktrees, tracked files, dependency versions, Moon tasks and existing tests. Preserve existing code and user changes; never scaffold a replacement monorepo.
- Find the first incomplete milestone in the implementation plan (M0–M5 for P0). Verify the preceding gate and actual repository state; do not trust unchecked or stale status alone. Work only on the milestone authorized by the user.
- Write a short implementation checklist in the session before editing. No separate task files are required.

## Git workflow

- Before implementing a new milestone, create one new branch using `m<milestone>/<what-a-task>` (lowercase, kebab-case, descriptive English slug). Examples: `m0/audit-repository`, `m1/projects-and-renderer`, `m2/durable-orchestration`.
- Use the verified, approved baseline containing all preceding milestone changes. Normally this is `main` after the previous milestone has been approved and merged. Do not branch from stale `main` or an arbitrary agent branch. If the approved baseline is unclear, stop and report it.
- With a clean working tree, use `git switch -c <branch> <approved-base>`; verify the resulting branch and HEAD before editing. If the correct milestone branch already exists, inspect and resume it rather than resetting or creating a duplicate. If old multi-agent branches contain work, preserve and reconcile it before starting.
- Keep all work for the same milestone on that branch, including fixes and resumed sessions. Make focused commits with descriptive messages; stage only intended changes. Never implement directly on `main`, force-push, discard user changes, or rewrite shared history.
- Push the verified milestone branch to `origin` as part of opening or updating its review pull request. Merge into `main`, delete old branches/worktrees, or begin the next milestone only with explicit user approval. A failed or blocked gate does not authorize milestone advancement.

## Implementation

- Treat `docs/IMPLEMENTATION_PLAN.md` as the product contract. Follow milestone order, implement the smallest working vertical slice, and satisfy its acceptance criteria. Do not implement later milestones early or expand scope without approval.
- Preserve existing Moonrepo architecture, package boundaries, dependency pins and auth conventions. Keep Pydantic/Zod contracts and consumers aligned. Verify official documentation for the actual dependency versions; record material architecture decisions in `docs/decision/` and request approval before changing the product contract.
- Use offline fixtures by default. Do not make paid API calls, provision services or enable live execution without explicit permission. Never invent endpoints, SDK methods, capabilities, metrics or prices. If credentials or licenses are missing, implement fixture-backed contracts where possible and report blockers honestly.
- Never expose or commit secrets, bypass authorization or failing tests, execute untrusted generated code, reset databases, delete volumes, or perform destructive migrations. Use isolated test resources and trusted renderer code.

## Finish and resume

- Run relevant existing checks, lint, type checks, tests, builds and smoke tests; verify the milestone gate from the implementation plan. Review the complete diff, including generated and untracked files. Fix failures within scope; report any checks not run and why.
- Update only the relevant milestone entry in `docs/IMPLEMENTATION_STATUS.md` with branch, actual changes, test commands/results, remaining work, blockers and gate status (`IN_PROGRESS`, `PASSED`, or `BLOCKED`). Update affected guides, decisions and `docs/RUNBOOK.md` when needed. Never overwrite earlier evidence.
- Commit intended changes, then run the `changes-verification` skill in strict mode on the final `HEAD`. Include the milestone acceptance checks and all locally runnable CI checks. Confirm the receipt matches the final SHA and every check passed. Re-run verification after any new commit.
- When the milestone gate and strict verification pass, immediately use the `create-pr` skill to push the branch and open or update its pull request against the verified base. Include the final SHA, completed work, checks and results, and remaining remote checks in the PR description. Report the PR link and stop for user review there.
- If a gate is incomplete or blocked, report the blocker and resume on the same branch and milestone. No separate handoff document is needed.
