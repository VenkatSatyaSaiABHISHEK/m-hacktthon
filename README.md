# MarsShotX — AI-Powered MRI Intelligence System

A healthcare research prototype connecting **MRI Technicians**, **Specialist Doctors**, and **Patients** through a unified FastAPI + PyTorch + Dual Grad-CAM + Google ADK + Next.js 16 + Supabase platform.

> **Important Medical & Research Disclaimer:**
> MarsShotX is a hackathon research prototype, **not** a clinically validated diagnostic system.
> The reported 99.34% weighted ensemble accuracy (ResNet18 96.97%, EfficientNet-B0 99.21%) is from an internal test split of 758 images. External MRI generalization is unverified, confidence scores are **uncalibrated**, and Grad-CAM heatmaps are attention visualizations only — not verified tumour boundaries, segmentations, sizes, or stages. **All cases, including `No Tumour` predictions, require specialist doctor review before release.**

## Architecture

- **Frontend (`frontend/`)**: Next.js 16 (App Router, TypeScript, Tailwind CSS, Lucide icons, Recharts)
  - `/login`: Role-based sign-in, patient invitation activation, password reset
  - `/technician`: Live DB stats, patient registration, JPEG/PNG MRI upload, real-time stage polling
  - `/doctor`: Three-panel radiology workstation (patient details, Dual Grad-CAM viewer with opacity/zoom/fullscreen, uncalibrated score charts, Google ADK agent timeline, report editor, IST appointment scheduler, idempotent approval)
  - `/patient`: Reassuring portal showing only doctor-approved reports, PDF downloads, and confirmed appointments
- **Backend (`backend/`)**: FastAPI, PyTorch, Torchvision, Grad-CAM, ReportLab, Resend, SlowAPI, Google ADK + LiteLLM (`ollama_chat/qwen3:1.7b`), Redis/RQ worker
- **Database & Storage (`supabase/migrations/`)**: 14-table PostgreSQL schema with Row Level Security (RLS), appointment double-booking prevention, and private `mri-private` storage bucket

## Local Startup Commands

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Install backend dependencies & run tests:
   ```bash
   pip install -r backend/requirements.txt
   python -m pytest backend/tests/test_marsshotx.py -v
   ```
3. (Optional) Seed synthetic demonstration data:
   ```bash
   python -m scripts.seed_demo
   ```
4. Start the FastAPI backend:
   ```bash
   uvicorn backend.main:app --reload --port 8000
   ```
5. Start the Next.js frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

## Docker Startup Commands

```bash
docker compose up --build -d
```
Pull the local Ollama model inside the Ollama container:
```bash
docker compose exec ollama ollama pull qwen3:1.7b
```

## Supabase Setup

1. Create a Supabase project and run `supabase/migrations/001_initial_schema.sql` in the SQL Editor.
2. Populate `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET` in `.env`.
3. Provision doctor and technician accounts via Supabase Auth and insert matching rows in `public.profiles` and `public.doctors`.

## Ollama Setup

1. Install Ollama locally or use the `ollama` service in `docker-compose.yml`.
2. Pull the model: `ollama pull qwen3:1.7b`.
3. If Ollama is offline, the pipeline preserves all ML predictions and Grad-CAM heatmaps and marks the AI narrative as `ai_incomplete`.

## Cloudflare Zero Trust Tunnel

1. Create a tunnel in Cloudflare Zero Trust and copy the tunnel token to `CLOUDFLARE_TUNNEL_TOKEN` in `.env`.
2. Configure public hostnames using `docs/cloudflared-ingress.yml` (routing only `frontend:3000` and `backend:8000`; never expose Redis, Ollama, or worker ports).
3. Start with tunnel profile:
   ```bash
   docker compose --profile tunnel up -d
   ```

## Optional Vercel Frontend Deployment

Deploy `frontend/` on Vercel with `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY` configured in Vercel Project Settings.
