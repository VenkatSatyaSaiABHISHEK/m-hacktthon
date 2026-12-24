"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Mail,
  ChevronRight,
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  FileText,
  Loader2,
  Search,
  ShieldAlert,
  Stethoscope,
  X,
} from "lucide-react";
import { VisitCalendar, dayLabel, timeLabel, istDay, verifyVisit, type Visit } from "@/components/VisitCalendar";
import { AgentTimeline } from "@/components/AgentTimeline";
import { AppShell } from "@/components/AppShell";
import { ModelScoreCharts } from "@/components/ModelScoreCharts";
import { MriHeatmapViewer } from "@/components/MriHeatmapViewer";
import { Elapsed } from "@/components/ScanProgress";
import {
  Metric,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
  StatusBadge,
  Textarea,
  useToast,
} from "@/components/ui";
import { api, getAuthorizedAssetUrl, getStoredUser } from "@/lib/api";
import {
  CLASS_LABELS,
  type AgentExecutionLog,
  type AgentRun,
  type Appointment,
  type HeatmapRecord,
  type MlPrediction,
  type MriCase,
  type NotificationRecord,
  type ReportRecord,
} from "@/types";

export default function DoctorPortalPage() {
  const { toast } = useToast();
  const [tab, setTab] = useState<"cases" | "appointments">("cases");

  const [stats, setStats] = useState<Record<string, number> | null>(null);
  const [cases, setCases] = useState<MriCase[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");

  // Active Case Review Workspace
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [openingCaseId, setOpeningCaseId] = useState<string | null>(null);
  const [loadingWorkspace, setLoadingWorkspace] = useState(false);
  const [activeCase, setActiveCase] = useState<MriCase | null>(null);
  const [prediction, setPrediction] = useState<MlPrediction | null>(null);
  const [heatmaps, setHeatmaps] = useState<HeatmapRecord[]>([]);
  const [agentRuns, setAgentRuns] = useState<AgentRun[]>([]);
  const [agentLogs, setAgentLogs] = useState<AgentExecutionLog[]>([]);
  const [report, setReport] = useState<ReportRecord | null>(null);

  // Report Editor & Appointment Form
  const [doctorReportText, setDoctorReportText] = useState("");
  const [clinicalObs, setClinicalObs] = useState("");
  const [doctorRecs, setDoctorRecs] = useState("");
  const [releaseHeatmaps, setReleaseHeatmaps] = useState(false);
  const [scheduleAppt, setScheduleAppt] = useState(true);
  const [includePdf, setIncludePdf] = useState(false);
  const [wsTab, setWsTab] = useState<"workspace" | "safety" | "agents">("workspace");
  const [visit, setVisit] = useState<Visit | null>(null);
  const [editing, setEditing] = useState(false);
  const visitLabel = visit
    ? dayLabel(visit.day) + " · " + timeLabel(visit.start) + " – " + timeLabel(visit.end) + " IST"
    : "Choose a time";
  const [savingDraft, setSavingDraft] = useState(false);
  const [approving, setApproving] = useState(false);
  const [confirmApproveOpen, setConfirmApproveOpen] = useState(false);
  const [confirmSendPdfOpen, setConfirmSendPdfOpen] = useState(false);

  const [email, setEmail] = useState<NotificationRecord | null>(null);
  const [showEmail, setShowEmail] = useState(false);
  const [retryingEmail, setRetryingEmail] = useState(false);
  const [retryError, setRetryError] = useState(false);
  async function retryFailedEmail() {
    if (retryingEmail || email?.status !== "failed" || retryError) return;
    setRetryingEmail(true);
    try {
      const { notification } = await api.retryNotification(email.id);
      if (notification.id !== email.id) throw new Error("Unexpected notification");
      setEmail(notification);
    } catch {
      // An interrupted response does not tell us whether SMTP accepted the message.
      setRetryError(true);
    } finally {
      setRetryingEmail(false);
    }
  }
  const editor = React.useRef<HTMLElement>(null);
  const releaseOptions = React.useRef<HTMLDivElement>(null);
  const emailDialog = React.useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (showEmail) emailDialog.current?.showModal();
  }, [showEmail]);

  // Availability form
  const [availDate, setAvailDate] = useState("");
  const [availStart, setAvailStart] = useState("10:00");
  const [availEnd, setAvailEnd] = useState("10:30");
  const [availBlocked, setAvailBlocked] = useState(false);

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      setAvailDate(istDay());
    });
    return () => cancelAnimationFrame(frame);
  }, []);

  const [summaryError, setSummaryError] = useState<string | null>(null);
  const listRequest = React.useRef<AbortController | null>(null);
  const loadCases = useCallback(async () => {
    listRequest.current?.abort();
    const controller = new AbortController();
    listRequest.current = controller;
    const { signal } = controller;
    try {
      const result = await api.listCases(
        {
          search: search || undefined,
          status: statusFilter || undefined,
          review_status: reviewFilter || undefined,
          date: dateFilter || undefined,
        },
        signal,
      );
      if (signal.aborted) return;
      setCases(result.cases);
      setError(null);
    } catch (err) {
      if (!signal.aborted) setError(err instanceof Error ? err.message : "Failed to load cases.");
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, [search, statusFilter, reviewFilter, dateFilter]);

  const loadSummary = useCallback(async () => {
    const results = await Promise.allSettled([
      api.dashboardStats().then((result) => setStats(result.stats)),
      api.listAppointments().then((result) => setAppointments(result.appointments)),
    ]);
    setSummaryError(
      results.some((r) => r.status === "rejected") ? "Some dashboard details could not be updated." : null,
    );
  }, []);

  const loadDashboard = () => Promise.all([loadCases(), loadSummary()]);

  useEffect(() => {
    const timer = window.setTimeout(loadCases, search ? 180 : 0);
    return () => {
      window.clearTimeout(timer);
      listRequest.current?.abort();
    };
  }, [loadCases, search]);

  useEffect(() => {
    const timer = window.setTimeout(loadSummary, 0);
    return () => window.clearTimeout(timer);
  }, [loadSummary]);

  const reviewRequest = React.useRef<AbortController | null>(null);
  useEffect(() => () => reviewRequest.current?.abort(), []);

  const closeWorkspace = () => {
    reviewRequest.current?.abort();
    setActiveCase(null);
    setSelectedCaseId(null);
    setOpeningCaseId(null);
    setLoadingWorkspace(false);
  };

  const openWorkspace = async (item: MriCase) => {
    reviewRequest.current?.abort();
    const controller = new AbortController();
    reviewRequest.current = controller;
    const { signal } = controller;
    const caseId = item.id;
    setActiveCase(item);
    setVisit(null);
    setEditing(false);
    setEmail(null);
    setRetryError(false);
    setReport(null);
    setPrediction(null);
    setHeatmaps([]);
    setAgentRuns([]);
    setAgentLogs([]);
    setSelectedCaseId(caseId);
    setOpeningCaseId(caseId);
    setLoadingWorkspace(true);
    try {
      const detail = await api.getCaseReview(caseId, signal);
      if (signal.aborted) return;
      if (detail.case.id !== caseId) throw new Error("Unexpected case returned. Please try again.");
      setActiveCase(detail.case);
      const rep = detail.report;
      if (rep && rep.case_id !== caseId) throw Error("Report does not match this case.");
      setReport(rep);
      let prediction = detail.prediction;
      if (prediction === undefined) {
        // Compatibility with the original API. Never hold the editor for the agent timeline.
        const predictionRead = api.getCasePredictions(caseId, signal).catch(() => null);
        void api
          .getCaseHeatmaps(caseId, signal)
          .then((result) => {
            if (!signal.aborted) setHeatmaps(result.heatmaps);
          })
          .catch(() => {
            if (!signal.aborted) toast("Heatmaps unavailable.", "error");
          });
        void api
          .getCaseAgents(caseId, signal)
          .then((result) => {
            if (!signal.aborted) {
              setAgentRuns(result.runs);
              setAgentLogs(result.logs);
            }
          })
          .catch(() => {
            if (!signal.aborted) toast("Agent history unavailable.", "error");
          });
        if (rep?.status === "approved") {
          // Approved text is immutable and does not depend on prediction defaults.
          prediction = null;
          void predictionRead.then((result) => {
            if (!signal.aborted) setPrediction(result?.prediction ?? null);
          });
        } else {
          prediction = (await predictionRead)?.prediction ?? null;
          if (signal.aborted) return;
        }
      } else {
        setHeatmaps(detail.heatmaps ?? []);
        setAgentRuns(detail.runs ?? []);
        setAgentLogs(detail.logs ?? []);
      }
      setPrediction(prediction);
      const isNoTumor =
        prediction?.ensemble_class === "notumor" && prediction.models_agree && !prediction.uncertainty_flags.length;
      setScheduleAppt(!isNoTumor);
      const existing = rep?.doctor_report_text?.trim() || "";
      const saved =
        existing &&
        (rep?.ai_draft_text ? existing !== rep.ai_draft_text.trim() : !existing.startsWith("MARSSHOTX AI-ASSISTED"));
      setDoctorReportText(
        saved || rep?.status === "approved"
          ? existing
          : isNoTumor
            ? "I reviewed your brain MRI and did not identify a tumour on this scan."
            : "I reviewed your brain MRI. Please discuss the findings and next steps with your doctor.",
      );
      setClinicalObs(rep?.clinical_observations || "");
      setDoctorRecs(rep?.doctor_recommendations || "");
      setReleaseHeatmaps(Boolean(rep?.release_heatmaps_to_patient));
    } catch (err) {
      if (signal.aborted) return;
      closeWorkspace();
      toast(err instanceof Error ? err.message : "Could not open case workspace.", "error");
    } finally {
      if (!signal.aborted) {
        setOpeningCaseId(null);
        setLoadingWorkspace(false);
      }
    }
  };

  const attachPdf = includePdf;
  const narrative = String(report?.ai_draft_json?.narrative_summary || "").trim();
  function sendApprovedPdf() {
    if (!activeCase) return;
    setConfirmSendPdfOpen(true);
  }
  async function confirmSendApprovedPdf() {
    if (!activeCase) return;
    setConfirmSendPdfOpen(false);
    setApproving(true);
    try {
      const result = await api.sendApprovedPdf(activeCase.id);
      setEmail(result.notification);
      setShowEmail(true);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Email delivery could not be confirmed.", "error");
    } finally {
      setApproving(false);
    }
  }
  const handleSaveDraft = async () => {
    if (!selectedCaseId) return;
    setSavingDraft(true);
    try {
      const res = await api.saveReportDraft(selectedCaseId, {
        doctor_report_text: doctorReportText,
        clinical_observations: clinicalObs || undefined,
        doctor_recommendations: doctorRecs || undefined,
        release_heatmaps_to_patient: releaseHeatmaps,
      });
      setReport(res.report);
      toast("Doctor draft saved.", "success");
      await loadDashboard();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to save draft.", "error");
    } finally {
      setSavingDraft(false);
    }
  };

  const handleApproveAndSubmit = async () => {
    if (!selectedCaseId || approving) return;
    setConfirmApproveOpen(false);
    setApproving(true);
    try {
      if (scheduleAppt) {
        if (!visit) throw Error("Choose a consultation time first.");
        await verifyVisit(visit);
      }
      const res = await api.approveReport(selectedCaseId, {
        doctor_report_text: doctorReportText,
        clinical_observations: clinicalObs || undefined,
        doctor_recommendations: doctorRecs || undefined,
        release_heatmaps_to_patient: releaseHeatmaps,
        schedule_appointment: scheduleAppt,
        attach_pdf: includePdf,
        appointment_date: scheduleAppt ? visit?.day : undefined,
        start_time: scheduleAppt ? visit?.start : undefined,
        end_time: scheduleAppt ? visit?.end : undefined,
      });
      setReport(res.report);
      setEmail(res.notification);
      setShowEmail(Boolean(res.notification));
      await loadDashboard();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Approval failed.", "error");
    } finally {
      setApproving(false);
    }
  };

  const handleSaveAvailability = async (e: React.FormEvent) => {
    e.preventDefault();
    const user = getStoredUser();
    if (!user?.doctor_id) return;
    try {
      await api.setDoctorAvailability(user.doctor_id, {
        available_date: availDate,
        start_time: availStart,
        end_time: availEnd,
        is_blocked: availBlocked,
      });
      toast("Availability updated (Asia/Kolkata).", "success");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update availability.", "error");
    }
  };

  const handleCancelAppointment = async (apptId: string) => {
    try {
      await api.updateAppointment(apptId, { status: "cancelled" });
      toast("Appointment cancelled.", "info");
      await loadDashboard();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to cancel appointment.", "error");
    }
  };

  return (
    <AppShell
      requiredRole="doctor"
      title={tab === "cases" ? "MRI worklist" : "Appointments"}
      subtitle="Review scans, approve reports and manage consultations."
      tabs={[
        { id: "cases", label: "MRI Cases", icon: <Stethoscope className="h-3.5 w-3.5" /> },
        { id: "appointments", label: "Appointments", icon: <Calendar className="h-3.5 w-3.5" /> },
      ]}
      activeTab={tab}
      onTabChange={(id) => setTab(id as "cases" | "appointments")}
    >
      <div className="space-y-6">
        {error && <ErrorBanner message={error} />}
        {summaryError && <ErrorBanner message={summaryError} />}

        {/* KPIs */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {!stats
            ? Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-24" />)
            : [
                { icon: "scan" as const, label: "Today's MRI Cases", val: stats.todays_cases ?? 0 },
                { icon: "waiting" as const, label: "Pending Reviews", val: stats.pending_reviews ?? 0 },
                { icon: "complete" as const, label: "Completed Reviews", val: stats.completed_reviews ?? 0 },
                { icon: "flagged" as const, label: "Flagged Cases", val: stats.flagged_cases ?? 0 },
                { icon: "calendar" as const, label: "Upcoming visits", val: stats.upcoming_appointments ?? 0 },
              ].map((k) => <Metric key={k.label} icon={k.icon} label={k.label} value={k.val} />)}
        </div>

        {tab === "cases" ? (
          <>
            {/* Filters */}
            <Card className="p-4">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
                <div className="relative">
                  <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
                  <Input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search patient or case ID..."
                    className="pl-9"
                  />
                </div>
                <Select
                  aria-label="Processing status"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                >
                  <option value="">All Processing Statuses</option>
                  <option value="awaiting_review">Awaiting Review</option>
                  <option value="approved">Approved</option>
                  <option value="failed">Failed</option>
                </Select>
                <Select
                  aria-label="Review status"
                  value={reviewFilter}
                  onChange={(e) => setReviewFilter(e.target.value)}
                >
                  <option value="">All Review Statuses</option>
                  <option value="pending">Pending</option>
                  <option value="in_review">In Review</option>
                  <option value="approved">Approved</option>
                </Select>
                <Input
                  aria-label="Upload date"
                  type="date"
                  value={dateFilter}
                  onChange={(e) => setDateFilter(e.target.value)}
                />
              </div>
            </Card>
            <Card>
              <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-4">
                <h2 className="font-semibold">Patient cases</h2>
                {!loading && (
                  <span className="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-700">
                    {cases.length}
                  </span>
                )}
                {(search || statusFilter || reviewFilter || dateFilter) && (
                  <Button
                    className="ml-auto"
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setSearch("");
                      setStatusFilter("");
                      setReviewFilter("");
                      setDateFilter("");
                    }}
                  >
                    Clear filters
                  </Button>
                )}
              </div>
              {loading ? (
                <div className="space-y-3">
                  {Array.from({ length: 3 }).map((_, i) => (
                    <Skeleton key={i} className="h-20" />
                  ))}
                </div>
              ) : cases.length === 0 ? (
                <EmptyState
                  icon={<FileText className="h-6 w-6" />}
                  title="No matching MRI cases"
                  description="Cases uploaded by technicians will appear here."
                />
              ) : (
                <div>
                  <div className="case-row hidden bg-slate-50 text-xs font-medium text-slate-600 lg:grid">
                    <span>Patient</span>
                    <span>Case ID</span>
                    <span>Uploaded</span>
                    <span>Processing</span>
                    <span>Review</span>
                    <span />
                  </div>
                  {cases.map((c) => (
                    <div
                      key={c.id}
                      className="case-row flex flex-wrap border-t border-slate-100 text-sm transition-colors hover:bg-blue-50/40 lg:grid"
                    >
                      <div className="flex w-full items-center gap-3">
                        <img
                          src={getAuthorizedAssetUrl(`/api/v1/cases/${c.id}/image?thumbnail=true`)}
                          fetchPriority="low"
                          loading="lazy"
                          decoding="async"
                          alt="MRI preview"
                          className="size-12 shrink-0 rounded-lg bg-slate-950 object-contain"
                          onError={(e) => {
                            e.currentTarget.hidden = true;
                          }}
                        />
                        <div>
                          <strong className="font-semibold">{c.patient_name || "Patient"}</strong>
                          <p className="text-xs text-slate-500">{c.patient_code}</p>
                        </div>
                      </div>
                      <div className="font-mono text-xs">
                        {c.case_code}
                        {c.low_confidence_flag && (
                          <span className="flex items-center gap-1 font-sans text-amber-700">
                            <AlertTriangle size={13} />
                            Flagged
                          </span>
                        )}
                      </div>
                      <span className="text-slate-600">{c.created_at.slice(0, 10)}</span>
                      <div>{c.case_code.startsWith("VISIT-") ? "Visit scan" : <StatusBadge status={c.status} />}</div>
                      <div>
                        {c.case_code.startsWith("VISIT-") ? (
                          "Consultation only"
                        ) : (
                          <StatusBadge status={c.review_status} />
                        )}
                      </div>
                      {c.case_code.startsWith("VISIT-") ? (
                        <a
                          className="font-semibold text-blue-700"
                          target="_blank"
                          rel="noreferrer"
                          href={getAuthorizedAssetUrl(`/api/v1/cases/${c.id}/image`)}
                        >
                          View visit scan
                        </a>
                      ) : (
                        <Button
                          variant={c.review_status === "approved" ? "outline" : "primary"}
                          size="sm"
                          disabled={!!openingCaseId}
                          onClick={() => openWorkspace(c)}
                        >
                          {openingCaseId === c.id ? (
                            <Loader2 className="animate-spin" size={16} />
                          ) : c.review_status === "approved" ? (
                            "View report"
                          ) : (
                            "Review case"
                          )}{" "}
                          <ChevronRight size={15} />
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Card>
            {/* Full-Page Review Workspace (Skeleton or Loaded) */}
            {activeCase && (
              <div className="review fixed inset-0 z-50 flex flex-col overflow-auto bg-[#eff3fa]">
                <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/95 px-3 sm:px-6 py-3.5 backdrop-blur-md">
                  <div className="mx-auto flex w-full items-center justify-between gap-2">
                    <div className="flex items-center gap-3">
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label="Back to cases"
                        disabled={approving || savingDraft}
                        onClick={closeWorkspace}
                      >
                        <ArrowLeft className="h-4 w-4" />
                        <span className="hidden sm:inline">Cases</span>
                      </Button>
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-base font-semibold text-slate-900">
                            {`${activeCase.patient_name || "Patient"} · ${activeCase.case_code}`}
                          </h2>
                          {activeCase && (
                            <StatusBadge status={report?.status === "approved" ? "approved" : activeCase.status} />
                          )}
                        </div>
                        {activeCase && (
                          <p className="text-xs text-slate-500">
                            Patient ID: {activeCase.patient_code}{" "}
                            <span className="hidden sm:inline">
                              &bull; Uploaded {activeCase.created_at.slice(0, 10)}
                            </span>
                          </p>
                        )}
                      </div>
                    </div>
                    <nav
                      aria-label="Workspace views"
                      className="hidden md:flex items-center gap-1 rounded-xl border border-slate-200 bg-slate-100/80 p-1"
                    >
                      {[
                        { id: "workspace", label: "Workspace" },
                        { id: "safety", label: "Model & Safety" },
                        { id: "agents", label: "AI Agents" },
                      ].map((tab) => (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setWsTab(tab.id as "workspace" | "safety" | "agents")}
                          className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
                            wsTab === tab.id
                              ? "bg-blue-600 text-white shadow-sm"
                              : "text-slate-600 hover:bg-white/70 hover:text-slate-900"
                          }`}
                        >
                          {tab.label}
                        </button>
                      ))}
                    </nav>
                    {activeCase && (
                      <Button
                        className="lg:hidden"
                        size="sm"
                        variant="outline"
                        onClick={() => editor.current?.scrollIntoView()}
                      >
                        Report
                      </Button>
                    )}
                    <button
                      aria-label="Close review"
                      disabled={approving || savingDraft}
                      type="button"
                      onClick={closeWorkspace}
                      className="flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-slate-100 cursor-pointer"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </header>

                <div className="min-h-0 grow overflow-y-auto lg:overflow-hidden p-3 lg:p-4">
                  {wsTab === "safety" ? (
                    <div className="mx-auto grid h-full max-w-6xl gap-4 lg:grid-cols-2 lg:overflow-y-auto">
                      <Card className="p-5 text-xs space-y-2.5 h-fit">
                        <h3 className="text-sm font-semibold text-slate-900">Patient &amp; Case Info</h3>
                        <div className="grid grid-cols-2 gap-2.5">
                          <div className="rounded-xl bg-slate-50 p-3">
                            <p className="text-[11px] text-slate-500">Patient</p>
                            <p className="font-semibold text-slate-900">{activeCase.patient_name}</p>
                          </div>
                          <div className="rounded-xl bg-slate-50 p-3">
                            <p className="text-[11px] text-slate-500">Case ID</p>
                            <p className="font-semibold text-slate-900">{activeCase.case_code}</p>
                          </div>
                          <div className="rounded-xl bg-slate-50 p-3">
                            <p className="text-[11px] text-slate-500">Age / Sex</p>
                            <p className="font-semibold text-slate-900">
                              {activeCase.patient_age}y / {activeCase.patient_gender || "N/A"}
                            </p>
                          </div>
                          <div className="rounded-xl bg-slate-50 p-3">
                            <p className="text-[11px] text-slate-500">Upload Date</p>
                            <p className="font-semibold text-slate-900">{activeCase.created_at.slice(0, 10)}</p>
                          </div>
                        </div>
                        {activeCase.clinical_notes && (
                          <div className="rounded-xl bg-slate-50 p-3">
                            <span className="font-medium text-slate-700">Technician Notes:</span>
                            <p className="mt-1 text-slate-600">{activeCase.clinical_notes}</p>
                          </div>
                        )}
                      </Card>
                      {prediction && (
                        <Card className="p-5 text-xs space-y-3 border-amber-200 bg-amber-50/40 h-fit">
                          <div className="flex items-center gap-1.5 font-semibold text-amber-900 text-sm">
                            <ShieldAlert className="h-4 w-4" />
                            Uncertainty &amp; Safety Flags
                          </div>
                          <div className="grid grid-cols-2 gap-2.5">
                            <div className="rounded-xl bg-white p-3 border border-amber-100">
                              <p className="text-[11px] text-slate-500">Calibration</p>
                              <p className="font-semibold uppercase text-slate-900">{prediction.calibration_status}</p>
                            </div>
                            <div className="rounded-xl bg-white p-3 border border-amber-100">
                              <p className="text-[11px] text-slate-500">Models Agree</p>
                              <p className="font-semibold text-slate-900">
                                {prediction.models_agree ? "Yes" : "No (Disagreement)"}
                              </p>
                            </div>
                            <div className="rounded-xl bg-white p-3 border border-amber-100">
                              <p className="text-[11px] text-slate-500">Norm. Entropy</p>
                              <p className="font-semibold text-slate-900">{prediction.normalized_entropy.toFixed(3)}</p>
                            </div>
                            <div className="rounded-xl bg-white p-3 border border-amber-100">
                              <p className="text-[11px] text-slate-500">Top-2 Margin</p>
                              <p className="font-semibold text-slate-900">{prediction.top_two_margin.toFixed(3)}</p>
                            </div>
                          </div>
                          <ul className="list-disc pl-4 space-y-1 text-amber-900">
                            {prediction.uncertainty_flags.map((f) => (
                              <li key={f}>{f.replace(/_/g, " ")}</li>
                            ))}
                          </ul>
                        </Card>
                      )}
                      {prediction && (
                        <div className="lg:col-span-2">
                          <ModelScoreCharts prediction={prediction} />
                        </div>
                      )}
                    </div>
                  ) : wsTab === "agents" ? (
                    <div className="mx-auto max-w-6xl lg:h-full lg:overflow-y-auto">
                      {!loadingWorkspace ? (
                        <AgentTimeline runs={agentRuns} logs={agentLogs} />
                      ) : (
                        <Skeleton className="h-96" />
                      )}
                    </div>
                  ) : (
                  <div className="grid h-full gap-4 lg:grid-cols-[1.15fr_0.9fr_1.05fr]">
                    {/* Column 1: Neuroimaging Viewer Bento Tile */}
                    <section aria-label="Neuroimaging Viewer" className="min-w-0 lg:overflow-y-auto">
                      <MriHeatmapViewer caseId={activeCase.id} heatmaps={heatmaps} />
                    </section>

                    {/* Column 2: Patient Info + Classification Probabilities Bento Stack */}
                    <section aria-label="Patient and probabilities" className="min-w-0 space-y-4 lg:overflow-y-auto">
                      <Card className="p-4 space-y-3 rounded-2xl">
                        <h3 className="text-sm font-semibold text-slate-900">Patient Info &amp; Safety Flags</h3>
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <div className="rounded-xl bg-slate-50 px-3 py-2">
                            <p className="text-[11px] text-slate-500">Patient</p>
                            <p className="font-semibold text-slate-900 truncate">{activeCase.patient_name}</p>
                          </div>
                          <div className="rounded-xl bg-slate-50 px-3 py-2">
                            <p className="text-[11px] text-slate-500">ID</p>
                            <p className="font-semibold text-slate-900 truncate">{activeCase.case_code}</p>
                          </div>
                          <div className="rounded-xl bg-slate-50 px-3 py-2">
                            <p className="text-[11px] text-slate-500">Age / Sex</p>
                            <p className="font-semibold text-slate-900">
                              {activeCase.patient_age}y / {activeCase.patient_gender || "N/A"}
                            </p>
                          </div>
                          <div className="rounded-xl bg-slate-50 px-3 py-2">
                            <p className="text-[11px] text-slate-500">Scan Date</p>
                            <p className="font-semibold text-slate-900">{activeCase.created_at.slice(0, 10)}</p>
                          </div>
                        </div>
                        {prediction && (
                          <div className="flex flex-wrap gap-1.5 text-[11px] font-semibold">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 ${
                                prediction.models_agree
                                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                  : "bg-amber-50 text-amber-800 border border-amber-200"
                              }`}
                            >
                              <CheckCircle2 className="h-3 w-3" />
                              {prediction.models_agree ? "Models Agree" : "Disagreement Flagged"}
                            </span>
                            <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-slate-700">
                              Uncalibrated · Review Required
                            </span>
                          </div>
                        )}
                      </Card>

                      {prediction && (
                        <Card className="p-4 space-y-3 rounded-2xl">
                          <div>
                            <h3 className="text-sm font-semibold text-slate-900">Classification Probabilities</h3>
                            <p className="text-[11px] text-slate-500">
                              Weighted ensemble (0.3 ResNet18 + 0.7 EfficientNet-B0) &middot; Uncalibrated
                            </p>
                          </div>
                          <div className="space-y-3">
                            {Object.entries(prediction.ensemble_scores)
                              .sort((a, b) => b[1] - a[1])
                              .map(([cls, prob], idx) => {
                                const pct = Math.max(0, Math.min(100, prob * 100));
                                const label =
                                  cls === "notumor"
                                    ? "No Tumour"
                                    : cls === "pituitary"
                                    ? "Pituitary Tumour"
                                    : cls.charAt(0).toUpperCase() + cls.slice(1);
                                return (
                                  <div key={cls} className="space-y-1">
                                    <div className="flex items-center justify-between text-xs">
                                      <span className="font-semibold text-slate-800">{label}</span>
                                      <span className="font-semibold text-slate-700">{pct.toFixed(2)}%</span>
                                    </div>
                                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                                      <div
                                        className={`h-full rounded-full ${
                                          idx === 0
                                            ? cls === "notumor"
                                              ? "bg-emerald-500"
                                              : "bg-blue-600"
                                            : "bg-slate-400"
                                        }`}
                                        style={{ width: `${Math.max(pct, 1)}%` }}
                                      />
                                    </div>
                                  </div>
                                );
                              })}
                          </div>
                          <div className="flex items-center justify-between border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
                            <span>Entropy: {prediction.normalized_entropy.toFixed(3)}</span>
                            <span>Top-2 Margin: {prediction.top_two_margin.toFixed(3)}</span>
                          </div>
                        </Card>
                      )}
                    </section>

                    {/* Column 3: Clinical Review & Reporting Bento Tile */}
                    <section
                      ref={editor}
                      aria-label="Report editor"
                      className="scroll-mt-36 min-w-0 rounded-2xl border border-slate-200 bg-white shadow-sm lg:flex lg:min-h-0 lg:flex-col"
                    >
                      <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-4">
                        <FileText size={20} className="text-blue-600" />
                        <h3 className="mr-auto text-lg font-semibold">MRI report</h3>
                        {!loadingWorkspace && <StatusBadge status={report?.status || "draft"} />}
                      </div>
                      {loadingWorkspace ? (
                        <div className="space-y-4 overflow-auto p-5" role="status">
                          <p className="flex items-center gap-2 text-sm text-slate-600">
                            <Loader2 className="animate-spin" size={16} />{" "}
                            {report ? "Loading model results..." : "Loading report..."}
                            <Elapsed />
                          </p>
                          <Skeleton className="h-36" />
                          <Skeleton className="h-24" />
                        </div>
                      ) : (
                        <>
                          <div className="space-y-4 p-5 lg:grow lg:overflow-y-auto">
                            <section className="space-y-3 rounded-2xl border border-blue-100 bg-blue-50/50 p-4">
                              <div className="flex flex-wrap justify-between gap-2">
                                <h4 className="font-semibold text-blue-950">AI summary</h4>
                                <span className="text-xs font-medium text-blue-700">For doctor review only</span>
                              </div>
                              <p className="whitespace-pre-wrap wrap-anywhere text-sm leading-relaxed text-slate-800">
                                {(() => {
                                  const rawText =
                                    narrative ||
                                    report?.ai_draft_text ||
                                    (report
                                      ? "No AI draft was saved for this case."
                                      : "Waiting for the MRI analysis to finish.");
                                  const parts = rawText.split(
                                    /(No Tumour|no tumour|notumor|Pituitary Tumour|Pituitary|Glioma|Meningioma|disagreement|mandatory doctor review|review required|uncalibrated|ResNet-?18|EfficientNet-B0|ensemble|\b\d+(?:\.\d+)?%?)/gi,
                                  );
                                  return parts.map((part, idx) => {
                                    const lower = part.toLowerCase();
                                    if (["no tumour", "notumor"].includes(lower)) {
                                      return (
                                        <mark
                                          key={idx}
                                          className="rounded-md bg-emerald-100 px-1.5 py-0.5 font-semibold text-emerald-900"
                                        >
                                          {part}
                                        </mark>
                                      );
                                    }
                                    if (["glioma", "meningioma", "pituitary", "pituitary tumour", "disagreement"].includes(lower)) {
                                      return (
                                        <mark
                                          key={idx}
                                          className="rounded-md bg-rose-100 px-1.5 py-0.5 font-semibold text-rose-900"
                                        >
                                          {part}
                                        </mark>
                                      );
                                    }
                                    if (["uncalibrated", "mandatory doctor review", "review required"].includes(lower)) {
                                      return (
                                        <mark
                                          key={idx}
                                          className="rounded-md bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-900"
                                        >
                                          {part}
                                        </mark>
                                      );
                                    }
                                    if (["resnet-18", "resnet18", "efficientnet-b0", "ensemble"].includes(lower)) {
                                      return (
                                        <strong key={idx} className="font-semibold text-blue-900">
                                          {part}
                                        </strong>
                                      );
                                    }
                                    if (/^\d+(?:\.\d+)?%?$/.test(part) && (part.includes(".") || part.includes("%"))) {
                                      return (
                                        <span
                                          key={idx}
                                          className="rounded bg-white px-1 py-0.5 font-mono text-[13px] font-semibold text-slate-900 ring-1 ring-blue-100"
                                        >
                                          {part}
                                        </span>
                                      );
                                    }
                                    return <span key={idx}>{part}</span>;
                                  });
                                })()}
                              </p>
                              {report?.ai_draft_text && narrative && (
                                <details className="rounded-xl border border-blue-100 bg-white p-3 text-sm">
                                  <summary className="cursor-pointer font-semibold text-blue-800">
                                    Full AI draft
                                  </summary>
                                  <p className="mt-3 whitespace-pre-wrap wrap-anywhere leading-relaxed">
                                    {report.ai_draft_text}
                                  </p>
                                </details>
                              )}
                              {report &&
                                report.status !== "approved" &&
                                report.status !== "ai_incomplete" &&
                                narrative && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => {
                                      setDoctorReportText((text) =>
                                        text.trim() ? text.trim() + "\n\n" + narrative : narrative,
                                      );
                                      setEditing(true);
                                    }}
                                    disabled={doctorReportText.includes(narrative) || approving || savingDraft}
                                  >
                                    Add summary to patient report
                                  </Button>
                                )}
                              {!report && (
                                <Button size="sm" variant="outline" onClick={() => openWorkspace(activeCase)}>
                                  Refresh analysis
                                </Button>
                              )}
                            </section>
                            {/* Highlight Strip */}
                            {prediction && (
                              <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-blue-100 bg-blue-50/60 p-3 text-xs">
                                <span className="rounded-full bg-blue-600 px-3 py-1 font-semibold text-white">
                                  Ensemble: {CLASS_LABELS[prediction.ensemble_class] || prediction.ensemble_class}
                                </span>
                                <span className="rounded-full border border-blue-200 bg-white px-3 py-1 font-medium text-slate-700">
                                  {prediction.models_agree ? "Models Agree" : "Model Disagreement Flagged"}
                                </span>
                                <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 font-medium text-amber-800">
                                  Uncalibrated Scores · Doctor Review Required
                                </span>
                              </div>
                            )}

                            {report?.status === "ai_incomplete" && (
                              <p className="rounded-lg bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
                                The AI writer did not finish the draft. Review the images and check the suggested text
                                before approval.
                              </p>
                            )}
                            <div className="space-y-3 rounded-xl border border-slate-200 p-4">
                              <div className="flex items-center justify-between gap-2">
                                <h4 className="text-sm font-semibold">Patient report</h4>
                                {report?.status !== "approved" && (
                                  <Button variant="outline" size="sm" onClick={() => setEditing((v) => !v)}>
                                    {editing ? "Preview report" : "Edit report"}
                                  </Button>
                                )}
                              </div>
                              {editing && report?.status !== "approved" ? (
                                <>
                                  <Textarea
                                    aria-label="Patient report"
                                    rows={5}
                                    value={doctorReportText}
                                    onChange={(e) => setDoctorReportText(e.target.value)}
                                    disabled={savingDraft || approving}
                                  />
                                  <div className="grid gap-3 2xl:grid-cols-2">
                                    <div>
                                      <label className="mb-1 block text-xs font-medium">Clinical Observations</label>
                                      <Textarea
                                        rows={3}
                                        aria-label="Clinical observations"
                                        value={clinicalObs}
                                        onChange={(e) => setClinicalObs(e.target.value)}
                                        disabled={savingDraft || approving}
                                      />
                                    </div>
                                    <div>
                                      <label className="mb-1 block text-xs font-medium">Doctor Recommendations</label>
                                      <Textarea
                                        rows={3}
                                        aria-label="Recommendations"
                                        value={doctorRecs}
                                        onChange={(e) => setDoctorRecs(e.target.value)}
                                        disabled={savingDraft || approving}
                                      />
                                    </div>
                                  </div>
                                  <label className="flex items-center gap-2 text-xs">
                                    <input
                                      type="checkbox"
                                      checked={releaseHeatmaps}
                                      onChange={(e) => setReleaseHeatmaps(e.target.checked)}
                                      disabled={savingDraft || approving}
                                      className="accent-blue-600"
                                    />
                                    Explicitly release Grad-CAM attention images to patient portal
                                  </label>
                                </>
                              ) : (
                                <div className="space-y-2 whitespace-pre-wrap text-sm leading-relaxed wrap-anywhere">
                                  <p>{doctorReportText}</p>
                                  {clinicalObs && (
                                    <p>
                                      <strong>Observations</strong> {clinicalObs}
                                    </p>
                                  )}
                                  {doctorRecs && (
                                    <p>
                                      <strong>Recommendations</strong> {doctorRecs}
                                    </p>
                                  )}
                                  {releaseHeatmaps && <p className="text-xs">Attention maps included</p>}
                                </div>
                              )}
                            </div>
                            {report?.status !== "approved" && (
                              <div ref={releaseOptions} className="space-y-3">
                                <h4 className="font-semibold text-sm">How should we notify the patient?</h4>
                                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                                  {[
                                    {
                                      key: "report_only",
                                      title: "Report only",
                                      desc: "Attach PDF + MRI scan",
                                      book: false,
                                      pdf: true,
                                      icon: <Mail size={19} />,
                                    },
                                    {
                                      key: "visit_only",
                                      title: "Visit only",
                                      desc: "Date, time & doctor only",
                                      book: true,
                                      pdf: false,
                                      icon: <Calendar size={19} />,
                                    },
                                    {
                                      key: "report_and_visit",
                                      title: "Report + visit",
                                      desc: "Attach PDF + schedule visit",
                                      book: true,
                                      pdf: true,
                                      icon: <CheckCircle2 size={19} />,
                                    },
                                  ].map((opt) => {
                                    const active = scheduleAppt === opt.book && includePdf === opt.pdf;
                                    return (
                                      <button
                                        type="button"
                                        key={opt.key}
                                        aria-pressed={active}
                                        onClick={() => {
                                          setScheduleAppt(opt.book);
                                          setIncludePdf(opt.pdf);
                                          setVisit(null);
                                        }}
                                        className="rounded-xl border border-slate-200 p-3 text-left text-sm font-semibold transition cursor-pointer aria-pressed:bg-blue-50 aria-pressed:border-blue-500 aria-pressed:text-blue-800 hover:border-blue-300"
                                      >
                                        {opt.icon}
                                        <span className="mt-2 block">{opt.title}</span>
                                        <span className="mt-1 block text-xs font-normal text-slate-600">
                                          {opt.desc}
                                        </span>
                                      </button>
                                    );
                                  })}
                                </div>
                                {scheduleAppt && (
                                  <VisitCalendar key={activeCase.id} visit={visit} onSelect={setVisit} />
                                )}
                                <div className="rounded-xl border border-slate-200 text-sm">
                                  <div className="flex items-center gap-2 rounded-t-xl bg-slate-900 px-4 py-2.5 text-xs font-medium text-white">
                                    <Mail size={15} />
                                    Patient email preview
                                  </div>
                                  <div className="space-y-2 p-4">
                                    <p className="font-semibold">
                                      {scheduleAppt ? "Appointment confirmed" : "Your MRI report is ready"}
                                    </p>
                                    <p>
                                      Hello {activeCase.patient_name || "there"},{" "}
                                      {scheduleAppt && includePdf
                                        ? "your doctor has approved your MRI report and scheduled your consultation. The PDF is attached."
                                        : scheduleAppt
                                          ? "your consultation appointment details are below (no PDF attached)."
                                          : "your doctor has approved your MRI report. The PDF is attached."}
                                    </p>
                                    <p className="font-medium">
                                      {getStoredUser()?.full_name} · {activeCase.case_code}
                                    </p>
                                    {scheduleAppt ? (
                                      <>
                                        <p className="font-semibold text-blue-700">{visitLabel}</p>
                                        <p>{activeCase.doctor_location || "Contact the clinic for directions"}</p>
                                        {visit && (
                                          <p>
                                            Please save this appointment in your calendar and visit at the confirmed
                                            time.
                                          </p>
                                        )}
                                      </>
                                    ) : (
                                      <p>No appointment was booked with this report.</p>
                                    )}
                                    <p className="border-t border-slate-100 pt-2 text-xs text-slate-500">
                                      {attachPdf
                                        ? "PDF attachment: CareSync-MRI.pdf"
                                        : "No PDF attached. Findings stay in CareSync Assistant."}
                                    </p>
                                  </div>
                                </div>
                              </div>
                            )}
                          </div>
                          {report?.status !== "approved" ? (
                            <div className="sticky bottom-0 flex flex-wrap items-center justify-end gap-2 border-t border-slate-200 bg-white p-4 rounded-b-2xl">
                              <button
                                className="mr-auto flex items-center gap-2 text-left text-xs font-medium text-blue-700 hover:underline"
                                onClick={() => releaseOptions.current?.scrollIntoView({ block: "nearest" })}
                              >
                                <Calendar size={15} />
                                {scheduleAppt ? visitLabel : "Report only"}
                              </button>
                              {editing && (
                                <Button variant="outline" disabled={savingDraft || approving} onClick={handleSaveDraft}>
                                  {savingDraft ? "Saving..." : "Save Draft"}
                                </Button>
                              )}
                              <Button
                                disabled={
                                  approving ||
                                  savingDraft ||
                                  !report ||
                                  doctorReportText.trim().length < 10 ||
                                  (scheduleAppt && !visit)
                                }
                                onClick={() => setConfirmApproveOpen(true)}
                              >
                                <CheckCircle2 className="h-4 w-4" />
                                {approving
                                  ? "Approving..."
                                  : scheduleAppt
                                    ? "Approve & Schedule"
                                    : "Approve & Send Report"}
                              </Button>
                            </div>
                          ) : (
                            <div className="rounded-b-2xl bg-emerald-50 p-4 text-sm text-emerald-900">
                              Approved {report.approved_at?.slice(0, 19).replace("T", " ")} UTC
                              {prediction?.ensemble_class === "notumor" && report.pdf_storage_path && (
                                <Button className="ml-2" size="sm" disabled={approving} onClick={sendApprovedPdf}>
                                  {approving ? "Sending..." : "Email approved PDF"}
                                </Button>
                              )}
                              {email && (
                                <Button className="ml-2" variant="outline" size="sm" onClick={() => setShowEmail(true)}>
                                  <Mail size={15} />
                                  Email · {email.status}
                                </Button>
                              )}
                            </div>
                          )}
                        </>
                      )}
                    </section>
                  </div>
                  )}
                </div>
              </div>
            )}
          </>
        ) : (
          /* Appointments & Availability Tab */
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="p-6">
              <h3 className="text-base font-semibold">Manage Availability (Asia/Kolkata)</h3>
              <form onSubmit={handleSaveAvailability} className="mt-4 space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium">Date</label>
                  <Input type="date" min={istDay()} value={availDate} onChange={(e) => setAvailDate(e.target.value)} />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Start</label>
                    <Input type="time" value={availStart} onChange={(e) => setAvailStart(e.target.value)} />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">End</label>
                    <Input type="time" value={availEnd} onChange={(e) => setAvailEnd(e.target.value)} />
                  </div>
                </div>
                <label className="flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={availBlocked} onChange={(e) => setAvailBlocked(e.target.checked)} />
                  Block this slot (unavailable)
                </label>
                <Button type="submit" className="w-full">
                  Save Slot
                </Button>
              </form>
            </Card>

            <Card className="p-6 lg:col-span-2">
              <h3 className="text-base font-semibold">Scheduled Consultations</h3>
              {appointments.length === 0 ? (
                <div className="mt-4">
                  <EmptyState
                    icon={<Calendar className="h-6 w-6" />}
                    title="No appointments scheduled"
                    description="Visits appear here after you confirm a consultation."
                  />
                </div>
              ) : (
                <div className="mt-4 divide-y divide-slate-200 dark:divide-slate-800">
                  {appointments.map((a) => (
                    <div key={a.id} className="flex items-center justify-between py-3 text-xs">
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-semibold">{a.patient_name}</span>
                          <StatusBadge status={a.status} />
                        </div>
                        <p className="mt-1 text-slate-500">
                          {dayLabel(a.appointment_date)} &bull; {timeLabel(a.start_time)} – {timeLabel(a.end_time)} IST
                          &bull; Case {a.case_code}
                          {a.case_code?.startsWith("VISIT-") && (
                            <a
                              className="ml-2 font-semibold text-blue-700"
                              target="_blank"
                              rel="noreferrer"
                              href={getAuthorizedAssetUrl(`/api/v1/cases/${a.case_id}/image`)}
                            >
                              View visit scan
                            </a>
                          )}
                        </p>
                      </div>
                      {a.status === "scheduled" && (
                        <Button variant="outline" size="sm" onClick={() => handleCancelAppointment(a.id)}>
                          Cancel
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        )}
      </div>

      <dialog
        ref={emailDialog}
        aria-label="Patient email"
        onCancel={(event) => {
          if (retryingEmail) event.preventDefault();
        }}
        onClose={() => setShowEmail(false)}
        className="m-auto w-[min(92vw,480px)] rounded-2xl p-6 text-slate-900 shadow-xl backdrop:bg-slate-950/45"
      >
        {email && (
          <>
            <div className="flex items-center gap-3">
              <Mail className="text-blue-600" />
              <h2 className="mr-auto text-lg font-semibold">Patient email</h2>
              <StatusBadge status={email.status} />
            </div>
            <dl className="my-5 grid grid-cols-[auto_1fr] gap-3 border-y border-slate-200 py-4 text-sm wrap-anywhere">
              <dt className="text-slate-500">To</dt>
              <dd>{email.recipient_email}</dd>
              <dt className="text-slate-500">Subject</dt>
              <dd>{email.subject}</dd>
            </dl>
            <p role="status" className="text-sm">
              Report approved.{" "}
              {
                {
                  sent: "The notification was sent.",
                  pending: "The notification is pending.",
                  failed: "The email failed to send.",
                  preview: "Preview only. No email was sent.",
                }[email.status]
              }
            </p>
            {retryError && (
              <p role="alert" className="mt-3 text-sm text-amber-800">
                We could not confirm the retry. Check the sender’s Sent folder before sending again.
              </p>
            )}
            <div className="mt-6 flex flex-wrap justify-end gap-2">
              {email.status === "failed" && !retryError && (
                <Button disabled={retryingEmail} onClick={retryFailedEmail}>
                  <Mail size={16} /> {retryingEmail ? "Sending…" : "Retry email"}
                </Button>
              )}
              <Button variant="outline" disabled={retryingEmail} onClick={() => emailDialog.current?.close()}>
                Done
              </Button>
            </div>
          </>
        )}
      </dialog>
      <ConfirmDialog
        open={confirmApproveOpen}
        title={scheduleAppt ? "Approve Report & Schedule Consultation" : "Approve & Send MRI Report"}
        description={
          attachPdf
            ? `Confirm you reviewed the scan and found no tumour. Email the approved PDF to ${activeCase?.patient_email || activeCase?.patient_name || "the patient"} without an appointment?`
            : `Publish the reviewed report for ${activeCase?.patient_name || activeCase?.case_code} and send a neutral email${scheduleAppt ? " confirming " + visitLabel : " without an appointment"}? Findings will be available in the portal.`
        }
        confirmLabel={attachPdf ? "Confirm & send PDF" : scheduleAppt ? "Approve & Schedule" : "Approve & Send Report"}
        onConfirm={handleApproveAndSubmit}
        onCancel={() => setConfirmApproveOpen(false)}
      />
      <ConfirmDialog
        open={confirmSendPdfOpen}
        title="Send Approved MRI Report (PDF)"
        description={`Confirm that the approved report shows no tumour and email the official PDF report to ${activeCase?.patient_email || activeCase?.patient_name || "the patient"}. Scheduled visits are excluded.`}
        confirmLabel="Confirm & Send PDF"
        onConfirm={confirmSendApprovedPdf}
        onCancel={() => setConfirmSendPdfOpen(false)}
      />
    </AppShell>
  );
}
