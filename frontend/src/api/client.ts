import type { RequestCodeResponse, TokenResponse, User, UserRole } from "../types/auth";
import type {
  AuditLogEntry,
  ChecklistBlockInput,
  ChecklistOption,
  EvaluationSyncBatchResponse,
  EvaluationSyncItemPayload,
  EvaluatorExamBrief,
  ExamConferenceResponse,
  ExamCreatePayload,
  ExamDetail,
  ExamReadiness,
  ExamShift,
  ExamStaffPayload,
  ExamSummary,
  ExamUpdatePayload,
  ImpactedEvaluationItem,
  InstitutionalOverviewResponse,
  PublishExamResponse,
  RevisionActionResponse,
  Station,
  StationAttachment,
  StationBankResponse,
  StationCreatePayload,
  StationOfflineBundle,
  StationUpdatePayload,
  StudentExamBulletin,
  StudentExamStatus,
  StudentExamSummary,
  UserCreatePayload,
  UserImportResult,
  UserListResponse,
  UserUpdatePayload,
} from "../types/osce";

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

async function rawFetchWithAuth(
  path: string,
  options: RequestInit = {},
  requiresAuth = true
): Promise<Response> {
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

  return res;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  requiresAuth = true
): Promise<T> {
  const res = await rawFetchWithAuth(path, options, requiresAuth);
  if (res.status === 204) {
    return undefined as T;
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

  checkAccess: (
    endpoint: "/access/admin-check" | "/access/professor-check" | "/access/student-check"
  ) => apiFetch<{ status: string; role: string; user: string }>(endpoint, { method: "GET" }, true),
};

export const usersApi = {
  list: (params?: { search?: string; role?: UserRole | ""; activeOnly?: boolean; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.role) qs.set("role", params.role);
    if (params?.activeOnly) qs.set("active_only", "true");
    if (params?.limit) qs.set("limit", String(params.limit));
    const query = qs.toString();
    return apiFetch<UserListResponse>(`/users${query ? `?${query}` : ""}`);
  },

  create: (payload: UserCreatePayload) =>
    apiFetch<User>("/users", { method: "POST", body: JSON.stringify(payload) }),

  update: (userId: number, payload: UserUpdatePayload) =>
    apiFetch<User>(`/users/${userId}`, { method: "PATCH", body: JSON.stringify(payload) }),

  importBatch: (file: File, defaultRole: UserRole, dryRun: boolean) => {
    const formData = new FormData();
    formData.append("file", file);
    const qs = new URLSearchParams({
      default_role: defaultRole,
      dry_run: String(dryRun),
    });
    return apiFetch<UserImportResult>(`/users/import?${qs.toString()}`, {
      method: "POST",
      body: formData,
    });
  },

  downloadTemplate: async () => {
    const res = await rawFetchWithAuth("/users/import-template", { method: "GET" }, true);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "modelo_importacao_osce.xlsx";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

export const examsApi = {
  list: (params?: { academic_term?: string; shift?: ExamShift | "" }) => {
    const qs = new URLSearchParams();
    if (params?.academic_term) qs.set("academic_term", params.academic_term);
    if (params?.shift) qs.set("shift", params.shift);
    const query = qs.toString();
    return apiFetch<ExamSummary[]>(`/exams${query ? `?${query}` : ""}`);
  },

  get: (examId: number) => apiFetch<ExamDetail>(`/exams/${examId}`),

  create: (payload: ExamCreatePayload) =>
    apiFetch<ExamDetail>("/exams", { method: "POST", body: JSON.stringify(payload) }),

  update: (examId: number, payload: ExamUpdatePayload) =>
    apiFetch<ExamDetail>(`/exams/${examId}`, { method: "PATCH", body: JSON.stringify(payload) }),

  remove: (examId: number) => apiFetch<void>(`/exams/${examId}`, { method: "DELETE" }),

  upsertStaff: (examId: number, payload: ExamStaffPayload) =>
    apiFetch<ExamDetail>(`/exams/${examId}/staff`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  removeStaff: (examId: number, userId: number) =>
    apiFetch<ExamDetail>(`/exams/${examId}/staff/${userId}`, { method: "DELETE" }),

  enrollStudents: (examId: number, userIds: number[]) =>
    apiFetch<ExamDetail>(`/exams/${examId}/students`, {
      method: "POST",
      body: JSON.stringify({ user_ids: userIds }),
    }),

  importStudents: (examId: number, file: File, dryRun: boolean) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<UserImportResult>(`/exams/${examId}/students/import?dry_run=${dryRun}`, {
      method: "POST",
      body: formData,
    });
  },

  removeStudent: (examId: number, userId: number) =>
    apiFetch<ExamDetail>(`/exams/${examId}/students/${userId}`, { method: "DELETE" }),

  getReadiness: (examId: number) => apiFetch<ExamReadiness>(`/exams/${examId}/readiness`),

  openExam: (examId: number) =>
    apiFetch<ExamDetail>(`/exams/${examId}/open`, { method: "POST" }),

  backToDraft: (examId: number) =>
    apiFetch<ExamDetail>(`/exams/${examId}/back-to-draft`, { method: "POST" }),
};

export const stationsApi = {
  listByExam: (examId: number) => apiFetch<Station[]>(`/exams/${examId}/stations`),

  create: (examId: number, payload: StationCreatePayload) =>
    apiFetch<Station>(`/exams/${examId}/stations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  update: (stationId: number, payload: StationUpdatePayload) =>
    apiFetch<Station>(`/stations/${stationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  remove: (stationId: number) =>
    apiFetch<void>(`/stations/${stationId}`, { method: "DELETE" }),

  saveChecklist: (stationId: number, blocks: ChecklistBlockInput[]) =>
    apiFetch<Station>(`/stations/${stationId}/checklist`, {
      method: "PUT",
      body: JSON.stringify({ blocks }),
    }),

  uploadAttachment: (stationId: number, file: File, label?: string) => {
    const formData = new FormData();
    formData.append("file", file);
    if (label && label.trim()) {
      formData.append("label", label.trim());
    }
    return apiFetch<StationAttachment>(`/stations/${stationId}/attachments`, {
      method: "POST",
      body: formData,
    });
  },

  deleteAttachment: (stationId: number, attachmentId: number) =>
    apiFetch<void>(`/stations/${stationId}/attachments/${attachmentId}`, {
      method: "DELETE",
    }),

  openAttachment: async (stationId: number, attachmentId: number, filename: string) => {
    const res = await rawFetchWithAuth(
      `/stations/${stationId}/attachments/${attachmentId}/file`,
      { method: "GET" },
      true
    );
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const win = window.open(url, "_blank", "noopener,noreferrer");
    if (!win) {
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },
};

export const evaluatorApi = {
  listOpenExams: () => apiFetch<EvaluatorExamBrief[]>("/evaluator/exams"),

  getStationBundle: (examId: number, stationId: number) =>
    apiFetch<StationOfflineBundle>(
      `/evaluator/exams/${examId}/stations/${stationId}/bundle`
    ),

  syncBatch: (items: EvaluationSyncItemPayload[]) =>
    apiFetch<EvaluationSyncBatchResponse>("/evaluations/sync", {
      method: "POST",
      body: JSON.stringify({ items }),
    }),
};

export const conferenceApi = {
  getConference: (examId: number) =>
    apiFetch<ExamConferenceResponse>(`/exams/${examId}/conference`),

  closeExam: (examId: number) =>
    apiFetch<ExamConferenceResponse>(`/exams/${examId}/close`, { method: "POST" }),

  reopenApplication: (examId: number) =>
    apiFetch<ExamConferenceResponse>(`/exams/${examId}/reopen-application`, { method: "POST" }),

  updateAbsence: (examId: number, userId: number, status: StudentExamStatus, justification?: string) =>
    apiFetch<ExamConferenceResponse>(`/exams/${examId}/students/${userId}/absence`, {
      method: "PATCH",
      body: JSON.stringify({ status, justification }),
    }),

  annulItem: (
    examId: number,
    payload: {
      station_id: number;
      item_id: number;
      mode: "REMOVE_FROM_TOTAL" | "GRANT_FULL_POINTS" | "RESTORE";
      justification: string;
    }
  ) =>
    apiFetch<RevisionActionResponse>(`/exams/${examId}/revisions/annul-item`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateItemScoring: (
    examId: number,
    payload: {
      station_id: number;
      item_id: number;
      options: ChecklistOption[];
      eliminatory_option_id?: string | null;
      block_max_score?: number | null;
      update_block_max_score?: boolean;
      justification: string;
    }
  ) =>
    apiFetch<RevisionActionResponse>(`/exams/${examId}/revisions/update-item`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adjustEvaluation: (
    examId: number,
    evaluationId: number,
    payload: {
      current_answers: Record<string, string>;
      student_feedback?: string | null;
      internal_note?: string | null;
      justification: string;
    }
  ) =>
    apiFetch<RevisionActionResponse>(`/exams/${examId}/revisions/evaluations/${evaluationId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listImpacted: (
    examId: number,
    stationId: number,
    params?: { onlyWithNotes?: boolean; itemId?: number; optionId?: string }
  ) => {
    const qs = new URLSearchParams();
    if (params?.onlyWithNotes) qs.set("only_with_notes", "true");
    if (params?.itemId !== undefined) qs.set("item_id", String(params.itemId));
    if (params?.optionId) qs.set("option_id", params.optionId);
    const query = qs.toString();
    return apiFetch<ImpactedEvaluationItem[]>(
      `/exams/${examId}/stations/${stationId}/impacted${query ? `?${query}` : ""}`
    );
  },

  listAuditLogs: (examId: number) =>
    apiFetch<AuditLogEntry[]>(`/exams/${examId}/audit-logs`),

  downloadExcel: async (examId: number, disciplineSlug: string) => {
    const res = await rawFetchWithAuth(`/exams/${examId}/export-excel`, { method: "GET" }, true);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `notas_osce_${disciplineSlug || examId}.xlsx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  downloadPrintKit: async (
    examId: number,
    options: { sections: string[]; largeFont: boolean; format: "pdf" | "html" },
    disciplineSlug: string
  ) => {
    const qs = new URLSearchParams({
      sections: options.sections.length > 0 ? options.sections.join(",") : "all",
      large_font: String(options.largeFont),
      format: options.format,
    });
    const res = await rawFetchWithAuth(
      `/exams/${examId}/print-kit?${qs.toString()}`,
      { method: "GET" },
      true
    );
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    if (options.format === "html") {
      window.open(url, "_blank", "noopener,noreferrer");
    } else {
      const a = document.createElement("a");
      a.href = url;
      a.download = `kit_impressao_${disciplineSlug || examId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },

  publishResults: (examId: number, notifyStudents = true) =>
    apiFetch<PublishExamResponse>(
      `/exams/${examId}/publish?notify_students=${notifyStudents}`,
      { method: "POST" }
    ),

  unpublishResults: (examId: number) =>
    apiFetch<PublishExamResponse>(`/exams/${examId}/unpublish`, { method: "POST" }),
};

export const studentPortalApi = {
  listExams: () => apiFetch<StudentExamSummary[]>("/student/exams"),

  getBulletin: (examId: number) =>
    apiFetch<StudentExamBulletin>(`/student/exams/${examId}`),
};

export const stationBankApi = {
  list: (params?: {
    search?: string;
    major_area?: string;
    system_name?: string;
    scenario?: string;
    discipline?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.search) qs.set("search", params.search);
    if (params?.major_area) qs.set("major_area", params.major_area);
    if (params?.system_name) qs.set("system_name", params.system_name);
    if (params?.scenario) qs.set("scenario", params.scenario);
    if (params?.discipline) qs.set("discipline", params.discipline);
    const query = qs.toString();
    return apiFetch<StationBankResponse>(`/station-bank${query ? `?${query}` : ""}`);
  },

  cloneIntoExam: (examId: number, sourceStationId: number) =>
    apiFetch<Station>(`/exams/${examId}/stations/clone-from/${sourceStationId}`, {
      method: "POST",
    }),

  downloadTemplate: async () => {
    const res = await rawFetchWithAuth("/station-bank/import-template", { method: "GET" }, true);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "modelo_estacao_osce.xlsx";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  importExcelIntoExam: (examId: number, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<Station>(`/exams/${examId}/stations/import-excel`, {
      method: "POST",
      body: formData,
    });
  },
};

export const institutionalApi = {
  getOverview: (params?: { academic_term?: string; discipline?: string }) => {
    const qs = new URLSearchParams();
    if (params?.academic_term) qs.set("academic_term", params.academic_term);
    if (params?.discipline) qs.set("discipline", params.discipline);
    const query = qs.toString();
    return apiFetch<InstitutionalOverviewResponse>(
      `/institutional/overview${query ? `?${query}` : ""}`
    );
  },

  downloadReportExcel: async (params?: { academic_term?: string; discipline?: string }) => {
    const qs = new URLSearchParams();
    if (params?.academic_term) qs.set("academic_term", params.academic_term);
    if (params?.discipline) qs.set("discipline", params.discipline);
    const query = qs.toString();
    const res = await rawFetchWithAuth(
      `/institutional/report-excel${query ? `?${query}` : ""}`,
      { method: "GET" },
      true
    );
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "relatorio_institucional_nde_osce.xlsx";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
