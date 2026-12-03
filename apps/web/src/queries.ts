import { ApiRequestError, fetchApiHealth } from "@repo/api-client";
import { queryOptions } from "@tanstack/react-query";
import { apiClient } from "./api";

export function retryTransientRead(failureCount: number, error: Error) {
  return (
    failureCount === 0 &&
    error instanceof ApiRequestError &&
    (error.code === "network_error" ||
      error.code === "timeout" ||
      error.status === 502 ||
      error.status === 503 ||
      error.status === 504)
  );
}

export const healthQueryOptions = queryOptions({
  queryKey: ["health"],
  queryFn: ({ signal }) => fetchApiHealth(apiClient, signal),
  retry: retryTransientRead,
  staleTime: 30_000,
});
