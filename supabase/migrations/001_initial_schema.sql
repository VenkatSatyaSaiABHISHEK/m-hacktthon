-- MarsShotX Supabase PostgreSQL Schema & RLS Policies
-- Research Prototype — Not for unverified clinical use

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Helper function for updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1. profiles (linked to auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('super_admin', 'technician', 'doctor', 'patient')),
    phone TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 2. doctors
CREATE TABLE IF NOT EXISTS public.doctors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id UUID UNIQUE NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    specialization TEXT NOT NULL DEFAULT 'Neuroradiology & Neurology',
    license_number TEXT,
    department TEXT DEFAULT 'Radiology & Neuro-Oncology',
    consultation_location TEXT DEFAULT 'MarsShotX Consultation Suite, Floor 2',
    mri_team_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_doctors_updated_at
    BEFORE UPDATE ON public.doctors
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 3. patients
CREATE TABLE IF NOT EXISTS public.patients (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_code TEXT UNIQUE NOT NULL,
    profile_id UUID UNIQUE REFERENCES public.profiles(id) ON DELETE SET NULL,
    full_name TEXT NOT NULL,
    age INTEGER NOT NULL CHECK (age >= 0 AND age <= 130),
    gender TEXT CHECK (gender IN ('Male', 'Female', 'Other', 'Prefer not to say') OR gender IS NULL),
    phone TEXT NOT NULL,
    email TEXT NOT NULL,
    assigned_doctor_id UUID NOT NULL REFERENCES public.doctors(id),
    clinical_notes TEXT,
    created_by UUID REFERENCES public.profiles(id),
    retention_until TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_patients_doctor ON public.patients(assigned_doctor_id);
CREATE INDEX IF NOT EXISTS idx_patients_email ON public.patients(email);
CREATE INDEX IF NOT EXISTS idx_patients_code ON public.patients(patient_code);

CREATE TRIGGER trg_patients_updated_at
    BEFORE UPDATE ON public.patients
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 4. mri_cases
CREATE TABLE IF NOT EXISTS public.mri_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_code TEXT UNIQUE NOT NULL,
    patient_id UUID NOT NULL REFERENCES public.patients(id) ON DELETE CASCADE,
    assigned_doctor_id UUID NOT NULL REFERENCES public.doctors(id),
    uploaded_by UUID REFERENCES public.profiles(id),
    status TEXT NOT NULL DEFAULT 'registered' CHECK (
        status IN (
            'registered', 'uploaded', 'validating', 'preprocessing',
            'inferring', 'gradcam', 'agent_analysis', 'awaiting_review',
            'approved', 'rejected', 'failed'
        )
    ),
    current_stage TEXT NOT NULL DEFAULT 'Patient Registered',
    stage_progress INTEGER NOT NULL DEFAULT 0 CHECK (stage_progress >= 0 AND stage_progress <= 100),
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (
        review_status IN ('pending', 'in_review', 'approved', 'rejected')
    ),
    clinical_notes TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cases_patient ON public.mri_cases(patient_id);
CREATE INDEX IF NOT EXISTS idx_cases_doctor ON public.mri_cases(assigned_doctor_id);
CREATE INDEX IF NOT EXISTS idx_cases_status ON public.mri_cases(status);
CREATE INDEX IF NOT EXISTS idx_cases_review_status ON public.mri_cases(review_status);
CREATE INDEX IF NOT EXISTS idx_cases_created_at ON public.mri_cases(created_at DESC);

CREATE TRIGGER trg_cases_updated_at
    BEFORE UPDATE ON public.mri_cases
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 5. mri_images
CREATE TABLE IF NOT EXISTS public.mri_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    storage_path TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL CHECK (mime_type IN ('image/jpeg', 'image/png')),
    file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0),
    width INTEGER,
    height INTEGER,
    sha256_hash TEXT NOT NULL,
    is_valid BOOLEAN NOT NULL DEFAULT TRUE,
    validation_notes TEXT,
    uploaded_by UUID REFERENCES public.profiles(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mri_images_case ON public.mri_images(case_id);

-- 6. ml_predictions
CREATE TABLE IF NOT EXISTS public.ml_predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID UNIQUE NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    model_version TEXT NOT NULL,
    resnet18_class TEXT NOT NULL,
    resnet18_scores JSONB NOT NULL,
    efficientnet_b0_class TEXT NOT NULL,
    efficientnet_b0_scores JSONB NOT NULL,
    ensemble_class TEXT NOT NULL,
    ensemble_scores JSONB NOT NULL,
    ensemble_weights JSONB NOT NULL,
    models_agree BOOLEAN NOT NULL,
    prediction_entropy DOUBLE PRECISION NOT NULL,
    normalized_entropy DOUBLE PRECISION NOT NULL,
    top_two_margin DOUBLE PRECISION NOT NULL,
    low_confidence_flag BOOLEAN NOT NULL,
    manual_review_required BOOLEAN NOT NULL DEFAULT TRUE,
    calibration_status TEXT NOT NULL DEFAULT 'uncalibrated',
    uncertainty_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    limitations JSONB NOT NULL DEFAULT '[]'::jsonb,
    processing_time_ms DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. heatmaps
CREATE TABLE IF NOT EXISTS public.heatmaps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    target_class TEXT NOT NULL,
    target_index INTEGER NOT NULL,
    model_name TEXT NOT NULL CHECK (model_name IN ('resnet18', 'efficientnet_b0', 'ensemble', 'original')),
    map_type TEXT NOT NULL CHECK (map_type IN ('original', 'heatmap', 'overlay', 'combined')),
    storage_path TEXT NOT NULL,
    released_to_patient BOOLEAN NOT NULL DEFAULT FALSE,
    disclaimer TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(case_id, model_name, map_type)
);

