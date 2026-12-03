import { apiErrorSchema, type ApiErrorCode } from "@repo/contracts/errors";
import { apiHealthSchema } from "@repo/contracts/health";
import {
  profileResponseSchema,
  type ProfileUser,
  type UpdateProfileInput as ProfileUpdateInput,
} from "@repo/contracts/profile";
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
