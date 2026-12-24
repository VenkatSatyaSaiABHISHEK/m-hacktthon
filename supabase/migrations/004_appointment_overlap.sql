-- Reject concurrent overlapping bookings, including different start times.
-- Existing conflicts must be resolved by the clinic before this can be applied.
BEGIN;
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE public.appointments ADD CONSTRAINT doctor_active_visit_no_overlap
  EXCLUDE USING gist (
    doctor_id WITH =,
    tsrange(appointment_date + start_time, appointment_date + end_time, '[)') WITH &&
  ) WHERE (status IN ('scheduled', 'rescheduled'));
COMMIT;