CREATE INDEX IF NOT EXISTS idx_heatmaps_case ON public.heatmaps(case_id);

-- 8. agent_runs
CREATE TABLE IF NOT EXISTS public.agent_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'incomplete', 'failed')),
    coordinator_summary TEXT,
    model_used TEXT NOT NULL DEFAULT 'ollama/qwen3:1.7b',
    verification_status TEXT CHECK (verification_status IN ('verified', 'flagged', 'failed', 'skipped')),
    verification_issues JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_case ON public.agent_runs(case_id);

-- 9. agent_execution_logs
CREATE TABLE IF NOT EXISTS public.agent_execution_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_run_id UUID NOT NULL REFERENCES public.agent_runs(id) ON DELETE CASCADE,
    case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    agent_name TEXT NOT NULL,
    step_order INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('started', 'completed', 'failed', 'skipped')),
    summary TEXT NOT NULL,
    output_json JSONB,
    duration_ms DOUBLE PRECISION,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_logs_run ON public.agent_execution_logs(agent_run_id);

-- 10. reports
CREATE TABLE IF NOT EXISTS public.reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID UNIQUE NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    ai_draft_json JSONB,
    ai_draft_text TEXT,
    doctor_report_text TEXT,
    clinical_observations TEXT,
    doctor_recommendations TEXT,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (
        status IN ('ai_incomplete', 'draft', 'approved', 'rejected')
    ),
    release_heatmaps_to_patient BOOLEAN NOT NULL DEFAULT FALSE,
    approved_by UUID REFERENCES public.doctors(id),
    approved_at TIMESTAMPTZ,
    pdf_storage_path TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    version_history JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_reports_updated_at
    BEFORE UPDATE ON public.reports
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 11. doctor_availability
CREATE TABLE IF NOT EXISTS public.doctor_availability (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doctor_id UUID NOT NULL REFERENCES public.doctors(id) ON DELETE CASCADE,
    available_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    slot_duration_minutes INTEGER NOT NULL DEFAULT 30 CHECK (slot_duration_minutes > 0),
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    block_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(doctor_id, available_date, start_time),
    CHECK (end_time > start_time)
);

CREATE TRIGGER trg_doctor_availability_updated_at
    BEFORE UPDATE ON public.doctor_availability
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 12. appointments
CREATE TABLE IF NOT EXISTS public.appointments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    patient_id UUID NOT NULL REFERENCES public.patients(id) ON DELETE CASCADE,
    doctor_id UUID NOT NULL REFERENCES public.doctors(id) ON DELETE CASCADE,
    appointment_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (
        status IN ('scheduled', 'rescheduled', 'cancelled', 'completed')
    ),
    consultation_location TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (end_time > start_time)
);

-- Prevent double-booking at the database level
CREATE UNIQUE INDEX IF NOT EXISTS uq_doctor_active_slot
    ON public.appointments (doctor_id, appointment_date, start_time)
    WHERE status IN ('scheduled', 'rescheduled');

CREATE INDEX IF NOT EXISTS idx_appointments_patient ON public.appointments(patient_id);
CREATE INDEX IF NOT EXISTS idx_appointments_doctor_date ON public.appointments(doctor_id, appointment_date);

CREATE TRIGGER trg_appointments_updated_at
    BEFORE UPDATE ON public.appointments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 13. notifications
