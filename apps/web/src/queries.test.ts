import { ApiRequestError, UnauthorizedApiError } from "@repo/api-client";
import { QueryClient, isCancelledError } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { meQueryOptions } from "./features/auth/hooks/use-auth";
import { retryTransientRead } from "./queries";

vi.mock("./api", async () => {
  const { createApiClient } = await import("@repo/api-client");
  return { apiClient: createApiClient("http://localhost:3000/api") };
});

it("retries only eligible transient read failures once", () => {
  const unavailable = new ApiRequestError("Unavailable", 503);
  expect(retryTransientRead(0, unavailable)).toBe(true);
  expect(retryTransientRead(1, unavailable)).toBe(false);
  expect(retryTransientRead(0, new ApiRequestError("Timed out", undefined, "timeout"))).toBe(true);
  expect(retryTransientRead(0, new UnauthorizedApiError())).toBe(false);
  expect(retryTransientRead(0, new ApiRequestError("Invalid request", 400))).toBe(false);
  expect(retryTransientRead(0, new DOMException("Canceled", "AbortError"))).toBe(false);
});

it("cancels the underlying session request when clearing the query cache", async () => {
  const fetch = vi.fn(
    (request: Request) =>
      new Promise<Response>((_, reject) => {
        request.signal.addEventListener("abort", () => reject(request.signal.reason), {
          once: true,
        });
      }),
  );
  vi.stubGlobal("fetch", fetch);
  const queryClient = new QueryClient();
  try {
    const result = queryClient.fetchQuery(meQueryOptions).catch((error: unknown) => error);
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    queryClient.clear();
    expect(isCancelledError(await result)).toBe(true);
    expect(fetch.mock.calls[0][0].signal.aborted).toBe(true);
    expect(queryClient.getQueryState(meQueryOptions.queryKey)).toBeUndefined();
  } finally {
    queryClient.clear();
    vi.unstubAllGlobals();
  }
});
