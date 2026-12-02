# Active assignments and resource leases

> Initial state: no assignment, no resource lease, no approval. Sole writer: integrator. Commit assignment changes on milestone branch before creating task worktrees; agents receive the exact assignment snapshot SHA.

| Assignment ID | Task | Owner | Attempt | Branch | Worktree | Base SHA | Contract SHA | Status |
|---|---|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — | — | UNASSIGNED |

## Assignment records

For each task, append a record using `../agent-templates/ASSIGNMENT.md`. Include approved exact write paths, runtime resources, dependency tickets, approvals, handoff path and lease expiry/release conditions. Keep historical records. An agent may not use a stale record as permission to start another task.

## Exclusive resources

| Resource | Holder | Lease | Release evidence |
|---|---|---|---|
| Root lockfiles / manifests / CI | NONE | — | — |
| Alembic migration chain | NONE | — | — |
| Shared contract schema | NONE | — | — |
| Docker lifecycle | Integrator only | — | — |
| Full E2E / real render slot | NONE | — | — |
| Live external calls | DISABLED | — | — |

If concurrent tasks need the same file/resource, serialize or split the task and approve a new assignment. Do not silently share a lease.