CREATE TABLE IF NOT EXISTS public.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id UUID REFERENCES public.mri_cases(id) ON DELETE SET NULL,
    patient_id UUID REFERENCES public.patients(id) ON DELETE CASCADE,
    appointment_id UUID REFERENCES public.appointments(id) ON DELETE SET NULL,
    channel TEXT NOT NULL DEFAULT 'email' CHECK (channel IN ('email', 'in_app')),
    recipient_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'sent', 'preview', 'failed')
    ),
    provider_message_id TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_notifications_updated_at
    BEFORE UPDATE ON public.notifications
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 14. audit_logs
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    actor_role TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON public.audit_logs(actor_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON public.audit_logs(created_at DESC);

-- ============================================================
-- ROW LEVEL SECURITY (RLS)
-- ============================================================
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.patients ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mri_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mri_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_predictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.heatmaps ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_execution_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_availability ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- Helper function to read current user's role safely
CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS TEXT AS $$
    SELECT role FROM public.profiles WHERE id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- profiles: users can read their own profile; staff can read doctor/patient profiles
CREATE POLICY "profiles_select_own" ON public.profiles
    FOR SELECT USING (id = auth.uid() OR public.current_user_role() IN ('doctor', 'technician'));

CREATE POLICY "profiles_update_own_safe" ON public.profiles
    FOR UPDATE USING (id = auth.uid())
    WITH CHECK (id = auth.uid() AND role = (SELECT role FROM public.profiles WHERE id = auth.uid()));

-- doctors: authenticated users can view active doctors
CREATE POLICY "doctors_select_authenticated" ON public.doctors
    FOR SELECT USING (auth.uid() IS NOT NULL);

-- patients: technicians & doctors can view/insert; patients can view ONLY their own record
CREATE POLICY "patients_staff_select" ON public.patients
    FOR SELECT USING (
        public.current_user_role() IN ('technician', 'doctor')
        OR profile_id = auth.uid()
    );

CREATE POLICY "patients_technician_insert" ON public.patients
    FOR INSERT WITH CHECK (public.current_user_role() IN ('technician', 'doctor'));

-- mri_cases: staff can view; patients can view ONLY their own cases
CREATE POLICY "cases_select_policy" ON public.mri_cases
    FOR SELECT USING (
        public.current_user_role() IN ('technician', 'doctor')
        OR EXISTS (
            SELECT 1 FROM public.patients p
            WHERE p.id = mri_cases.patient_id AND p.profile_id = auth.uid()
        )
    );

-- reports: doctors & technicians can view drafts; patients can ONLY view APPROVED reports for their own cases
CREATE POLICY "reports_select_policy" ON public.reports
    FOR SELECT USING (
        public.current_user_role() IN ('doctor', 'technician')
        OR (
            status = 'approved'
            AND EXISTS (
                SELECT 1 FROM public.mri_cases c
                JOIN public.patients p ON p.id = c.patient_id
                WHERE c.id = reports.case_id AND p.profile_id = auth.uid()
            )
        )
    );

-- Only doctors can update/approve reports
CREATE POLICY "reports_doctor_update" ON public.reports
    FOR UPDATE USING (public.current_user_role() = 'doctor');

-- ml_predictions & agent_runs: NEVER exposed to patients via RLS
CREATE POLICY "ml_predictions_staff_only" ON public.ml_predictions
    FOR SELECT USING (public.current_user_role() IN ('doctor', 'technician'));

CREATE POLICY "agent_runs_staff_only" ON public.agent_runs
    FOR SELECT USING (public.current_user_role() IN ('doctor', 'technician'));

CREATE POLICY "agent_logs_staff_only" ON public.agent_execution_logs
    FOR SELECT USING (public.current_user_role() IN ('doctor', 'technician'));

-- heatmaps: staff can view; patients ONLY if released_to_patient = TRUE AND report approved
CREATE POLICY "heatmaps_select_policy" ON public.heatmaps
    FOR SELECT USING (
        public.current_user_role() IN ('doctor', 'technician')
        OR (
            released_to_patient = TRUE
            AND EXISTS (
                SELECT 1 FROM public.reports r
                JOIN public.mri_cases c ON c.id = r.case_id
                JOIN public.patients p ON p.id = c.patient_id
                WHERE r.case_id = heatmaps.case_id
                  AND r.status = 'approved'
                  AND p.profile_id = auth.uid()
            )
        )
    );

-- appointments: doctors/technicians can view; patients can view their own
CREATE POLICY "appointments_select_policy" ON public.appointments
    FOR SELECT USING (
        public.current_user_role() IN ('doctor', 'technician')
        OR EXISTS (
            SELECT 1 FROM public.patients p
            WHERE p.id = appointments.patient_id AND p.profile_id = auth.uid()
        )
    );

-- Private storage bucket for MRI scans, heatmaps, and PDFs
INSERT INTO storage.buckets (id, name, public)
VALUES ('mri-private', 'mri-private', FALSE)
ON CONFLICT (id) DO NOTHING;
