"use client";

import { useCallback,useEffect, useRef, useState } from "react";
import { Maximize,Minimize,Expand,Shrink,Bot, CalendarDays, CheckCircle2, ChevronRight, Download, FileText, MessageCircleMore, Upload, X } from "lucide-react";

import { api, ApiError, API_URL, chatRequest } from "@/lib/api";
import { DoctorCharacter } from "./DoctorCharacter";
import "./patient-chat.css";
import { dayLabel, timeLabel, type Visit } from "./VisitCalendar";
import { PatientReport } from "./PatientReport";
import type { Appointment, MriCase } from "@/types";

type Portal = {
  token?:string;
  reports: MriCase[];
  appointments: Appointment[];
  now: number;
  loading: boolean;
  error: string | null;
  onBooked: (a: Appointment) => void;
};
const topics = [
  { id: "reports", icon: FileText, label: "Find my MRI report" },
  { id: "book", icon: CalendarDays, label: "Book appointment with document" },
];
const action =
  "flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 p-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50";
const choice =
  "w-full rounded-xl border border-blue-100 bg-white p-3 text-left font-medium text-blue-800 hover:border-blue-400 hover:bg-blue-50";
const bubble = "rounded-2xl rounded-bl-sm bg-white p-4 shadow-sm";

export function PatientChat({ portal }: { portal?: Portal }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [topic, setTopic] = useState<(typeof topics)[number] | null>(null);

  const [token,setToken]=useState("")
 const [size,setSize]=useState<"compact"|"large"|"full">("compact")
 const [guide, setGuide] = useState<{ title: string; text: string }>({
   title: "Hi there!",
   text: "Select an option on the right to check your MRI report or book a doctor consultation.",
 });
 const signedIn=!!portal
 const reset=useCallback(()=>{
   setToken("");
   setTopic(null);
   setGuide({
     title: "Hi there!",
     text: "Select an option on the right to check your MRI report or book a doctor consultation.",
   });
 },[])
 useEffect(()=>{
 if(!token)return
 const timer=setTimeout(()=>dialog.current?.close(),10*60*1000)
 return ()=>clearTimeout(timer)
 },[token])
  const chatId = signedIn ? "portal-chat" : "patient-chat";
  useEffect(() => {
    const modal = dialog.current;
    return () => modal?.close();
  }, []);
  useEffect(() => {
    if (!signedIn) return;
    const task = new URLSearchParams(location.search).get("task");
    const intent = topics.find((t) => t.id === task);
    if (!intent) return;
    const timer = setTimeout(() => {
      setTopic(intent);
      dialog.current?.showModal();
      window.history.replaceState(null, "", location.pathname);
    }, 0);
    return () => clearTimeout(timer);
  }, [signedIn]);
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        aria-controls={chatId}
        onClick={() => dialog.current?.showModal()}
        className="fixed right-4 bottom-[max(1rem,env(safe-area-inset-bottom))] z-50 inline-flex items-center gap-2 rounded-full bg-blue-600 px-5 py-3.5 text-sm font-semibold text-white shadow-lg shadow-blue-900/25 ring-2 ring-white hover:bg-blue-700 motion-safe:hover:-translate-y-1 sm:right-7 sm:bottom-7"
      >
        <MessageCircleMore size={22} aria-hidden /> Chat with us
      </button>
      <dialog
        ref={dialog}
        id={chatId}
        aria-labelledby={chatId + "-heading"}
        onClose={()=>{reset();setSize("compact")}}
        onClick={(event) => {
          if (event.target === event.currentTarget) dialog.current?.close();
        }}
        className={"fixed inset-0 m-0 hidden h-dvh w-screen max-h-none max-w-none bg-transparent p-0 text-[#102749] backdrop:bg-slate-900/45 backdrop:backdrop-blur-md open:flex "+(size==="full"?"items-stretch justify-stretch":"items-end justify-between gap-6 p-3 sm:p-6")}
      >
        {/* Left-side Lottie Animation in open blurred space */}
        {size!=="full"&&(
          <div
            aria-hidden="true"
            className="pointer-events-none relative z-0 hidden min-w-0 flex-1 items-center justify-center self-center overflow-hidden select-none lg:flex"
          >
            <iframe
              src="https://lottie.host/embed/2e313983-67e7-4c4b-98f4-a8a5414da02b/csTp4ridQ5.lottie"
              title="CareSync MRI Animation"
              className="aspect-square max-h-[min(76vh,560px)] w-full max-w-[min(46vw,560px)] rounded-3xl border-0 pointer-events-none"
              style={{ background: "transparent" }}
            />
          </div>
        )}

        <div
          className={"pointer-events-none relative z-20 ml-auto flex shrink-0 flex-col items-end "+(size==="full"?"h-dvh w-screen":"max-h-[calc(100dvh-1.5rem)] w-[min(29rem,calc(100vw-1.5rem))] "+(size==="large"?"sm:w-[min(42rem,calc(100vw-2rem))]":""))}
        >
        {/* Doctor Lottie Character + Comic Speech Bubble resting ON TOP of the chat box (transparent background) */}
        {size!=="full"&&(
          <div aria-live="polite" className="chat-doctor-guide shrink-0">
            <div className="chat-doctor-message">
              <p key={guide.title + guide.text}>
                <strong>{guide.title}</strong>
                {guide.text}
              </p>
            </div>
            <DoctorCharacter className="chat-doctor-character" />
          </div>
        )}

        {/* Sleek Chat Window underneath */}
        <div
          className={"pointer-events-auto relative z-10 flex w-full flex-col overflow-hidden bg-slate-50 shadow-2xl ring-1 ring-slate-200/70 motion-safe:transition-[width,height] motion-safe:duration-200 "+(size==="full"?"h-dvh w-screen rounded-none":"max-h-[calc(100dvh-12rem)] rounded-3xl "+(size==="large"?"h-[min(44rem,76dvh)]":""))}
        >
        <header className="sticky top-0 z-10 flex items-center gap-1 bg-[#102749] px-3 py-4 text-white sm:gap-2 sm:px-5">
          <span className="mr-1 hidden rounded-2xl bg-blue-600 p-2 min-[365px]:block"><Bot size={22}/></span>
          <div className="grow">
            <h2 id={chatId + "-heading"} className="text-sm font-semibold sm:text-base">CareSync Assistant</h2>
            <p className="text-xs text-blue-200">{token||portal?"Patient tools":"Guided patient help"}</p>
          </div>
          {size!=="full"&&<button type="button" title={size==="large"?"Compact chat":"Enlarge chat"} aria-label={size==="large"?"Compact chat":"Enlarge chat"} onClick={()=>setSize(size==="large"?"compact":"large")} className="rounded-full p-2 hover:bg-white/15">{size==="large"?<Shrink size={17}/>:<Expand size={17}/>}</button>}
          <button type="button" title={size==="full"?"Exit full screen":"Full screen"} aria-label={size==="full"?"Exit full screen":"Full screen"} onClick={()=>setSize(size==="full"?"compact":"full")} className="rounded-full p-2 hover:bg-white/15">{size==="full"?<Minimize size={17}/>:<Maximize size={17}/>}</button>
          <button
            type="button"
            aria-label="Close chat"
            onClick={() => dialog.current?.close()}
            className="rounded-full p-2 hover:bg-white/15"
          >
            <X size={20} />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto overscroll-contain p-4 text-sm leading-relaxed sm:p-5">
          <div className="mx-auto max-w-3xl space-y-4">
 {!topic&&<p className="w-fit rounded-2xl rounded-bl-sm bg-white px-4 py-3 shadow-sm">Hi! How can I help you today?</p>}
          {topic ? (
            <div key={topic.label} className="appear space-y-4">
              <p className="ml-auto w-fit rounded-2xl rounded-br-sm bg-blue-600 px-4 py-2.5 text-white">
                {topic.label}
              </p>
              {!portal ? (
                topic.id === "book" ? (
                  <ExternalDocumentBooking />
                ) : (
                  <DirectReportLookup onGuideChange={setGuide} />
                )
              ) : portal.loading ? (
                <p role="status">Opening your portal...</p>
              ) : portal.error ? (
                <p role="alert">{portal.error}</p>
              ) : (
                <PatientTools portal={portal} task={topic.id} />
              )}
              <button
                type="button"
                className="w-full py-2 font-medium text-blue-700 hover:underline"
                onClick={() => {
                  setTopic(null);
                  setGuide({
                    title: "Hi there!",
                    text: "Select an option on the right to check your MRI report or book a doctor consultation.",
                  });
                }}
              >
                Other questions
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              {topics.map((item) => (
                  <button
                    type="button"
                    key={item.label}
                    onClick={() => {
                      setTopic(item);
                      setGuide(
                        item.id === "book"
                          ? {
                              title: "Book a consultation",
                              text: "Upload your MRI image or PDF report and choose an open doctor slot.",
                            }
                          : {
                              title: "Check your report",
                              text: "Enter the email and phone number registered at the clinic — no password needed.",
                            },
                      );
                    }}
                    className="flex w-full items-center gap-3 rounded-xl border border-blue-100 bg-white p-4 text-left font-medium shadow-xs hover:border-blue-400 hover:bg-blue-50"
                  >
                    <item.icon size={18} className="text-blue-600" />
                    {item.label}
                    <ChevronRight size={16} className="ml-auto text-blue-600" />
                  </button>
                ))}
            </div>
          )}
          </div>
        </div>
        </div>
        </div>
      </dialog>
    </>
  );
}

