import {
  connectionAvailabilitySchema,
  connectionSchema,
  modelDiscoverySchema,
  planningConnectionSchema,
  planningPatchSchema,
  type PlanningConnection,
  type PlanningPatch,
} from "@repo/contracts/connections";
import {
  discoverySchema,
  researchOperationSchema,
  scriptOperationSchema,
  topicSelectionSchema,
  type SearchInput,
  type SelectTopic,
} from "@repo/contracts/discovery";
import { apiErrorSchema, type ApiErrorCode } from "@repo/contracts/errors";
import { apiHealthSchema } from "@repo/contracts/health";
import {
  profileResponseSchema,
  type ProfileUser,
  type UpdateProfileInput as ProfileUpdateInput,
} from "@repo/contracts/profile";
import {
  projectDetailSchema,
  projectListSchema,
  projectSchema,
  scriptRevisionSchema,
  type ProjectUpdate,
} from "@repo/contracts/projects";
import {
  narrationSchema,
  preflightInputSchema,
  preflightSchema,
  runAcceptedSchema,
  runSchema,
  type PreflightInput,
} from "@repo/contracts/runs";
import axios, { type AxiosInstance, type AxiosRequestConfig } from "axios";

export type ApiClient = { baseUrl: string };
export type LoginInput = { email: string; password: string };
export type RegisterInput = LoginInput & { name: string };
export type SessionUser = ProfileUser;
export type UpdateProfileInput = ProfileUpdateInput;

const transports = new WeakMap<ApiClient, AxiosInstance>();

export function createApiClient(baseUrl: string): ApiClient {
  return { baseUrl: baseUrl.replace(/\/$/, "") };
}

export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    readonly code?: ApiErrorCode | "network_error" | "timeout",
    readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

export class UnauthorizedApiError extends ApiRequestError {
  constructor() {
    super("Unauthorized", 401, "unauthorized");
    this.name = "UnauthorizedApiError";
  }
}

export async function fetchApiHealth(client: ApiClient, signal?: AbortSignal) {
  return apiHealthSchema.parse(
    await request(client, "/health", "Failed to check API health.", { signal }),
  );
}

export async function fetchSessionUser(client: ApiClient, signal?: AbortSignal) {
  const data = await request(client, "/session", "Failed to load current user.", { signal }, true);
  return profileResponseSchema.parse(data).user;
}

export async function loginWithEmail(client: ApiClient, input: LoginInput) {
  const data = await request(client, "/api/auth/sign-in/email", "Authentication failed.", {
    data: input,
    method: "POST",
  });
  return profileResponseSchema.parse(data).user;
}

export async function registerWithEmail(client: ApiClient, input: RegisterInput) {
  const data = await request(client, "/api/auth/sign-up/email", "Registration failed.", {
    data: input,
    method: "POST",
  });
  return profileResponseSchema.parse(data).user;
}

export async function logoutCurrentUser(client: ApiClient) {
  await request(client, "/api/auth/sign-out", "Failed to log out.", { method: "POST" });
}

export async function updateCurrentUserProfile(client: ApiClient, input: UpdateProfileInput) {
  const data = await request(
    client,
    "/profile",
    "Failed to update profile.",
    { data: input, method: "PATCH" },
    true,
  );
  return profileResponseSchema.parse(data).user;
}

export async function fetchProjects(client: ApiClient, signal?: AbortSignal) {
  const data = await request(client, "/projects", "Failed to load projects.", { signal }, true);
  return projectListSchema.parse(data);
}

export async function createProject(client: ApiClient, title: string) {
  const data = await request(
    client,
    "/projects",
    "Failed to create the project.",
    {
      data: { title },
      method: "POST",
    },
    true,
  );
  return projectSchema.parse(data);
}

export async function fetchProject(client: ApiClient, id: string, signal?: AbortSignal) {
  const data = await request(
    client,
    `/projects/${encodeURIComponent(id)}`,
    "Failed to load the project.",
    { signal },
    true,
  );
  return projectDetailSchema.parse(data);
}

