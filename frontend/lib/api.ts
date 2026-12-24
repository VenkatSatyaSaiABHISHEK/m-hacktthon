import type {
  AgentExecutionLog,
  AgentRun,
  Appointment,
  AuthUser,
  Doctor,
  HeatmapRecord,
  MlPrediction,
  MriCase,
  NotificationRecord,
  Patient,
  ReportRecord,
  StaffMember,
  SuperAdminOverview,
  SystemHealthResponse,
} from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";
export const API_URL = API_BASE;
const TOKEN_KEY = "marsshotx_token";
const REFRESH_KEY = "marsshotx_refresh_token";
const USER_KEY = "marsshotx_user";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function setAuthSession(token: string, user: AuthUser, refreshToken?: string | null): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
  if (refreshToken) {
    localStorage.setItem(REFRESH_KEY, refreshToken);
  } else {
    localStorage.removeItem(REFRESH_KEY);
  }
}

export function clearAuthSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(USER_KEY);
}

async function tryRefreshToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (!refresh) return null;
  try {
    const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { access_token: string; refresh_token?: string };
    // A refresh started before logout must not restore the old session.
    if (localStorage.getItem(REFRESH_KEY) !== refresh) return null;
    localStorage.setItem(TOKEN_KEY, data.access_token);
    if (data.refresh_token) {
      localStorage.setItem(REFRESH_KEY, data.refresh_token);
    }
    return data.access_token;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}, retryOn401 = true, token = getStoredToken()): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401 && retryOn401 && !path.includes("/auth/login") && !path.includes("/auth/refresh")) {
    const newToken = token && token === getStoredToken() ? await tryRefreshToken() : null;
    if (newToken) {
      return apiFetch<T>(path, init, false);
    }
    if (token && token === getStoredToken() && typeof window !== "undefined") {
      clearAuthSession();
      window.location.replace("/login");
    }
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errJson = await res.json();
      detail = errJson.detail || errJson.message || detail;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export function getAuthorizedAssetUrl(path: string): string {
  const token = getStoredToken();
  const sep = path.includes("?") ? "&" : "?";
  return `${API_BASE}${path}${token ? `${sep}token=${encodeURIComponent(token)}` : ""}`;
}

// The public assistant never borrows or replaces a staff session.
export function chatRequest<T>(path:string,token:string|null,init:RequestInit={}){
  return apiFetch<T>("/api/v1/"+path,{...init,cache:"no-store"},false,token)
}
export async function chatAsset(path:string,token:string,signal:AbortSignal){
 const response=await fetch(API_BASE+"/api/v1/"+path,{signal,cache:"no-store",headers:{Authorization:"Bearer "+token}})
 if(!response.ok)throw new ApiError("Unable to load the file.",response.status)
 return response.blob()
}

export const api = {
  health: () => apiFetch<{ status: string; environment: string; timezone: string }>("/api/v1/health"),
  modelsStatus: () =>
    apiFetch<{ loaded: boolean; device: string; version: string; classes: string[]; calibration_status: string }>(
      "/api/v1/models/status",
    ),

  lookupEmail: (email: string) =>
    apiFetch<{ found: boolean; full_name: string; role: string }>("/api/v1/auth/lookup-email", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  requestPatientCode: (email: string, phone: string) =>
    apiFetch("/api/v1/patient-access/code", { method: "POST", body: JSON.stringify({ email, phone }) }),
  activateAccess: (email: string, phone: string, code: string, pin: string) =>
    apiFetch("/api/v1/patient-access/activate", { method: "POST", body: JSON.stringify({ email, phone, code, pin }) }),
  patientSlots: () =>
    apiFetch<{ slots: { day: string; start: string; end: string }[] }>("/api/v1/patient-visits/slots"),
  bookPatientVisit: (body: FormData) =>
    apiFetch<{ appointment: Appointment }>("/api/v1/patient-visits/book", { method: "POST", body }),
  login: async (email: string, pin: string, phone?: string) => {
    const data = await apiFetch<{ access_token: string; refresh_token?: string | null; user: AuthUser }>(
      "/api/v1/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, pin, phone }),
      },
    );
    setAuthSession(data.access_token, data.user, data.refresh_token);
    return data;
  },

  activatePatient: (email: string, invite_token: string, pin: string) =>
    apiFetch<{ status: string; email: string }>("/api/v1/auth/activate-patient", {
      method: "POST",
      body: JSON.stringify({ email, invite_token, pin }),
    }),

  passwordReset: (email: string) =>
    apiFetch<{ status: string; message: string }>("/api/v1/auth/password-reset", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  changePin: (email: string, current_pin: string, new_pin: string) =>
    apiFetch<{ status: string; message: string }>("/api/v1/auth/change-pin", {
      method: "POST",
      body: JSON.stringify({ email, current_pin, new_pin }),
    }),

  adminOverview: () => apiFetch<SuperAdminOverview>("/api/v1/admin/overview"),

  adminCreateDoctor: (payload: {
    full_name: string;
    email: string;
    pin: string;
    mri_team_id?: string;
    phone?: string;
    specialization: string;
    license_number?: string;
    department?: string;
    consultation_location?: string;
  }) =>
    apiFetch<{ doctor: Doctor }>("/api/v1/admin/doctors", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adminUpsertMriTeam: (payload: { team_name: string; email: string; pin: string; phone?: string }) =>
    apiFetch<{ mri_team: StaffMember; updated: boolean }>("/api/v1/admin/mri-team", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adminListStaff: () => apiFetch<{ staff: StaffMember[] }>("/api/v1/admin/staff"),

  adminCreateStaff: (payload: {
    full_name: string;
    email: string;
    pin: string;
    phone?: string;
    role: "technician" | "super_admin";
  }) =>
    apiFetch<{ staff: StaffMember }>("/api/v1/admin/staff", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adminResetUserPin: (profileId: string, new_pin: string) =>
    apiFetch<{ status: string; message: string }>(`/api/v1/admin/users/${profileId}/reset-pin`, {
      method: "POST",
      body: JSON.stringify({ new_pin }),
    }),

  adminUpdateUser: (
    profileId: string,
    payload: { full_name: string; specialization?: string; consultation_location?: string },
  ) =>
    apiFetch<{ status: string; full_name: string }>(`/api/v1/admin/users/${profileId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  adminSystemHealth: () => apiFetch<SystemHealthResponse>("/api/v1/admin/system-health"),

  me: () => apiFetch<AuthUser>("/api/v1/auth/me"),
  listDoctors: () => apiFetch<{ doctors: Doctor[] }>("/api/v1/doctors"),
  dashboardStats: () => apiFetch<{ role: string; stats: Record<string, number> }>("/api/v1/dashboard/stats"),

  registerPatient: (payload: {
    full_name: string;
    patient_code?: string;
    age?: number;
    gender?: string;
    phone: string;
    email: string;
    assigned_doctor_id: string;
    clinical_notes?: string;
  }) =>
    apiFetch<{ patient: Patient }>("/api/v1/patients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPatients: (search?: string) =>
    apiFetch<{ patients: Patient[] }>(`/api/v1/patients${search ? `?search=${encodeURIComponent(search)}` : ""}`),

  createCase: (payload: { patient_id: string; assigned_doctor_id?: string; clinical_notes?: string }) =>
    apiFetch<{ case: MriCase }>("/api/v1/cases", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadCaseMri: (caseId: string, file: File, onProgress?: (pct: number) => void): Promise<{ status: string }> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/api/v1/cases/${caseId}/upload`);
      const token = getStoredToken();
      if (token) {
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      }
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && onProgress) {
          onProgress(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText));
        } else {
          let msg = `Upload failed (${xhr.status})`;
          try {
            msg = JSON.parse(xhr.responseText).detail || msg;
          } catch {
            // ignore
          }
          reject(new ApiError(msg, xhr.status));
        }
      };
      xhr.onerror = () => reject(new ApiError("Network error during upload.", 0));
      const formData = new FormData();
      formData.append("file", file);
      xhr.send(formData);
    });
  },

  analyzeCase: (caseId: string) =>
    apiFetch<{ case_id: string; job_ref: string; status: string }>(`/api/v1/cases/${caseId}/analyze`, {
      method: "POST",
    }),

  listCases: (
    params?: { status?: string; review_status?: string; search?: string; date?: string; mine_only?: boolean },
    signal?: AbortSignal,
  ) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.review_status) qs.set("review_status", params.review_status);
    if (params?.search) qs.set("search", params.search);
    if (params?.date) qs.set("date", params.date);
    if (params?.mine_only) qs.set("mine_only", "true");
    const q = qs.toString();
    return apiFetch<{ cases: MriCase[] }>(`/api/v1/cases${q ? `?${q}` : ""}`, { signal });
  },

  getCase: (caseId: string) =>
    apiFetch<{ case: MriCase; images: unknown[]; report: ReportRecord | null }>(`/api/v1/cases/${caseId}`),

  getCaseReview: (caseId: string, signal: AbortSignal) =>
    apiFetch<{
      case: MriCase;
      report: ReportRecord | null;
      // Older servers ignore the review flag and return just the case detail.
      prediction?: MlPrediction | null;
      heatmaps?: HeatmapRecord[];
      runs?: AgentRun[];
      logs?: AgentExecutionLog[];
    }>(`/api/v1/cases/${caseId}?review=true`, { signal }),

  getCaseStatus: (caseId: string) =>
    apiFetch<{
      case_id: string;
      case_code: string;
      status: string;
      current_stage: string;
      stage_progress: number;
      review_status: string;
      error_message?: string | null;
    }>(`/api/v1/cases/${caseId}/status`),

  getCasePredictions: (caseId: string, signal?: AbortSignal) =>
    apiFetch<{ prediction: MlPrediction }>(`/api/v1/cases/${caseId}/predictions`, { signal }),

  getCaseHeatmaps: (caseId: string, signal?: AbortSignal) =>
    apiFetch<{ heatmaps: HeatmapRecord[] }>(`/api/v1/cases/${caseId}/heatmaps`, { signal }),

  getCaseAgents: (caseId: string, signal?: AbortSignal) =>
    apiFetch<{ runs: AgentRun[]; logs: AgentExecutionLog[] }>(`/api/v1/cases/${caseId}/agents`, { signal }),
  getAnalysisActivity: (caseId: string, signal: AbortSignal) =>
    apiFetch<{ runs: AgentRun[]; logs: AgentExecutionLog[]; prediction: MlPrediction | null }>(
      `/api/v1/cases/${caseId}/agents?activity=true`,
      { signal },
    ),

  getReport: (caseId: string, signal?: AbortSignal) =>
    apiFetch<{ report: ReportRecord }>(`/api/v1/reports/${caseId}`, { signal }),

  saveReportDraft: (
    caseId: string,
    payload: {
      doctor_report_text: string;
      clinical_observations?: string;
      doctor_recommendations?: string;
      release_heatmaps_to_patient: boolean;
    },
  ) =>
    apiFetch<{ report: ReportRecord }>(`/api/v1/reports/${caseId}/draft`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  approveReport: (
    caseId: string,
    payload: {
      doctor_report_text: string;
      clinical_observations?: string;
      doctor_recommendations?: string;
      release_heatmaps_to_patient: boolean;
      schedule_appointment: boolean;
      attach_pdf?: boolean;
      appointment_date?: string;
      start_time?: string;
      end_time?: string;
      consultation_location?: string;
      appointment_notes?: string;
    },
  ) =>
    apiFetch<{
      report: ReportRecord;
      appointment: Appointment | null;
      notification: NotificationRecord;
      already_approved: boolean;
    }>(`/api/v1/reports/${caseId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDoctorAvailability: (doctorId: string) =>
    apiFetch<{
      doctor_id: string;
      timezone: string;
      availability: Array<{
        id: string;
        available_date: string;
        start_time: string;
        end_time: string;
        is_blocked: boolean;
        block_reason?: string | null;
      }>;
      booked_slots: Array<{ appointment_date: string; start_time: string; end_time: string; status: string }>;
    }>(`/api/v1/doctors/${doctorId}/availability`),

  setDoctorAvailability: (
    doctorId: string,
    payload: {
      available_date: string;
      start_time: string;
      end_time: string;
      is_blocked: boolean;
      block_reason?: string;
    },
  ) =>
    apiFetch(`/api/v1/doctors/${doctorId}/availability`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listAppointments: () => apiFetch<{ appointments: Appointment[] }>("/api/v1/appointments"),

  updateAppointment: (
    appointmentId: string,
    payload: {
      appointment_date?: string;
      start_time?: string;
      end_time?: string;
      status?: string;
      notes?: string;
    },
  ) =>
    apiFetch<{ appointment: Appointment }>(`/api/v1/appointments/${appointmentId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  listNotifications: () => apiFetch<{ notifications: NotificationRecord[] }>("/api/v1/notifications"),

  deleteCase: (caseId: string) =>
    apiFetch<{ deleted: boolean; case_id: string }>(`/api/v1/cases/${caseId}`, {
      method: "DELETE",
    }),

  sendApprovedPdf: (id:string)=>apiFetch<{notification:NotificationRecord}>(`/api/v1/reports/${id}/send-pdf`,{method:"POST"}),
  retryNotification: (notificationId: string) =>
    apiFetch<{ notification: NotificationRecord }>(`/api/v1/notifications/${notificationId}/retry`, {
      method: "POST",
    }),

  checkPatientReport: (email: string, phone: string) =>
    chatRequest<{
      found: boolean;
      status: "no_record" | "no_scan" | "pending_review" | "no_tumor" | "scheduled" | "followup";
      patient_name?: string;
      case_id?: string;
      case_code?: string;
      message: string;
      doctor_report_text?: string | null;
      doctor_recommendations?: string | null;
      approved_at?: string | null;
      appointment?: Appointment | null;
      pdf_token?: string;
    }>("patient-access/check-report", null, {
      method: "POST",
      body: JSON.stringify({ email, phone }),
    }),

  getPublicSlots: () =>
    chatRequest<{
      doctors: Array<{ id: string; full_name: string; specialization: string; consultation_location: string }>;
      slots: Array<{ day: string; start: string; end: string; doctor_id?: string; doctor_name?: string; location?: string }>;
    }>("patient-access/slots", null),

  requestAppointmentWithDoc: (data: FormData) =>
    chatRequest<{ appointment: Appointment; case_code: string; message: string }>(
      "patient-access/request-appointment",
      null,
      { method: "POST", body: data },
    ),
};
