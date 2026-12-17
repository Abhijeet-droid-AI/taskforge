import type { ApiErrorDetail, ApiErrorPayload } from "@/lib/types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: ApiErrorDetail[];
  requestId?: string;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: ApiErrorDetail[],
    requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
};

function cleanDetailMessage(message: string): string {
  return message.replace(/^Value error,\s*/i, "");
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.details && error.details.length > 0) {
      return error.details.map((detail) => cleanDetailMessage(detail.message)).join(" ");
    }
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Something went wrong. Please try again.";
}

export function isApiErrorStatus(error: unknown, status: number): boolean {
  return error instanceof ApiError && error.status === status;
}

export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) {
    return false;
  }
  return failureCount < 1;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let response: Response;
  const hasBody = options.body !== undefined;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: options.method ?? "GET",
      credentials: "include",
      headers: hasBody ? { "Content-Type": "application/json" } : undefined,
      body: hasBody ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError(
      0,
      "network_error",
      "Cannot reach the server. Check your connection and try again.",
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    // Some error responses may have no JSON body.
  }

  if (!response.ok) {
    const errorPayload = payload as Partial<ApiErrorPayload> | null;
    const code = errorPayload?.error?.code ?? "http_error";
    const message =
      errorPayload?.error?.message ?? `Request failed with status ${response.status}.`;
    throw new ApiError(
      response.status,
      code,
      message,
      errorPayload?.error?.details,
      errorPayload?.request_id,
    );
  }

  return payload as T;
}
