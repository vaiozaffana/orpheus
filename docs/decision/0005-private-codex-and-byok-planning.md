---
status: accepted
date: 2026-12-04
supersedes: []
superseded_by: null
---

# Bind Codex to the private installation operator

## Context

M3 uses one standalone planner and one live execution harness for native motion graphics. The internal deployment binds execution to a single authorized Orpheus operator. Fixture production remains available for local development and CI.

## Decision

Use Codex CLI 0.173.0 with the operator's official ChatGPT sign-in. Run it from a fresh workspace in a dedicated non-root service. The service owns its auth directory. Orpheus selects an opaque, operator-bound runtime and passes only approved scene intent and a response schema through a restricted Unix socket. Use ephemeral read-only sessions with shell tools, user configuration, MCP servers, apps, plugins, and web search disabled. The runner's network can reach only the operator's restricted egress proxy. [Codex authentication](https://learn.chatgpt.com/docs/auth) · [Non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) · [Pinned configuration schema](https://raw.githubusercontent.com/openai/codex/rust-v0.173.0/codex-rs/core/config.schema.json)

The worker acts as the MCP host bridge. Its existing A2A handoffs and scoped MCP calls read the approved revision and publish validated USS. The runner receives neither MCP credentials nor access to Orpheus storage or the database. Codex is the only live execution adapter.

Planning uses owner-owned credentials and Chat Completions on an operator-approved HTTPS origin and API prefix. Encrypt the key with AES-GCM bound to its owner, connection, and base URL. Resolve approved origins to public IPs and connect to an inspected address while authenticating the original TLS hostname. A connection revision freezes the model and key selection in preflight.

## Consequences

The planner and Codex have independent call limits and no automatic provider fallback. An interrupted or uncertain external call requires operator review before a new run. Provider usage can outlive cancellation. Subscription capacity and unconfigured gateway pricing are shown as unknown. The operator explicitly accepts that exposure for each live plan. An authorized run is required to verify live generation. [Private runtime runbook](../RUNBOOK.md#run-m3-private-production)
