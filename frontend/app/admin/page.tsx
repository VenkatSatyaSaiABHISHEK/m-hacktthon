"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Cpu,
  Database,
  KeyRound,
  Mail,
  RefreshCw,
  Server,
  ShieldCheck,
  Stethoscope,
  UserPlus,
  Users,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Metric, Button, Card, ErrorBanner, Input, Skeleton, StatusBadge, cn, useToast } from "@/components/ui";
import { api } from "@/lib/api";
import { CLASS_LABELS, type StaffMember, type SuperAdminOverview, type SystemHealthResponse } from "@/types";

type AdminTab = "overview" | "doctors" | "staff" | "health";

export default function SuperAdminPortalPage() {
  const { toast } = useToast();
  const [tab, setTab] = useState<AdminTab>("overview");
  const [overview, setOverview] = useState<SuperAdminOverview | null>(null);
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add Doctor Form
  const [docName, setDocName] = useState("");
  const [docRoom, setDocRoom] = useState("");
  const [docSpec, setDocSpec] = useState("Consultant Neuroradiologist");
  const [docEmail, setDocEmail] = useState("");
  const [docPin, setDocPin] = useState("");
  const [docMriTeamId, setDocMriTeamId] = useState("");
  const [creatingDoc, setCreatingDoc] = useState(false);

  // MRI Team Entity Form (Email + 6-Digit PIN only)
  const [teamEmail, setTeamEmail] = useState("");
  const [teamPin, setTeamPin] = useState("");
  const [savingTeam, setSavingTeam] = useState(false);

  // Inline PIN Reset & Edit User
  const [resetTargetId, setResetTargetId] = useState<string | null>(null);
  const [resetPinVal, setResetPinVal] = useState("");
  const [editTargetId, setEditTargetId] = useState<string | null>(null);
  const [editNameVal, setEditNameVal] = useState("");
  const [editSpecVal, setEditSpecVal] = useState("");
  const [editRoomVal, setEditRoomVal] = useState("");

  const [healthError, setHealthError] = useState<string | null>(null);
  const [healthVersion, setHealthVersion] = useState(0);
  const healthVisible = tab === "health";
  useEffect(() => {
    if (!healthVisible) return;
    let current = true;
    api.adminSystemHealth().then(
      result => {
        if (current) {
          setHealth(result);
          setHealthError(null);
        }
      },
      err => {
        if (current) setHealthError(err instanceof Error ? err.message : "Health check failed.");
      }
    );
    return () => { current = false; };
  }, [healthVisible, healthVersion]);

  const [staffError, setStaffError] = useState<string | null>(null);
  const loadAll = useCallback(async () => {
    const overviewRequest = api.adminOverview().then(
      data => {
        setOverview(data);
        setError(null);
      },
      err => setError(err instanceof Error ? err.message : "Failed to load dashboard.")
    ).finally(() => setLoading(false));

    const staffRequest = api.adminListStaff().then(
      ({ staff }) => {
        setStaff(staff);
        setStaffError(null);
        const team = staff.find(member => member.role === "technician");
        if (team) setDocMriTeamId(current => current || team.id);
      },
      err => setStaffError(err instanceof Error ? err.message : "Failed to load staff.")
    );
    await Promise.all([overviewRequest, staffRequest]);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(loadAll, 0);
    return () => window.clearTimeout(timer);
  }, [loadAll]);

  const handleCreateDoctor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(docPin)) {
      toast("Doctor PIN must be exactly 6 digits.", "error");
      return;
    }
    setCreatingDoc(true);
    try {
      await api.adminCreateDoctor({
        full_name: docName,
        email: docEmail,
        pin: docPin,
        mri_team_id: docMriTeamId || undefined,
        specialization: docSpec,
        consultation_location: docRoom.trim() ? `Room ${docRoom.trim()}` : "Room 101",
      });
      toast("Doctor account created with 6-digit PIN.", "success");
      setDocName("");
      setDocRoom("");
      setDocEmail("");
      setDocPin("");
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to create doctor.", "error");
    } finally {
      setCreatingDoc(false);
    }
  };

  const handleSaveMriTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(teamPin)) {
      toast("MRI Team PIN must be exactly 6 digits.", "error");
      return;
    }
    setSavingTeam(true);
    try {
      const res = await api.adminUpsertMriTeam({
        team_name: "MRI Team",
        email: teamEmail,
        pin: teamPin,
      });
      toast(
        res.updated ? "MRI Team 6-digit PIN updated." : "MRI Team credentials created.",
        "success"
      );
      setTeamEmail("");
      setTeamPin("");
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to save MRI Team.", "error");
    } finally {
      setSavingTeam(false);
    }
  };

  const handleResetUserPin = async (profileId: string) => {
    if (!/^\d{6}$/.test(resetPinVal)) {
      toast("New PIN must be exactly 6 digits.", "error");
      return;
    }
    try {
      const res = await api.adminResetUserPin(profileId, resetPinVal);
      toast(res.message, "success");
      setResetTargetId(null);
      setResetPinVal("");
    } catch (err) {
      toast(err instanceof Error ? err.message : "PIN reset failed.", "error");
    }
  };

  const handleSaveUserEdit = async (profileId: string, isDoctor: boolean) => {
    if (!editNameVal.trim()) {
      toast("Name cannot be empty.", "error");
      return;
    }
    try {
      await api.adminUpdateUser(profileId, {
        full_name: editNameVal.trim(),
        specialization: isDoctor ? editSpecVal.trim() || undefined : undefined,
        consultation_location: isDoctor ? editRoomVal.trim() || undefined : undefined,
      });
      toast("Updated successfully.", "success");
      setEditTargetId(null);
      await loadAll();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Update failed.", "error");
    }
  };

  return (
    <AppShell
      requiredRole="super_admin"
      title="Operations Overview"
      subtitle="Hospital-wide MRI workflow, doctor availability, staff PIN management, and live diagnostics"
      tabs={[
        { id: "overview", label: "Overview", icon: <Activity className="h-3.5 w-3.5" /> },
        { id: "doctors", label: "Doctors", icon: <Stethoscope className="h-3.5 w-3.5" /> },
        { id: "staff", label: "MRI Team", icon: <Users className="h-3.5 w-3.5" /> },
        { id: "health", label: "System Health", icon: <Server className="h-3.5 w-3.5" /> },
      ]}
      activeTab={tab}
      onTabChange={(id) => setTab(id as AdminTab)}
      headerActions={
        <Button variant="outline" size="sm" className="rounded-full" onClick={healthVisible ? () => setHealthVersion(v => v + 1) : loadAll}>
          <RefreshCw className="h-3.5 w-3.5 text-blue-600" />
          Refresh
        </Button>
      }
    >
      <div className="space-y-6">
        {error && <ErrorBanner message={error} />}
        {staffError && <ErrorBanner message={staffError} />}

        {tab === "overview" && (
          <div className="space-y-6">
            {/* Primary KPIs */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {loading || !overview ? (
                Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-28" />)
              ) : (
                [
                  {
                    icon: "scan" as const, label: "MRI Scans Done",
                    value: overview.total_mri_scans,
                    sub: `${overview.mri_scans_today} added today (${overview.today_ist})`,
                  },
                  {
                    icon: "doctor" as const, label: "Doctors Free Today",
                    value: `${overview.doctors_free_today} / ${overview.total_doctors}`,
                    sub: "Available for consultations",
                  },
                  {
                    icon: "people" as const, label: "Patients Registered",
                    value: overview.total_patients,
                    sub: `${overview.patients_today} admitted today`,
                  },
                  {
                    icon: "processing" as const, label: "MRI Team Staff",
                    value: overview.total_technicians,
                    sub: "Active technicians",
                  },
                  {
                    icon: "mail" as const, label: "Emails Processed",
                    value: overview.emails_total,
                    sub: `${overview.emails_sent} sent · ${overview.emails_preview} preview · ${overview.emails_failed} failed`,
                  },
                ].map(k => <Metric key={k.label} icon={k.icon} label={k.label} value={k.value} detail={k.sub} />))}
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              {/* Doctors Free to Treat */}
              <Card className="border-sky-100 p-5">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-base font-semibold text-slate-900">Doctor Availability Today</h2>
                  <span className="rounded-full bg-sky-50 px-2.5 py-1 text-[11px] font-medium text-sky-700">
                    IST ({overview?.today_ist})
                  </span>
                </div>
                <div className="space-y-2.5">
                  {overview?.doctors_status.map((d) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between rounded-lg border border-sky-100 bg-sky-50/40 px-3.5 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">{d.full_name}</p>
                        <p className="text-slate-500">{d.specialization}</p>
                      </div>
                      <div className="text-right">
                        <span
                          className={cn(
                            "inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold",
                            d.is_free_today
                              ? "bg-sky-100 text-sky-800"
                              : "bg-amber-100 text-amber-800"
                          )}
                        >
                          {d.is_free_today ? "Free to Treat" : "Fully Booked"}
                        </span>
                        <p className="mt-1 text-[11px] text-slate-500">{d.booked_today} booked today</p>
                      </div>
                    </div>
                  ))}
                </div>
              </Card>

              {/* Case Breakdown & System Quick Check */}
              <Card className="border-sky-100 p-5 space-y-5">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">MRI Case Breakdown</h2>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    {Object.entries(overview?.cases_by_status || {}).map(([st, count]) => (
                      <div key={st} className="flex items-center justify-between rounded-lg bg-sky-50/60 px-3 py-2">
                        <span className="capitalize text-slate-700">{st.replace(/_/g, " ")}</span>
                        <span className="font-bold text-sky-700">{count}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {Object.keys(overview?.cases_by_class || {}).length > 0 && (
                  <div>
                    <h3 className="text-xs font-semibold text-slate-500 uppercase">AI Ensemble Classifications (Uncalibrated)</h3>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
                      {Object.entries(overview?.cases_by_class || {}).map(([cls, count]) => (
                        <div key={cls} className="flex items-center justify-between rounded-lg border border-sky-100 px-3 py-2">
                          <span>{CLASS_LABELS[cls] || cls}</span>
                          <span className="font-bold text-slate-900">{count}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </Card>
            </div>
          </div>
        )}

        {tab === "doctors" && (
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Add Doctor Form */}
            <Card className="border-sky-100 p-6 lg:col-span-5">
              <div className="mb-4 flex items-center gap-2">
                <UserPlus className="h-5 w-5 text-sky-600" />
                <h2 className="text-base font-semibold text-slate-900">Add New Doctor (Email + 6-Digit PIN)</h2>
              </div>
              <form onSubmit={handleCreateDoctor} className="space-y-3">
                <div>
                  <label className="mb-1 block text-xs font-medium">Doctor Name *</label>
                  <Input required value={docName} onChange={(e) => setDocName(e.target.value)} placeholder="Dr. Ananya Rao" />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Room Number *</label>
                    <Input required value={docRoom} onChange={(e) => setDocRoom(e.target.value)} placeholder="204" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">Specialization *</label>
                    <Input required value={docSpec} onChange={(e) => setDocSpec(e.target.value)} placeholder="Neuroradiologist" />
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium">Email *</label>
                    <Input required type="email" value={docEmail} onChange={(e) => setDocEmail(e.target.value)} placeholder="doctor@hospital.org" />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium">6-Digit PIN *</label>
                    <Input
                      required
                      inputMode="numeric"
                      maxLength={6}
                      value={docPin}
                      onChange={(e) => setDocPin(e.target.value.replace(/\D/g, "").slice(0, 6))}
                      placeholder="123456"
                      className="font-mono tracking-widest"
                    />
                  </div>
                </div>
                <Button type="submit" disabled={creatingDoc} className="w-full">
                  {creatingDoc ? "Creating Doctor..." : "Create Doctor Account"}
                </Button>
              </form>
            </Card>

            {/* Doctors Directory */}
            <Card className="border-sky-100 p-6 lg:col-span-7">
              <h2 className="mb-4 text-base font-semibold text-slate-900">
                Provisioned Doctors ({overview?.total_doctors ?? 0})
              </h2>
              <div className="divide-y divide-sky-100">
                {overview?.doctors_status.map((d) => (
                  <div key={d.id} className="py-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-slate-900">{d.full_name}</p>
                        <p className="text-slate-500">
                          {d.email} &bull; {d.specialization}
                          {d.consultation_location ? ` · ${d.consultation_location}` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-[11px] font-medium",
                            d.is_free_today ? "bg-sky-100 text-sky-800" : "bg-amber-100 text-amber-800"
                          )}
                        >
                          {d.is_free_today ? "Free Today" : "Busy"}
                        </span>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setEditTargetId(d.profile_id);
                            setEditNameVal(d.full_name);
                            setEditSpecVal(d.specialization || "");
                            setEditRoomVal(d.consultation_location || "");
                            setResetTargetId(null);
                          }}
                        >
                          Edit
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setResetTargetId(d.profile_id);
                            setResetPinVal("");
                            setEditTargetId(null);
                          }}
                        >
                          <KeyRound className="h-3.5 w-3.5" />
                          Reset PIN
                        </Button>
                      </div>
                    </div>
                    {editTargetId === d.profile_id && (
                      <div className="mt-2 grid gap-2 rounded-xl bg-blue-50/70 p-3 sm:grid-cols-3">
                        <Input
                          value={editNameVal}
                          onChange={(e) => setEditNameVal(e.target.value)}
                          placeholder="Doctor Name"
                        />
                        <Input
                          value={editSpecVal}
                          onChange={(e) => setEditSpecVal(e.target.value)}
                          placeholder="Specialization"
                        />
                        <Input
                          value={editRoomVal}
                          onChange={(e) => setEditRoomVal(e.target.value)}
                          placeholder="Room Number"
                        />
                        <div className="flex gap-2 sm:col-span-3">
                          <Button size="sm" onClick={() => handleSaveUserEdit(d.profile_id, true)}>
                            Save Changes
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => setEditTargetId(null)}>
                            Cancel
                          </Button>
                        </div>
                      </div>
                    )}
                    {resetTargetId === d.profile_id && (
                      <div className="mt-2 flex items-center gap-2 rounded-lg bg-sky-50 p-2.5">
                        <Input
                          inputMode="numeric"
                          maxLength={6}
                          value={resetPinVal}
                          onChange={(e) => setResetPinVal(e.target.value.replace(/\D/g, "").slice(0, 6))}
                          placeholder="New 6-digit PIN"
                          className="max-w-40 font-mono"
                        />
                        <Button size="sm" className="bg-sky-600 hover:bg-sky-700" onClick={() => handleResetUserPin(d.profile_id)}>
                          Save PIN
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => setResetTargetId(null)}>
                          Cancel
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}

        {tab === "staff" && (
          <div className="grid gap-6 lg:grid-cols-12">
            <Card className="p-6 lg:col-span-5">
              <h2 className="mb-1 text-base font-semibold text-slate-900">MRI Team Credentials</h2>
              <p className="mb-4 text-xs text-slate-500">
                Single shared Email &amp; 6-digit PIN for the MRI Team. Super Admin accounts can only be created from the database.
              </p>
              <form onSubmit={handleSaveMriTeam} className="space-y-4">
                <div>
                  <label className="mb-1 block text-xs font-medium">MRI Team Email *</label>
                  <Input required type="email" value={teamEmail} onChange={(e) => setTeamEmail(e.target.value)} placeholder="mri.team@hospital.org" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">6-Digit PIN *</label>
                  <Input
                    required
                    inputMode="numeric"
                    maxLength={6}
                    value={teamPin}
                    onChange={(e) => setTeamPin(e.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="112233"
                    className="font-mono tracking-widest"
                  />
                </div>
                <Button type="submit" disabled={savingTeam} className="w-full">
                  {savingTeam ? "Saving..." : "Save MRI Team Credentials"}
                </Button>
              </form>
            </Card>

            <Card className="p-6 lg:col-span-7">
              <h2 className="mb-4 text-base font-semibold text-slate-900">MRI Team Account</h2>
              <div className="divide-y divide-slate-100">
                {staff
                  .filter((member) => member.role === "technician")
                  .map((member) => (
                    <div key={member.id} className="py-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-slate-900">{member.full_name}</p>
                          <p className="text-slate-500">{member.email}</p>
                        </div>
                        <div className="flex items-center gap-2">
                          <StatusBadge status="MRI Team" />
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              setEditTargetId(member.id);
                              setEditNameVal(member.full_name);
                              setResetTargetId(null);
                            }}
                          >
                            Edit Name
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              setResetTargetId(member.id);
                              setResetPinVal("");
                              setEditTargetId(null);
                            }}
                          >
                            <KeyRound className="h-3.5 w-3.5" />
                            Reset PIN
                          </Button>
                        </div>
                      </div>
                      {editTargetId === member.id && (
                        <div className="mt-2 flex items-center gap-2 rounded-xl bg-blue-50/70 p-2.5">
                          <Input
                            value={editNameVal}
                            onChange={(e) => setEditNameVal(e.target.value)}
                            placeholder="MRI Team Name"
                            className="max-w-60"
                          />
                          <Button size="sm" onClick={() => handleSaveUserEdit(member.id, false)}>
                            Save Name
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => setEditTargetId(null)}>
                            Cancel
                          </Button>
                        </div>
                      )}
                      {resetTargetId === member.id && (
                        <div className="mt-2 flex items-center gap-2 rounded-xl bg-blue-50/70 p-2.5">
                          <Input
                            inputMode="numeric"
                            maxLength={6}
                            value={resetPinVal}
                            onChange={(e) => setResetPinVal(e.target.value.replace(/\D/g, "").slice(0, 6))}
                            placeholder="New 6-digit PIN"
                            className="max-w-40 font-mono"
                          />
                          <Button size="sm" onClick={() => handleResetUserPin(member.id)}>
                            Save PIN
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => setResetTargetId(null)}>
                            Cancel
                          </Button>
                        </div>
                      )}
                    </div>
                  ))}
              </div>
            </Card>
          </div>
        )}

        {healthVisible && healthError && <ErrorBanner message={healthError} />}
        {healthVisible && !health && !healthError && <Skeleton className="h-48" />}
        {tab === "health" && health && (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[
                { title: "FastAPI Backend", icon: <Server className="h-4 w-4 text-sky-600" />, status: health.api.status, detail: `${health.api.environment} · ${health.api.timezone}` },
                { title: "Database", icon: <Database className="h-4 w-4 text-sky-600" />, status: health.database.status, detail: `Backend: ${health.database.backend}` },
                { title: "ML Inference Engine", icon: <Cpu className="h-4 w-4 text-sky-600" />, status: health.ml_engine.status, detail: `Device: ${health.ml_engine.device} · Models: ${(health.ml_engine.models || []).join(", ")}` },
                { title: "AI report model", icon: <ShieldCheck className="h-4 w-4 text-sky-600" />, status: health.report_model?.status ?? "unknown", detail: health.report_model ? `${health.report_model.provider} · ${health.report_model.model}` : "Model status unavailable" },
                { title: "Redis / Background Worker", icon: <Activity className="h-4 w-4 text-sky-600" />, status: health.redis_worker.status, detail: health.redis_worker.url },
                { title: "Patient email", icon: <Mail className="h-4 w-4 text-sky-600" />, status: health.email_service.provider ? health.email_service.status : "unknown", detail: health.email_service.provider ? `${health.email_service.provider} · ${health.email_service.from || "No sender"}` : "Provider status unavailable" },
              ].map((svc) => (
                <Card key={svc.title} className="border-sky-100 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                      {svc.icon}
                      {svc.title}
                    </div>
                    <StatusBadge status={svc.status} />
                  </div>
                  <p className="mt-2 text-xs text-slate-500 wrap-anywhere">{svc.detail}</p>
                </Card>
              ))}
            </div>

            <Card className="border-sky-100 p-6">
              <div className="mb-3 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-sky-600" />
                <h2 className="text-base font-semibold text-slate-900">Recent Security &amp; Activity Audit Logs</h2>
              </div>
              <div className="divide-y divide-sky-100 text-xs">
                {health.audit_logs.map((log) => (
                  <div key={log.id} className="flex items-center justify-between py-2.5">
                    <div>
                      <span className="font-semibold text-slate-900">{log.action}</span>
                      <span className="ml-2 text-slate-500">({log.resource_type})</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <StatusBadge status={log.actor_role || "system"} />
                      <span className="font-mono text-[11px] text-slate-400">{log.created_at.slice(0, 19).replace("T", " ")}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        )}
      </div>
    </AppShell>
  );
}
