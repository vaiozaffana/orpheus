---
status: accepted
date: 2026-12-04
supersedes: []
superseded_by: null
---

# Durably coordinate fixture production in PostgreSQL

## Context

Video production spans browser connections and Celery worker lifetimes. M2 requires a frozen script and settings, ordered progress, and a resumable path through planner and executor boundaries.

## Decision

PostgreSQL owns the run, fixture plan, job, scene, artifact, usage, event, inbox, and outbox ledgers. Accept a run and its first delivery in one transaction. Celery Beat claims due outbox rows and retries Redis delivery. The run worker holds a PostgreSQL advisory lock while advancing a versioned LangGraph thread. Row leases and fencing protect commits. LangGraph checkpoints hold IDs and resume at an interrupt once the corresponding agent task is terminal.

Use Python A2A SDK 1.4.0 with A2A 1.0 JSON-RPC for planning and scene task handoffs. The receiver persists the message hash, internal operation, server task, and outbox before returning acceptance. Use MCP SDK 2.3.0 with Streamable HTTP and the stable 2025-11-25 initialize handshake. Scope tool discovery and calls to planning, execution, and graph identities. A short-lived loopback service credential binds audience, role, run, owner, and fence. Retain event and tool history in PostgreSQL so reconnects do not depend on transport sessions. [A2A 1.0](https://a2a-protocol.org/v1.0.0/specification/) · [MCP 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)

## Consequences

The fixture processes scenes sequentially. The worker reuses validated scenes on user-authorized resume and verifies previously written MP4 bytes before attaching the final asset. Each run reserves zero dollars for fixture jobs. Live adapters and credential resolution remain M3 work. [Development runbook](../RUNBOOK.md#run-m2-fixture-production)
