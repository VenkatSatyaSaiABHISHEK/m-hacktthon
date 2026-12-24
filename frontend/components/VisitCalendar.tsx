"use client";
import { useState, useEffect } from "react";
import { CalendarDays, RefreshCw } from "lucide-react";
import { api, getStoredUser } from "@/lib/api";

type Schedule = Awaited<ReturnType<typeof api.getDoctorAvailability>>;
export type Visit = { day: string; start: string; end: string };
const zone = "Asia/Kolkata";
export function istDay() {
  const parts = new Intl.DateTimeFormat("en", {
    timeZone: zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((key) => parts.find((part) => part.type === key)?.value).join("-");
}
export const dayLabel = (d: string) =>
  new Date(d + "T12:00:00+05:30").toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: zone,
  });
export const timeLabel = (t: string) =>
  new Date("2000-01-01T" + t + "+05:30").toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    timeZone: zone,
  });
const overlaps = (v: Visit, s: string, e: string) =>
  v.start.slice(0, 5) < e.slice(0, 5) && v.end.slice(0, 5) > s.slice(0, 5);
function conflict(data: Schedule, v: Visit) {
  if (!v.start || !v.end || v.end <= v.start) return "Choose a valid time range.";
  if (Date.parse(v.day + "T" + v.start + "+05:30") <= Date.now()) return "This time has passed.";
  if (data.booked_slots.some((b) => b.appointment_date === v.day && overlaps(v, b.start_time, b.end_time)))
    return "Already booked";
  if (
    data.availability.some((b) => b.is_blocked && b.available_date === v.day && overlaps(v, b.start_time, b.end_time))
  )
    return "Blocked";
  return "";
}
export async function verifyVisit(v: Visit) {
  const doctor = getStoredUser()?.doctor_id;
  if (!doctor) throw Error("Doctor profile unavailable.");
  const problem = conflict(await api.getDoctorAvailability(doctor), v);
  if (problem) throw Error(problem + " Please choose another visit time.");
}

export function VisitCalendar({ visit, onSelect }: { visit: Visit | null; onSelect: (v: Visit | null) => void }) {
  const [day, setDay] = useState(istDay);
  const [data, setData] = useState<Schedule | null>(null);
  const [error, setError] = useState(false);
  const [version, setVersion] = useState(0);
  const [start, setStart] = useState("10:00");
  const [end, setEnd] = useState("10:30");
  useEffect(() => {
    let current = true;
    const id = getStoredUser()?.doctor_id;
    if (id)
      api
        .getDoctorAvailability(id)
        .then((d) => {
          if (current) setData(d);
        })
        .catch(() => {
          if (current) setError(true);
        });
    return () => {
      current = false;
    };
  }, [version]);
  const today = istDay();
  const days = Array.from({ length: 7 }, (_, i) =>
    new Date(Date.parse(today) + 86400000 * i).toISOString().slice(0, 10),
  );
  const booked = (d: string) =>
    data?.booked_slots
      .filter((b) => b.appointment_date === d)
      .sort((a, b) => a.start_time.localeCompare(b.start_time)) || [];
  const slots =
    data?.availability
      .filter((s) => s.available_date === day && !s.is_blocked)
      .sort((a, b) => a.start_time.localeCompare(b.start_time)) || [];
  const manual = { day, start, end };
  const problem = data ? conflict(data, manual) : "";
  return (
    <div className="space-y-3 rounded-xl border border-slate-200 p-3 text-xs">
      <div className="flex items-center gap-2">
        <CalendarDays className="text-blue-600" size={16} />
        <strong>{dayLabel(day)}</strong>
        <span className="text-slate-500">India time · IST</span>
        <button
          type="button"
          className="ml-auto p-1"
          aria-label="Refresh availability"
          onClick={() => {
            onSelect(null);
            setData(null);
            setError(false);
            setVersion((v) => v + 1);
          }}
        >
          <RefreshCw size={15} />
        </button>
      </div>
      {!data ? (
        <p role="status">
          {error || !getStoredUser()?.doctor_id
            ? "Could not load availability. Refresh to try again."
            : "Checking calendar…"}
        </p>
      ) : (
        <>
          <div className="grid grid-cols-7 gap-1">
            {days.map((d) => (
              <button
                key={d}
                type="button"
                aria-label={dayLabel(d) + ", " + booked(d).length + " booked"}
                aria-pressed={d === day}
                onClick={() => {
                  setDay(d);
                  onSelect(null);
                }}
                className="rounded-lg bg-slate-50 py-2 text-slate-600 hover:bg-blue-50 aria-pressed:bg-blue-600 aria-pressed:text-white"
              >
                <span className="block text-[10px]">
                  {d === today ? "Today" : dayLabel(d).split(",")[0].slice(0, 3)}
                </span>
                <strong className="text-base">{Number(d.slice(-2))}</strong>
                <span className="block text-[10px]">{booked(d).length}</span>
              </button>
            ))}
          </div>
          <p className="text-[11px] text-slate-500">Numbers below each date show scheduled visits.</p>
          <div className="flex flex-wrap items-center gap-2">
            <strong>Available slots</strong>
            {slots.map((s) => {
              const v = { day, start: s.start_time.slice(0, 5), end: s.end_time.slice(0, 5) };
              const reason = conflict(data, v);
              return (
                <button
                  type="button"
                  key={s.id}
                  disabled={!!reason}
                  title={reason}
                  onClick={() => onSelect(v)}
                  aria-pressed={visit?.day === day && visit.start === v.start && visit.end === v.end}
                  className="rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-2 font-medium text-blue-700 disabled:border-slate-200 disabled:bg-slate-50 disabled:text-slate-500 disabled:line-through aria-pressed:bg-blue-600 aria-pressed:text-white"
                >
                  {timeLabel(v.start)} – {timeLabel(v.end)}
                </button>
              );
            })}
            {!slots.length && <span className="text-slate-500">No published slots</span>}
          </div>
          <details open={!slots.length} className="text-slate-600">
            <summary className="font-medium text-blue-700">Set a custom time</summary>
            <div className="mt-2 flex flex-wrap items-end gap-2">
              <label>
                Start
                <input
                  className="block rounded-lg border border-slate-300 p-2"
                  type="time"
                  value={start}
                  onChange={(e) => {
                    setStart(e.target.value);
                    onSelect(null);
                  }}
                />
              </label>
              <label>
                End
                <input
                  className="block rounded-lg border border-slate-300 p-2"
                  type="time"
                  value={end}
                  onChange={(e) => {
                    setEnd(e.target.value);
                    onSelect(null);
                  }}
                />
              </label>
              <button
                type="button"
                className="rounded-lg bg-slate-900 px-3 py-2.5 text-white disabled:opacity-40"
                disabled={!!problem}
                onClick={() => onSelect(manual)}
              >
                Use time
              </button>
            </div>
            {problem && <p className="mt-1 text-amber-800">{problem}</p>}
          </details>
          <div className="flex flex-wrap gap-1.5 border-t border-slate-100 pt-2 text-slate-600">
            <span className="font-medium">{booked(day).length} booked</span>
            {booked(day).map((b) => (
              <span className="rounded bg-slate-100 px-2" key={b.start_time}>
                {timeLabel(b.start_time)} – {timeLabel(b.end_time)}
              </span>
            ))}
            {data.availability
              .filter((s) => s.is_blocked && s.available_date === day)
              .map((s) => (
                <span key={s.id} className="rounded bg-amber-50 px-2 text-amber-800">
                  Blocked {timeLabel(s.start_time)} – {timeLabel(s.end_time)}
                </span>
              ))}
          </div>
        </>
      )}
    </div>
  );
}
