import { fetchConnectionAvailability, fetchConnections } from "@repo/api-client";
import { queryOptions } from "@tanstack/react-query";
import { apiClient } from "../../api";

export const connectionAvailability = queryOptions({
  queryKey: ["connections", "availability"],
  queryFn: ({ signal }) => fetchConnectionAvailability(apiClient, signal),
});

export const connections = queryOptions({
  queryKey: ["connections", "list"],
  queryFn: ({ signal }) => fetchConnections(apiClient, signal),
});
