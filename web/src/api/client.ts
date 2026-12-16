import type {
  AlertResponse,
  AlertsRequest,
  ApiErrorPayload,
  AuditResponse,
  DeepSeekKeyStatus,
  MeResponse,
  PRReviewRequest,
  ReadyResponse,
  ReviewResponse,
  TriageRequest,
  TriageResponse,
} from "./types";
import type { AppSettings } from "../lib/storage";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly details?: unknown;

  constructor(
    message: string,
    options: { status: number; code?: string; requestId?: string; details?: unknown },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status;
    this.code = options.code ?? "request_failed";
    this.requestId = options.requestId;
    this.details = options.details;
  }
}

function base(settings: AppSettings): string {
  return settings.apiBaseUrl.replace(/\/+$/, "");
}

function headers(settings: AppSettings, json = false): HeadersInit {
  const result: Record<string, string> = {
    "X-API-Key": settings.tenantApiKey,
    "X-Request-ID": crypto.randomUUID(),
  };
  if (settings.deepseekApiKey.trim()) {
    result["X-DeepSeek-API-Key"] = settings.deepseekApiKey.trim();
  }
  if (json) result["Content-Type"] = "application/json";
  return result;
}

async function request<T>(
  settings: AppSettings,
  path: string,
  init: RequestInit = {},
  timeoutMs = 180_000,
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${base(settings)}${path}`, {
      ...init,
      headers: { ...headers(settings, init.body !== undefined), ...(init.headers ?? {}) },
      signal: controller.signal,
    });
    const payload = (await response.json().catch(() => ({}))) as T & ApiErrorPayload;
    if (!response.ok) {
      const error = payload.error;
      throw new ApiError(error?.message ?? `Request failed with HTTP ${response.status}`, {
        status: response.status,
        code: error?.code,
        requestId: error?.request_id ?? response.headers.get("X-Request-ID") ?? undefined,
        details: error?.details,
      });
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The analysis is taking too long. Try again or reduce the payload.", {
        status: 0,
        code: "client_timeout",
      });
    }
    throw new ApiError(
      error instanceof Error ? error.message : "Unable to reach the security engine.",
      { status: 0, code: "network_error" },
    );
  } finally {
    window.clearTimeout(timeout);
  }
}

export const api = {
  ready(settings: AppSettings): Promise<ReadyResponse> {
    return request<ReadyResponse>(settings, "/readyz", {}, 6_000);
  },

  me(settings: AppSettings): Promise<MeResponse> {
    return request<MeResponse>(settings, "/v1/me", {}, 10_000);
  },

  verifyDeepSeekKey(settings: AppSettings, key: string): Promise<DeepSeekKeyStatus> {
    return request<DeepSeekKeyStatus>(
      { ...settings, deepseekApiKey: key },
      "/v1/account/deepseek/verify",
      { method: "POST" },
      15_000,
    );
  },

  audit(settings: AppSettings, limit = 200): Promise<AuditResponse> {
    return request<AuditResponse>(settings, `/v1/audit/events?limit=${limit}`, {}, 15_000);
  },

  review(settings: AppSettings, payload: PRReviewRequest): Promise<ReviewResponse> {
    return request<ReviewResponse>(settings, "/v1/pr-review", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  triage(settings: AppSettings, payload: TriageRequest): Promise<TriageResponse> {
    return request<TriageResponse>(settings, "/v1/triage/finding", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  correlate(settings: AppSettings, payload: AlertsRequest): Promise<AlertResponse> {
    return request<AlertResponse>(settings, "/v1/alerts/correlate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
