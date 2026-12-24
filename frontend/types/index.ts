export type UserRole = "super_admin" | "technician" | "doctor" | "patient";

export interface AuthUser {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  doctor_id?: string | null;
  patient_id?: string | null;
}

export interface Doctor {
  id: string;
  profile_id: string;
  full_name: string;
  email: string;
  specialization: string;
  department?: string;
  consultation_location?: string;
  mri_team_id?: string | null;
  mri_team_name?: string | null;
}

export interface Patient {
  id: string;
  patient_code: string;
  full_name: string;
  age: number;
  gender?: string | null;
  phone: string;
  email: string;
  assigned_doctor_id: string;
  assigned_doctor_name?: string;
  assigned_doctor_specialization?: string;
  assigned_doctor_location?: string;
  clinical_notes?: string | null;
  invite_token?: string;
  created_at: string;
}

export interface MriCase {
  id: string;
  case_code: string;
  patient_id: string;
  patient_name?: string;
  patient_email?: string;
  patient_code?: string;
  patient_age?: number;
  patient_gender?: string | null;
  assigned_doctor_id: string;
  doctor_name?: string;
  doctor_specialization?: string;
  doctor_location?: string;
  status: string;
  current_stage: string;
  stage_progress: number;
  review_status: string;
  clinical_notes?: string | null;
  error_message?: string | null;
  ensemble_class?: string | null;
  models_agree?: boolean | null;
  low_confidence_flag?: boolean | null;
  report_status?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MlPrediction {
  id: string;
  case_id: string;
  model_version: string;
  resnet18_class: string;
  resnet18_scores: Record<string, number>;
  efficientnet_b0_class: string;
  efficientnet_b0_scores: Record<string, number>;
  ensemble_class: string;
  ensemble_scores: Record<string, number>;
  ensemble_weights: Record<string, number>;
  models_agree: boolean;
  prediction_entropy: number;
  normalized_entropy: number;
  top_two_margin: number;
  low_confidence_flag: boolean;
  manual_review_required: boolean;
  calibration_status: string;
  uncertainty_flags: string[];
  limitations: string[];
  processing_time_ms: number;
}

export interface HeatmapRecord {
  id: string;
  case_id: string;
  target_class: string;
  target_index: number;
  model_name: "original" | "resnet18" | "efficientnet_b0" | "ensemble";
  map_type: "original" | "heatmap" | "overlay" | "combined";
  storage_path: string;
  released_to_patient: boolean;
  disclaimer: string;
}

export interface AgentRun {
  id: string;
  case_id: string;
  status: string;
  coordinator_summary?: string | null;
  model_used: string;
  verification_status?: string | null;
  verification_issues: string[];
  started_at: string;
  completed_at?: string | null;
  error_message?: string | null;
}

export interface AgentExecutionLog {
  id: string;
  agent_run_id: string;
  case_id: string;
  agent_name: string;
  step_order: number;
  status: string;
  summary: string;
  duration_ms?: number | null;
  error_message?: string | null;
  created_at: string;
}

export interface ReportRecord {
  id: string;
  case_id: string;
  ai_draft_json?: Record<string, unknown> | null;
  ai_draft_text?: string | null;
  doctor_report_text?: string | null;
  clinical_observations?: string | null;
  doctor_recommendations?: string | null;
  status: "ai_incomplete" | "draft" | "approved" | "rejected";
  release_heatmaps_to_patient: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  pdf_storage_path?: string | null;
  has_pdf?: boolean;
  version?: number;
}

export interface Appointment {
  id: string;
  case_id: string;
  case_code?: string;
  patient_id: string;
  patient_name?: string;
  doctor_id: string;
  doctor_name?: string;
  appointment_date: string;
  start_time: string;
  end_time: string;
  timezone: string;
  status: "scheduled" | "rescheduled" | "cancelled" | "completed";
  consultation_location?: string | null;
  notes?: string | null;
}

export interface NotificationRecord {
  id: string;
  case_id?: string | null;
  patient_id?: string | null;
  appointment_id?: string | null;
  recipient_email: string;
  subject: string;
  status: "pending" | "sent" | "preview" | "failed";
  provider_message_id?: string | null;
  retry_count: number;
  error_message?: string | null;
  sent_at?: string | null;
  created_at: string;
}

export interface DoctorStatusItem extends Doctor {
  booked_today: number;
  is_free_today: boolean;
}

export interface SuperAdminOverview {
  total_mri_scans: number;
  mri_scans_today: number;
  total_doctors: number;
  doctors_free_today: number;
  total_patients: number;
  patients_today: number;
  total_technicians: number;
  emails_total: number;
  emails_sent: number;
  emails_preview: number;
  emails_failed: number;
  cases_by_status: Record<string, number>;
  cases_by_class: Record<string, number>;
  doctors_status: DoctorStatusItem[];
  today_ist: string;
}

export interface StaffMember {
  id: string;
  email: string;
  full_name: string;
  role: string;
  phone?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface SystemHealthResponse {
  api: { status: string; environment: string; timezone: string };
  database: { status: string; backend: string };
  ml_engine: { status: string; device?: string; version?: string; models?: string[]; error?: string };
  report_model?: { status: string; provider: string; model: string };
  redis_worker: { status: string; url: string };
  email_service: { provider?: string; status: string; from: string };
  audit_logs: Array<{
    id: string;
    actor_role?: string;
    action: string;
    resource_type: string;
    created_at: string;
  }>;
}

export const CLASS_LABELS: Record<string, string> = {
  glioma: "Glioma",
  meningioma: "Meningioma",
  notumor: "No Tumour",
  pituitary: "Pituitary Tumour",
};
