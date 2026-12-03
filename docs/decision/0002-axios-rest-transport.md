---
status: accepted
date: 2026-12-03
supersedes: []
superseded_by: null
---

# Use Axios for the shared browser REST client

## Context

[Decision 0001](0001-python-services-and-moon.md) retained browser Zod contracts and introduced a typed fetch client during the migration to FastAPI. Orpheus needs a consistent request deadline, cancellation, and error handling as the API grows.

## Decision

Use one configured Axios transport per `@repo/api-client` instance, with its browser fetch adapter, cookie credentials, and a ten-second REST timeout. Reuse the public endpoint functions and Zod parsers. Keep session cookies and unsafe-request Origin validation in FastAPI. The default browser base URL is `/api`, mounted by the Vite and Caddy reverse proxies. Explicit API origins remain configurable.

## Consequences

Keeping the previous hand-written fetch transport would require implementing deadline and error normalization directly. Axios adds a dependency and keeps those transport details within the existing package boundary. TanStack Query owns server state and retries. Future run events use native EventSource with a same-origin session as defined by the implementation plan.