function AppointmentDetail({ visit }: { visit: Appointment }) {
  return (
    <div className={bubble}>
      <strong>
        {dayLabel(visit.appointment_date)} · {timeLabel(visit.start_time)} IST
      </strong>
      <p className="capitalize text-blue-700">{visit.status}</p>
      <p>{[visit.doctor_name, visit.consultation_location, visit.case_code].filter(Boolean).join(" · ")}</p>
    </div>
  );
}

function PatientTools({ portal, task }: { portal: Portal; task: string }) {
  const [report, setReport] = useState<MriCase>();
  const [booking, setBooking] = useState(task === "book");
  const upcoming = portal.appointments
    .filter(
      (a) =>
        ["scheduled", "rescheduled"].includes(a.status) &&
        Date.parse(a.appointment_date + "T" + a.end_time + "+05:30") > portal.now,
    )
    .sort((a, b) => (a.appointment_date + a.start_time).localeCompare(b.appointment_date + b.start_time));
  const scheduled = upcoming.find((a) => a.case_id === report?.id);
  if (booking) return <Booking token={portal.token} report={report} onBooked={portal.onBooked} />;
  if (task === "visits")
    return (
      <>
        {portal.appointments.length === 0 ? (
          <p className={bubble}>You have no appointments yet.</p>
        ) : (
          <>
            <p>Upcoming visits</p>
            {upcoming.length === 0 && <p>No upcoming visits.</p>}
            {upcoming.map((a) => (
              <AppointmentDetail key={a.id} visit={a} />
            ))}
            {upcoming.length < portal.appointments.length && (
              <details className="space-y-2">
                <summary>Other appointments</summary>
                {portal.appointments
                  .filter((a) => !upcoming.includes(a))
                  .map((a) => (
                    <AppointmentDetail key={a.id} visit={a} />
                  ))}
              </details>
            )}
          </>
        )}
        <button className={choice} onClick={() => setBooking(true)}>
          Book a new visit with a scan
        </button>
      </>
    );
  if (!report)
    return (
      <>
        <p className={bubble}>
          {portal.reports.length
            ? "Which approved report would you like to open?"
            : "No approved reports yet. Check again after your doctor finishes reviewing your scan."}
        </p>
        {portal.reports.map((c) => (
          <button key={c.id} className={choice} onClick={() => setReport(c)}>
            Brain MRI report · {c.case_code}
            <span className="block text-xs text-slate-600">
              {dayLabel(c.created_at.slice(0, 10))} {c.created_at.slice(0, 4)}
            </span>
          </button>
        ))}
      </>
    );
  return (
    <>
      <button className="text-blue-700" onClick={() => setReport(undefined)}>
        ← All reports
      </button>
      <p className="font-semibold">{report.case_code}</p>
      <div className="wrap-anywhere bg-white">
        <PatientReport token={portal.token} key={report.id} selectedCaseId={report.id} />
      </div>
      {scheduled ? (
        <>
          <p>You have a visit for this report.</p>
          <AppointmentDetail visit={scheduled} />
        </>
      ) : (
        <>
          <p className={bubble}>Would you like to book a visit to discuss this report?</p>
          <button className={action} onClick={() => setBooking(true)}>
            Book with this report
          </button>
        </>
      )}
    </>
  );
}

