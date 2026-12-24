-- Staff review joins logs directly by case, not just by agent run.
CREATE INDEX IF NOT EXISTS idx_agent_logs_case_step
    ON public.agent_execution_logs (case_id, step_order);
CREATE INDEX IF NOT EXISTS idx_cases_doctor_created
    ON public.mri_cases (assigned_doctor_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_case_created
    ON public.notifications (case_id, created_at DESC);