export async function updateProject(client: ApiClient, id: string, input: ProjectUpdate) {
  const data = await request(
    client,
    `/projects/${encodeURIComponent(id)}`,
    "Failed to save the settings.",
    {
      data: input,
      method: "PATCH",
    },
    true,
  );
  return projectSchema.parse(data);
}

export async function saveProjectScript(
  client: ApiClient,
  id: string,
  content: string,
  generationOperationId?: string,
) {
  const data = await request(
    client,
    `/projects/${encodeURIComponent(id)}/scripts`,
    "Failed to save the script.",
    {
      data: { content, generationOperationId },
      method: "POST",
    },
    true,
  );
  return scriptRevisionSchema.parse(data);
}

export async function fetchDiscovery(client: ApiClient, projectId: string, signal?: AbortSignal) {
  return discoverySchema.parse(
    await request(
      client,
      `/projects/${encodeURIComponent(projectId)}/discovery`,
      "Failed to load discovery status.",
      { signal },
      true,
    ),
  );
}

export async function startResearch(
  client: ApiClient,
  projectId: string,
  data: SearchInput,
  key: string,
) {
  return researchOperationSchema.parse(
    await request(
      client,
      `/projects/${encodeURIComponent(projectId)}/research`,
      "Failed to start research.",
      { method: "POST", data, headers: { "Idempotency-Key": key } },
      true,
    ),
  );
}

export async function selectTopic(client: ApiClient, projectId: string, data: SelectTopic) {
  return topicSelectionSchema.parse(
    await request(
      client,
      `/projects/${encodeURIComponent(projectId)}/topic`,
      "Failed to save the topic.",
      { method: "PUT", data },
      true,
    ),
  );
}

export async function generateScript(
  client: ApiClient,
  projectId: string,
  planningConnectionId: string | undefined,
  key: string,
) {
  return scriptOperationSchema.parse(
    await request(
      client,
      `/projects/${encodeURIComponent(projectId)}/scripts/generate`,
      "Failed to generate the script.",
      {
        method: "POST",
        data: { planningConnectionId, approveUsage: !!planningConnectionId },
        headers: { "Idempotency-Key": key },
      },
      true,
    ),
  );
}

export async function deleteProject(client: ApiClient, id: string) {
  await request(
    client,
    `/projects/${encodeURIComponent(id)}`,
    "Failed to delete the project.",
    { method: "DELETE" },
    true,
  );
}

export function assetDownloadUrl(client: ApiClient, id: string) {
  return `${client.baseUrl}/assets/${encodeURIComponent(id)}/download`;
}

export async function fetchLatestRun(client: ApiClient, projectId: string, signal?: AbortSignal) {
  const path = `/projects/${encodeURIComponent(projectId)}/runs/latest`;
  const data = await request(client, path, "Failed to load production status.", { signal }, true);
  return runSchema.nullable().parse(data);
}

export async function preflightRun(
  client: ApiClient,
  projectId: string,
  input: PreflightInput | string,
) {
  const path = `/projects/${encodeURIComponent(projectId)}/preflight`;
  const data = await request(
    client,
    path,
    "Failed to prepare production.",
    {
      method: "POST",
      data: preflightInputSchema.parse(
        typeof input === "string" ? { scriptRevisionId: input } : input,
      ),
    },
    true,
  );
  return preflightSchema.parse(data);
}

export async function uploadProjectNarration(
  client: ApiClient,
  projectId: string,
  language: "id" | "en",
  file: File,
) {
  return narrationSchema.parse(
    await request(
      client,
      `/projects/${encodeURIComponent(projectId)}/narration?language=${language}`,
      "Failed to upload narration.",
      { method: "POST", headers: { "Content-Type": "audio/wav" }, data: file },
      true,
    ),
  );
}

export async function fetchConnectionAvailability(client: ApiClient, signal?: AbortSignal) {
  return connectionAvailabilitySchema.parse(
    await request(
      client,
      "/connections/availability",
      "Failed to load AI availability.",
      { signal },
      true,
    ),
  );
}