function Booking({ report, onBooked,token }: { token?:string;report?: MriCase; onBooked: Portal["onBooked"] }) {
  const [slots, setSlots] = useState<Visit[]>();
  const [day, setDay] = useState("");
  const [slot, setSlot] = useState<Visit>();
  const [name, setName] = useState("");
  const [file, setFile] = useState<File>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [result, setResult] = useState<Appointment>();
  useEffect(() => {
    let active = true;
    const request=token?chatRequest<{slots:Visit[]}>("patient-visits/slots",token):api.patientSlots()
    request
      .then(({ slots }) => {
        if (active) setSlots(slots);
      })
      .catch(() => {
        if (active) setError("Unable to load appointment times.");
      });
    return () => {
      active = false;
    };
  }, [retry,token]);
  function refresh() {
    setSlots(undefined);
    setDay("");
    setSlot(undefined);
    setError("");
    setConfirm(false);
    setRetry((r) => r + 1);
  }
  async function submit() {
    if (!slot || busy) return;
    const data = new FormData();
    for (const [key, value] of Object.entries({ ...slot, name: name.trim() })) data.append(key, value);
    if (report) data.append("case_id", report.id);
    else if (file) data.append("file", file);
    else return;
    setBusy(true);
    setError("");
    try {
      const { appointment } = await (token?chatRequest<{appointment:Appointment}>("patient-visits/book",token,{method:"POST",body:data}):api.bookPatientVisit(data));
      setResult(appointment);
      onBooked(appointment);
    } catch (err) {
      setConfirm(false);
      if (err instanceof ApiError && err.status === 409) refresh();
      setError(
        err instanceof ApiError && err.status < 500
          ? err.message
          : "I couldn't verify the booking. Check your appointments before trying again.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (result)
    return (
      <div role="status" className="space-y-2">
        <strong className="text-emerald-700">Appointment confirmed</strong>
        <AppointmentDetail visit={result} />
      </div>
    );
  return (
    <div className="space-y-3">
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      {!slots && !error && <p role="status">Checking available times…</p>}
      {slots?.length === 0 && (
        <p className={bubble}>
          No appointment times are available in the next seven days. Please contact the clinic or check again later.
        </p>
      )}
      {!!slots?.length && (
        <>
          <p className={bubble}>
            {report
              ? "We’ll use your approved report " + report.case_code + "."
              : "Enter your name and attach your MRI image. It will be saved for your visit only, without AI analysis."}{" "}
            An available doctor will be assigned automatically.
          </p>
          <form
            hidden={confirm}
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (slot && (report || file)) {
                setError("");
                setConfirm(true);
              }
            }}
          >
            <label className="block font-medium">
              Full name as recorded by the clinic
              <input
                required
                minLength={2}
                maxLength={120}
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={choice}
              />
            </label>
            {!report && (
              <label className="block font-medium">
                MRI scan · JPEG or PNG up to 15 MB
                <input
                  type="file"
                  required
                  className="mt-1 block w-full text-xs file:mr-2 file:rounded-lg file:bg-blue-100 file:px-3 file:py-2 file:text-blue-800"
                  accept="image/jpeg,image/png"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f && (f.size > 15 * 1024 * 1024 || !["image/jpeg", "image/png"].includes(f.type))) {
                      e.target.value = "";
                      setFile(undefined);
                      setError("Choose a JPEG or PNG up to 15 MB.");
                      return;
                    }
                    setFile(f);
                    setError("");
                  }}
                />
              </label>
            )}
            <label className="block font-medium">
              Which day works for you?
              <select
                className={choice}
                value={day}
                required
                onChange={(e) => {
                  setDay(e.target.value);
                  setSlot(undefined);
                }}
              >
                <option value="">Choose a date</option>
                {Array.from(new Set(slots.map((s) => s.day))).map((d) => (
                  <option key={d} value={d}>
                    {dayLabel(d)}
                  </option>
                ))}
              </select>
            </label>
            {day && (
              <fieldset>
                <legend>Choose a time (IST)</legend>
                <div className="grid grid-cols-2 gap-2">
                  {slots
                    .filter((s) => s.day === day)
                    .map((s) => (
                      <button
                        type="button"
                        key={s.start + s.end}
                        aria-pressed={s === slot}
                        className={s === slot ? action : choice}
                        onClick={() => setSlot(s)}
                      >
                        {timeLabel(s.start)} – {timeLabel(s.end)}
                      </button>
                    ))}
                </div>
              </fieldset>
            )}
            <button type="submit" className={action} disabled={!slot || !name.trim() || (!file && !report)}>
              Review appointment
            </button>
          </form>
          {confirm && slot && (
            <div className="space-y-3">
              <div className={bubble}>
                <strong>{name}</strong>
                <p className="wrap-anywhere">{report?.case_code || file?.name}</p>
                <p>
                  {dayLabel(day)} · {timeLabel(slot.start)} – {timeLabel(slot.end)} IST
                </p>
              </div>
              <button className={action} disabled={busy} onClick={submit}>
                {busy ? "Confirming your visit…" : "Confirm appointment"}
              </button>
              <button className={choice} disabled={busy} onClick={() => setConfirm(false)}>
                Change details
              </button>
            </div>
          )}
        </>
      )}
      {!confirm && (slots || error) && (
        <button className="text-blue-700" onClick={refresh}>
          Refresh times
        </button>
      )}
    </div>
  );
}

