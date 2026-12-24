# CareSync MRI — Complete Presentation Guide & Technical Deck

> **Core Message:** *Beyond MRI Classification — From AI Analysis to Doctor-Verified Patient Care.*
>
> **Team Avishkar** · Healthcare Research Prototype (originally **MarsShotX**, presented as **CareSync MRI**)
>
> **Important Notice:** CareSync MRI is a **healthcare research prototype**, not a clinically validated diagnostic system. All model confidence scores are **uncalibrated** and every report requires **mandatory doctor review**.

---

## Slide 1 — Team Avishkar & How This Project Started

### Who Built This — Team Avishkar
| Roll Number | Name |
|---|---|
| `23B21A4565` | **Chinthalapudi Venkata Satya Sai Abhishek** |
| `23B21A4544` | **Rudravarapu Veera Bhadra Sai** |
| `23B21A4536` | **Kurapati Srinivasa Bhaskar** |

### How the Project Started
When we started building for the **MarsShotX** hackathon challenge, most MRI AI projects stopped at a single step: *upload a brain scan → output a class label*.

We realized that in a real hospital workflow, classification alone does not help a patient or reduce a doctor's workload. After a scan is taken, hospitals still have to handle:
- Manual image checks and report writing
- Disconnected communication between MRI technicians, doctors, and patients
- Lack of visual explainability for AI predictions
- Manual appointment scheduling, PDF delivery, and patient notifications

So we expanded the idea into **CareSync MRI** — a unified, end-to-end platform connecting the **MRI Team**, **Doctors**, **Super Admins**, and **Patients** (through a no-login guided assistant chatbot), powered by a dual-model PyTorch ensemble, Dual Grad-CAM heatmaps, and a 6-agent Google ADK workflow.

---

## Slide 2 — Opening Slide: Our Live Landing Page (`/` — Interactive Tour)

Our presentation starts directly on our **full-screen interactive landing page** (`http://localhost:3000/`), designed to feel like a live animated PPT without needing PowerPoint.

### Header (Fixed & Transparent)
- **Brand:** `CareSync MRI`
- **Highlight Pills:**
  - `99.34% Ensemble` (internal test accuracy)
  - `Dual Grad-CAM` (visual attention maps)
  - `6-Agent Google ADK` (multi-agent workflow)
- **Highlighted External Button:** `Future Deep Learning Model ↗` → links directly to our deployed preview (`https://brain-tumor-analysis-dw8q.onrender.com/`)
- **Actions:** Full-screen toggle & `Sign in ↗` (opens staff-only login at `/login`)

### The 11 Scrollable Story Scenes on the Landing Page
1. **Overview** — Introduces CareSync MRI and the end-to-end promise: from brain scan to doctor-verified report.
2. **Problem** — Why standalone MRI classifiers leave doctors and patients with manual work and fragmented communication.
3. **Solution** — Unified platform combining dual-model AI, explainability, doctor verification, and guided patient access.
4. **Workflow** — 4-step journey:
   1. *The MRI team uploads a scan*
   2. *AI prepares a draft*
   3. *A doctor reviews the draft*
   4. *The patient gets the result* (email PDF / visit time, or check anytime via **CareSync Assistant** using email & phone — no login required)
5. **Models** — Dual-backbone architecture (`ResNet18` + `EfficientNet-B0` weighted ensemble).
6. **Scan Demo** — Interactive comparison of **Original**, **ResNet18**, **EfficientNet-B0**, and **Combined** attention views.
7. **AI Agents** — Explains the 6 specialized Google ADK agents.
8. **Results** — `753 correct · 5 mistakes` (`99.34%` on `758` internal test images).
9. **Connected Portals** — Interactive preview of the **3 staff workspaces**: `MRI team`, `Doctor`, and `Admin` (patient access is handled directly through the chatbot, not a separate portal login).
10. **Technology** — Plain-language overview of Next.js, React, FastAPI, Supabase, PyTorch, Grad-CAM, Google ADK, Groq, and Gmail.
11. **Team** — Flowing credits for **Team Avishkar**.

### Floating Bottom Bar
- Slide arrows, progress indicator (`01 / 11`), scroll tip, and the floating **`Chat with us`** button that opens **CareSync Assistant** from any slide.

---

## Slide 3 — Problem Statement

