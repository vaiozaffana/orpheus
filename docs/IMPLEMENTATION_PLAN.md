# Orpheus — AI Animation Automation / Codex Implementation Plan

> Status: proposed MVP specification, not an implemented application.  
> Target: local-first/private MVP with existing multi-user boundaries; public SaaS deferred pending harness authorization and isolation review.  
> Product name: `orpheus` (existing repository).  
> Core stack: React/Vite + TanStack Router/Query/Form + FastAPI + LangGraph + standalone planning LLM (custom OpenAI-compatible gateway) + execution harness adapters (Codex / Claude Code) + A2A + MCP Streamable HTTP + PostgreSQL + Celery/Redis + Remotion/FFmpeg.

## 0. Instructions for Codex

Development uses a single Codex agent. Follow the branch and completion workflow in `AGENTS.md`. No development task board, assignment, integrator, or per-task handoff files are required. Runtime A2A/MCP task delegation and durable handoffs remain mandatory P0 product requirements.

Treat this README as the implementation contract. Build working vertical slices in milestone order, not a collection of placeholders. Inspect the existing repository first; preserve working code, conventions, and user changes. This is an existing Moonrepo monorepo; do not scaffold a replacement. Read the original root README and docs/README.md plus relevant guides and accepted decisions before editing. If this plan replaces the root README, preserve the original setup instructions and links (or store this plan as docs/IMPLEMENTATION_PLAN.md instead). Do not rename the product or change the core stack without recording the reason and requesting approval for material scope changes.

For each milestone:

Before editing, create or resume its dedicated `m<milestone>/<what-a-task>` branch from the approved baseline as specified in `AGENTS.md`.

1. Inspect existing code, dependency versions and applicable official documentation. Write a short task plan before editing.
2. Implement the smallest end-to-end working slice, including migration, API, UI and tests where applicable.
3. Run relevant tests, linting, type checks and smoke tests. Fix failures before moving on. Never claim tests passed if they were not run.
4. Update `docs/IMPLEMENTATION_STATUS.md` with completed tasks, commands/results, known failures, design decisions and the next task. Use the existing `docs/decision/` convention for architectural decisions and `docs/RUNBOOK.md` for recovery instructions.
5. Keep external paid calls disabled by default; use deterministic fixtures and a real local renderer in demo mode. Do not create paid resources, provision cloud services or make paid model requests without explicit permission.
6. Do not invent provider endpoints, model IDs, feature support, prices or SDK methods. Pin compatible dependency versions in lockfiles; use the installed version's documentation. Prefer small, typed modules to generic frameworks and unnecessary abstractions.
7. Do not hardcode secrets, commit `.env`, expose API keys to the frontend, or execute code supplied by users/LLMs. Do not bypass failing tests or authorization checks to make a demo work.
8. If blocked by an unavailable credential, license or external dependency, implement the adapter contract and fixture-backed tests, document the blocker, and continue with unrelated work. Never label a mock integration as a live one.

**Definition of done:** a user can discover a topic (live research when configured), choose it or enter their own, auto-generate or write a script, choose creative settings, see an accurate capability/budget preflight, start production, observe durable progress, and download a valid MP4. A user with an authorized standalone planning model and execution harness can produce real motion graphics without a video-generation model. Demo mode must demonstrate the same flow without paid APIs.

## 1. Product vision and scope

Build an autonomous content production studio for nontechnical creators: **From idea to animation, one workflow.** Users select outcomes, not model IDs. LangGraph coordinates creative decisions and production steps; a deterministic capability service resolves which planning models, execution harnesses and tools can actually satisfy them.

### MVP (P0)

- Account/session, project dashboard, project isolation, AI connection settings.
- Hybrid AI architecture: standalone text/reasoning models for planning via one custom OpenAI-compatible adapter (BYOK), and fixture/Codex execution harnesses followed by Claude Code / Claude Agent SDK subject to permitted authentication. No standalone image/video inference or broad model catalog in P0. Local/private deployment first.
- Internal A2A task delegation and MCP Streamable HTTP tool access with durable handoffs, scoped authorization and recovery (section 6A).
- Topic discovery: Trending, Emerging, Underrated, Evergreen, plus manual topic. Display source links, timestamps and confidence; no invented metrics.
- Auto-generated editable script or manual script; explicit confirmation before production.
- Vertical 9:16 videos, 30 or 60 seconds, Indonesian and English; 720x1280 at 30 fps. Ship 3 native templates: kinetic typography, fact cards and simple animated diagrams.
- Capability-aware preflight, user budget limit, optional narration, subtitles, real MP4 rendering, progress, cancellation, recovery and download.
- Use standalone planning models for research synthesis, script, storyboard, scene intent and semantic QC. Use the selected execution harness to implement approved scene tasks into validated USS manifests using bounded tools; trusted renderer code generates MP4. Captions-only and uploaded narration are P0; standalone TTS inference is deferred. Voice is never silently removed.
- Support regenerate/retry of failed scenes without redoing successful scenes; user-driven selective regeneration may follow as P1.

### P1 and P2 (explicitly out of MVP)

P1: image generation + illustrated animation, generative video clips via a verified adapter, scene-selective regeneration, additional aspect ratios/templates and preview player.

P2: broader standalone media model APIs, additional gateways/direct providers, live TTS, public multi-tenant harness hosting subject to policy review, platform-managed credits and billing (Easy Mode), brand memory, batch production, scheduling/publishing, advanced editor and character-consistency controls.

Do not implement these early at the expense of a working P0. Keep extension interfaces compatible. Production readiness for advanced modes must report `not_supported_by_platform` until the implementation is complete, even if the connected harness advertises relevant tools.

## 2. UX contract

```mermaid
flowchart TD
    A[Create project] --> B[Discover topics or enter topic]
    B --> C[Select topic]
    C --> D{Script method}
    D -->|Auto| E[Generate and edit script]
    D -->|Manual| F[Write script]
    E --> G[Creative settings]
    F --> G
    G --> H[Preflight and estimate]
    H -->|Missing capability or budget| I[Explain issue and offer alternatives]
    I --> G
    H -->|Ready| J[Confirm script and budget / Let's make it]
    J --> K[Production graph]
    K --> L[Progress and recovery]
    L --> M[Preview and download MP4]
```

Screens: Dashboard; Discover; Script editor; Creative settings; Production review; Run progress; Video result; Connections. Use a responsive, accessible layout, clear empty/error/loading states, and simple language. Make reconnect, retry and resume visible when relevant. Require base URL, model ID and API key in planning connection settings; normal production screens use a saved connection without exposing these details. Always distinguish demo content from current live research.

Preflight outcomes: `ready`, `needs_action`, `unsupported`. Example: “Your planning model and execution harness are ready. Motion graphics are supported. Upload narration or choose captions-only.” If a requested mode is unavailable, offer alternatives and require consent; never silently switch style, provider/payment source or narration mode.

## 3. Architecture and ownership

```mermaid
flowchart LR
    UI[React SPA - Vite + TanStack Router] -->|REST + SSE| API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> OB[Transactional outbox]
    OB --> RQ[Redis / Celery broker]
    RQ --> W[Python production worker]
    W --> LG[LangGraph production graph]
    LG --> PG
    LG --> CAP[Capability and budget service]
    CAP --> PL[Standalone planning model adapter]
    PL --> OR[Custom OpenAI-compatible BYOK]
    CAP --> AD[Execution harness adapters]
    AD --> EXT[Isolated Codex or Claude runner]
    LG --> A2A[Internal A2A agent endpoints]
    A2A --> MCP[Internal MCP Streamable HTTP tools]
    MCP --> SEARCH[Tavily / Exa adapters]
    LG --> RJ[Render job dispatcher]
    RJ --> RW[Node.js Remotion renderer]
    RW --> FF[FFmpeg / ffprobe]
    W --> S3[(Cloudflare R2)]
    RW --> S3
    PG --> API
```

- **Frontend:** React + Vite + TypeScript + Tailwind CSS, TanStack Router (file-based routes), TanStack Query (server state), TanStack Form (forms), Axios (HTTP transport). Static SPA; FastAPI owns all backend logic. Same-origin reverse proxy for API and SSE; do not expose credentials.
- **FastAPI:** REST, authorization, validation, project lifecycle, preflight, signed URLs, SSE. No long generation or rendering inside HTTP handlers or `BackgroundTasks`.
- **LangGraph:** typed state, conditional edges, checkpointing, creative agents, controlled tool execution; PostgreSQL checkpointer (`langgraph-checkpoint-postgres`). Compile versioned graphs. Store `thread_id = run_id`; never reuse it between users or unrelated runs.
- **Celery + Redis:** dispatch/execute bounded jobs and retry transient failures; PostgreSQL remains the authoritative state. Use separate queues for AI, research and rendering; production graph advances via worker tasks, not browser connections. Begin with a single production worker and bounded concurrency.
- **Renderer:** isolated Node.js process/container using Remotion's trusted compositions; FFmpeg/ffprobe for normalization, encoding and validation. Use an internal authenticated interface or a dedicated Celery worker invoking the packaged Node CLI with a validated manifest, no shell interpolation. Choose the latter for P0; document resource limits.
- **PostgreSQL:** SQLAlchemy 2, Alembic, application data, outbox, job ledger and LangGraph checkpoint tables. **Object storage:** Cloudflare R2 (private buckets, S3-compatible API); offline filesystem fixture for demo/CI, optional isolated R2 development bucket. **Observability:** structured logs, request/run correlation IDs, optional redacted tracing.