const chatInput =
  "w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 shadow-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

function DirectReportLookup({
  onGuideChange,
}: {
  onGuideChange: (g: { title: string; text: string }) => void;
}) {
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.checkPatientReport>> | null>(null);

  const handleCheck = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !phone.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.checkPatientReport(email.trim(), phone.trim());
      setResult(res);
      if (res.status === "no_record" || res.status === "no_scan") {
        onGuideChange({
          title: "No scan found",
          text: "Upload your PDF or MRI image on the right to send an appointment request to a doctor.",
        });
      } else if (res.status === "no_tumor") {
        onGuideChange({
          title: "Report ready",
          text: "Good news — your report is ready. Read the approved findings below.",
        });
      } else if (res.status === "followup") { onGuideChange({title:"Report ready", text:"Read the approved report and contact your clinic for next steps."}) } else if (res.status === "scheduled") {
        onGuideChange({
          title: "Consultation scheduled",
          text: "Your doctor has reviewed your scan and scheduled a consultation. See details on the right.",
        });
      } else if (res.status === "pending_review") {
        onGuideChange({
          title: "Under review",
          text: "Your MRI scan is being reviewed by your doctor. Please check back soon.",
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check your report.");
    } finally {
      setLoading(false);
    }
  };

  if (result) {
    if (result.status === "no_record" || result.status === "no_scan") {
      return (
        <div className="space-y-3">
          <div className="rounded-2xl rounded-bl-sm border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
            <p className="font-semibold">No MRI Scan Found</p>
            <p className="mt-1 leading-relaxed">{result.message}</p>
          </div>
          <ExternalDocumentBooking
            initialEmail={email.trim()}
            initialPhone={phone.trim()}
            initialName={result.patient_name || ""}
          />
          <button
            type="button"
            onClick={() => setResult(null)}
            className="text-xs font-medium text-blue-700 hover:underline"
          >
            &larr; Try another email
          </button>
        </div>
      );
    }

    if (result.status === "pending_review") {
      return (
        <div className="space-y-3">
          <div className={bubble}>
            <p className="font-semibold text-slate-900">
              {result.patient_name ? `Hello, ${result.patient_name}` : "Report in Progress"}
            </p>
            <p className="mt-1 text-slate-700">{result.message}</p>
            {result.case_code && (
              <p className="mt-2 text-xs text-slate-500">Case Reference: {result.case_code}</p>
            )}
          </div>
          <button
            type="button"
            onClick={() => setResult(null)}
            className="text-xs font-medium text-blue-700 hover:underline"
          >
            &larr; Check another email
          </button>
        </div>
      );
    }

    return (
      <div className="space-y-3">
        <div
          className={`rounded-2xl rounded-bl-sm p-4 shadow-sm ${
            result.status === "no_tumor"
              ? "border border-emerald-200 bg-emerald-50 text-emerald-950"
              : "border border-blue-200 bg-blue-50 text-blue-950"
          }`}
        >
          <div className="flex items-center gap-2">
            <CheckCircle2
              size={18}
              className={result.status === "no_tumor" ? "text-emerald-600" : "text-blue-600"}
            />
            <p className="font-semibold">{result.message}</p>
          </div>
          {result.patient_name && (
            <p className="mt-1 text-xs opacity-80">
              Patient: {result.patient_name} &bull; Case {result.case_code}
            </p>
          )}
        </div>

        {result.appointment && <AppointmentDetail visit={result.appointment} />}

        {result.doctor_report_text && (
          <div className={bubble + " space-y-2 text-xs"}>
            <p className="font-semibold text-slate-900">Doctor Report Summary</p>
            <p className="whitespace-pre-wrap text-slate-700">{result.doctor_report_text}</p>
            {result.doctor_recommendations && (
              <p className="border-t border-slate-100 pt-2 text-slate-600">
                <span className="font-medium text-slate-800">Recommendations: </span>
                {result.doctor_recommendations}
              </p>
            )}
          </div>
        )}

        {result.case_id && result.pdf_token && (
          <a
            href={`${API_URL}/api/v1/reports/${result.case_id}/pdf?token=${encodeURIComponent(result.pdf_token)}`}
            target="_blank"
            rel="noopener noreferrer"
            className={action}
          >
            <Download size={16} />
            Download Report PDF
          </a>
        )}

        <button
          type="button"
          onClick={() => setResult(null)}
          className="text-xs font-medium text-blue-700 hover:underline"
        >
          &larr; Check another report
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleCheck} className="space-y-3">
      <p className={bubble}>
        Enter your registered email and phone number to check your MRI report.
      </p>
      <div className="space-y-3 rounded-2xl bg-white p-4 shadow-sm">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={chatInput}
          />
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">Phone Number</label>
          <input
            type="tel"
            required
            minLength={7}
            maxLength={25}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="Enter your phone number"
            className={chatInput}
          />
        </div>
        {error && (
          <p role="alert" className="text-xs font-medium text-red-600">
            {error}
          </p>
        )}
        <button type="submit" disabled={loading} className={action}>
          {loading ? "Checking database..." : "Check My Report"}
        </button>
      </div>
    </form>
  );
}

function ExternalDocumentBooking({
  initialEmail = "",
  initialPhone = "",
  initialName = "",
}: {
  initialEmail?: string;
  initialPhone?: string;
  initialName?: string;
}) {
  const [fullName, setFullName] = useState(initialName);
  const [email, setEmail] = useState(initialEmail);
  const [phone, setPhone] = useState(initialPhone);
  const [file, setFile] = useState<File | null>(null);
  const [doctors, setDoctors] = useState<
    Array<{ id: string; full_name: string; specialization: string; consultation_location: string }>
  >([]);
  const [selectedDoctorId, setSelectedDoctorId] = useState<string>("");
  const [slots, setSlots] = useState<
    Array<{ day: string; start: string; end: string; doctor_id?: string; doctor_name?: string; location?: string }>
  >([]);
  const [loadingSlots, setLoadingSlots] = useState(true);
  const [slotAttempt, setSlotAttempt] = useState(0);
  const [selectedSlot, setSelectedSlot] = useState<{
    day: string;
    start: string;
    end: string;
    doctor_id?: string;
    doctor_name?: string;
    location?: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [booked, setBooked] = useState<{ appointment: Appointment; message: string } | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getPublicSlots()
      .then((res) => {
        if (!active) return;
        setDoctors(res.doctors || []);
        setSlots(res.slots || []);
        if (res.doctors && res.doctors.length > 0) setSelectedDoctorId(res.doctors[0].id);
        if (res.slots && res.slots.length > 0) setSelectedSlot(res.slots[0]);
      })
      .catch(() => {
        if (active) setError("Could not load available doctor slots.");
      })
      .finally(() => {
        if (active) setLoadingSlots(false);
      });
    return () => {
      active = false;
    };
  }, [slotAttempt]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !selectedSlot) return;
    setBusy(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("full_name", fullName.trim());
      fd.append("email", email.trim());
      fd.append("phone", phone.trim());
      fd.append("day", selectedSlot.day);
      fd.append("start", selectedSlot.start);
      fd.append("end", selectedSlot.end);
      fd.append("file", file);
      const res = await api.requestAppointmentWithDoc(fd);
      setBooked({ appointment: res.appointment, message: res.message });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send appointment request.");
    } finally {
      setBusy(false);
    }
  };

  if (booked) {
    return (
      <div className="space-y-3">
        <div className="rounded-2xl rounded-bl-sm border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-950">
          <div className="flex items-center gap-2 font-semibold">
            <CheckCircle2 size={16} className="text-emerald-600" />
            <span>Appointment Sent to Doctor</span>
          </div>
          <p className="mt-1">{booked.message}</p>
        </div>
        <AppointmentDetail visit={booked.appointment} />
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3 rounded-2xl bg-white p-4 shadow-sm text-xs">
      <p className="font-semibold text-slate-900">Upload Document &amp; Book Doctor Appointment</p>
      <div>
        <label className="mb-1 block font-medium text-slate-700">Full Name</label>
        <input
          type="text"
          required
          minLength={2}
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          placeholder="Your full name"
          className={chatInput}
        />
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div>
          <label className="mb-1 block font-medium text-slate-700">Email</label>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={chatInput}
          />
        </div>
        <div>
          <label className="mb-1 block font-medium text-slate-700">Phone Number</label>
          <input
            type="tel"
            required
            minLength={7}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="Phone number"
            className={chatInput}
          />
        </div>
      </div>
      <div>
        <label className="mb-1 block font-medium text-slate-700">Upload Report / MRI (PDF or Image)</label>
        <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-blue-300 bg-blue-50/40 px-3 py-3 text-blue-700 hover:bg-blue-50">
          <Upload size={15} />
          <span className="truncate">{file ? file.name : "Choose PDF, JPG, or PNG file"}</span>
          <input
            type="file"
            required
            accept=".pdf,image/jpeg,image/png"
            className="hidden"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
        </label>
      </div>
      {doctors.length > 0 && (
        <div>
          <label className="mb-1 block font-medium text-slate-700">Select Doctor</label>
          <select
            value={selectedDoctorId}
            onChange={(e) => {
              const docId = e.target.value;
              setSelectedDoctorId(docId);
              const first = slots.find((s) => !s.doctor_id || s.doctor_id === docId) || slots[0] || null;
              setSelectedSlot(first);
            }}
            className={chatInput}
          >
            {doctors.map((d) => (
              <option key={d.id} value={d.id}>
                {d.full_name} &bull; {d.consultation_location}
              </option>
            ))}
          </select>
        </div>
      )}
      <div>
        <div className="mb-1 flex items-center justify-between">
          <label className="block font-medium text-slate-700">Select Doctor Slot (IST)</label>
          <button
            type="button"
            onClick={() => {setLoadingSlots(true);setError("");setSlotAttempt((n) => n + 1)}}
            className="text-[11px] font-medium text-blue-600 hover:underline"
          >
            Refresh
          </button>
        </div>
        {loadingSlots ? (
          <p className="text-slate-500">Loading open slots...</p>
        ) : slots.length === 0 ? (
          <p className="text-amber-700">No open doctor slots found for the next 7 days.</p>
        ) : (
          <div className="grid max-h-36 grid-cols-1 gap-1.5 overflow-y-auto pr-1">
            {slots
              .filter((s) => !selectedDoctorId || !s.doctor_id || s.doctor_id === selectedDoctorId)
              .slice(0, 12)
              .map((s) => {
                const active =
                  selectedSlot?.day === s.day &&
                  selectedSlot?.start === s.start &&
                  selectedSlot?.end === s.end &&
                  selectedSlot?.doctor_id === s.doctor_id;
                return (
                  <button
                    type="button"
                    key={`${s.doctor_id || "doc"}-${s.day}-${s.start}-${s.end}`}
                    onClick={() => setSelectedSlot(s)}
                    className={`rounded-lg border px-2.5 py-1.5 text-left font-medium transition ${
                      active
                        ? "border-blue-600 bg-blue-600 text-white"
                        : "border-slate-200 bg-white text-slate-700 hover:border-blue-300"
                    }`}
                  >
                    {dayLabel(s.day)} &bull; {timeLabel(s.start)} – {timeLabel(s.end)} IST
                    {s.doctor_name ? ` · ${s.doctor_name}` : ""}
                  </button>
                );
              })}
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="font-medium text-red-600">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy || !file || !selectedSlot} className={action}>
        {busy ? "Sending to doctor..." : "Send & Book Appointment"}
      </button>
    </form>
  );
}
