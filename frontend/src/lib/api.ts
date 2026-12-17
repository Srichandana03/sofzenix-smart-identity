"use client";

/**
 * Browser API client. Requests go to same-origin /api/v1 (proxied to FastAPI by next.config rewrites).
 * - Session cookies are httpOnly; we echo the readable sfx_csrf cookie in X-CSRF-Token (double submit).
 * - On 401 we try one silent refresh (rotating refresh token) and replay the request.
 */
export const API = "/api/v1";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public detail?: unknown,
  ) {
    super(message);
  }
}

/** True when this browser may hold a session: the readable sfx_csrf cookie is set at sign-in (with the refresh token's
 * lifetime) and removed at sign-out. Without it there is nothing to ask the API about. */
export function mayHaveSession(): boolean {
  return csrf() !== "";
}

function csrf(): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(/(?:^|;\s*)sfx_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

function messageFrom(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d: { loc?: (string | number)[]; msg?: string }) => {
        const field = d.loc?.filter((x) => x !== "body").join(".");
        return field ? `${field}: ${d.msg}` : (d.msg ?? "");
      })
      .join("; ");
  }
  return fallback;
}

let refreshing: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${API}/auth/refresh`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRF-Token": csrf() },
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      setTimeout(() => (refreshing = null), 0);
    });
  return refreshing;
}

type Opts = Omit<RequestInit, "body"> & { body?: unknown; query?: Record<string, string | number | boolean | undefined | null>; raw?: boolean };

export async function request<T = unknown>(path: string, opts: Opts = {}, retry = true): Promise<T> {
  const { body, query, raw, headers, ...rest } = opts;
  let url = path.startsWith("http") ? path : `${API}${path}`;
  if (query) {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    const s = qs.toString();
    if (s) url += (url.includes("?") ? "&" : "?") + s;
  }
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const res = await fetch(url, {
    credentials: "same-origin",
    ...rest,
    headers: {
      ...(body !== undefined && !isForm ? { "Content-Type": "application/json" } : {}),
      ...(rest.method && rest.method !== "GET" ? { "X-CSRF-Token": csrf() } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });
  if (res.status === 401 && retry && !path.startsWith("/auth/login") && !path.startsWith("/auth/refresh")) {
    if (await refreshSession()) return request<T>(path, opts, false);
  }
  if (!res.ok) {
    let detail: unknown;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, messageFrom(detail, res.statusText || "Request failed"), detail);
  }
  if (raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export const api = {
  get: <T = unknown>(p: string, query?: Opts["query"]) => request<T>(p, { query }),
  post: <T = unknown>(p: string, body?: unknown) => request<T>(p, { method: "POST", body }),
  put: <T = unknown>(p: string, body?: unknown) => request<T>(p, { method: "PUT", body }),
  patch: <T = unknown>(p: string, body?: unknown) => request<T>(p, { method: "PATCH", body }),
  del: <T = unknown>(p: string) => request<T>(p, { method: "DELETE" }),
  upload: <T = unknown>(p: string, form: FormData) => request<T>(p, { method: "POST", body: form }),
};

/** Download an authenticated binary response (PDF, ZIP, PNG) as a file. */
export async function download(path: string, filename: string, query?: Opts["query"]): Promise<void> {
  const res = await request<Response>(path, { query, raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof Error) return e.message;
  return "Something went wrong";
}
