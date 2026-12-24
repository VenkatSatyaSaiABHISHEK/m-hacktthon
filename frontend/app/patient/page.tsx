"use client";

import { PatientReport } from "@/components/PatientReport";
import { PatientChat } from "@/components/PatientChat";
import React, { useEffect, useState } from "react";
import { Bell, Calendar, FileText, ShieldCheck, Stethoscope } from "lucide-react";
import { dayLabel, timeLabel } from "@/components/VisitCalendar";
import { AppShell } from "@/components/AppShell";
import { Button, Card, EmptyState, ErrorBanner, Skeleton, StatusBadge } from "@/components/ui";
import { api, getStoredUser } from "@/lib/api";
import type { Appointment, MriCase, NotificationRecord } from "@/types";

export default function PatientPortalPage() {
  const user = getStoredUser();

  const [now, setNow] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(timer);
  }, []);
  const [cases, setCases] = useState<MriCase[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [notificationsFailed, setNotificationsFailed] = useState(false);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .listNotifications()
      .then(({ notifications }) => {
        if (active) setNotifications(notifications);
      })
      .catch(() => {
        if (active) setNotificationsFailed(true);
      });
    Promise.all([api.listCases(), api.listAppointments()])
      .then(([casesRes, apptsRes]) => {
        if (!active) return;
        setCases(casesRes.cases);
        setNow(Date.now());
        setAppointments(apptsRes.appointments);
        setSelectedCaseId(casesRes.cases.find((c) => c.report_status === "approved")?.id ?? null);
      })
      .catch(() => {
        if (active) setError("We could not load your portal. Please try again.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const approvedCases = cases.filter((c) => c.report_status === "approved");
  const nextAppointment = appointments
    .filter(
      (a) =>
        ["scheduled", "rescheduled"].includes(a.status) &&
        Date.parse(a.appointment_date + "T" + a.end_time + "+05:30") > now,
    )
    .sort((a, b) => (a.appointment_date + a.start_time).localeCompare(b.appointment_date + b.start_time))[0];

  return (
    <AppShell
      requiredRole="patient"
      title={`Welcome, ${user?.full_name || "Patient"}`}
      subtitle="Your doctor-reviewed MRI reports and consultation schedule"
    >
      <div className="space-y-6">
        {error ? (
          <div className="space-y-3">
            <ErrorBanner message={error} />
            <Button variant="outline" onClick={() => window.location.reload()}>
              Reload portal
            </Button>
          </div>
        ) : loading ? (
          <Skeleton className="h-40" />
        ) : (
          <>
            {cases.length > 0 && (
              <Card className="border-blue-200 bg-blue-50/70 p-5">
                <div className="flex items-start gap-3">
                  <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-blue-600" />
                  <div className="text-sm text-slate-900">
                    {approvedCases.length > 0 ? (
                      <p>
                        Your MRI report is ready.{" "}
                        {nextAppointment ? "Your consultation details are below." : "Open the approved report below."}
                      </p>
                    ) : (
                      <p>
                        Your MRI scan is being reviewed by your medical team. Your report will appear here once your
                        doctor has completed their review.
                      </p>
                    )}
                  </div>
                </div>
              </Card>
            )}

            {/* Summary Cards */}
            <div className="grid gap-4 md:grid-cols-3">
              <Card className="p-5">
                <div className="flex items-center gap-3 text-sm font-medium text-slate-600 [&_svg]:size-10 [&_svg]:rounded-xl [&_svg]:bg-blue-50 [&_svg]:p-2.5">
                  <FileText className="h-4 w-4 text-blue-600" />
                  MRI Report Status
                </div>
                <p className="mt-4 text-xl font-semibold tracking-tight">
                  {approvedCases.length > 0
                    ? `${approvedCases.length} approved report${approvedCases.length === 1 ? "" : "s"}`
                    : cases.length
                      ? "Under Doctor Review"
                      : "No scans yet"}
                </p>
              </Card>

              <Card className="p-5">
                <div className="flex items-center gap-3 text-sm font-medium text-slate-600 [&_svg]:size-10 [&_svg]:rounded-xl [&_svg]:bg-blue-50 [&_svg]:p-2.5">
                  <Calendar className="h-4 w-4 text-blue-600" />
                  Upcoming Appointment
                </div>
                <p className="mt-4 text-xl font-semibold tracking-tight">
                  {nextAppointment
                    ? `${dayLabel(nextAppointment.appointment_date)} at ${timeLabel(nextAppointment.start_time)} IST`
                    : "No visit scheduled"}
                </p>
              </Card>

              <Card className="p-5">
                <div className="flex items-center gap-3 text-sm font-medium text-slate-600 [&_svg]:size-10 [&_svg]:rounded-xl [&_svg]:bg-blue-50 [&_svg]:p-2.5">
                  <Stethoscope className="h-4 w-4 text-blue-600" />
                  Assigned Doctor
                </div>
                <p className="mt-4 text-xl font-semibold tracking-tight">
                  {cases.find((c) => c.id === selectedCaseId)?.doctor_name ||
                    nextAppointment?.doctor_name ||
                    cases[0]?.doctor_name ||
                    "Not assigned"}
                </p>
              </Card>
            </div>

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Approved Reports */}
              <Card className="p-6 lg:col-span-2">
                <h2 className="text-base font-semibold">Doctor-Approved MRI Reports</h2>
                {approvedCases.length === 0 ? (
                  <div className="mt-4">
                    <EmptyState
                      icon={<FileText className="h-6 w-6" />}
                      title="No approved reports available yet"
                      description="For your safety, reports are only released after your doctor completes their review."
                    />
                  </div>
                ) : (
                  <div className="mt-4 space-y-4">
                    <div className="flex flex-wrap gap-2">
                      {approvedCases.map((c) => (
                        <Button
                          key={c.id}
                          variant={selectedCaseId === c.id ? "primary" : "outline"}
                          size="sm"
                          aria-pressed={selectedCaseId === c.id}
                          onClick={() => setSelectedCaseId(c.id)}
                        >
                          {c.case_code} ({c.created_at.slice(0, 10)})
                        </Button>
                      ))}
                    </div>

                    {selectedCaseId && <PatientReport key={selectedCaseId} selectedCaseId={selectedCaseId} />}
                  </div>
                )}
              </Card>

              {/* Appointments & Notifications */}
              <div className="space-y-6">
                <Card className="p-6">
                  <h2 className="text-base font-semibold">My Appointments</h2>
                  {appointments.length === 0 ? (
                    <p className="mt-3 text-xs text-slate-500">No appointments scheduled yet.</p>
                  ) : (
                    <div className="mt-3 space-y-3">
                      {appointments.map((a) => (
                        <div
                          key={a.id}
                          className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold">{a.doctor_name}</span>
                            <StatusBadge status={a.status} />
                          </div>
                          <p className="mt-1 text-slate-600 dark:text-slate-400">
                            {dayLabel(a.appointment_date)} &bull; {timeLabel(a.start_time)} &ndash;{" "}
                            {timeLabel(a.end_time)} IST
                          </p>
                          {a.consultation_location && <p className="mt-1 text-slate-500">{a.consultation_location}</p>}
                        </div>
                      ))}
                    </div>
                  )}
                </Card>

                <Card className="p-6">
                  <div className="flex items-center gap-2">
                    <Bell className="h-4 w-4 text-blue-600" />
                    <h2 className="text-base font-semibold">Recent Notifications</h2>
                  </div>
                  {notificationsFailed ? (
                    <p className="mt-3 text-sm text-slate-600">Notifications unavailable.</p>
                  ) : notifications.length === 0 ? (
                    <p className="mt-3 text-xs text-slate-500">No notifications yet.</p>
                  ) : (
                    <div className="mt-3 space-y-2">
                      {notifications.map((n) => (
                        <div key={n.id} className="rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/60">
                          <p className="font-medium">{n.subject}</p>
                          <StatusBadge status={n.status} />
                          <p className="mt-0.5 text-slate-500">{n.created_at.slice(0, 10)}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              </div>
            </div>
          </>
        )}
      </div>
      <PatientChat
        portal={{
          now,
          reports: approvedCases,
          appointments,
          loading,
          error,
          onBooked: (appointment) => setAppointments((prev) => [appointment, ...prev]),
        }}
      />
    </AppShell>
  );
}