Traditional brain MRI workflows face six practical gaps:
1. **High doctor workload** — Repetitive screening and manual report drafting slow down reviews.
2. **Delayed reporting** — Time gap between MRI capture and patient notification.
3. **Fragmented communication** — Technicians, doctors, and patients work across disconnected tools.
4. **Black-box AI** — Conventional classifiers output a label with no visual explanation or uncertainty flags.
5. **Manual scheduling** — Booking follow-up slots and sending emails/PDFs requires manual coordination.
6. **No unified workflow** — Lack of a single system covering upload → AI draft → doctor sign-off → patient delivery.

---

## Slide 4 — Our Proposed Solution

CareSync MRI integrates every step into one connected platform:
- **Dual-Model Ensemble** (`ResNet18` + `EfficientNet-B0`) for 4-class brain MRI analysis.
- **Dual Grad-CAM** attention maps so doctors can inspect *where* the models looked.
- **6-Agent Google ADK Pipeline** with Groq (`openai/gpt-oss-20b`) draft generation and deterministic Python verification.
- **Mandatory Human-in-the-Loop** — no AI result is ever emailed or shown to a patient until a doctor reviews and approves it.
- **3 Staff Workspaces + No-Login Patient Chatbot** — streamlined operations for staff and frictionless access for patients.

---

## Slide 5 — Complete End-to-End Flow (MRI Team → AI → Doctor → Patient)

```mermaid
flowchart TD
    A["MRI Technician Portal<br/>Register Patient (DOB -> Auto Age)<br/>Upload JPEG/PNG MRI Scan"] --> B["FastAPI Backend Validation<br/>File Type, Size & Magic Bytes"]
    B --> C["Private Supabase Storage<br/>mri-private bucket"]
    B --> D["Dual PyTorch Preprocessing<br/>(Both Models Loaded at Startup)"]

    D --> E1["ResNet18<br/>224x224 Direct Resize<br/>Weight: 0.30"]
    D --> E2["EfficientNet-B0<br/>320x320 Aspect-Ratio Padding<br/>Weight: 0.70"]

    E1 --> F["Weighted Ensemble Softmax<br/>Glioma | Meningioma | Pituitary | No Tumour"]
    E2 --> F

    F --> G["Uncertainty & Safety Engine<br/>Agreement, Norm. Entropy, Top-2 Margin"]
    F --> H["Dual Grad-CAM (OpenCV)<br/>Attention Overlay Only (Not Tumour Boundary)"]

    G --> I["6-Agent Google ADK Pipeline"]
    H --> I

    subgraph ADK["Google ADK Multi-Agent Workflow"]
        A1["1. Coordinator Agent"] --> A2["2. MRI Analysis Agent"]
        A2 --> A3["3. Explainability Agent"]
        A3 --> A4["4. Evidence & Safety Agent"]
        A4 --> A5["5. Report Generation Agent<br/>(Groq: openai/gpt-oss-20b · ZERO PII)"]
        A5 --> A6["6. Verification Agent<br/>(Deterministic Python Fact Check)"]
    end

    I --> ADK
    ADK --> J["Supabase PostgreSQL<br/>cases, predictions, reports, agent_runs"]

    J --> K["Doctor Portal (Command Bento Grid)<br/>Tabs: Workspace | Model & Safety | AI Agents"]
    K --> L{"Doctor Approval &<br/>Delivery Mode"}

    L -->|"Report only"| M1["2-Page CareSync-MRI.pdf<br/>(Summary + Brain MRI Plate)"]
    L -->|"Visit only"| M2["Schedule Doctor Slot (Max 20/Day)<br/>Date, Time & Room (No PDF)"]
    L -->|"Report + visit"| M3["2-Page CareSync-MRI.pdf<br/>+ Confirmed Consultation Slot"]

    M1 --> N["Gmail SMTP Notification<br/>+ 7-Day Signed Patient Pass Link"]
    M2 --> N
    M3 --> N

    N --> O["CareSync Assistant Chatbot<br/>(No Login: Email + Phone Check<br/>OR External PDF/Image Booking)"]
```

---

## Slide 6 — Staff Login (`/login`) & The 3 Role-Based Portals

Staff sign in at `/login` using **Email + 6-Digit PIN** (verified via Supabase Auth + FastAPI role-based guards).
There is **no public signup** and **no patient login page** — staff accounts are provisioned only by the Super Admin or database.

