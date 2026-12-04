import { fetchProject, fetchProjects } from "@repo/api-client";
import { queryOptions } from "@tanstack/react-query";
import { apiClient } from "../../api";
import { retryTransientRead } from "../../queries";

export const projectsQuery = queryOptions({
  queryKey: ["projects"],
  queryFn: ({ signal }) => fetchProjects(apiClient, signal),
  retry: retryTransientRead,
});

export const projectQuery = (id: string) =>
  queryOptions({
    queryKey: ["projects", id],
    queryFn: ({ signal }) => fetchProject(apiClient, id, signal),
    retry: retryTransientRead,
  });
