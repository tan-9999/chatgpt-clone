import type {
  Conversation,
  Message,
  ModelInfo,
  Paginated,
  User,
  UsageSummary,
  DocumentInfo
} from "./types";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080/api/v1";
const REFRESH_KEY = "chat.refresh";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// ---------- session / token handling ----------
let accessToken: string | null = null; // memory only
let refreshPromise: Promise<string | null> | null = null;
let onSessionExpired: (() => void) | null = null;

export function setSessionExpiredHandler(fn: (() => void) | null) {
  onSessionExpired = fn;
}

function startSession(access: string, refresh: string) {
  accessToken = access;
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearSession() {
  accessToken = null;
  localStorage.removeItem(REFRESH_KEY);
}

async function doRefresh(retried = false): Promise<string | null> {
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (!refresh) return null;
  try {
    const res = await fetch(`${API_URL}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    });
    if (res.status === 401) {
      // Another tab may have rotated the token a moment ago. If so, use its new one (once).
      const current = localStorage.getItem(REFRESH_KEY);
      if (!retried && current && current !== refresh) return doRefresh(true);
      clearSession();
      return null;
    }
    if (!res.ok) return null;
    const data = await res.json();
    accessToken = data.access;
    if (data.refresh) localStorage.setItem(REFRESH_KEY, data.refresh);
    return accessToken;
  } catch {
    return null; // network error: keep the session and try again later
  }
}

/** Single-flight: concurrent callers share ONE refresh request (tokens rotate, so a second one would fail). */
export function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function authFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
    const send = (token: string | null) => {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    // For FormData, the browser must set the multipart boundary itself.
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(`${API_URL}${path}`, { ...init, headers });
  };


  const token = accessToken ?? (await refreshAccessToken());
  let res = await send(token);

  if (res.status === 401) {
    // Someone may have refreshed already; otherwise refresh now, then retry once.
    const fresh =
      accessToken && accessToken !== token
        ? accessToken
        : await refreshAccessToken();
    if (!fresh) {
      onSessionExpired?.();
      return res;
    }
    res = await send(fresh);
  }
  return res;
}

// ---------- helpers ----------
export async function errorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    const msgs = Object.values(data ?? {})
      .flat()
      .filter((m): m is string => typeof m === "string");
    if (msgs.length) return msgs.join(" ");
  } catch {
    // body wasn't JSON; fall through
  }
  return `Request failed (${res.status})`;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

// ---------- endpoints ----------
async function me(): Promise<User> {
  return json<User>(await authFetch("/auth/me/"));
}

async function login(email: string, password: string): Promise<User> {
  const res = await fetch(`${API_URL}/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    throw new ApiError(
      res.status,
      res.status === 401
        ? "Invalid email or password."
        : await errorMessage(res),
    );
  }
  const { access, refresh } = await res.json();
  startSession(access, refresh);
  return me();
}

async function register(
  email: string,
  password: string,
  firstName: string,
): Promise<User> {
  const res = await fetch(`${API_URL}/auth/register/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, first_name: firstName }),
  });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res));
  const { user, access, refresh } = await res.json();
  startSession(access, refresh);
  return user as User;
}

async function logout(): Promise<void> {
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (refresh) {
    try {
      await authFetch("/auth/logout/", {
        method: "POST",
        body: JSON.stringify({ refresh }),
      });
    } catch {
      // best effort: we clear the local session regardless
    }
  }
  clearSession();
}

async function updateConversation(
  id: string,
  body: { title?: string; model?: string; system_prompt?: string },
): Promise<Conversation> {
  return json<Conversation>(
    await authFetch(`/conversations/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  );
}

export const api = {
  me,
  login,
  register,
  logout,
  updateConversation,
  listModels: async () => json<ModelInfo[]>(await authFetch("/models/")),
  listConversations: async (page = 1) =>
    json<Paginated<Conversation>>(
      await authFetch(`/conversations/?page=${page}`),
    ),
  getConversation: async (id: string) =>
    json<Conversation>(await authFetch(`/conversations/${id}/`)),
  createConversation: async (body: {
    title: string;
    model?: string;
    system_prompt?: string;
  }) =>
    json<Conversation>(
      await authFetch("/conversations/", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    ),
  deleteConversation: async (id: string) =>
    json<void>(await authFetch(`/conversations/${id}/`, { method: "DELETE" })),
  listMessages: async (id: string) =>
    json<Paginated<Message>>(
      await authFetch(`/conversations/${id}/messages/?page_size=500`),
    ),
  usageSummary: async (days = 30) =>
    json<UsageSummary>(await authFetch(`/usage/summary/?days=${days}`)),

  listDocuments: async (conversationId: string) =>
    json<DocumentInfo[]>(await authFetch(`/conversations/${conversationId}/documents/`)),
  uploadDocument: async (conversationId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return json<DocumentInfo>(
      await authFetch(`/conversations/${conversationId}/documents/`, { method: "POST", body: form }),
    );
  },
  deleteDocument: async (conversationId: string, documentId: string) =>
    json<void>(await authFetch(`/conversations/${conversationId}/documents/${documentId}/`, { method: "DELETE" })),
};