### 1. MRI Technician Portal (`/technician`)
- **Register New Patient** (`Name`, auto-generated `Patient ID`, `Date of Birth` with live auto-calculated `Age`, `Gender` toggle, `Email`, `Phone Number`).
- **Upload Brain MRI** (JPEG/PNG) and immediately launch the AI analysis pipeline.
- **Live Analysis Progress** — tracks each of the 6 Google ADK agents and model predictions in real time.
- **View AI Draft & Heatmaps** — inspect the generated draft (`CARESYNC MRI · TEAM AVISHKAR — AI DRAFT REPORT`) before the doctor signs off.
- **Delete Mistaken Cases** — removes the case record and cleans up associated storage files (`DELETE /api/v1/cases/{case_id}`).

### 2. Doctor Portal (`/doctor` — Command Bento Grid)
Designed as a **zero-scroll, 3-tab workstation** inspired by modern clinical suites:
- **`Workspace` Tab:**
  - Compact **Neuroimaging Viewer** (`Original`, `ResNet18`, `EfficientNet-B0`, `Combined` attention views with zoom, opacity slider, and fullscreen). Defaults to `Original` when **No Tumour** is predicted to avoid misleading heatmap focus.
  - **Clinical Text Highlighting** inside the AI summary (`No Tumour` in emerald, tumour classes/disagreement in rose, `uncalibrated`/`mandatory doctor review` in amber, model scores highlighted as bold badges).
  - **Editable Final Report** with 1-click approval and **3 Delivery Modes**:
    - `Report only` — sends 2-page `CareSync-MRI.pdf` (no visit booked)
    - `Visit only` — sends doctor name, room, date & time slot (no PDF attached)
    - `Report + visit` — sends both the 2-page PDF and confirmed appointment slot
  - **In-App Confirmation Dialog** before sending emails/PDFs.
- **`Model & Safety` Tab:**
  - Exact scores for `ResNet18`, `EfficientNet-B0`, and `Weighted Ensemble`.
  - Uncertainty metrics: model agreement, normalized entropy, top-2 margin, and explicit **uncalibrated** flags.
- **`AI Agents` Tab:**
  - Live execution trace of all 6 Google ADK agents with execution times (ms) and deterministic verification status.

### 3. Super Admin Portal (`/admin`)
- Provision **MRI Team** and **Doctor** accounts (no self-signup for staff).
- Manage doctor profiles (`specialization`, `room number`, `availability`).
- Monitor live counts (patients, doctors, cases, appointments) and system health.
- **Automatic `Expired` Status:** Past uncompleted appointments automatically show as `expired` if a doctor forgets to close them.
- **Daily Capacity Control:** Each doctor has a hard limit of **20 appointments per day** enforced on the backend.

---

## Slide 7 — CareSync Assistant Chatbot (No-Login Patient Experience)

Instead of forcing patients to remember passwords or create accounts, we built **CareSync Assistant** directly into the landing page via the floating **`Chat with us`** button:

- **Blurred Glass Backdrop + Guided Doctor Lottie Character** with live comic-style speech prompts explaining each step.
- **Two Patient Flows:**
  1. **Find my MRI report (No Password Needed)**
     - Patient enters **Email + Phone Number**.
     - Backend normalizes phone digits (handling `+91` prefixes) and checks across all matching patient records in Supabase.
     - **If doctor-approved & No Tumour:** Displays clear reassurance message and download access to the approved PDF.
     - **If doctor-approved & Follow-up Scheduled:** Shows appointment details (doctor, room, date, IST time slot) and approved report access without leaking raw AI probabilities.
     - **If not yet approved:** Never exposes raw AI drafts or unapproved predictions.
  2. **Book appointment with document (External Scans)**
     - For patients who did **not** get scanned at our center.
     - Patient enters name, email, phone, uploads an external **PDF / JPG / PNG** report, picks a doctor (`Dr. abhi · Room 401`, `Dr. Bhaskar · Room 402`, `Dr. Sai · Room 403`), and chooses an open **IST time slot** (enforcing the 20/day limit per doctor).
- **Dynamic Personal Patient Pass (`/api/v1/patient-access/pass?token=<jwt>`):**
  - Every approved email includes a short-lived signed link opening a clean personal HTML view showing the patient's greeting, appointment date/time, doctor room, and approved PDF download button.

---

## Slide 8 — Deep Dive: How We Deployed Two Models at Once

