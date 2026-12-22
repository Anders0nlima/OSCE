import type { RequestCodeResponse, TokenResponse, User } from "../types/auth";

const API_URL = import.meta.env.VITE_API_URL || "/api/v1";
const ACCESS_TOKEN_KEY = "osce_access_token";
const REFRESH_TOKEN_KEY = "osce_refresh_token";
const CACHED_USER_KEY = "osce_cached_user";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getStoredTokens() {
  return {
    accessToken: localStorage.getItem(ACCESS_TOKEN_KEY),
    refreshToken: localStorage.getItem(REFRESH_TOKEN_KEY),
  };
}

export function storeSession(data: TokenResponse) {
  localStorage.setItem(ACCESS_TOKEN_KEY, data.access_token);
  localStorage.setItem(REFRESH_TOKEN_KEY, data.refresh_token);
  localStorage.setItem(CACHED_USER_KEY, JSON.stringify(data.user));
}

export function getCachedUser(): User | null {
  const raw = localStorage.getItem(CACHED_USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function clearSession() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(CACHED_USER_KEY);
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      return String(body.detail[0].msg);
    }
  } catch {
    // Ignora corpo nao-JSON
  }
  return `Erro na requisição (${res.status})`;
}

async function tryRefreshToken(): Promise<string | null> {
  const { refreshToken } = getStoredTokens();
  if (!refreshToken) return null;

  const res = await fetch(`${API_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });

  if (!res.ok) {
    clearSession();
    return null;
  }

  const data = (await res.json()) as TokenResponse;
  storeSession(data);
  return data.access_token;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  requiresAuth = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  if (requiresAuth) {
    const { accessToken } = getStoredTokens();
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }
  }

  let res = await fetch(`${API_URL}${path}`, { ...options, headers });

  if (res.status === 401 && requiresAuth) {
    const newAccessToken = await tryRefreshToken();
    if (newAccessToken) {
      headers.set("Authorization", `Bearer ${newAccessToken}`);
      res = await fetch(`${API_URL}${path}`, { ...options, headers });
    }
  }

  if (!res.ok) {
    const message = await parseErrorDetail(res);
    throw new ApiError(res.status, message);
  }

  return (await res.json()) as T;
}

export const authApi = {
  requestCode: (email: string) =>
    apiFetch<RequestCodeResponse>(
      "/auth/request-code",
      { method: "POST", body: JSON.stringify({ email }) },
      false
    ),

  verifyCode: (email: string, code: string) =>
    apiFetch<TokenResponse>(
      "/auth/verify-code",
      { method: "POST", body: JSON.stringify({ email, code }) },
      false
    ),

  me: () => apiFetch<User>("/auth/me", { method: "GET" }, true),

  checkAccess: (endpoint: "/access/admin-check" | "/access/professor-check" | "/access/student-check") =>
    apiFetch<{ status: string; role: string; user: string }>(endpoint, { method: "GET" }, true),
};