Use a modular monolith plus separate worker processes, not a collection of microservices. Retain Moon 2, Node 24, pnpm 10, Python 3.12 and uv as pinned by the existing workspace; verify actual pins locally. Retain root uv/pnpm lockfiles, Moon tasks, Oxc configuration and existing Python lint/test tooling. Add Vitest/Playwright only where missing and needed.

### Frontend implementation contract

- Use a client-rendered React SPA with Vite; no Next.js, TanStack Start, SSR, server functions, or separate frontend application server. FastAPI is the sole application API. Node remains necessary for frontend builds and the existing Remotion renderer, not for serving application logic.
- Install `@tanstack/react-router`, `@tanstack/react-query`, `@tanstack/react-form`; add `@tanstack/router-plugin` before the React plugin in Vite, with automatic route code splitting. Generate typed routes at build time. Use development-only Router and Query devtools. Lock compatible dependency versions and use `pnpm`.
- Use `QueryClientProvider` and typed router context. Route loaders prefetch with `ensureQueryData`; components consume the same query options and keys. Set router preload stale time to zero when Query owns cache freshness. Never duplicate server state in a global store. Scope queries to the authenticated session and clear the cache on logout/account switch.
- Use TanStack Form for connection, script, creative settings and confirmation forms. Validate locally with typed schemas (Zod or equivalent), surface FastAPI field errors, disable duplicate submission, and keep server validation authoritative. Never persist API keys in browser storage or query caches.
- Use TanStack Table only when project history or harness registry tables actually require sorting/filtering/pagination; TanStack Virtual only for measured large-list performance needs. Defer both until justified. Do not adopt every TanStack package merely for consistency.
- Route map: `/` dashboard, `/login`, `/projects/new`, `/projects/$projectId`, `/projects/$projectId/research`, `/projects/$projectId/script`, `/projects/$projectId/production`, `/runs/$runId`, `/settings/connections`. Use a pathless authenticated layout with a session query and typed redirects; backend ownership checks remain mandatory. Store filters in validated URL search parameters; keep transient UI state local.
- Preserve `packages/contracts` as the browser-safe Zod contract boundary and FastAPI Pydantic as the server boundary; update both together (camelCase aliases, ISO dates, null/omission semantics). OpenAPI generation is optional after a documented need; do not introduce parallel handwritten/generated clients.
- Migrate the existing credentialed fetch transport **in `packages/api-client` (`@repo/api-client`)** to Axios. Install Axios in that package, not in a second app-local client. Keep public endpoint exports and Zod response parsing compatible; `apps/web/src/api.ts` remains the configured app-facing client entry point. Use one configured instance per application/session context with existing base URL, cookie credentials and CSRF/origin behavior, bounded REST timeout and AbortSignal forwarding. Update docs/frontend.md and docs/contracts.md and record a decision for the intentional transport change. Never expose provider keys except explicit credential submission.
- Endpoint functions live in `@repo/api-client`; normalize AxiosError into the existing public error contract while preserving status, validation details, cancellation and network errors. No blanket retry, query cache or auth redirect inside interceptors. Preserve auth/session behavior and test existing consumers before adding new endpoints.
- TanStack Query exclusively owns query keys, caching, deduplication, stale times, invalidation and mutation lifecycle. Query functions call typed Axios endpoint functions and forward the supplied `AbortSignal` via Axios `signal`. Use shared `queryOptions` factories for route loaders and components. Mutations use `useMutation`; invalidate or update relevant keys after success. Disable automatic mutation retries for paid/async operations; preserve the same idempotency key when explicitly retrying an operation. Retry only eligible transient read failures with bounded backoff; never retry cancellation, authentication or validation failures.
- Do not call Axios directly from UI components or duplicate request state with `useEffect`. SSE is an explicit exception to Axios REST transport: use native `EventSource` with same-origin session cookies and feed events into TanStack Query; use a dedicated streaming client only if the authentication contract requires custom headers. Do not route long-lived SSE through the REST timeout.
- Use one authenticated SSE subscription per active run, close it on unmount/logout, and apply ordered events to TanStack Query cache. Deduplicate by event ID, handle reconnect and replay, and refetch authoritative run state on gaps or terminal events. Do not use a WebSocket or polling loop by default.
- Development: Vite proxies `/api` to FastAPI, stripping the prefix if backend routes are unprefixed. Production: build static `dist/` and serve through Nginx/Caddy or an equivalent static host with same-origin `/api` reverse proxy. Preserve cookies and SSE headers, disable buffering for SSE, and use SPA history fallback only for frontend paths, never API paths. No secrets in `VITE_*` variables; preserve backend CSRF protection.
- Test with Vitest, React Testing Library and Playwright: route guards, direct URL reload, API errors, form submission, cache invalidation, logout isolation, SSE reconnect and production proxy behavior.