This is one of the most common judge questions. Here is the exact implementation (`backend/ml/model_loader.py` & `backend/models/config.json`):

1. **Single-Process Startup Loading (`ModelBundle` Singleton):**
   - When FastAPI starts (`@asynccontextmanager lifespan` in `backend/main.py`), it calls `get_model_bundle()` **once**.
   - Both trained PyTorch checkpoints (`resnet18.pth` and `efficientnet_b0.pth`) are loaded into memory together inside a cached `ModelBundle` dataclass (`_cached_bundle`) and switched to evaluation mode.
   - **Auto Device Selection:** `torch.device("cuda" if torch.cuda.is_available() else "cpu")` — uses GPU if available, otherwise runs cleanly on CPU without code changes.
   - **No Reload Per Request:** Because both models stay warm in RAM, incoming MRI scans never pay disk-loading latency.

2. **Config-Driven Dual Preprocessing:**
   Every setting is defined in `backend/models/config.json`:
   | Setting | ResNet18 | EfficientNet-B0 |
   |---|---|---|
   | Checkpoint | `resnet18.pth` | `efficientnet_b0.pth` |
   | Input Size | `224 × 224` | `320 × 320` |
   | Resize Strategy | `direct` resize | `aspect_ratio_padding` |
   | Ensemble Weight | **`0.30` (30%)** | **`0.70` (70%)** |
   | Normalization | ImageNet mean `[0.485, 0.456, 0.406]`, std `[0.229, 0.224, 0.225]` | Same |

3. **Weighted Ensemble Softmax Fusion:**
   - Each model computes softmax probabilities across the 4 classes: `glioma`, `meningioma`, `notumor`, `pituitary`.
   - Final ensemble probability:

   $$P_{\text{ensemble}} = 0.30 \cdot P_{\text{ResNet18}} + 0.70 \cdot P_{\text{EfficientNet-B0}}$$

4. **Uncertainty & Safety Signals (Computed Together):**
   - **Model Agreement:** Do `ResNet18` and `EfficientNet-B0` predict the same top class?
   - **Normalized Entropy:** Measures how spread out the probability distribution is.
   - **Top-2 Margin:** Distance between the highest and second-highest class score.
   - **Calibration Flag:** Always explicitly flagged as `uncalibrated`.

---

## Slide 9 — Dataset & Model Performance (Internal Test Results)

Trained strictly on the **Official MarsShotX Dataset** (`no external MRI training datasets used`, ImageNet-pretrained backbones):
- **Training images:** `3,534`
- **Validation images:** `757`
- **Testing images:** `758`

| Model | Internal Test Accuracy | Role in System |
|---|---|---|
| **ResNet18** | **96.97%** | Fast complementary CNN backbone (`weight = 0.30`) |
| **EfficientNet-B0** | **99.21%** | High-resolution aspect-ratio backbone (`weight = 0.70`) |
| **Weighted Ensemble** | **99.34%** | **`753 / 758` correct (`5` mistakes)** |

> **Honest Disclosure:** These metrics are from one internal test split. Scores are **not** calibrated diagnostic probabilities, and generalization across external hospitals/scanners has not yet been clinically validated.

---

## Slide 10 — Explainable AI: Dual Grad-CAM

- Generates **two separate attention maps** (one from `ResNet18`, one from `EfficientNet-B0`) plus a **Combined** overlay using OpenCV.
- Properly **unpads** the `EfficientNet-B0` Grad-CAM map back onto the original MRI aspect ratio so overlays align accurately with brain anatomy.
- Clearly labeled in the UI and PDF as **"attention visualization only — not a tumour boundary or clinical segmentation."**
- When the model predicts **`No Tumour`**, the viewer defaults to **`Original MRI`** so doctors aren't distracted by normal-region heatmaps.

---

## Slide 11 — 6-Agent Google ADK Pipeline & Groq LLM Integration

We split the post-upload workflow into **6 specialized Google ADK agents** instead of one giant prompt:

| # | Agent | Responsibility |
|---|---|---|
| 1 | **Coordinator Agent** | Initiates workflow, tracks case state, logs execution progress |
| 2 | **MRI Analysis Agent** | Runs the PyTorch dual-model ensemble tool |
| 3 | **Explainability Agent** | Runs Dual Grad-CAM generation and saves overlays to private storage |
| 4 | **Evidence & Safety Agent** | Computes agreement, entropy, top-2 margin & safety warnings |
| 5 | **Report Generation Agent** | Calls **Groq (`openai/gpt-oss-20b`)** to write a structured draft summary (**Zero PII sent**) |
| 6 | **Verification Agent** | Runs **deterministic Python checks** comparing the draft against exact ML scores & flags |

