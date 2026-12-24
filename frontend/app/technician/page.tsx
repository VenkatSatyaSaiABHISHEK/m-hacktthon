"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Download,
  FileText,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import { Elapsed, ScanProgress } from "@/components/ScanProgress";
import { ScanLabels } from "@/components/ScanLabels";
import { AnalysisPanel } from "@/components/AnalysisPanel";
import { AppShell } from "@/components/AppShell";
import { ModelScoreCharts } from "@/components/ModelScoreCharts";
import { MriHeatmapViewer } from "@/components/MriHeatmapViewer";
import {
  Metric,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
  StatusBadge,
  cn,
  useToast,
} from "@/components/ui";
import { api, getAuthorizedAssetUrl } from "@/lib/api";
import type { Doctor, HeatmapRecord, MlPrediction, MriCase, ReportRecord } from "@/types";

const PROCESSING_STATUSES = new Set([
  "uploaded",
  "validating",
  "preprocessing",
  "inferring",
  "gradcam",
  "agent_analysis",
]);

export default function TechnicianPortalPage() {
  const { toast } = useToast();

  const [stats, setStats] = useState<Record<string, number> | null>(null);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [cases, setCases] = useState<MriCase[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Full-screen New Patient & MRI Scan Modal
  const [modalOpen, setModalOpen] = useState(false);
  const [fullName, setFullName] = useState("");
  const [dob, setDob] = useState("");
  const [gender, setGender] = useState<"Male" | "Female">("Male");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [assignedDoctorId, setAssignedDoctorId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [uploadStep, setUploadStep] = useState(0);
  const [uploadError, setUploadError] = useState("");
  const pending = React.useRef<{ patient?: string; caseId?: string; uploaded?: boolean }>({});
  useEffect(
    () => () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    },
    [previewUrl],
  );
  const [submitting, setSubmitting] = useState(false);
  const [activeCaseId, setActiveCaseId] = useState<string | null>(null);

  const [trackedId, setTrackedId] = useState<string | null>(null);
  const activity = React.useRef<HTMLElement>(null);
  const tracked =
    cases.find((c) => c.id === trackedId) || cases.find((c) => PROCESSING_STATUSES.has(c.status)) || cases[0];

  // Read-only Report Viewer Modal for MRI Team
  const [viewCase, setViewCase] = useState<MriCase | null>(null);
  const [viewPrediction, setViewPrediction] = useState<MlPrediction | null>(null);
  const [viewHeatmaps, setViewHeatmaps] = useState<HeatmapRecord[]>([]);
  const [viewReport, setViewReport] = useState<ReportRecord | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);

  const [reportError, setReportError] = useState(false);
  const [reportSeconds, setReportSeconds] = useState<string | null>(null);
  const request = React.useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  const [snapshot, setSnapshot] = useState<
    Awaited<ReturnType<typeof api.getCaseAgents>> & { prediction?: MlPrediction | null }
  >();
  const loadData = useCallback(async () => {
    try {
      const extra = Promise.allSettled([api.dashboardStats(), api.listDoctors()] as const);
      const caseRes = await api.listCases();
      setCases(caseRes.cases);
      setLoading(false);
      const [statsRes, docRes] = await extra;
      if (statsRes.status === "fulfilled") setStats(statsRes.value.stats);
      if (docRes.status === "fulfilled") {
        setDoctors(docRes.value.doctors);
        setAssignedDoctorId((current) => current || docRes.value.doctors[0]?.id || "");
      }
      if (statsRes.status === "rejected" || docRes.status === "rejected")
        throw Error("Some dashboard data is unavailable. Refresh to try again.");
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load MRI Team dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(loadData, 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  // Poll active or processing cases
  useEffect(() => {
    const hasProcessing = cases.some((c) => PROCESSING_STATUSES.has(c.status)) || Boolean(activeCaseId);
    if (!hasProcessing) return;

    let pending = false;
    let disposed = false;
    const timer = setInterval(async () => {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const caseRes = await api.listCases();
        if (disposed) return;
        setCases(caseRes.cases);
        if (
          cases.some(
            (c) =>
              PROCESSING_STATUSES.has(c.status) &&
              caseRes.cases.some((n) => n.id === c.id && !PROCESSING_STATUSES.has(n.status)),
          )
        ) {
          void api
            .dashboardStats()
            .then((r) => setStats(r.stats))
            .catch(() => {});
        }
        if (activeCaseId) {
          const st = caseRes.cases.find((c) => c.id === activeCaseId) ?? (await api.getCaseStatus(activeCaseId));
          if (!PROCESSING_STATUSES.has(st.status) && st.status !== "registered") {
            setActiveCaseId((current) => (current === activeCaseId ? null : current));
          }
        }
      } catch {
        // Retry on the next tick.
      } finally {
        pending = false;
      }
    }, 3000);
    return () => {
      disposed = true;
      clearInterval(timer);
    };
  }, [cases, activeCaseId]);

  const handleFileSelect = (file: File | null) => {
    if (!file) return;
    if (!["image/jpeg", "image/png"].includes(file.type)) {
      toast("Only JPEG and PNG MRI images are supported.", "error");
      return;
    }
    if (file.size > 15 * 1024 * 1024) {
      toast("File exceeds 15 MB limit.", "error");
      return;
    }
    setSelectedFile(file);
    setUploadProgress(0);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleOpenReport = async (c: MriCase) => {
    const started = performance.now();
    setReportSeconds(null);
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setTrackedId(c.id);
    setViewCase(c);
    setViewReport(null);
    setViewHeatmaps([]);
    setViewPrediction(null);
    setSnapshot(undefined);
    setReportError(false);
    setLoadingReport(true);
    try {
      const data = await api.getCaseReview(c.id, controller.signal);
      if (controller.signal.aborted) return;
      if (data.case.id !== c.id || (data.report && data.report.case_id !== c.id)) throw Error("Case mismatch");
      setViewCase(data.case);
      setViewPrediction(data.prediction ?? null);
      setViewHeatmaps(data.heatmaps ?? []);
      setViewReport(data.report);
      setReportSeconds(((performance.now() - started) / 1000).toFixed(2));
      setSnapshot({ runs: data.runs ?? [], logs: data.logs ?? [], prediction: data.prediction });
    } catch {
      if (!controller.signal.aborted) setReportError(true);
    } finally {
      if (!controller.signal.aborted) setLoadingReport(false);
    }
  };

  useEffect(() => {
    if (!viewCase || viewReport || loadingReport || reportError) return;
    const latest = cases.find((c) => c.id === viewCase.id);
    if (!latest?.report_status || latest.report_status === viewCase.report_status) return;
    const timer = setTimeout(() => void handleOpenReport(latest), 0);
    return () => clearTimeout(timer);
  }, [cases, viewCase, viewReport, loadingReport, reportError]);

  const dismissUpload = () => {
    if (submitting) return;
    pending.current = {};
    setUploadError("");
    setFullName("");
    setEmail("");
    setPhone("");
    setSelectedFile(null);
    setPreviewUrl(null);
    setModalOpen(false);
  };

  const handleSubmitNewPatientAndScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      toast("Please upload a JPEG or PNG MRI image.", "error");
      return;
    }
    if (submitting) return;
    setSubmitting(true);
    setUploadError("");
    setUploadProgress(0);
    const job = pending.current;
    try {
      if (!job.patient) {
        setUploadStep(0);
        let computedAge: number | undefined;
        if (dob) {
          const birth = new Date(dob);
          const today = new Date();
          let years = today.getFullYear() - birth.getFullYear();
          const m = today.getMonth() - birth.getMonth();
          if (m < 0 || (m === 0 && today.getDate() < birth.getDate())) years -= 1;
          if (years >= 0 && years <= 130) computedAge = years;
        }
        const { patient } = await api.registerPatient({
          full_name: fullName,
          age: computedAge,
          gender,
          phone,
          email,
          assigned_doctor_id: assignedDoctorId,
        });
        job.patient = patient.id;
      }
      if (!job.caseId) {
        setUploadStep(1);
        job.caseId = (await api.createCase({ patient_id: job.patient })).case.id;
      }
      const cid = job.caseId;
      const alreadyQueued = job.uploaded && (await api.getCaseStatus(cid)).status !== "uploaded";
      if (!job.uploaded) {
        setUploadStep(2);
        await api.uploadCaseMri(cid, selectedFile, setUploadProgress);
        job.uploaded = true;
      }
      setUploadStep(4);
      if (!alreadyQueued) await api.analyzeCase(cid);
      pending.current = {};
      setActiveCaseId(cid);
      setTrackedId(cid);
      toast("Scan saved. Analysis is starting.", "success");

      setFullName("");
      setPhone("");
      setEmail("");
      setSelectedFile(null);
      setPreviewUrl(null);
      setUploadProgress(0);
      setModalOpen(false);
      void loadData();
      requestAnimationFrame(() => activity.current?.scrollIntoView({ block: "nearest" }));
    } catch {
      setUploadError(
        job.uploaded
          ? "The scan is saved. We could not confirm analysis. Check the case activity before retrying."
          : job.patient
            ? "Patient saved. Check the image and connection, then retry this step."
            : "Unable to register this patient. Check the details and connection, then try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      requiredRole="technician"
      title="MRI Processing & Patient Queue"
      subtitle="Live view of registered patients, scan processing stages, and doctor review status"
      headerActions={
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" className="rounded-full" onClick={loadData}>
            <RefreshCw className="h-3.5 w-3.5 text-blue-600" />
            Refresh
          </Button>
          <Button size="sm" className="rounded-full" onClick={() => setModalOpen(true)}>
            <Plus className="h-4 w-4" />
            New Patient
          </Button>
        </div>
      }
    >
      <div className="space-y-6 pb-20">
        {error && <ErrorBanner message={error} />}

        {/* Overview KPIs from real DB */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {loading || !stats
            ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24" />)
            : [
                { icon: "people" as const, label: "Total Patients", val: stats.total_patients ?? 0 },
                { icon: "scan" as const, label: "Scans Today (IST)", val: stats.scans_uploaded_today ?? 0 },
                { icon: "processing" as const, label: "Processing", val: stats.cases_processing ?? 0 },
                { icon: "complete" as const, label: "Completed AI", val: stats.completed_analyses ?? 0 },
                { icon: "waiting" as const, label: "Awaiting Doctor", val: stats.awaiting_doctor_review ?? 0 },
                { icon: "flagged" as const, label: "Failed Jobs", val: stats.failed_jobs ?? 0 },
              ].map((k) => <Metric key={k.label} icon={k.icon} label={k.label} value={k.val} />)}
        </div>

        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(360px,29%)]">
          {/* Live Patient & Processing Queue */}
          <Card className="p-4 xl:p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Patient queue</h2>
              <span className="text-xs text-slate-500">{cases.length} total cases</span>
            </div>

            {loading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-20" />
                ))}
              </div>
            ) : cases.length === 0 ? (
              <EmptyState
                icon={<Activity className="h-6 w-6" />}
                title="No MRI cases yet"
                description="Click + New Patient to register a patient and upload an MRI scan."
              />
            ) : (
              <div className="space-y-3">
                {cases.map((c) => (
                  <div
                    key={c.id}
                    className={cn(
                      "flex flex-col gap-3 rounded-xl border p-4 transition-colors sm:flex-row sm:items-center sm:justify-between",
                      tracked?.id === c.id ? "border-blue-300 bg-blue-50/40" : "border-slate-200 hover:border-blue-200",
                    )}
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">{c.patient_name || "Patient"}</span>
                        <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
                          {c.patient_code || c.case_code}
                        </span>
                        <StatusBadge status={c.status} />
                      </div>
                      <p className="text-xs text-slate-500">
                        Case: <span className="font-mono">{c.case_code}</span> &bull; Assigned Doctor:{" "}
                        <span className="font-medium text-slate-700">{c.doctor_name || "Doctor"}</span>
                      </p>
                      <p className="text-xs font-medium text-blue-700">
                        Process Stage: {c.current_stage} ({c.stage_progress}%)
                      </p>
                      {c.error_message && (
                        <p className="flex items-center gap-1 text-xs text-rose-600">
                          <AlertCircle className="h-3.5 w-3.5" />
                          {c.error_message}
                        </p>
                      )}
                    </div>
                    <div className="w-full sm:w-56 sm:shrink-0">
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className={`h-full transition-all ${c.status === "failed" ? "bg-rose-600" : "bg-blue-600"}`}
                          style={{ width: `${c.stage_progress}%` }}
                        />
                      </div>
                      <div className="mt-1.5 flex justify-end text-[11px] text-slate-500">
                        {c.status === "awaiting_review" && (
                          <span className="flex items-center gap-1 font-medium text-blue-700">
                            <CheckCircle2 className="h-3 w-3" /> Ready for Doctor
                          </span>
                        )}
                        {c.status === "approved" && <span className="font-medium text-slate-700">Doctor Approved</span>}
                      </div>
                      <div className="mt-2 flex flex-wrap justify-end gap-1">
                        <Button
                          aria-pressed={tracked?.id === c.id}
                          variant="ghost"
                          className="px-2 text-blue-700"
                          size="sm"
                          onClick={() => {
                            setTrackedId(c.id);
                            activity.current?.scrollIntoView({ block: "nearest" });
                          }}
                        >
                          Activity
                        </Button>
                        {(c.status === "awaiting_review" || c.status === "approved") && (
                          <Button variant="outline" size="sm" onClick={() => handleOpenReport(c)}>
                            <FileText className="h-3.5 w-3.5 text-blue-600" />
                            View Report
                          </Button>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={`Delete case ${c.case_code}`}
                          className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
                          onClick={async () => {
                            if (!window.confirm(`Delete MRI case ${c.case_code}? This cannot be undone.`)) return;
                            try {
                              await api.deleteCase(c.id);
                              toast(`Deleted case ${c.case_code}`, "success");
                              void loadData();
                            } catch (err) {
                              toast(err instanceof Error ? err.message : "Could not delete case.", "error");
                            }
                          }}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </Button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
          <aside
            ref={activity}
            className="min-w-0 scroll-mt-24 lg:sticky lg:top-24 lg:max-h-[calc(100dvh-7rem)] lg:overflow-auto"
          >
            {tracked && !viewCase ? (
              <AnalysisPanel
                key={tracked.id}
                item={tracked}
                live={PROCESSING_STATUSES.has(tracked.status) || activeCaseId === tracked.id}
              />
            ) : (
              !viewCase && (
                <Card className="p-6">
                  <Activity className="mb-3 text-blue-600" />
                  <h2 className="font-semibold">Analysis activity</h2>
                  <p className="mt-2 text-sm text-slate-500">
                    Add a patient and upload an MRI scan to follow the six agents here.
                  </p>
                </Card>
              )
            )}
          </aside>
        </div>
      </div>

      {/* Read-Only Report & Grad-CAM Modal for MRI Team */}
      {viewCase && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-50">
          <div className="w-full px-[3vw] py-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-semibold text-slate-900">
                    {viewCase.patient_name || "Patient"} ({viewCase.patient_code})
                  </h2>
                  <StatusBadge status={viewCase.status} />
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  Case {viewCase.case_code} &bull; Doctor: {viewCase.doctor_name} (Read-Only MRI Team View)
                </p>
              </div>
              <div className="flex items-center gap-2">
                {reportSeconds && (
                  <span className="text-xs tabular-nums text-slate-500">Report data loaded in {reportSeconds}s</span>
                )}
                {viewReport?.status === "approved" && viewReport.pdf_storage_path && (
                  <a
                    href={getAuthorizedAssetUrl(`/api/v1/reports/${viewCase.id}/pdf`)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <Button size="sm">
                      <Download className="h-4 w-4" />
                      Download Approved PDF
                    </Button>
                  </a>
                )}
                <button
                  type="button"
                  aria-label="Close report"
                  onClick={() => {
                    request.current?.abort();
                    setViewCase(null);
                    setViewPrediction(null);
                    setViewHeatmaps([]);
                    setViewReport(null);
                  }}
                  className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-slate-100 cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {reportError ? (
              <div className="space-y-3">
                <ErrorBanner message="Unable to load this report." />
                <Button onClick={() => handleOpenReport(viewCase)}>Retry report</Button>
              </div>
            ) : loadingReport ? (
              <div className="grid gap-6 lg:grid-cols-2">
                <div className="col-span-full flex items-center gap-3 text-sm font-medium text-blue-700">
                  <Loader2 className="motion-safe:animate-spin" size={18} />
                  Opening the saved report and analysis <Elapsed />
                </div>
                <Skeleton className="h-96" />
                <Skeleton className="h-96" />
              </div>
            ) : (
              <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(360px,30%)]">
                <div className="min-w-0 space-y-5">
                  <Card className="p-5 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-slate-900">
                        {viewReport?.status === "approved"
                          ? "Doctor-Approved Report"
                          : "AI Draft Report (Awaiting Doctor Approval)"}
                      </h3>
                      {viewReport && <StatusBadge status={viewReport.status} />}
                    </div>
                    {viewReport?.status === "ai_incomplete" && (
                      <p className="text-xs text-amber-800">
                        The AI writer could not finish the report. Check the model scores and attention maps separately.
                        Doctor review is required.
                      </p>
                    )}
                    {viewReport?.status === "approved" ? (
                      <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap wrap-anywhere">
                        {viewReport.doctor_report_text || "Approved by doctor."}
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {viewPrediction && (
                          <div className="grid grid-cols-3 gap-2 text-xs">
                            <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                              <p className="text-[11px] text-slate-500">ResNet18 (0.3)</p>
                              <p className="font-semibold text-slate-900">
                                {viewPrediction.resnet18_class === "notumor"
                                  ? "No Tumour"
                                  : viewPrediction.resnet18_class === "pituitary"
                                  ? "Pituitary Tumour"
                                  : viewPrediction.resnet18_class.charAt(0).toUpperCase() +
                                    viewPrediction.resnet18_class.slice(1)}
                              </p>
                            </div>
                            <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
                              <p className="text-[11px] text-slate-500">EfficientNet-B0 (0.7)</p>
                              <p className="font-semibold text-slate-900">
                                {viewPrediction.efficientnet_b0_class === "notumor"
                                  ? "No Tumour"
                                  : viewPrediction.efficientnet_b0_class === "pituitary"
                                  ? "Pituitary Tumour"
                                  : viewPrediction.efficientnet_b0_class.charAt(0).toUpperCase() +
                                    viewPrediction.efficientnet_b0_class.slice(1)}
                              </p>
                            </div>
                            <div className="rounded-xl border border-blue-200 bg-blue-50 px-3 py-2">
                              <p className="text-[11px] text-blue-700">Ensemble</p>
                              <p className="font-semibold text-blue-950">
                                {viewPrediction.ensemble_class === "notumor"
                                  ? "No Tumour"
                                  : viewPrediction.ensemble_class === "pituitary"
                                  ? "Pituitary Tumour"
                                  : viewPrediction.ensemble_class.charAt(0).toUpperCase() +
                                    viewPrediction.ensemble_class.slice(1)}
                              </p>
                            </div>
                          </div>
                        )}
                        {viewReport?.ai_draft_json?.narrative_summary ? (
                          <div className="space-y-1.5 rounded-xl border border-blue-100 bg-blue-50/70 p-3.5 text-sm">
                            <h4 className="text-xs font-semibold text-blue-900">CareSync MRI · AI Summary</h4>
                            <p className="whitespace-pre-wrap wrap-anywhere leading-relaxed text-slate-800">
                              {String(viewReport.ai_draft_json.narrative_summary)}
                            </p>
                          </div>
                        ) : null}
                        <details className="rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-xs">
                          <summary className="cursor-pointer font-semibold text-slate-700 hover:text-blue-700">
                            View Full Technical Draft (CareSync MRI)
                          </summary>
                          <pre className="mt-3 max-h-64 overflow-y-auto whitespace-pre-wrap wrap-anywhere rounded-lg bg-white p-3 font-sans text-xs leading-relaxed text-slate-700 border border-slate-200/70">
                            {(viewReport?.ai_draft_text || "Report not yet generated.")
                              .replaceAll("MARSSHOTX AI-ASSISTED MRI DRAFT REPORT", "CARESYNC MRI · TEAM AVISHKAR — AI DRAFT REPORT")
                              .replaceAll("MarsShotX", "CareSync MRI · Team Avishkar")}
                          </pre>
                        </details>
                      </div>
                    )}
                  </Card>
                  <MriHeatmapViewer caseId={viewCase.id} heatmaps={viewHeatmaps} />
                  {viewPrediction && <ModelScoreCharts prediction={viewPrediction} />}
                </div>
                <AnalysisPanel key={viewCase.id} item={viewCase} snapshot={snapshot} />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Full-Screen New Patient & MRI Upload Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-white">
          <div className="mx-auto w-full max-w-6xl px-6 py-8">
            <div className="mb-6 flex items-center justify-between border-b border-slate-200 pb-4">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">New Patient &amp; MRI Upload</h2>
                <p className="mt-0.5 text-xs text-slate-500">Patient ID is generated automatically upon submission.</p>
              </div>
              <button
                type="button"
                aria-label="Close upload"
                disabled={submitting}
                onClick={dismissUpload}
                className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 text-slate-600 hover:bg-slate-100 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {submitting && selectedFile && (
              <ScanProgress step={uploadStep} percent={uploadProgress} bytes={selectedFile.size} />
            )}
            <form onSubmit={handleSubmitNewPatientAndScan} className="space-y-5" hidden={submitting}>
              {uploadError && <ErrorBanner message={uploadError} />}
              <fieldset className="space-y-5" disabled={submitting || (!!uploadError && uploadStep > 0)}>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-700">Patient Name *</label>
                    <Input
                      required
                      autoFocus
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="e.g. Rohan Verma"
                    />
                  </div>

                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <label className="block text-xs font-medium text-slate-700">Date of Birth *</label>
                      {dob && (
                        <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                          {(() => {
                            const b = new Date(dob);
                            const t = new Date();
                            let y = t.getFullYear() - b.getFullYear();
                            const m = t.getMonth() - b.getMonth();
                            if (m < 0 || (m === 0 && t.getDate() < b.getDate())) y -= 1;
                            return y >= 0 && y <= 130 ? `${y} yrs` : "";
                          })()}
                        </span>
                      )}
                    </div>
                    <Input
                      required
                      type="date"
                      value={dob}
                      onChange={(e) => setDob(e.target.value)}
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-700">Gender *</label>
                    <div className="grid grid-cols-2 gap-2">
                      {(["Male", "Female"] as const).map((g) => (
                        <button
                          key={g}
                          type="button"
                          onClick={() => setGender(g)}
                          className={cn(
                            "h-10 rounded-xl border text-xs font-semibold transition-all cursor-pointer",
                            gender === g
                              ? "border-blue-600 bg-blue-50 text-blue-700"
                              : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50",
                          )}
                        >
                          {g}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-700">Email Address *</label>
                    <Input
                      required
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="patient@example.com"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-700">Phone Number *</label>
                    <Input
                      required
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="+91-9876543210"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700">Assigned Doctor *</label>
                  <Select required value={assignedDoctorId} onChange={(e) => setAssignedDoctorId(e.target.value)}>
                    {doctors.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.full_name} ({d.specialization})
                      </option>
                    ))}
                  </Select>
                </div>
              </fieldset>
              <fieldset disabled={submitting || (!!uploadError && uploadStep === 4)}>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700">
                    MRI Scan Image (JPEG / PNG) *
                  </label>
                  {!selectedFile ? (
                    <label
                      onDragOver={(e) => e.preventDefault()}
                      onDrop={(e) => {
                        e.preventDefault();
                        handleFileSelect(e.dataTransfer.files?.[0] || null);
                      }}
                      className="flex h-52 cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-200 bg-blue-50/30 p-6 text-center transition-colors hover:border-blue-500"
                    >
                      <UploadCloud className="h-9 w-9 text-blue-600" />
                      <p className="mt-2 text-sm font-medium text-slate-800">
                        Drag &amp; drop MRI scan here, or click to browse
                      </p>
                      <p className="mt-1 text-xs text-slate-500">JPEG or PNG (max 15 MB)</p>
                      <input
                        type="file"
                        accept="image/jpeg,image/png"
                        className="hidden"
                        onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
                      />
                    </label>
                  ) : (
                    <div className="rounded-2xl border border-slate-200 p-4">
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-3 min-w-0">
                          {previewUrl && (
                            <img
                              src={previewUrl}
                              alt="MRI Preview"
                              className="h-20 w-20 rounded-xl object-cover bg-slate-950"
                            />
                          )}
                          <div className="min-w-0">
                            <p className="truncate text-sm font-medium">{selectedFile.name}</p>
                            <p className="text-xs text-slate-500">{(selectedFile.size / 1024).toFixed(1)} KB</p>
                          </div>
                        </div>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setSelectedFile(null);
                            setPreviewUrl(null);
                            setUploadProgress(0);
                          }}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Remove
                        </Button>
                      </div>
                      <ScanLabels key={previewUrl} file={selectedFile} />
                    </div>
                  )}
                </div>
              </fieldset>
              <div className="flex gap-3 pt-2">
                <Button type="button" variant="outline" size="lg" disabled={submitting} onClick={dismissUpload}>
                  Cancel
                </Button>
                <Button type="submit" size="lg" className="flex-1" disabled={submitting || !selectedFile}>
                  {uploadError ? "Retry step" : "Submit & Start AI Analysis"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </AppShell>
  );
}
