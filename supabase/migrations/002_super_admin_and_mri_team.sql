-- Migration 002: Add super_admin role and doctors.mri_team_id
ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_role_check;
ALTER TABLE public.profiles
    ADD CONSTRAINT profiles_role_check
    CHECK (role IN ('super_admin', 'technician', 'doctor', 'patient'));

ALTER TABLE public.doctors
    ADD COLUMN IF NOT EXISTS mri_team_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL;