### Why Groq + Strict Restrictions?
- Replaced slow/unreachable local Ollama dependency during demo deployment with fast **Groq API (`openai/gpt-oss-20b`, `max_tokens=800`)**.
- **Zero-PII Rule:** Patient names, emails, and phone numbers are **never** sent to Groq — only anonymized `case_code` and ML outputs.
- **No Hallucinated Diagnoses:** The Verification Agent checks the LLM output deterministically in Python against actual model predictions and preserves verified ML/Grad-CAM results even if the LLM fails.

---

## Slide 12 — How the Backend Works (FastAPI + Supabase)

### API Entry Point (`backend/main.py`)
- Built with **FastAPI** (`title="MarsShotX — AI-Powered MRI Intelligence System"`, `version="1.0.0"`).
- **Rate Limiting:** `slowapi` (`120/minute` default per IP).
- **CORS Protection:** Configured origins for dev (`localhost:3000`, `127.0.0.1:3000`) and production.
- **Modular Routers (`backend/routes/`):**
  - `auth.py` — Staff login & JWT verification
  - `admin.py` — Super Admin provisioning, doctors, stats, system health
  - `patients.py` — Patient registration (`DOB` + auto-age)
  - `cases.py` — MRI upload, pipeline launch, case retrieval, **`DELETE /api/v1/cases/{case_id}`**
  - `reports.py` — Report editing, approval, PDF generation, 3-mode email delivery
  - `appointments.py` — Slot booking, **20/day limit**, auto `expired` status
  - `notifications.py` — Notification logs
  - `patient_access.py` — No-login chatbot lookup, doctor slots, external booking, signed patient pass HTML & PDF download
  - `patient_visits.py` — Visit history helpers

### Persistence & Services (`backend/services/`)
- **Supabase PostgreSQL (`db_service.py`):** Stores `profiles`, `patients`, `doctors`, `doctor_availability`, `mri_cases`, `ml_predictions`, `reports`, `appointments`, `notifications`, `agent_runs`, `agent_execution_logs`. Includes **thread-safe locking + 20s TTL auth caching + retry logic** to prevent Windows HTTP/2 concurrency socket errors (`WinError 10035`).
- **Supabase Private Storage (`storage_service.py`):** `mri-private` bucket for uploaded MRIs, Grad-CAM overlays, and external patient documents (thread-safe lock + 4× retry with backoff).
- **PDF Generation (`pdf_service.py`):** Generates a hospital-grade **2-page `CareSync-MRI.pdf`** (Page 1: structured clinical summary, patient/doctor metadata, IST timestamps; Page 2: dedicated **Brain MRI Reference Plate**).
- **Email Service (`email_service.py`):** Sends neutral, clean HTML notifications via **Gmail SMTP** with explicit `PDF Attached` indicator and 7-day signed patient pass link.
- **Auth Service (`auth_service.py`):** Verifies Supabase JWTs for staff **plus** scoped HS256 patient tokens (`iss="marsshotx-local"`, `role="patient"`, `patient_id`).

---

## Slide 13 — How the Frontend Works (Next.js 16 + React 19)

- **Framework:** **Next.js `16.5.1` (Turbopack)** with **React `19.3.1`**, **TypeScript `5`**, **Tailwind CSS `4.3.3`**.
- **Routes (`frontend/app/`):**
  - `/` — Interactive 11-scene animated landing page (`page.tsx` + `tour.css`)
  - `/login` — Staff-only sign-in with full-page skeleton preloader & peeking doctor Lottie
  - `/technician` — MRI Team workspace (patient registration, upload, live pipeline, draft view, delete)
  - `/doctor` — Zero-scroll Command Bento Grid (`Workspace` | `Model & Safety` | `AI Agents`)
  - `/admin` — Super Admin portal (staff provisioning, doctors, health, stats)