export async function fetchConnections(client: ApiClient, signal?: AbortSignal) {
  return connectionSchema
    .array()
    .parse(await request(client, "/connections", "Failed to load connections.", { signal }, true));
}

export async function saveConnection(
  client: ApiClient,
  input: PlanningConnection | { provider: "codex" },
) {
  return connectionSchema.parse(
    await request(
      client,
      "/connections",
      "Failed to save connection.",
      {
        method: "POST",
        data: input.provider === "codex" ? input : planningConnectionSchema.parse(input),
      },
      true,
    ),
  );
}

export async function updateConnection(client: ApiClient, id: string, input: PlanningPatch) {
  return connectionSchema.parse(
    await request(
      client,
      `/connections/${encodeURIComponent(id)}`,
      "Failed to update connection.",
      { method: "PATCH", data: planningPatchSchema.parse(input) },
      true,
    ),
  );
}

export async function probeConnection(client: ApiClient, id: string) {
  return connectionSchema.parse(
    await request(
      client,
      `/connections/${encodeURIComponent(id)}/probe`,
      "Connection test failed.",
      { method: "POST" },
      true,
    ),
  );
}

export async function discoverConnectionModels(client: ApiClient, id: string) {
  return modelDiscoverySchema.parse(
    await request(
      client,
      `/connections/${encodeURIComponent(id)}/models`,
      "Model discovery failed.",
      {},
      true,
    ),
  );
}

export async function disconnectConnection(client: ApiClient, id: string) {
  await request(
    client,
    `/connections/${encodeURIComponent(id)}`,
    "Failed to disconnect.",
    { method: "DELETE" },
    true,
  );
}

export async function startProductionRun(client: ApiClient, projectId: string, planId: string) {
  const path = `/projects/${encodeURIComponent(projectId)}/runs`;
  const data = await request(
    client,
    path,
    "Failed to start production.",
    {
      method: "POST",
      headers: { "Idempotency-Key": planId },
      data: { planId, confirmed: true },
    },
    true,
  );
  return runAcceptedSchema.parse(data);
}

export async function changeRun(client: ApiClient, runId: string, action: "cancel" | "resume") {
  const data = await request(
    client,
    `/runs/${encodeURIComponent(runId)}/${action}`,
    `Failed to ${action} production.`,
    { method: "POST" },
    true,
  );
  return runSchema.parse(data);
}

export function runEventsUrl(client: ApiClient, runId: string, after: number) {
  return `${client.baseUrl}/runs/${encodeURIComponent(runId)}/events?after=${after}`;
}

async function request(
  client: ApiClient,
  path: string,
  fallback: string,
  config: AxiosRequestConfig,
  requiresSession = false,
) {
  let transport = transports.get(client);
  if (!transport) {
    transport = axios.create({
      adapter: "fetch",
      timeout: 10_000,
      withCredentials: true,
      withXSRFToken: false,
    });
    transports.set(client, transport);
  }

  try {
    const { data } = await transport.request<unknown>({
      ...config,
      baseURL: client.baseUrl,
      url: path,
    });
    return data;
  } catch (error) {
    if (!axios.isAxiosError<unknown>(error)) throw error;
    if (axios.isCancel(error)) throw new DOMException("The request was aborted.", "AbortError");

    const status = error.response?.status;
    if (status === 401 && requiresSession) throw new UnauthorizedApiError();

    const data = error.response?.data;
    const detail = data && typeof data === "object" && "detail" in data ? data.detail : undefined;
    const parsed = apiErrorSchema.safeParse(data);
    const transportCode = !status
      ? error.code === "ETIMEDOUT" || error.code === "ECONNABORTED"
        ? "timeout"
        : "network_error"
      : undefined;
    throw new ApiRequestError(
      typeof detail === "string" ? detail : fallback,
      status,
      parsed.success ? parsed.data.error : transportCode,
      detail,
    );
  }
}