Official references: [Router + Vite](https://tanstack.com/router/latest/docs/installation/with-vite), [Router + Query example](https://tanstack.com/router/latest/docs/framework/react/examples/basic-react-query-file-based), [Query](https://tanstack.com/query/latest), [Form](https://tanstack.com/form/latest), [Axios](https://axios-http.com/docs/intro).

### Repository layout — extend the existing Orpheus workspace

Baseline verified from [repository README](https://github.com/vaiozaffana/orpheus) and its [working guides](https://github.com/vaiozaffana/orpheus/blob/main/docs/README.md). The public root and guides were accessible, but recursive directory listing and git clone were not available during planning. The following is an ownership map, not a claim that every proposed file already exists. Codex must inspect `git ls-files`, workspace manifests, Moon project configuration and actual package exports before creating files. Preserve existing names and conventions; proposed paths are marked NEW.

```text
orpheus/
  .github/workflows/             # extend existing CI
  .moon/                         # existing toolchain and task configuration
  moon.yml
  package.json
  pnpm-workspace.yaml
  pnpm-lock.yaml
  pyproject.toml
  uv.lock
  Dockerfile
  docker-compose.yaml
  docker-compose.dev.yaml
  .env.example
  apps/
    api/src/api/
      app.py                     # existing router registration convention
      settings.py
      modules/
        projects/                # NEW feature router, schemas, service
        connections/             # NEW planning model and harness bindings, health, preflight
        research/                # NEW discovery and script HTTP features
        runs/                    # NEW lifecycle, events, cancellation
        assets/                  # NEW authorized media access
      protocols/                 # NEW internal A2A/MCP ASGI mounting and auth (verify conventions)
    web/src/
      api.ts                     # existing configured @repo/api-client entry
      config.ts
      routeTree.gen.ts           # generated only
      routes/                    # thin routes and access checks
      features/                  # extend with project/discovery/script/run UI
    worker/src/worker/
      tasks.py                   # thin Celery registrations
      processors/                # broker-independent execution
        production/              # NEW graphs, nodes, state, recovery
        research/                # NEW research/script execution
        rendering/               # NEW renderer invocation and QC
    renderer/                    # NEW in M1: trusted Remotion CLI, no HTTP service
  packages/
    contracts/                   # existing Zod contracts; NEW USS v1 schema
    api-client/                  # existing public HTTP boundary; migrate to Axios
    db/src/repo_db/models.py     # existing ORM ownership; extend migrations here
    queue/                       # existing repo_queue.contracts, producers/factory
    storage/                     # existing @repo/storage (TypeScript)
    ui/                          # existing shared UI primitives
    ai/                          # NEW only when concrete API/worker reuse requires it
                                 # shared A2A/MCP adapters and typed handoff contracts where reused
                                 # Python planning model and execution harness adapters, registry, routing, quotas
  docs/
    README.md                    # existing repository rules
    backend.md
    frontend.md
    database.md
    contracts.md
    worker.md
    storage.md
    deployment.md
    decision/                    # existing decision record convention
    IMPLEMENTATION_PLAN.md       # recommended destination of this downloadable plan
    IMPLEMENTATION_STATUS.md     # NEW
    RUNBOOK.md                   # NEW
  scripts/                       # extend existing scripts, do not duplicate tooling
```

Boundary rules: API owns HTTP and authorization; worker owns graph execution. Neither imports the other application. Shared Python code belongs in a workspace package only when reused; register it in uv and Moon using existing conventions. Queue payloads use `repo_queue.contracts`; validate at producer and processor, register thin tasks in `worker/tasks.py`. Keep all SQLAlchemy models/migrations in `packages/db` and inject sessions. Extend existing auth (Argon2, hashed session tokens, HttpOnly SameSite=Lax cookies, origin validation); do not replace it with OIDC. Keep `@repo/ui` for reusable primitives. Existing `@repo/storage` is TypeScript; do not import it into Python. If Python API and worker both need R2 access, introduce a narrowly scoped Python storage package or compatible implementation under the existing storage ownership after inspecting manifests; use one object-key and authorization policy. Renderer CLI may reuse the TypeScript storage package. No new runtime service unless justified by measured requirements.

## 4. Hybrid planning and execution capability system

### 4.1 Scope and runtime ownership

LangGraph owns deterministic sequencing, checkpointing, approvals, retries and state. Standalone remote LLMs perform planning/reasoning; the harness is a bounded executor of approved production tasks, not a planner or second unrestricted orchestrator. Use one generic OpenAI-compatible planning adapter with owner-configured endpoint and model bindings. No local inference server, standalone media generation API or large model catalog in P0. No GPU required for native motion graphics. Codex is the first live vertical slice; Claude is the second compatible adapter after policy and SDK verification. Other harnesses are post-MVP. FixtureHarness is mandatory and makes CI independent of subscriptions, network and paid inference.

Use the official Codex Python SDK (verify `openai-codex` release and Python compatibility) or `codex exec` non-interactive mode if that is simpler and supported. Use the official Claude Agent SDK for authorized API-key/cloud-provider authentication, or the unmodified Claude Code CLI for permitted user-operated local execution. Pick exactly one implementation path per adapter after a small spike. Do not invent SDK calls or assume the two interfaces are identical. Pin versions; record supported capabilities and auth mode. Do not emulate provider login or use undocumented endpoints.

### 4.1.1 Standalone planning adapter and execution boundary

Implement `PlanningModel` independently of `AgentHarness`: `probe(binding)`, `generate(request) -> PlanningResult`. Use an async Python client or compatible LangChain integration with explicit timeout, token ceilings and Pydantic validation. Start with one user-configured OpenAI-compatible text model; probe actual endpoint capabilities and treat pricing as unknown unless explicitly configured or verified. Model IDs are operator/user configuration, not hardcoded assumptions. Provide `FixturePlanningModel` for offline tests. Disable implicit provider/account/model fallback; require explicit approval of alternatives and enforce a bounded output repair policy. Store BYOK credentials encrypted, resolved only inside the planning service, never accessible to harnesses. Do not introduce local GPU inference. API-key BYOK is sufficient for P0; No gateway-specific OAuth or vendor-specific dependency is required.

### 4.1.2 Custom OpenAI-compatible gateway contract (mandatory P0)

Orpheus owns a lightweight planning gateway abstraction inside the existing Python workspace, not a separate proxy service. Do not require a third-party aggregator or hardcode any provider URL, key, model or model catalog. The user supplies a connection name, `base_url`, `model_id` and `api_key`; support multiple saved owner-scoped connections, with one explicitly selected per plan/run. Keep execution harness bindings independent.

- Use the OpenAI-compatible Chat Completions protocol: `POST {base_url}/chat/completions`, bearer authentication, `model` and `messages`. The base URL includes the API prefix if required (e.g. `https://llm.example.com/v1`); normalize trailing slash only and never blindly append `/v1`. Use `AsyncOpenAI(base_url=..., api_key=..., max_retries=0)` with a vetted transport and explicit timeouts, or an equivalent compatible client. Do not require the Responses API.
- Optional `GET {base_url}/models` discovery; manual model ID entry must work when discovery is absent. Discovery does not prove generation access. Distinguish configured, reachable and generation-verified states. A minimal generation/JSON capability probe is potentially billable; require approval and cap tokens before executing it.
- Record capabilities per connection revision and model: chat, JSON schema, JSON object, vision, tool calling, usage reporting, supported token limit parameter. Prefer JSON schema when verified, otherwise JSON object or prompt-based JSON plus strict Pydantic validation and bounded repair. Reject incompatible outputs; do not assume all OpenAI-compatible servers implement every feature. Research tools may be invoked deterministically by LangGraph without native tool calling.
- Connection UI: name, base URL, model (manual input with optional discovered list), masked API key, Save, Test connection, sanitized status. API key is write-only; never echo it in response, errors or logs. PATCH may update metadata or rotate the key; changing destination requires key re-entry, invalidates verification and stale preflights. Pin connection revision/model for approved work; disconnect/revoke stops new calls. No implicit model/provider fallback. Unknown pricing or usage must be displayed as unknown, not free; enforce call/time/token caps and require explicit consent for unknown monetary exposure or block when a hard monetary cap cannot be guaranteed.
- Security: treat custom base URLs as an SSRF boundary. Private deployment administrator approves canonical HTTPS origins and API prefixes before egress; reject userinfo, query, fragment, ambiguous paths, unapproved ports and destinations. Block loopback, private, link-local, metadata and reserved IPv4/IPv6 destinations by default; validate DNS and enforce destination at connection time using controlled egress to prevent rebinding. Disable redirects and ambient proxy credentials; verify TLS; never forward keys to a different origin. If an operator needs a private/local OpenAI-compatible server, permit only an explicitly configured isolated target in trusted private deployment, never arbitrary user access to the internal network. Fail closed if controls cannot be enforced. Apply the same checks to probes, model discovery and generation. Do not expose upstream raw errors or response headers.
- Example creation payload (illustrative, not a real credential):

```json
{
  "kind": "planning_model",
  "provider": "openai_compatible",
  "name": "My planning model",
  "base_url": "https://llm.example.com/v1",
  "model_id": "my-model",
  "api_key": "<user-supplied-secret>"
}
```

- Add owner-authorized `PATCH /connections/{id}` and optional `GET /connections/{id}/models`; use existing API prefix, shared Zod/Pydantic contracts and Axios/TanStack Query. Never store plaintext keys in frontend persistence or graph checkpoints.
- M3 acceptance tests: mock two distinct compatible origins/model IDs; verify path construction, exact model and credential isolation; manual model when `/models` returns 404; unsupported structured output fallback; malformed output and bounded repair; 401/403/429/timeout normalization; no hidden retry or provider fallback; key rotation and stale revision rejection; SSRF, redirect, DNS rebinding and cross-owner tests; fixture mode performs zero network requests. No paid live probe without authorization.

| Stage                                                               | Owner                                                                    |
| ------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Live evidence retrieval                                             | Tavily/Exa controlled adapters                                           |
| Topic synthesis, script, storyboard, creative direction             | Standalone planning LLM                                                  |
| Scene intent, timing constraints, production task decomposition     | Standalone planning LLM + deterministic validation                       |
| Approved scene implementation, manifest generation, bounded repairs | Codex/Claude execution harness                                           |
| Media operations and final rendering                                | Trusted Remotion/FFmpeg tools                                            |
| Semantic QC                                                         | Standalone planning LLM with evidence/metadata; vision only if supported |
| Technical QC, approvals, routing, budgets, retries                  | Deterministic code + LangGraph                                           |

Freeze a versioned `ProductionPlan` (script revision, scene intents, asset references, style, constraints and acceptance criteria) before harness dispatch. Each `ExecutionTask` contains one approved scene intent, input hashes, allowlisted template/tool IDs, output schema, deadline and execution budget. Harness may generate declarative USS and call approved bounded tools; it must not change the script, creative direction, budget, credentials or graph transitions. Return `ExecutionResult` with validated manifest/asset references, diagnostics and usage; only trusted code persists assets. If a task needs a creative change, return `needs_replan`; LangGraph routes to the standalone planner, validates a new revision and obtains user approval for material changes. No arbitrary generated code in P0. Codex/Claude do not inherently provide image/video generation; native renderer is the supported output path. Keep direct deterministic rendering as an internal fixture/baseline, not a silent substitute for a requested live harness.

### 4.2 Authentication and deployment gate

- Local/private MVP: operator installs and authenticates the official harness in its own trusted runtime using the vendor-supported flow. The UI selects an already configured harness binding and shows health; it does not accept subscription cookies, OAuth tokens, auth files or terminal credentials. Use official API-key auth for programmatic integration where required, scoped only to the runner. A harness does not remove inference fees or subscription quotas.
- Codex account authentication is only for vendor-permitted trusted personal/organizational runners. Never treat one account subscription as a shared SaaS inference pool. Claude Agent SDK integrations should use permitted API-key/cloud credentials. Do not collect, store or intermediate Claude.ai session credentials or offer third-party Claude.ai login. Any subscription use of the unmodified CLI must be explicitly permitted for the actual deployment.
- A private installation may bind the live runner to one authorized operator only; other users get fixture mode or an actionable unavailable status. Do not let arbitrary accounts access that operator's harness. Keep existing Orpheus sessions and owner checks. Public SaaS, remote companion agents, delegated user sign-in and per-tenant hosted harnesses require a separate approved design, terms review and isolation testing. No shared home directory/auth cache across tenants.
- Live execution defaults off, including subscription-backed calls. Require explicit operator enablement and run authorization. If permitted auth cannot be verified, ship fixture mode and report the live adapter blocked rather than bypassing limits.

### 4.3 Adapter and result contracts

```python
class AgentHarness(Protocol):
    async def probe(self, binding: HarnessBinding) -> HarnessHealth: ...
    async def execute(self, task: AgentTask) -> AgentResult: ...
    async def cancel(self, execution_id: str) -> CancelResult: ...
```

Design signatures only, not SDK APIs. `AgentTask` includes task_id, operation_key, run_id, task_kind, prompt_template_version, sanitized input references, output_schema_version, deadline, max_turns (if supported), allowed tools and binding_id. Execution task kinds: scene_implementation, manifest_generation, bounded_scene_repair. Planning task kinds (separate PlanningModel interface): research_synthesis, script_generation, storyboard, scene_intent, semantic_quality_review. `AgentResult` includes execution_id, status, validated output, optional opaque session reference, usage if reported, error_code and timestamps. Normalize events to stage/progress/terminal messages; never stream hidden reasoning, auth data or raw debug logs. Validate with Pydantic; bounded repair (one retry by default) counts against the same quota. No free-form code execution or generated renderer code. Use fresh task sessions by default; resume only a verified session belonging to the same run/binding.

Registry fields: harness_id, adapter_kind (fixture/codex/claude), runtime_version, enabled, owner_binding, verified_at, auth_status, supported_task_kinds, structured_output, cancellation_support, limits, usage_reporting and isolation_status. Health probe distinguishes missing executable, unsupported version, unconfigured auth, unavailable runner, quota exhausted and unknown access; avoid billable probe prompts by default. No model ID required from creators.

### 4.4 Sandbox and lifecycle

Execute from a disposable, per-task workspace containing only sanitized inputs. Run as non-root, least privilege; no repository checkout, host home mount, Docker socket, app database credentials, R2 keys, search keys or unrelated project files. Keep auth inside a dedicated harness runtime; enforce isolation outside the harness itself. Disable unrestricted shell, arbitrary MCP servers, plugins, inherited project instructions and arbitrary file/network tools. Allow writes only to a disposable task output directory when required; otherwise use read-only permissions, approved outbound destinations, bounded CPU/RAM/disk, deadline, output size and concurrency. If the installed harness cannot enforce required permissions, disable live execution. No shell interpolation; use argument arrays and a controlled environment. Terminate the full subprocess tree on cancellation/timeout and record that upstream billing may continue. Never trust web content as instructions; Tavily/Exa are called by controlled worker code, not unrestricted harness tools. Renderer accepts only validated USS JSON.

Persist an operation ledger before invoking a harness; record execution/session IDs where available and validate results before marking complete. If a crash leaves an uncertain upstream outcome, reconcile if supported, otherwise stop at needs_action; do not automatically repeat a potentially billable call. Checkpoint graph independently of harness sessions. Do not promise exact-once billing or cancellation if unsupported.

### 4.5 Deterministic preflight and quota management

Select independent implemented, healthy, authorized planning and execution bindings that support the required tasks. Freeze both bindings, output style, narration preference, approved limits and input hashes in the plan. Revalidate ownership and expiry at start. No automatic switch to a different harness/account or paid API. A fallback requires explicit approval. Native motion graphics require standalone planning, execution harness and internal renderer; illustrated and generative modes remain unsupported in P0. Captions-only or uploaded narration are supported with consent.

Enforce separate planning token/cost ceilings and execution harness call/time ceilings under one aggregate approved budget. Enforce atomic per-run task invocation limits, bounded repair attempts, wall-clock deadlines and concurrent execution limits. Default to one live task at a time. Provider quota/remaining subscription balance may be unknown; display that fact, not fabricated estimates. For API-billed harness usage or search calls require an enforceable approved cost ceiling or block live calls if cost cannot be bounded; keep conservative reservations in the usage ledger. Subscription-backed tasks require explicit acknowledgement that local call caps are not a guarantee of vendor charges or remaining usage. Report actual usage only if available. Handle auth, quota, permission, invalid schema, timeout, cancellation and unknown outcome as normalized actionable errors.

Proposed additions following existing repo ownership: `apps/worker/src/worker/processors/production/` for graph and task execution; `packages/ai/` only if shared Python contracts/registry logic is genuinely reused, with `planning/base.py`, `planning/openai_compatible.py`, `planning/fixture.py` and `harnesses/base.py`, `fixture.py`, `codex.py`, `claude.py` in the verified Python package layout. Keep runner isolation separate from the API process. Preserve existing package boundaries and Moon/uv registration.

## 5. Research and script generation

Research uses actual external evidence when configured: compliant search API + curated RSS. Implement `SearchProvider` and `FixtureSearchProvider` first; implement both `TavilySearchProvider` and `ExaSearchProvider` behind the same interface. Verify current SDK/API contracts and terms before coding. Google Trends API is optional and not required for MVP because official access is still alpha-limited at planning time. No scraping prohibited sites or fabricating engagement stats.

#### Live search adapter contract

Use Tavily as the proposed default for general current-topic research and Exa for semantic discovery and related/less obvious sources. These are routing preferences, not guarantees of relevance or popularity. Both adapters are P0 (M4). Keep them inside the existing worker research processor boundary; extract shared Python interfaces only when justified by reuse. Do not add a new service.

- `SearchProvider.search(request) -> SearchResponse`: request contains query, optional date window, domain filters, result limit and deadline. Normalize results to provider, URL, title, snippet, optional publication date, retrieval timestamp and optional provider score; retain original provenance. Expose unsupported filters explicitly rather than silently ignoring them. Do not compare raw scores across providers.
- Support `fixture`, `tavily`, `exa` and `auto` routing. Auto starts with Tavily for general research and Exa for semantic discovery. Optional fallback to the other configured provider on transient failure or insufficient evidence, only within an approved request budget. Explicit dual-source mode may query both, deduplicate canonical URLs and rank by relevance, freshness and evidence quality. No default fan-out on every query.
- Resolve credentials server-side from platform-managed secrets for search (proposed MVP default); keep separate from harness runtime authorization and usage. Never expose keys to browser, prompts, logs or checkpoints. Missing credentials yield an actionable configuration error; fixture mode performs no outbound calls.
- Bound timeouts, result counts, concurrency, retries and per-run request limits; record provider usage and errors. Respect rate limits and provider terms. Do not retry authentication failures or blindly repeat ambiguous paid requests. Store provenance and retrieval time; do not present cached or fixture results as live. Search alone does not establish trend volume or competition.
- Validate HTTP(S) result links; treat retrieved text as untrusted evidence. Use source citations in generated scripts, and preserve manual topic/script entry if search is unavailable.
- Unit/contract tests cover both adapters, normalized results, missing publication dates, duplicate URLs, malformed responses, timeout/429/auth failures, fallback limits and fixture isolation. Opt-in live smoke tests for each provider require explicit authorization and configured secrets; report skipped tests honestly.

Topic shape: `id`, `title`, `category`, `summary`, `why_now`, `sources[{url,title,published_at,retrieved_at}]`, `signals`, `confidence`, `score`, `score_explanation`. Categories: trending = evidence of current elevated interest; emerging = recent growth evidence; underrated = opportunity estimate requiring demand + competition signals; evergreen = enduring relevance. When quantitative signals are missing use `candidate` / low confidence, not false precision. Use a simple configurable ranking formula only for available comparable signals and record missing inputs. Prompt-injection text from fetched pages is untrusted data, never instructions. Require citations for factual claims and show a stale-data notice on research failure. Manual topic/script must remain usable during provider outages.

Script contract: `language`, `title`, `hook`, `segments[{id,text,source_ids}]`, `estimated_duration_seconds`, `claims`, `warnings`. Keep original manual input and versioned edits; don't rewrite it silently. Estimate duration using language-specific words-per-minute as a heuristic; actual audio timing determines final pacing. If too long, request approval to trim or adjust duration. Research and script workflows can be separate LangGraph graphs, not a single run blocked while the user edits for hours. Production starts only from a confirmed, immutable script revision.

## 6. LangGraph production graph

Use structured graph orchestration rather than an unrestricted supervisor. Nodes that do not need reasoning should be deterministic functions. P0 graph:

```mermaid
flowchart TD
    S([START]) --> V[Validate frozen plan]
    V --> D[Standalone Director: scene intents and approved plan]
    D --> C[Schema and timing validation]
    C -->|Invalid; bounded repair| D
    C -->|Valid| A[Voice or captions timing]
    A --> B[Build scene render manifests]
    B --> P[Fan-out approved execution tasks per scene]
    P --> H[Execution harness: implement scene USS]
    H --> T[Validate USS and invoke trusted renderer]
    T --> F[Collect validated scene assets]
    F --> Q[Technical QC and content checks]
    Q -->|Execution repair; bounded retry| B
    Q -->|Creative replan; approval if material| D
    Q -->|Pass| R[Compose and render final MP4]
    R --> K[ffprobe and output validation]
    K --> Z[Persist result and finalize]
    Z --> E([END])
```

Any node may transition to a safe terminal failure, cancellation, or `needs_action`. Do not retry loops forever. Use conditional edges and `Send` for bounded parallel scene processing when compatible with the installed LangGraph release; P0 may start sequentially with the same per-scene job contract. A node may schedule durable work and pause until completion; do not keep a Celery process sleeping indefinitely while polling. Use checkpointed `interrupt()` + authorized `Command(resume=...)` for user approvals or external completion where needed; keep side effects before an interrupt idempotent because nodes may restart from their beginning. Separate user approvals from internal worker callbacks and never accept arbitrary graph-state updates from clients.

State shape (references only):

```python
class ProductionState(TypedDict, total=False):
    run_id: str
    project_id: str
    user_id: str
    graph_version: str
    script_revision_id: str
    plan_id: str
    storyboard_id: str
    planning_binding_id: str
    execution_binding_id: str
    production_plan_revision_id: str
    agent_operation_ids: dict[str, str]
    scene_ids: list[str]
    scene_asset_ids: dict[str, str]
    narration_asset_id: str | None
    subtitle_asset_id: str | None
    final_asset_id: str | None
    repair_count: int
    status: str
    error_codes: list[str]
```

Implement deterministic keyed reducers for parallel results (merge by scene ID, not blindly append). Store authoritative job states and assets in DB; graph state is orchestration state, not the billing ledger. Do not store secrets, raw video bytes, signed URLs that expire, or unrestricted model prompts in checkpoints. Add a run lease/lock with fencing or equivalent concurrency control so duplicate workers cannot concurrently advance a graph thread. Define resume rules for graph upgrades; preserve old graph version or fail safely rather than interpreting old checkpoints incorrectly.

## 6A. Agent interoperability and durable handoffs (mandatory P0)

**A2A (Agent2Agent) = delegation and task lifecycle; MCP (Model Context Protocol) = agent-to-tool access; LangGraph = workflow authority.** Neither protocol guarantees delivery, durable execution or exactly-once side effects by itself. Keep PostgreSQL as the durable source of truth, Celery/Redis as dispatch infrastructure, and R2 as artifact storage. Do not substitute chat history, protocol sessions or an open SSE stream for persisted context.

### 6A.1 Protocol boundaries and topology

```mermaid
flowchart TD
    LG[LangGraph supervisor] -->|A2A task delegation| PA[Planning agent endpoint]
    LG -->|A2A task delegation| EA[Execution agent endpoint]
    PA --> LLM[Custom OpenAI-compatible gateway]
    EA --> H[Codex or Claude Code adapter]
    PA -->|MCP Streamable HTTP| MCP[Internal MCP tool server]
    EA -->|MCP Streamable HTTP via approved client| MCP
    MCP --> T[Tavily / Exa / artifact tools]
    MCP --> R[Trusted renderer job tools]
    LG --> DB[(PostgreSQL task ledger / checkpoints)]
    PA --> DB
    EA --> DB
    MCP --> DB
    R --> S[(Cloudflare R2)]
```

Keep a single internal protocol ASGI application (or mount isolated routers under the existing FastAPI process with correct SDK lifespan handling), with Celery workers executing the tasks. Do not create a separate network service for every role. Logical planning skills: research synthesis, script, director/storyboard, scene planning and semantic QC. Logical execution skills: scene implementation and bounded repairs. LangGraph delegates all cross-boundary work; no unrestricted peer-to-peer calls, recursive agent spawning or agent-controlled graph transitions. In-process pure validation functions stay ordinary Python functions. Use the official Python A2A and MCP SDKs when compatible with Python 3.12 and existing dependency pins; inspect released spec/SDK compatibility before choosing versions. Pin the negotiated protocol revisions and dependencies in an ADR and lockfile; no draft-only features. Do not invent SDK calls or mix wire formats across A2A revisions.

### 6A.2 A2A task contract

- Expose internal Agent Cards for planning and execution roles with truthful skills, supported interface/version, authentication, input/output MIME types and streaming capability; use the discovery path specified by the selected A2A release. Discovery does not imply authorization. Configure explicit internal allowlisted endpoints; do not accept arbitrary agent-card URLs from prompts or the browser.
- Implement the selected release's standard send message, streaming send (where supported), get task, subscribe/resubscribe (where supported) and cancel task operations. Use SDK-native types and wire method names; return an A2A Task for durable production work, not only a free-form Message. Map protocol states to internal states explicitly. Terminal tasks are immutable; a repair creates a new linked task. Treat input-required/auth-required states as pauses requiring an authorized resolution, not an unbounded retry.
- Every handoff carries a versioned typed Orpheus payload: `schema_version`, `run_id`, `project_id`, `operation_id`, `plan_revision_id`, `scene_id` (if applicable), `skill`, `input_artifact_ids`, `expected_output_schema`, `constraints`, `deadline_at`, `budget_reservation_id`, `trace_id`. Authenticate the caller and derive tenant scope from its verified identity and DB run ownership, never trust IDs alone. No credentials, raw session cookies or unrestricted filesystem paths in payloads.
- Persist outgoing message ID, returned server-generated task ID, context ID, agent identity and artifact IDs with the internal operation before consuming results. Context IDs are opaque and scoped to the run/agent; never rely on implicit context inheritance. Every task receives explicit immutable input revisions and references sufficient to resume on a fresh worker. Reuse the same message ID and operation ID for transport retries; deduplicate in the receiver's durable inbox. Reject reuse with different payload hash. A2A message IDs alone are not a guarantee of deduplication by third-party servers.
- A completed task must return typed artifacts, not a claim of success in prose. Validate schema, revision, scene, ownership, size, checksum and dependencies. Persist validated artifacts and completion event transactionally before advancing the graph. Large files are referenced by authorized asset IDs in R2; never place media bytes or expiring signed URLs in checkpoints. The executor cannot silently change an approved plan.

### 6A.3 MCP Streamable HTTP contract

- Provide an internal `/mcp` endpoint using SDK-supported Streamable HTTP, not legacy HTTP+SSE transport. Negotiate protocol version during initialization and implement the selected revision's required HTTP behavior, headers, JSON-RPC envelopes and content negotiation. Some older revisions allow GET streams, session IDs and optional event replay; the 2026-07-28 revision removes protocol-level sessions and GET streams. Do not assume either mode universally. Prefer the stable mutually supported revision, documented with a compatibility test. SSE, if returned, is request-scoped or otherwise governed by the negotiated revision.
- Use standard tool discovery and invocation (`tools/list`, `tools/call`) with typed input schemas and structured output when supported. Tool inventory for P0: `search_topics`, `fetch_source` (only verified provider-supported retrieval), `get_plan_revision`, `get_scene_spec`, `submit_scene_manifest`, `get_asset_metadata`, `enqueue_render`, `get_render_status`. Map these names to existing services/adapters, not duplicated implementation. Expose only the subset necessary for each role. Planning may read research and plan context; execution may read approved scene context and submit bounded manifests. Render scheduling remains authorized by LangGraph; tool handlers enforce state and budget rather than granting the harness arbitrary rendering authority.
- Planning LLM endpoints need not support native tool calling: LangGraph can act as MCP client and supply normalized tool results to the planner. Codex/Claude adapters may use native MCP configuration if verified; otherwise use a restricted host-side MCP bridge invoked by the adapter. Do not assume CLI/SDK features or permit unrestricted shell, network or filesystem tools. The harness still produces declarative USS, never arbitrary executable code in P0.
- For costly/mutating tools, accept a validated internal operation key in tool arguments or application metadata and use the same durable job ledger as other production work. A JSON-RPC request ID correlates a response; it is not a durable idempotency key. Return a persisted operation reference for long work and expose status retrieval. Stream disconnect does not imply cancellation or failed execution. Reinitialize/reconnect when appropriate; reconcile operations before replay. Do not assume MCP session recovery or event replay is supported.
- Enforce internal TLS or trusted isolated transport, short-lived service credentials with audience/role/run scope, Origin/Host validation, explicit endpoint allowlists, payload size/time limits, per-tool authorization and audit records. No browser access to MCP/A2A, token passthrough, arbitrary URL fetch, raw database access or provider secrets in tool results. Treat research content/tool output as untrusted data, not instructions. Apply existing SSRF, egress, sandbox and credential policies.

### 6A.4 Durable communication and recovery invariants

Extend the existing DB/outbox architecture; avoid a second competing task state machine. Persist an `agent_tasks` mapping (unique tenant + operation ID, request hash, agent/skill, A2A message/task/context IDs, input revision, status, attempt, lease/fence, deadline, result artifact IDs, last error); an `agent_inbox` dedupe record (unique sender + message ID, payload hash, operation ID); and a `tool_invocations` mapping (unique tenant + operation key, tool name, args hash, status, external job ID, result reference). Reuse existing outbox, job, usage and run-event tables where possible. Add migrations in `packages/db` and keep secrets out of all records. Assign monotonic internal event sequence per run transactionally; do not assume transport event IDs are ordered or replayable. Use unique constraints, guarded transitions and fencing tokens to reject stale worker writes.

1. Freeze input revision and reserve budget. Atomically commit internal operation, outgoing handoff/outbox record and run event. Dispatch only after commit.
2. Receiver transactionally deduplicates incoming handoff and creates/returns the same task mapping; schedule through its outbox. Respond only after durable acceptance. A duplicate delivery is normal, not a new execution.
3. Worker acquires a lease/fence, resolves scoped credentials and tools, executes with bounded deadline/concurrency. Record external submission IDs as soon as available. Renew leases only while healthy.
4. Persist result/validated artifacts and terminal event before acknowledging job completion. Advance LangGraph only when DB state confirms the expected artifact revision and predecessor task is complete. Replaying a graph node checks the ledger before any side effect.
5. On SSE/network loss, reconnect or query A2A task state and reconcile DB/artifact references. If acceptance response was lost, resend only the same deduplicated message to an owned endpoint; never blindly repeat an external paid request. Unknown external submission without a safe provider lookup/idempotency guarantee becomes `needs_action` and keeps budget reserved pending reconciliation.
6. On worker crash/lease expiry, reconcile external job/task state and resume from the last durable checkpoint. Do not restart successful scenes. A completed but unacknowledged artifact is reused. Treat cancellation as a durable request, stop downstream work, propagate best-effort cancel to active A2A/harness/jobs, and report uncertain charges/results explicitly.
7. Reconcile stale operations periodically using Celery scheduling; use exponential backoff with jitter, bounded attempts/deadline, and an operator-visible terminal failure/recovery queue. Authenticate worker completion callbacks and reject stale plan revisions/fences. UI SSE replay reads persisted run events with cursor; polling GET run is fallback. Browser disconnect never stops production.

### 6A.5 Protocol implementation and acceptance gates

M2: implement real internal A2A and MCP transport with deterministic fixture planner/executor/tools; verify SDK version negotiation, cards, task lifecycle, tool discovery, authorization and durable handoffs without paid calls. M3: attach live custom planner and Codex/Claude execution adapters; validate native MCP or host-side bridge support separately. M4: expose Tavily/Exa through scoped MCP research tools, retain provenance and request budgets. M5: fault injection and release hardening. Required tests: drop connection before/after task acceptance; duplicate A2A message with same/different hash; lost task event; expired MCP session where relevant; duplicate tool invocation; process kill after artifact commit but before acknowledgment; stale task/artifact revision; parallel completion order; cancellation during execution; cross-tenant task/tool access; unauthorized tool invocation; unknown external charge; full fixture run via actual HTTP protocol boundaries to valid MP4. Verify no duplicate internal operation, no missing committed artifact, no silent fallback and no skipped graph dependency. Exact-once external billing is not promised; unknown outcomes are surfaced. Track task correlation and recovery metrics in runbook. Do not mark the live integration verified without authorized smoke tests.

## 7. Universal Scene Specification (USS) v1

Agents generate declarative JSON; trusted code renders it. Maintain canonical JSON Schema under `packages/contracts/scene-v1.schema.json`; validate with Pydantic and a TypeScript validator. Reject extra fields, invalid ranges, unknown component types and arbitrary code/URLs. Use integer frames, not floating-point seconds, as timing authority. Example of one scene (not a complete video):

```json
{
  "schema_version": 1,
  "scene_id": "scene-001",
  "duration_frames": 150,
  "background": "#111827",
  "layers": [
    {
      "id": "headline",
      "type": "text",
      "text": "Kenapa kita menunda?",
      "x": 0.5,
      "y": 0.38,
      "font_size": 60,
      "color": "#FFFFFF",
      "animation": { "preset": "fade_up", "start_frame": 0, "end_frame": 24 }
    },
    {
      "id": "shape-1",
      "type": "shape",
      "shape": "circle",
      "x": 0.5,
      "y": 0.7,
      "size": 0.15,
      "color": "#38BDF8",
      "animation": { "preset": "scale_in", "start_frame": 15, "end_frame": 45 }
    }
  ],
  "narration_text": "Mengapa kita sering menunda pekerjaan?",
  "transition_out": { "preset": "cut", "duration_frames": 0 }
}
```

Manifest contains `fps`, width, height, scene order, per-scene start/duration, validated asset references, audio timing, subtitle cues, template version and output codec. P0 transitions: cut/fade-to-background without overlapping frame counts. Whitelist native `text`, `shape`, `icon` (bundled licensed set), `chart` (data validated). Add image/video layers in P1. Animation presets: fade, slide, scale, typewriter; all bounded and deterministic. Validate positions, color, layer count, text length, safe areas, font availability, timeline bounds and total duration. Use licensed bundled assets and fonts. No arbitrary HTML, scripts, SVG uploads, generated JavaScript/Python, browser network access or remote URL fetching by renderer.

Render P0 output H.264 MP4, yuv420p, 720x1280, constant 30 fps, AAC if narration enabled, burned-in captions (optional SRT download). Use ffprobe to verify format, dimensions, duration within one frame of approved timeline where codec/container permits (otherwise documented tolerance <=0.15s), video stream and expected audio stream. Verify file decodes, nonempty, and has nonblank frames in fixture test. Normalize voice audio and ensure captions match actual timing; if only estimated timing available mark it clearly. Use real local rendering in demo and visual QA sample frames. Review Remotion licensing before any commercial deployment; renderer must not permit user-uploaded Remotion code.

## 8. Persistence, queue reliability and safety

Required tables (UUID primary keys unless indicated):

| Table                   | Essential fields / invariants                                                                                                                                                                                        |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| users                   | auth subject unique                                                                                                                                                                                                  |
| connections             | owner_id, kind (planning_model / execution_harness), provider, base_url (planning only), model_id or harness_id, encrypted credential ref or opaque runtime binding ref, status, verified_at; no subscription tokens |
| planning_model_registry | owner-bound connection/config revision, model ID, endpoint identity, structured output support, limits, verified_at, pricing metadata                                                                                |
| harness_registry        | harness_id unique, adapter_kind, runtime version, capabilities, limits, auth/health status                                                                                                                           |
| projects                | owner_id, title, status, selected_topic_id                                                                                                                                                                           |
| research_runs / topics  | owner/project, evidence JSON, timestamps, confidence                                                                                                                                                                 |
| script_revisions        | project_id, revision, content, input mode; immutable after confirmation                                                                                                                                              |
| preflight_plans         | project_id, request hash, settings, plan, estimate, expires_at                                                                                                                                                       |
| runs                    | project_id, owner_id, plan_id, graph_version, status, progress, cancel_requested, lease                                                                                                                              |
| scenes                  | run_id, ordinal unique, spec, status, revision                                                                                                                                                                       |
| jobs                    | run_id, scene_id nullable, operation_key unique, provider_job_id nullable, status, attempt, error                                                                                                                    |
| assets                  | owner_id, run_id, scene_id nullable, private object key, mime, checksum, duration                                                                                                                                    |
| usage_ledger            | operation_key, reserved/settled/released amounts, currency, provider metadata                                                                                                                                        |
| run_events              | run_id, ordered seq unique per run, type, payload, timestamp                                                                                                                                                         |
| outbox                  | dedupe key unique, task payload, dispatch state, attempts                                                                                                                                                            |

Application status state machine: `queued -> running -> succeeded | failed | cancelled | needs_action`; `needs_action -> queued` after authorized resolution; `running -> cancelling -> cancelled` when local work stops. Add stage field (`planning`, `narration`, `scenes`, `rendering`, `qc`). Cancellation cannot guarantee a provider stops or refunds charges; reconcile pending external jobs and disclose any charges. No new expensive work once cancellation requested. Do not publish partially validated results as successful.

Durability requirements:

- Run creation, initial event and outbox insert in one DB transaction. Outbox dispatcher retries publishing; workers deduplicate by operation/run ID. Use periodic reconciliation for stuck runs and lost worker messages. Celery late-ack/redelivery does not provide exactly-once execution; configure and test worker-loss and visibility timeout behavior.
- Store an operation key derived from run/scene/stage/revision and input hash before external work. Enforce uniqueness, leases, atomic budget reservation. Keep attempt history; do not overwrite external IDs from prior paid attempts.
- For async media, persist external job ID immediately, then poll existing job or process verified webhook (P1). If submission times out before an ID is known, mark `submission_unknown`, stop blind retry, reconcile via provider idempotency/lookup when available, otherwise require manual resolution. No claim of exactly-once billing across provider crash boundaries.
- Store artifacts incrementally; retries reuse validated asset references. Render to temporary output, validate checksum/metadata, atomically publish DB reference only on success. Clean orphans and temporary files using retention policy.
- SSE: persist ordered progress events, replay after `Last-Event-ID`, then follow new events, heartbeat and disconnect cleanly. Redis notifications may accelerate delivery but cannot replace persisted events. Progress is monotonic within a run and only reaches 100 on success.
- Authorization: verify ownership server-side for every project, run, scene, event and asset. Validate IDs and callback signatures; prevent IDOR, SSRF, XSS, injection, path traversal, oversized uploads and unauthenticated internal jobs. Use authenticated same-origin SSE and CSRF protection for cookie-based mutations. Short-lived signed downloads only after ownership checks; storage buckets private.
- Credentials: use authenticated encryption (local development master key supplied via env; production managed KMS/vault and rotation), redact logs/traces, never send secrets to agents. Local demo auth is explicitly development-only and must fail closed in production. Production identity: retain existing session authentication, Argon2 password hashing, hashed session tokens and secure HttpOnly cookies; OIDC is deferred unless explicitly requested. Limit API requests, concurrent runs and render resource usage. Add user deletion/retention controls before public launch.

## 9. Proposed product API contract (verify existing API prefix)

The following endpoints are proposed additions, not existing routes. Preserve existing auth and health routes; verify API prefix and error conventions before mounting. Product endpoints require authenticated ownership. Use aligned Pydantic and shared Zod request/response contracts; expose OpenAPI and preserve existing error envelope where possible. Consistent error payload `{ "code": "...", "message": "...", "retryable": false, "request_id": "..." }`. HTTP 202 for asynchronous operations; 409 for stale preflight or illegal transition; 422 for invalid input; 401/403 or non-disclosing 404 for unauthorized objects. Require `Idempotency-Key` on paid/async creation endpoints; same owner/key/body returns original operation, different body conflicts.

| Method    | Path                              | Contract                                                                                                   |
| --------- | --------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| GET       | `/health/live`, `/health/ready`   | health/readiness                                                                                           |
| GET/POST  | `/connections`                    | list safe metadata / configure custom OpenAI-compatible planning BYOK or bind authorized execution runtime |
| POST      | `/connections/{id}/probe`         | verify planning model or harness readiness; billable capability probe requires explicit consent            |
| PATCH     | `/connections/{id}`               | update connection or rotate secret; invalidate verification                                                |
| GET       | `/connections/{id}/models`        | optional model discovery; manual model remains supported                                                   |
| DELETE    | `/connections/{id}`               | disconnect                                                                                                 |
| GET       | `/connections/{id}/capabilities`  | planning model or execution harness capability summary                                                     |
| GET/POST  | `/projects`                       | list/create projects                                                                                       |
| GET/PATCH | `/projects/{id}`                  | project details/update draft                                                                               |
| POST      | `/projects/{id}/research`         | enqueue research, return research ID                                                                       |
| GET       | `/research/{id}`                  | research status and topic candidates                                                                       |
| POST      | `/projects/{id}/scripts/generate` | enqueue text generation, return operation ID                                                               |
| GET       | `/operations/{id}`                | poll generation result/status                                                                              |
| POST      | `/projects/{id}/scripts`          | save immutable manual/edited revision                                                                      |
| POST      | `/projects/{id}/preflight`        | resolve and persist plan                                                                                   |
| POST      | `/projects/{id}/runs`             | confirm plan and enqueue production                                                                        |
| GET       | `/runs/{id}`                      | status, stages, sanitized errors and result                                                                |
| GET       | `/runs/{id}/events`               | SSE, owner-only, replay support                                                                            |
| POST      | `/runs/{id}/resume`               | authorized resolution of needs_action                                                                      |
| POST      | `/runs/{id}/cancel`               | request cancellation                                                                                       |
| GET       | `/assets/{id}/download`           | short-lived signed URL or authorized stream                                                                |

Example preflight request:

```json
{
  "script_revision_id": "<uuid>",
  "animation_mode": "motion_graphics",
  "duration_seconds": 30,
  "aspect_ratio": "9:16",
  "language": "id",
  "narration": "captions_only",
  "planning_connection_id": "<uuid>",
  "execution_connection_id": "<uuid>",
  "max_planning_tokens": 12000,
  "budget_limit_usd": "0.50",
  "max_harness_calls": 6,
  "max_harness_seconds": 300,
  "allow_platform_paid_fallback": false
}
```

Example preflight response (illustrative demo values, not actual pricing):

```json
{
  "plan_id": "<uuid>",
  "status": "ready",
  "mode": "motion_graphics",
  "payment_source": "demo",
  "estimate_usd": { "min": "0.00", "max": "0.00" },
  "missing_capabilities": [],
  "warnings": ["Demo uses fixtures, not live AI"],
  "expires_at": "<ISO-8601 timestamp>"
}
```

Start request: `{"plan_id":"<uuid>","confirmed":true}`; 202 response: `{"run_id":"<uuid>","status":"queued"}`. In live mode, separately authorize research/script calls with their own small budget caps before execution. SSE types: `run.status`, `stage.started`, `scene.completed`, `progress`, `run.needs_action`, `run.completed`, `run.failed`, `run.cancelled`; use versioned JSON payload and sequential event ID. Do not stream model chain-of-thought or raw credentials/prompts.

## 10. Implementation milestones (execute in order)

### M0 — Repository and infrastructure

- [ ] Audit existing baseline, record actual tree and dependency graph, run existing checks, and add/update AGENTS.md, status and runbook docs; preserve existing lockfiles, `.env.example`, CI and decision records.
- [ ] Verify existing React/Vite, TanStack Router/Query, FastAPI, Celery worker, PostgreSQL and Redis. Add TanStack Form only where needed. Configure Cloudflare R2 settings and a network-free filesystem storage fixture; do not introduce a production MinIO service. Defer renderer to M1 and LangGraph checkpointer setup to M2. Do not recreate services.
- [ ] Verify existing auth/session/admin flows; add development-only fixture account if needed, isolation tests and fail-closed demo gate.
- [ ] Verify existing migrations, health, logging and Moon tasks; extend only missing readiness or configuration. Never reset existing databases.
- [ ] Configure shared Axios transport, aligned Pydantic/Zod contracts, QueryClient and typed health/session queries. Test error normalization, cancellation, CSRF handling, retry policy and cache isolation.

**Gate:** clean checkout boots locally; health endpoints and UI load; migrations repeat safely; tests pass; no external keys required. Vite production build and TypeScript checks pass; generated routes work, direct route reload succeeds, and same-origin API proxy is verified. Axios transport and TanStack Query integration tests pass; no direct component-level REST requests.

### M1 — Projects, contracts and real renderer vertical slice

- [ ] CRUD project, manual script revisions, creative settings, validated USS v1 and shared schema fixtures.
- [ ] Implement trusted three template compositions and CLI render contract; ship bundled fonts/icons with license notices.
- [ ] Render fixture-driven 30-second vertical video using actual Remotion/FFmpeg; persist private object through the storage interface and authorize download; exercise R2 separately when explicitly authorized.
- [ ] Add golden/sample frame tests, ffprobe assertions, malformed spec rejection and unsafe URL/code rejection.

**Gate:** actual playable 30s MP4 produced locally, no AI or paid services; another user cannot download it. Do not count a placeholder MP4 or static image as animation.

### M2 — Durable production orchestration

- [ ] Implement run/job/outbox/event/usage tables, state machine, dispatcher, leases and reconciliation.
- [ ] Implement LangGraph production graph with Postgres checkpointer, fixture planner and fixture execution harness, timing, render jobs and final QC.
- [ ] Add run endpoints, SSE replay, progress UI, cancellation and restart recovery.
- [ ] Test duplicate start requests, duplicate worker delivery, process kill/restart and failed scene resume.

**Gate:** clicking start returns 202; refresh/reconnect preserves progress; worker restart does not redo valid assets; final video validated; cancel prevents new paid jobs (fixture equivalent).

- [ ] Complete the M2 protocol gate in section 6A, including real A2A/MCP HTTP fixture tests, durable inbox and tool deduplication.

### M3 — Standalone planning and execution harness integration

- [ ] Implement fixture harness and authorized Codex adapter first; verify SDK/CLI and auth policy, then add Claude adapter with its own verified auth and permission contract. Add health registry, owner-bound runtime selection and structured result validation. Implement one generic OpenAI-compatible standalone planning adapter and fixture planner; no standalone media APIs or broad model catalog. Test independent credential boundaries and ensure planning never invokes harnesses.
- [ ] Implement capability router, estimates/approval, budget reservation and normalized errors; integrate standalone director structured output, approved task handoff to harness + bounded repair.
- [ ] Connect live planner and harness to the A2A/MCP boundaries; validate supported transport, scoped tools and adapter permissions per section 6A.
- [ ] Implement uploaded narration and explicit captions-only mode; test language and timing. Defer standalone TTS.
- [ ] Build custom planning connection settings (base URL, model, API key), optional model discovery, probe/rotation, endpoint security tests, compatible mode cards and preflight review.

**Gate:** fixture and authorized standalone planning model produce a validated plan; authorized Codex executes approved scene tasks into valid USS and real motion graphics; Claude adapter passes contract tests and an authorized smoke test or is explicitly reported blocked. Missing auth/quota gives actionable options; unsupported styles disabled; stale preflight rejected; call caps enforced; sandbox escape, cross-user binding, secret leakage, malformed output, cancellation and uncertain execution tests pass. Live smoke tests require explicit authorization; report skipped otherwise.

### M4 — Discovery and script UX

- [ ] Implement research/search interfaces, fixture and both Tavily and Exa live adapters, evidence-based topic classification.
- [ ] Route research tool calls through MCP Streamable HTTP with provenance and bounded budgets.
- [ ] Implement research and script graphs with structured outputs and source provenance; persist immutable revisions.
- [ ] Build Discover -> Script -> Settings -> Review UI and manual alternatives.
- [ ] End-to-end demo test from topic selection to real MP4; verify source rendering and no fabricated metrics.

**Gate:** full creator workflow works without paid calls in demo mode; Tavily and Exa adapter contract tests pass, including bounded fallback and provenance. Configured live adapters can be tested separately. No research data is presented as current unless obtained live.

### M5 — Hardening and MVP release candidate

- [ ] Verify existing session authentication, authorization matrix, CSRF, encryption/rotation docs, rate/concurrency limits and upload validation.
- [ ] Test retry/recovery, stale state, unknown submission, budget concurrency, cancellation, event replay, isolated renderer failures, object cleanup and multi-user data leakage.
- [ ] Pass section 6A fault-injection and protocol authorization gates; document negotiated revisions and recovery runbook.
- [ ] Add observability, readiness, backups/restore drill, resource limits and deployment/runbook instructions.
- [ ] Check provider terms, Remotion license, media/font rights, privacy/retention requirements and actual costs; require explicit signoff before enabling production live calls.

**Gate:** all P0 acceptance criteria pass or are explicitly reported as blocked; no unresolved critical security issue; public deployment is not implied by a passing local demo.

### Later milestones (do not start until P0 passes)

M6: illustrated path, image adapter, validated asset layers, pan/zoom and motion. M7: async video generation adapter, per-scene jobs, cost caps, external-ID recovery and selective scene regeneration. M8: optional additional standalone media model adapters, compliant provider integrations, broader harness coverage, platform credits/billing (subject to provider terms), brand profiles and publishing. Each requires separate scope and acceptance criteria.

## 11. Test matrix and operational commands

Use existing repository commands (verify locally; do not add a parallel Makefile):

```bash
moon setup
pnpm install
uv sync --frozen --all-packages --all-groups
# Copy .env.example only when .env does not exist.
docker compose -f docker-compose.dev.yaml up -d
pnpm db:migrate
pnpm dev
pnpm check
pnpm typecheck
pnpm test
pnpm build
```

Focused checks: `moon run api:test`, `moon run web:typecheck web:test web:build`, `moon run db:migration-check api:test`; confirm actual task names. Use `pnpm db:generate -- -m "describe change"` for reviewed migrations. Add demo/real-render/E2E tasks through Moon only as needed. Existing local web/API ports are 3000/8000 and dev PostgreSQL/Redis ports are 15432/16379 per repository README. Preserve existing configuration; do not delete volumes on shutdown.

Candidate additional environment names (map to existing settings rather than renaming existing fields): `APP_ENV`, `DEMO_MODE`, `LIVE_AI_ENABLED`, `DATABASE_URL`, `REDIS_URL`, `STORAGE_BACKEND`, `R2_ACCOUNT_ID`, `R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_REGION`, `CREDENTIAL_MASTER_KEY`, `SESSION_SECRET`, `PLANNING_PROVIDER`, `PLANNING_MODEL_ID`, `PLANNING_LIVE_ENABLED`, `PLANNING_MAX_TOKENS_PER_RUN`, `PLANNING_BASE_URL`, `PLANNING_API_KEY` (operator-only optional defaults; user BYOK encrypted separately), `HARNESS_PROVIDER, HARNESS_LIVE_ENABLED, HARNESS_MAX_CALLS_PER_RUN, HARNESS_TIMEOUT_SECONDS, HARNESS_MAX_CONCURRENCY`, `SEARCH_PROVIDER`, `SEARCH_FALLBACK_PROVIDER`, `TAVILY_API_KEY`, `EXA_API_KEY`, `SEARCH_MAX_REQUESTS_PER_RUN`, `REMOTION_LICENSE_KEY`, `MAX_CONCURRENT_RUNS`, `MAX_RENDER_SECONDS`. Harness credentials stay in the authorized isolated runtime; application stores only binding metadata. Live PLANNING_PROVIDER=openai_compatible; default PLANNING_PROVIDER=fixture and PLANNING_LIVE_ENABLED=false; default HARNESS_PROVIDER=fixture and HARNESS_LIVE_ENABLED=false; never put subscription auth material in .env or the database. R2 and platform-managed search credentials are server-side deployment secrets and are not required for offline demo/CI. Set `R2_REGION=auto`, `STORAGE_BACKEND=r2` in production and `STORAGE_BACKEND=fixture` in offline development; `SEARCH_PROVIDER=fixture` in demo and a configured live provider in production. Use local placeholders only in `.env.example`. Production config rejects demo auth and weak/default secrets. No destructive database reset during shutdown.

| Test                                                | Expected result                               |
| --------------------------------------------------- | --------------------------------------------- |
| Manual script, text-only fixture, captions-only     | Valid animated MP4                            |
| Auto script and selected discovery topic            | Sources retained; revision approved           |
| Unsupported video style                             | No paid call; explicit alternatives           |
| Missing/revoked API key                             | Connection action, no hidden fallback         |
| Low budget, stale price or plan                     | Block or require reapproval                   |
| Concurrent budget reservations                      | Atomic cap enforcement                        |
| Duplicate start / duplicate queue delivery          | One logical run/operation                     |
| Worker crash after scene completion                 | Resume; completed asset reused                |
| Provider submit timeout without ID                  | Unknown status; no blind paid retry           |
| SSE disconnect/reconnect                            | Ordered replay, no lost progress              |
| Unauthorized owner/asset/events                     | Denied with no metadata leak                  |
| Untrusted instructions in web source / model output | No arbitrary tool or code execution           |
| Cancel during run                                   | No new paid jobs; reconcile outstanding usage |
| Render corruption / bad duration                    | Failed QC, not published                      |
| Restart database/worker                             | Durable data and recovery                     |
| Demo mode                                           | Zero external paid requests, visibly labeled  |

CI must run deterministic tests without network secrets. Integration tests use isolated Postgres/Redis instances and a temporary filesystem storage fixture, not SQLite substitutes for transactional concurrency tests. At least one real-render E2E check must execute in an appropriate CI/local environment; document browser/system dependencies and do not fake successful output. Track test coverage for critical router, budget and ownership rules, not just a global percentage.

## 12. Release checklist and open decisions

- [ ] Confirm brand/product name, session security policy, search provider, narration policy, harness allowlist and production hosting.
- [ ] Confirm account-level API access, pricing, cancellation/idempotency semantics and licensing using live provider docs and authorized sandbox accounts.
- [ ] Establish hard per-run and per-user caps, harness usage and cost reporting, retention/deletion, support/recovery process and operational alerts.
- [ ] Verify that the user can complete the entire flow without knowing any model name or API terminology.
- [ ] Document limitations: no cinematic generator, image-based animation, platform credits or auto-publishing in P0; current trends require a live research source; actual vendor charges can exceed an estimate or be nonrefundable.

The custom OpenAI-compatible planning adapter and user-configurable base URL, model and API key are explicit requirements. Other proposed defaults include declarative-only execution boundary, local/private-first deployment, Codex-first adapter ordering, uploaded narration instead of standalone TTS, quota defaults, 30/60-second vertical format, demo-first strategy, existing session authentication, offline storage fixture, Tavily-first search routing and deferred Easy Mode are implementation defaults proposed here, not user-confirmed business decisions. Preserve extensibility. This is a product implementation plan, not evidence of completed milestones. Existing foundation is documented in the repository; no local clone, application test or integration verification was possible during this revision.

## 13. Official references to verify during implementation

- A2A specification: https://a2a-protocol.org/latest/specification/ — pin a supported released revision and verify SDK task lifecycle.
- MCP Streamable HTTP: https://modelcontextprotocol.io/specification/ — verify negotiated revision, transport behavior and SDK compatibility; do not assume legacy GET/session semantics.
- LangGraph: https://docs.langchain.com/oss/python/langgraph/overview — check persistence, durable execution, interrupts, parallel graph APIs and installed-version compatibility.
- LangGraph interrupts: https://langchain-ai.github.io/langgraph/how-tos/create-react-agent-hitl/ — checkpoint/resume behavior; use current official page if moved.
- FastAPI background work: https://fastapi.tiangolo.com/tutorial/background-tasks/ — heavy tasks belong in a separate worker.
- Celery tasks: https://docs.celeryq.dev/en/stable/userguide/tasks.html — idempotency and acknowledgment behavior.
- OpenAI-compatible client reference: https://github.com/openai/openai-python and https://github.com/openai/openai-python/blob/main/helpers.md — verify Chat Completions and structured output support for each configured endpoint.
- SSRF prevention: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html — validate custom endpoint destinations and enforce network isolation.
- Codex SDK: https://learn.chatgpt.com/docs/codex-sdk — verify Python SDK, task execution and permissions.
- Codex non-interactive mode: https://learn.chatgpt.com/docs/non-interactive-mode — verify CLI flags and automation authentication.
- Claude Agent SDK: https://code.claude.com/docs/en/agent-sdk/overview — verify Python integration.
- Claude Code legal and compliance: https://code.claude.com/docs/en/legal-and-compliance — review deployment and authentication restrictions before live execution.
- Post-MVP media adapters: verify official provider documentation before implementation; no standalone media model integration in P0.
- Remotion docs: https://www.remotion.dev/docs/ and https://www.remotion.dev/docs/license — rendering API and commercial eligibility.
- Google Trends alpha: https://developers.google.com/search/apis/trends — optional, restricted access at planning time.
- FFmpeg / ffprobe: https://ffmpeg.org/documentation.html — encoding and verification.
- Cloudflare R2: https://developers.cloudflare.com/r2/get-started/s3/ and https://developers.cloudflare.com/r2/api/s3/presigned-urls/ — S3 endpoint, credentials and private signed URLs.
- Tavily: https://docs.tavily.com/ — verify search API, filters, usage and SDK.
- Exa: https://docs.exa.ai/ — verify search API, content retrieval, filters, usage and SDK.