- **Key UI Engineering:**
  - `AppShell.tsx` — Slim inline tab bar with top-right Sign out button + full-page skeleton loader so stale data never flashes.
  - `MriHeatmapViewer.tsx` — Single-row mode pills (`Original`, `ResNet18`, `EfficientNet`, `Combined`), zoom/opacity/fullscreen controls.
  - `PatientChat.tsx` + `patient-chat.css` — Floating CareSync Assistant dialog (`z-index: 40`), blurred backdrop, transparent doctor guide Lottie + comic speech bubble, report lookup & external booking flows.
  - **Visualization & Motion:** `recharts` (`3.11.3`), `lottie-web` (`5.13.0`), `motion` (`15.0.3`), `lucide-react` (`1.96.0`), `tesseract.js` (`7.0.0`).
- **Central API Client (`frontend/lib/api.ts`):** Points to `NEXT_PUBLIC_API_URL` (`http://localhost:8001` in dev), handles auth headers, timeouts, and friendly error messages.

---

## Slide 14 — Security & Privacy Architecture

```mermaid
flowchart LR
    subgraph Staff["Staff Access (Admin / MRI Team / Doctor)"]
        S1["/login<br/>Email + 6-Digit PIN"] --> S2["Supabase Auth + JWT"]
        S2 --> S3["FastAPI RBAC Guards<br/>require_roles(...)"]
    end

    subgraph Controls["Server-Side Controls"]
        C1["Supabase Row Level Security"]
        C2["Private Storage (mri-private)"]
        C3["Zero-PII LLM Boundary (Groq)"]
        C4["Deterministic Fact Verification"]
        C5["Human-in-the-Loop Gate"]
        C6["Rate Limiting (120/min) & Audit Logs"]
    end

    subgraph Patient["Patient Access (No Portal Login)"]
        P1["CareSync Assistant<br/>Email + Phone Verification"] --> P2["Scoped HS256 JWT<br/>(role='patient', patient_id)"]
        P2 --> P3["Personal Pass & Approved PDF<br/>(No Raw AI / Unapproved Drafts)"]
    end

    S3 --> C1
    S3 --> C2
    S3 --> C3
    C3 --> C4
    C4 --> C5
    S3 --> C6
    C5 --> P3
```

| Role | Allowed | Explicitly Blocked |
|---|---|---|
| **Super Admin** | Manage staff accounts, doctors, stats, system health, delete cases | Approving clinical reports as a doctor |
| **MRI Team** | Register patients, upload MRIs, view progress & drafts, delete mistaken cases | Editing/approving final doctor reports, releasing results to patients |
| **Doctor** | View MRI + Grad-CAM, edit/approve reports, schedule slots (max 20/day), send email/PDF | Modifying other doctors' cases, bypassing approval gate |
| **Patient (Chatbot)** | Check approved report (Email + Phone), download PDF, book external scan visit | Raw AI probabilities, unapproved drafts, other patients' records, staff routes |

---

## Slide 15 — Complete Technology Stack

| Layer | Tools & Services |
|---|---|
| **Frontend** | Next.js `16.5.1` (Turbopack), React `19.3.1`, TypeScript `5`, Tailwind CSS `4.3.3` |
| **UI, Charts & Animation** | `lucide-react`, `recharts`, `motion`, `lottie-web`, `tesseract.js` |
| **Backend API** | Python `3.13`, FastAPI, Uvicorn, Pydantic, `slowapi` (rate limiting) |
| **Machine Learning** | PyTorch, `torchvision` (`ResNet18` + `EfficientNet-B0`), NumPy, OpenCV (Dual Grad-CAM) |
| **Multi-Agent AI & LLM** | **Google ADK** (6 specialized agents) + **Groq API** (`openai/gpt-oss-20b`) |
| **Database & Storage** | **Supabase** (PostgreSQL, Auth/JWT, Row Level Security, private `mri-private` bucket) |
| **Documents & Email** | **ReportLab** (2-page `CareSync-MRI.pdf`), **Gmail SMTP** |

---

## Slide 16 — Judge Q&A Cheat Sheet (Ready-to-Speak Answers)

### Q1. *How did you deploy two deep learning models at once?*
> We load both `ResNet18` (`224×224`, weight `0.30`) and `EfficientNet-B0` (`320×320` aspect-ratio padded, weight `0.70`) **once at FastAPI startup** into a single cached `ModelBundle` in memory (`backend/ml/model_loader.py`). When an MRI is uploaded, the backend runs both models on the same image without reloading weights, combines their softmax outputs using a weighted ensemble, computes uncertainty metrics, and runs Dual Grad-CAM. It auto-selects CUDA GPU if available and falls back cleanly to CPU.

