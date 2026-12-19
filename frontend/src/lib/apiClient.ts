/** Central API client with Bearer token interceptor, error normalization, and abort support. */

const TOKEN_KEY = "finpilot_access_token";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    sessionStorage.setItem(TOKEN_KEY, token);
  } else {
    sessionStorage.removeItem(TOKEN_KEY);
  }
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

let onUnauthorizedCallback: (() => void) | null = null;

export function registerUnauthorizedHandler(cb: (() => void) | null): void {
  onUnauthorizedCallback = cb;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {},
): Promise<T> {
  const { skipAuth, headers, body, ...rest } = options;
  const reqHeaders = new Headers(headers);

  if (!skipAuth) {
    const token = getStoredToken();
    if (token) {
      reqHeaders.set("Authorization", `Bearer ${token}`);
    }
  }

  if (body && !(body instanceof FormData) && !reqHeaders.has("Content-Type")) {
    reqHeaders.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: reqHeaders,
    body,
  });

  if (response.status === 401 && !skipAuth) {
    setStoredToken(null);
    onUnauthorizedCallback?.();
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    if (contentType.includes("application/json")) {
      const errJson = await response.json().catch(() => null);
      detail = errJson?.detail ?? detail;
    } else {
      const txt = await response.text().catch(() => "");
      if (txt) detail = txt;
    }
    throw new ApiError(response.status, detail);
  }

  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }
  return (await response.text()) as unknown as T;
}

export async function apiStreamText(
  path: string,
  bodyPayload: unknown,
  onChunk: (chunk: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(bodyPayload),
    signal,
  });

  if (res.status === 401) {
    setStoredToken(null);
    onUnauthorizedCallback?.();
    throw new ApiError(401, "Session expired.");
  }
  if (!res.ok) {
    const errText = await res.text().catch(() => `HTTP ${res.status}`);
    throw new ApiError(res.status, errText);
  }

  const reader = res.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder();
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    onChunk(decoder.decode(value, { stream: true }));
  }
}
