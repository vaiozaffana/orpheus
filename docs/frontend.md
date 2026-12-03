# Frontend

The React application lives in `apps/web`. Run it with `moon run web:dev`.

## Rules

- Route files own routing/access redirects; substantial UI belongs in `src/features/<feature>`.
- Use TanStack Query for server state and local React state for form drafts.
- Use the configured `@repo/api-client` instance from `src/api.ts` for auth, session, and feature operations. Its Axios transport sends cookies, has a ten-second REST timeout, and forwards the query's `AbortSignal`.
- Share `queryOptions` between route loaders and components. Read queries may retry once for temporary transport or gateway failures. Clear the QueryClient after a successful login, registration, or logout so cached account data cannot cross the session change.
- Parse public responses with Zod and reuse shared schemas for form validation.
- Use `@repo/ui` for reusable primitives. Keep product components in the app.
- Treat `VITE_*` values as public and validate them in `src/config.ts`.
- Never edit `src/routeTree.gen.ts` manually.

The default `VITE_API_URL=/api` uses the Vite development proxy and the production proxy in [Deployment](deployment.md). Set `CLIENT_ORIGINS` to the browser origin when it differs from `http://localhost:3000`.

The Vite proxy targets port 8000, the port used by `moon run api:dev`. Set `API_PROXY_PORT` when running FastAPI separately on another port.

Run `moon run web:typecheck web:test web:build` after changing routes or shared UI.