### Q2. *Why combine ResNet18 and EfficientNet-B0 instead of just using one model?*
> EfficientNet-B0 already hits `99.21%` with higher-resolution aspect-ratio padding, while ResNet18 (`96.97%`) uses a different architecture and direct resize. Combining them raises internal test accuracy to **`99.34%` (`753/758`)**, lets us measure **model agreement**, and gives doctors **two independent Grad-CAM attention views** to compare.

### Q3. *Are you replacing doctors or diagnosing patients automatically?*
> **No.** CareSync MRI is a **human-in-the-loop research prototype**. Every score is explicitly flagged as `uncalibrated`, Grad-CAM is marked as attention-only (not a tumour boundary), and **no report or email ever reaches a patient until a doctor reviews, edits if needed, and approves it**.

### Q4. *How do you prevent the LLM from hallucinating or leaking patient data?*
> Two safeguards: (1) **Zero PII** — patient names, emails, and phone numbers are never sent to Groq (`openai/gpt-oss-20b`), only anonymized case IDs and ML outputs. (2) **Deterministic Verification Agent** — Python checks verify the generated draft against the exact recorded model labels, scores, and safety flags before showing it to the doctor.

### Q5. *How does the backend handle security when patients don't log in?*
> Patients use **CareSync Assistant** with **Email + Phone verification** matched against Supabase (normalized digits). Approved passes and PDF downloads are protected by **short-lived HS256 JWT tokens** strictly scoped to `role="patient"` and that single `patient_id`. Patients can **never** access staff routes, raw AI scores, or unapproved drafts.

### Q6. *Why did you build 3 delivery modes (`Report only`, `Visit only`, `Report + visit`)?*
> In real clinics, a doctor handles normal and abnormal scans differently. For a clear (`No Tumour`) scan, sending **Report only** avoids unnecessary appointments. For cases needing follow-up, a doctor can send **Visit only** (neutral notification with date, room, and IST time slot — no alarming raw label) or **Report + visit** (2-page PDF + confirmed slot).

### Q7. *What happens if a doctor forgets to close an old appointment or gets overbooked?*
> Every doctor is capped at **20 appointments per day** enforced server-side in FastAPI. Past uncompleted appointments are automatically marked **`expired`** when queried so schedules stay accurate.

### Q8. *How do you store scans and reports — locally or in the cloud?*
> Everything is stored in **Supabase**: structured data in PostgreSQL (patients, doctors, cases, ML predictions, agent logs, reports, appointments, audit logs) and MRI scans/heatmaps/documents in the private **`mri-private`** storage bucket.

### Q9. *How did you handle Windows concurrency errors and network stability?*
> During testing, parallel dashboard requests triggered non-blocking socket errors (`WinError 10035`) with Supabase HTTP/2. We solved it with **thread-safe locks, a 20-second auth profile cache, and automatic retries with backoff** in both `db_service.py` and `storage_service.py`.

### Q10. *What is completed vs. what is future scope?*
> **Completed:** End-to-end MRI upload, dual-model ensemble, Dual Grad-CAM, 6-agent Google ADK + Groq pipeline, 3 staff portals, 2-page PDF export, Gmail notifications, 3-mode approval, no-login CareSync Assistant chatbot, 20/day slot cap, auto `expired` status, Supabase storage & auth.
> **Future Scope:** Clinical validation with hospitals, probability calibration, full 3D DICOM series support, multilingual patient assistance, HMS/EHR integration, and expanded imaging modalities.

---

## Slide 17 — Conclusion

**CareSync MRI** proves that healthcare AI becomes truly useful when it goes **beyond classification**:
- Dual deep learning (`99.34%` internal test ensemble) + Dual Grad-CAM transparency
- 6-agent Google ADK workflow with Zero-PII Groq summarization & deterministic verification
- Mandatory human-in-the-loop doctor review with 3 smart delivery modes
- Frictionless patient experience through the no-login **CareSync Assistant** chatbot

> **Built by Team Avishkar:**
> `23B21A4565` Chinthalapudi Venkata Satya Sai Abhishek · `23B21A4544` Rudravarapu Veera Bhadra Sai · `23B21A4536` Kurapati Srinivasa Bhaskar
