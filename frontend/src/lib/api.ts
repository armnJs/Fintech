import type {
  AuditLog,
  CaseDetail,
  CaseSummary,
  FieldMapPoint,
  LeaderboardEntry,
  Nudge,
  OverviewMetrics,
  Payment,
  SentimentCity,
  SentimentState,
  SystemConfig,
  User,
} from "./types";

import { offlineDb } from "./offlineDb";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TOKEN_STORAGE_KEY = "recoveriq_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null) {
  if (typeof window === "undefined") return;
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export async function loginUser(username: string, password: string): Promise<LoginResponse> {
  const res = await apiFetch<LoginResponse>("/api/auth/login", null, {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  setStoredToken(res.access_token);
  return res;
}

export async function logoutUser(): Promise<void> {
  setStoredToken(null);
  try {
    await offlineDb.cachedCases.clear();
  } catch {
    // ignore IndexedDB errors
  }
}

async function apiFetch<T>(
  path: string,
  user: Pick<User, "id" | "role"> | null,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers || {});
  const token = getStoredToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (user) {
    headers.set("X-User-Id", user.id);
    headers.set("X-User-Role", user.role);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || err.message || message;
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  getUsers: () => apiFetch<User[]>("/api/auth/users", null),

  getCases: (user: User, params = "") =>
    apiFetch<CaseSummary[]>(`/api/cases${params ? `?${params}` : ""}`, user),

  getCaseDetail: (user: User, caseId: string) =>
    apiFetch<CaseDetail>(`/api/cases/${caseId}`, user),

  ingestSampleCsv: (user: User) =>
    apiFetch<{
      created_count: number;
      duplicate_count: number;
      rejected_duplicates: { row: number; account_no: string; reason: string }[];
    }>("/api/cases/intake/sample", user, { method: "POST" }),

  uploadCsv: (user: User, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return apiFetch<{
      created_count: number;
      duplicate_count: number;
      rejected_duplicates: { row: number; account_no: string; reason: string }[];
    }>("/api/cases/intake/csv", user, { method: "POST", body: fd });
  },

  reassignCase: (user: User, caseId: string, agentId: string, reason = "Workload rebalance") =>
    apiFetch<CaseSummary>(`/api/cases/${caseId}/reassign`, user, {
      method: "POST",
      body: JSON.stringify({ agent_id: agentId, reason }),
    }),

  flagDispute: (user: User, caseId: string, reason: string) =>
    apiFetch<CaseSummary>(`/api/cases/${caseId}/dispute`, user, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  resolveDispute: (user: User, caseId: string) =>
    apiFetch<CaseSummary>(`/api/cases/${caseId}/resolve-dispute`, user, { method: "POST" }),

  getWorklist: (user: User, agentId?: string) =>
    apiFetch<CaseSummary[]>(
      `/api/agent/worklist${agentId ? `?agent_id=${encodeURIComponent(agentId)}` : ""}`,
      user
    ),

  checkIn: (user: User, payload: Record<string, unknown>) =>
    apiFetch("/api/agent/checkin", user, { method: "POST", body: JSON.stringify(payload) }),

  createPtp: (user: User, payload: Record<string, unknown>) =>
    apiFetch("/api/agent/ptp", user, { method: "POST", body: JSON.stringify(payload) }),

  offlineSync: (user: User, items: { kind: string; payload: Record<string, unknown> }[]) =>
    apiFetch<{ synced_count: number; deduplicated_count: number }>("/api/agent/offline-sync", user, {
      method: "POST",
      body: JSON.stringify({ items }),
    }),

  getNudges: (user: User) => apiFetch<Nudge[]>("/api/nudges", user),

  sendNudge: (user: User, caseId: string, channel: string) =>
    apiFetch<Nudge>("/api/nudges/send", user, {
      method: "POST",
      body: JSON.stringify({ case_id: caseId, channel }),
    }),

  getPayments: (user: User) => apiFetch<Payment[]>("/api/payments", user),

  initiatePayment: (user: User, caseId: string, amount: number, method: string) =>
    apiFetch<Payment>("/api/payments/initiate", user, {
      method: "POST",
      body: JSON.stringify({ case_id: caseId, amount, method }),
    }),

  triggerWebhook: (gatewayTxnId: string, status = "CONFIRMED") =>
    apiFetch<{
      accepted: boolean;
      receipt_no?: string;
      case_status?: string;
      learning_summary?: string;
    }>("/api/payments/webhook", null, {
      method: "POST",
      body: JSON.stringify({ gateway_txn_id: gatewayTxnId, status }),
    }),

  getReceipt: (user: User, paymentId: string) =>
    apiFetch<{
      receipt_no: string;
      gateway_txn_id: string;
      account_no: string;
      borrower_name: string;
      amount_paid: number;
      method: string;
      confirmed_at: string;
      issuer: string;
    }>(`/api/payments/${paymentId}/receipt`, user),

  simulateNextDay: (user: User) =>
    apiFetch<{
      evaluated_through: string;
      broken_ptp_count: number;
      escalations: {
        account_no: string;
        borrower_name: string;
        promised_amount: number;
        escalated_to: string;
        new_risk_score: number;
      }[];
    }>("/api/payments/simulate-next-day", user, { method: "POST" }),

  getOverview: (user: User) => apiFetch<OverviewMetrics>("/api/analytics/overview", user),

  getSentimentGeo: (user: User) =>
    apiFetch<{ cities: SentimentCity[]; states: SentimentState[] }>("/api/analytics/sentiment-geo", user),

  getLeaderboard: (user: User) => apiFetch<LeaderboardEntry[]>("/api/analytics/leaderboard", user),

  getFieldMap: (user: User) => apiFetch<FieldMapPoint[]>("/api/analytics/field-map", user),

  getLearning: (user: User) =>
    apiFetch<{
      current_weights: Record<string, number>;
      events: {
        id: string;
        outcome_type: string;
        previous_weights: Record<string, number>;
        new_weights: Record<string, number>;
        delta_summary: string;
        manager_reviewed: boolean;
        created_at: string;
      }[];
    }>("/api/analytics/learning", user),

  approveLearning: (user: User, eventId: string) =>
    apiFetch(`/api/analytics/learning/${eventId}/review`, user, { method: "POST" }),

  getConfig: (user: User) => apiFetch<SystemConfig>("/api/admin/config", user),

  updateConfig: (user: User, patch: Partial<SystemConfig>) =>
    apiFetch<SystemConfig>("/api/admin/config", user, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  getAuditLogs: (user: User, limit = 60) =>
    apiFetch<AuditLog[]>(`/api/admin/audit-logs?limit=${limit}`, user),

  getScalability: (user: User) =>
    apiFetch<{
      stages: { stage: string; target_scale: string; architecture: string }[];
    }>("/api/admin/scalability", user),
};
