# Orpheus — Development Runbook

> Development supplement. Preserve existing application operations and recovery instructions. Add actual operational procedures as milestones are implemented.

## Start or resume

Read `AGENTS.md`, the implementation plan, current status and relevant guides. Inspect `git status`, `git branch --show-current`, `git worktree list` and existing commits. Use a single active Codex development session on the appropriate milestone branch. Preserve dirty files and any previous multi-agent commits. Never reset or force-remove a worktree. Resume an existing milestone branch when appropriate.

## Local checks

Verify actual Moon tasks, dependency pins, local ports, database and Redis isolation, and fixture storage before running tests. Use existing project tooling. Candidate commands from the plan include `moon setup`, `pnpm install`, `uv sync --frozen --all-packages --all-groups`, `pnpm db:migrate`, `pnpm check`, `pnpm typecheck`, `pnpm test`, and `pnpm build`. Run migrations only against an approved database. Do not delete volumes or expose credentials. Use fixtures without external paid calls.

For M0, apply `pnpm db:migrate` twice against a fresh isolated PostgreSQL database and confirm `moon run db:migration-check` reports one head. Send a validated example job via `repo_queue.enqueue_example_job` using the isolated Redis worker and check its result. Verify `/api/health/live` and `/api/health/ready` through Vite and the built SPA's Caddy proxy. In a fresh browser profile, open `/profile` directly, register through the normal auth form, save a profile update, reload the route, sign out and switch accounts. An untrusted Origin should receive a 403 on an unsafe request and the browser's active session should remain valid.

## Render a local project

Set `NODE_ENV=development` and `STORAGE_BACKEND=fixture`. Start FastAPI and the operator shell with the same isolated `DATABASE_URL` and absolute `STORAGE_FIXTURE_DIR`. Apply migrations with `pnpm db:migrate`. Keep the fixture directory writable only by the local operator. Install Chromium or Chrome and set `ORPHEUS_CHROME_EXECUTABLE` to its absolute path. Put FFmpeg and FFprobe on `PATH` or supply their paths through `ORPHEUS_FFMPEG` and `ORPHEUS_FFPROBE`.

Create a project at `/projects`, save a manual script revision, and copy the project UUID from the URL. Keep the fixture script short enough to fit 16 short scenes.

```sh
cd apps/api
uv run --all-packages --all-groups python scripts/render_project_fixture.py <project-uuid>
```

The command prints an asset UUID after the video passes media checks and is attached to the saved revision. Refresh the project to download it. Caption timings are estimated by dividing the selected duration across the script segments.

For the M1 gate, set `M1_SMOKE_DATABASE_URL` to a disposable migrated PostgreSQL database. Run `uv run --all-packages --all-groups python scripts/smoke_m1.py /tmp/<new-evidence-dir>` from the repository root. It creates two test accounts, renders a 30-second project and writes `verified.mp4` after checking ownership and download headers. The renderer also validates stream metadata, full decode, and animated sample frames before publishing.

## Failure or interruption

Inspect Git and application state before restarting. Preserve changes and commits; update status with actual evidence and blockers. Resume the same milestone branch. Fix regressions without rewriting shared history; do not mark a failed or untested gate passed. Report missing credentials, licenses or unsupported integrations; never bypass safety controls. For exposed credentials or unexpected live calls, stop affected work, notify the operator and follow approved rotation/recovery procedures.

## Completion

Review the milestone diff, run the acceptance gate, update status, and commit scoped changes. Run `changes-verification` in strict mode on the final SHA, then use `create-pr` to push and open or update the milestone pull request for review. Ask for user approval before merging, removing old branches/worktrees, or starting the next milestone.
