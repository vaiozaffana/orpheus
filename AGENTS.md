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
- Merge into `main`, push to a remote, delete old branches/worktrees, or begin the next milestone only with explicit user approval. A failed or blocked gate does not authorize milestone advancement.

## Implementation

- Treat `docs/IMPLEMENTATION_PLAN.md` as the product contract. Follow milestone order, implement the smallest working vertical slice, and satisfy its acceptance criteria. Do not implement later milestones early or expand scope without approval.
- Preserve existing Moonrepo architecture, package boundaries, dependency pins and auth conventions. Keep Pydantic/Zod contracts and consumers aligned. Verify official documentation for the actual dependency versions; record material architecture decisions in `docs/decision/` and request approval before changing the product contract.
- Use offline fixtures by default. Do not make paid API calls, provision services or enable live execution without explicit permission. Never invent endpoints, SDK methods, capabilities, metrics or prices. If credentials or licenses are missing, implement fixture-backed contracts where possible and report blockers honestly.
- Never expose or commit secrets, bypass authorization or failing tests, execute untrusted generated code, reset databases, delete volumes, or perform destructive migrations. Use isolated test resources and trusted renderer code.

## Mandatory review and pull request skills

- After completing each implementation task (including a feature, refactor, or bug fix), and before submitting a milestone, explicitly invoke the installed `$code-review-and-quality` skill. Locate and read its installed `SKILL.md` and follow its instructions; upstream reference: https://github.com/addyosmani/agent-skills/blob/main/skills/code-review-and-quality/SKILL.md. Do not substitute an informal self-review or silently skip the skill. Use Codex for the review; do not launch another coding agent.
- Review the task diff against its requirements, and at the milestone gate review the complete branch diff against the approved baseline. Assess correctness, readability and simplicity, architecture, security, and performance. Review tests and evidence, classify findings by severity, fix required and critical findings within scope, rerun affected checks, and repeat review until no merge-blocking findings remain. Record unresolved optional findings and any pre-existing issues honestly.
- Once the milestone implementation, required tests, and review have passed, update the implementation status and commit the final reviewed changes. Verify the clean checkout and exact commit to be submitted. If review fixes change the submitted code, reverify it before proceeding.
- Then explicitly invoke `$create-pr` by reading and following `~/projects/orpheus/.agents/skills/create-pr/SKILL.md`. Verify the intended remote, head milestone branch, and approved base branch. Create one PR per milestone (or update the existing PR for that branch instead of creating a duplicate). Include the scope, actual test evidence, review outcome, and known limitations in the PR description, following the local skill's format.
- Do not create a ready-for-review PR if required checks, review, or the milestone gate are blocked. If either skill is missing, unreadable, or incompatible with repository safety rules, or if PR creation fails, report the blocker and stop the affected workflow; do not install a replacement, invent a PR URL, or silently bypass the skill. Never auto-merge or start the next milestone without user approval.

## Finish and resume

- Run relevant existing checks, lint, type checks, tests, builds and smoke tests; verify the milestone gate from the implementation plan. Review the complete diff, including generated and untracked files. Fix failures within scope; report any checks not run and why.
- Update only the relevant milestone entry in `docs/IMPLEMENTATION_STATUS.md` with branch, actual changes, test commands/results, remaining work, blockers and gate status (`IN_PROGRESS`, `PASSED`, or `BLOCKED`). Update affected guides, decisions and `docs/RUNBOOK.md` when needed. Never overwrite earlier evidence.
- Follow the mandatory skill sequence above. Report the branch, final commit SHA, completed work, tests, review findings and their resolution, gate status, PR URL and state (if created), blockers, and recommended next step. Never claim a test, review, or PR operation succeeded without evidence.
- Stop after the milestone PR is created or updated, or when a blocker prevents completion. Wait for user review and approval before merging or advancing. If work is incomplete, resume the same branch and milestone in the next session. No separate handoff document is needed.

