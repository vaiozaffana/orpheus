import { afterEach, describe, expect, it, vi } from "vitest";
import {
  UnauthorizedApiError,
  createApiClient,
  fetchApiHealth,
  fetchSessionUser,
  loginWithEmail,
  logoutCurrentUser,
  registerWithEmail,
  updateCurrentUserProfile,
} from "./index";

const user = {
  createdAt: "2026-11-11T00:00:00Z",
  email: "user@example.com",
  emailVerified: false,
  id: "user-id",
  image: null,
  name: "User",
  role: "user",
  updatedAt: "2026-11-11T00:00:00Z",
};

describe("API client", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("uses the configured base path and cookie credentials", async () => {
    const fetch = vi
      .fn<(request: Request) => Promise<Response>>()
      .mockResolvedValue(Response.json({ session: {}, user }));
    vi.stubGlobal("fetch", fetch);

    await expect(fetchSessionUser(createApiClient("http://localhost:3000/api/"))).resolves.toEqual(
      user,
    );
    const [[request]] = fetch.mock.calls;
    expect(request.url).toBe("http://localhost:3000/api/session");
    expect(request.credentials).toBe("include");
    expect(request.headers.has("X-XSRF-TOKEN")).toBe(false);
  });

  it("maps missing sessions to UnauthorizedApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    await expect(fetchSessionUser(createApiClient("http://localhost:8000"))).rejects.toBeInstanceOf(
      UnauthorizedApiError,
    );
  });

  it("returns FastAPI authentication errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          Response.json({ detail: "Invalid email or password." }, { status: 401 }),
        ),
    );
    await expect(
      loginWithEmail(createApiClient("http://localhost:8000"), {
        email: "user@example.com",
        password: "wrong",
      }),
    ).rejects.toMatchObject({ status: 401, message: "Invalid email or password." });
  });

  it("preserves auth and profile routes, JSON bodies, and omitted image fields", async () => {
    const fetch = vi.fn(async (request: Request) => {
      if (request.url.endsWith("sign-out")) return new Response(null, { status: 204 });
      return Response.json({ user });
    });
    vi.stubGlobal("fetch", fetch);
    const client = createApiClient("http://localhost:8000");
    const credentials = { email: user.email, password: "example-password" };
    await registerWithEmail(client, { ...credentials, name: user.name });
    await loginWithEmail(client, credentials);
    await updateCurrentUserProfile(client, { name: "Updated" });
    await updateCurrentUserProfile(client, { name: "Updated", image: null });
    await logoutCurrentUser(client);

    const requests = fetch.mock.calls.map(([request]) => request);
    expect(requests.map(({ method, url }) => [method, new URL(url).pathname])).toEqual([
      ["POST", "/api/auth/sign-up/email"],
      ["POST", "/api/auth/sign-in/email"],
      ["PATCH", "/profile"],
      ["PATCH", "/profile"],
      ["POST", "/api/auth/sign-out"],
    ]);
    await expect(requests[2].json()).resolves.toEqual({ name: "Updated" });
    await expect(requests[3].json()).resolves.toEqual({ name: "Updated", image: null });
    expect(requests[4].body).toBeNull();
  });

  it("keeps response validation and distinguishes API errors from network failures", async () => {
    const details = [{ loc: ["body", "name"], msg: "Name is required" }];
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(Response.json({ ok: true, service: "api" }))
        .mockResolvedValueOnce(Response.json({ user: {} }))
        .mockResolvedValueOnce(
          Response.json({ error: "validation_error", detail: details }, { status: 422 }),
        )
        .mockRejectedValueOnce(new TypeError("Failed to fetch")),
    );
    const client = createApiClient("http://localhost:8000");

    await expect(fetchApiHealth(client)).resolves.toEqual({ ok: true, service: "api" });
    await expect(fetchSessionUser(client)).rejects.toMatchObject({ name: "ZodError" });
    await expect(updateCurrentUserProfile(client, { name: "" })).rejects.toMatchObject({
      status: 422,
      code: "validation_error",
      details,
    });
    await expect(fetchSessionUser(client)).rejects.toMatchObject({ code: "network_error" });
  });

  it("forwards cancellation without treating it as a network failure", async () => {
    const fetch = vi.fn(
      (request: Request) =>
        new Promise<Response>((_, reject) => {
          request.signal.addEventListener("abort", () => reject(request.signal.reason), {
            once: true,
          });
        }),
    );
    vi.stubGlobal("fetch", fetch);
    const controller = new AbortController();
    const result = fetchSessionUser(createApiClient("http://localhost:8000"), controller.signal);
    const canceled = expect(result).rejects.toMatchObject({ name: "AbortError" });
    expect(fetch).toHaveBeenCalledTimes(1);
    controller.abort();
    await canceled;
  });

  it("normalizes a request that exceeds the REST deadline", async () => {
    vi.useFakeTimers();
    try {
      vi.stubGlobal(
        "fetch",
        vi.fn(
          (request: Request) =>
            new Promise<Response>((_, reject) => {
              request.signal.addEventListener("abort", () => reject(request.signal.reason), {
                once: true,
              });
            }),
        ),
      );
      const result = fetchSessionUser(createApiClient("http://localhost:8000"));
      const timedOut = expect(result).rejects.toMatchObject({ code: "timeout" });
      await vi.advanceTimersByTimeAsync(10_000);
      await timedOut;
    } finally {
      vi.useRealTimers();
    }
  });
});
