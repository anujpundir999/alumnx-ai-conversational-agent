import type {
  AnalyticsConversationsResponse,
  AnalyticsSummary,
  ChatResponse,
  ConversationMessagesResponse,
  ConversationSummary,
  LoginResponse,
  SentimentType,
  User,
} from "./types";

const API_BASE =
  (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const TOKEN_KEY = "alumnx_fde_token";
const USER_KEY = "alumnx_fde_user";

export function getStoredSession(): { token: string | null; user: User | null } {
  if (typeof window === "undefined") {
    return { token: null, user: null };
  }
  const token = window.localStorage.getItem(TOKEN_KEY);
  const rawUser = window.localStorage.getItem(USER_KEY);
  let user: User | null = null;
  if (rawUser) {
    try {
      user = JSON.parse(rawUser) as User;
    } catch {
      user = null;
    }
  }
  return { token, user };
}

export function saveSession(token: string, user: User): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  login: (email: string, name: string) =>
    apiFetch<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, name }),
    }),

  getMe: (token: string) => apiFetch<User>("/auth/me", { method: "GET" }, token),

  listConversations: (token: string, q?: string) => {
    const query = q && q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
    return apiFetch<ConversationSummary[]>(`/conversations${query}`, { method: "GET" }, token);
  },

  createConversation: (token: string, title = "New Chat") =>
    apiFetch<ConversationSummary>(
      "/conversations",
      { method: "POST", body: JSON.stringify({ title }) },
      token
    ),

  getConversationMessages: (token: string, conversationId: string) =>
    apiFetch<ConversationMessagesResponse>(
      `/conversations/${conversationId}/messages`,
      { method: "GET" },
      token
    ),

  deleteConversation: (token: string, conversationId: string) =>
    apiFetch<void>(`/conversations/${conversationId}`, { method: "DELETE" }, token),

  sendChat: (token: string, message: string, conversationId?: string | null) =>
    apiFetch<ChatResponse>(
      "/chat",
      {
        method: "POST",
        body: JSON.stringify({
          message,
          conversation_id: conversationId || null,
        }),
      },
      token
    ),

  uploadResume: (
    token: string,
    file: File,
    message?: string,
    conversationId?: string | null
  ) => {
    const formData = new FormData();
    formData.append("file", file);
    if (message && message.trim()) {
      formData.append("message", message.trim());
    }
    if (conversationId) {
      formData.append("conversation_id", conversationId);
    }
    return apiFetch<ChatResponse>(
      "/chat/resume",
      { method: "POST", body: formData },
      token
    );
  },

  submitFeedback: (token: string, messageId: string, sentiment: SentimentType) =>
    apiFetch(
      "/feedback",
      {
        method: "POST",
        body: JSON.stringify({ message_id: messageId, sentiment }),
      },
      token
    ),

  getAnalyticsSummary: () =>
    apiFetch<AnalyticsSummary>("/analytics/summary", { method: "GET" }),

  getAnalyticsConversations: (q = "", page = 1, pageSize = 15) => {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (q.trim()) params.set("q", q.trim());
    return apiFetch<AnalyticsConversationsResponse>(
      `/analytics/conversations?${params.toString()}`,
      { method: "GET" }
    );
  },
};

export function formatUsd(amount: number): string {
  if (!amount) return "$0.0000";
  if (amount < 0.01) return `$${amount.toFixed(5)}`;
  return `$${amount.toFixed(4)}`;
}

export function formatInr(amount: number): string {
  if (!amount) return "₹0.00";
  if (amount < 1) return `₹${amount.toFixed(3)}`;
  return `₹${amount.toFixed(2)}`;
}

export function formatTokens(count: number): string {
  return new Intl.NumberFormat("en-IN").format(count || 0);
}

export function formatTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function formatDateShort(iso: string): string {
  try {
    const d = new Date(iso);
    const now = new Date();
    if (d.toDateString() === now.toDateString()) {
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    }
    return d.toLocaleDateString([], { day: "numeric", month: "short" });
  } catch {
    return "";
  }
}

export function formatStageName(stage: string): string {
  const labels: Record<string, string> = {
    intent_router: "Intent Router",
    rag_synthesis: "RAG Synthesis",
    skill_extractor: "Skill Extractor",
    job_reranker: "Job Reranker",
    followup_context: "Follow-up Context",
    async_sentiment: "Async Sentiment",
  };
  return labels[stage] || stage.replace(/_/g, " ");
}
