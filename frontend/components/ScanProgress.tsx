"use client";

import { useEffect, useState } from "react";
import { Check, Clock3, Loader2, ScanLine } from "lucide-react";

export function Elapsed() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = performance.now();
    const timer = setInterval(() => setSeconds(Math.floor((performance.now() - start) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <span
      className="inline-flex shrink-0 items-center gap-1.5 text-xs font-medium tabular-nums"
      aria-label="Elapsed time"
    >
      <Clock3 size={14} />
      {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
    </span>
  );
}

const stages = ["Register patient", "Create MRI case", "Transfer scan", "Validate and save scan", "Start analysis"];
const details = [
  "Saving the patient details and assigned doctor.",
  "Preparing the case and assigning its reference number.",
  "Transferring the scan to the server.",
  "Transfer complete. The server is checking the image and saving it to private storage.",
  "The scan is saved. Waiting for the analysis queue to confirm.",
];

export function ScanProgress({ step, percent, bytes }: { step: number; percent: number; bytes: number }) {
  const current = step === 2 && percent >= 100 ? 3 : step;
  return (
    <section className="appear mx-auto max-w-lg rounded-3xl border border-blue-100 bg-white p-6 shadow-xl shadow-blue-900/5 sm:p-8">
      <div className="flex items-center gap-3 text-blue-700">
        <ScanLine className="rounded-2xl bg-blue-50 p-2.5" size={48} />
        <div className="mr-auto">
          <h2 className="font-semibold text-slate-900">MRI upload</h2>
          <p className="text-xs text-slate-500">
            {(bytes / 1048576).toFixed(2)} MB &middot; Step {current + 1} of 5
          </p>
        </div>
        <Elapsed />
      </div>
      <ol className="my-6 space-y-2">
        {stages.map((title, i) => (
          <li
            key={title}
            aria-current={current === i ? "step" : undefined}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm aria-[current=step]:bg-blue-50"
          >
            {i < current ? (
              <Check className="text-emerald-600" size={18} />
            ) : i === current ? (
              <Loader2 className="motion-safe:animate-spin text-blue-600" size={18} />
            ) : (
              <span className="size-[18px] rounded-full border border-slate-300" />
            )}
            <span className={i === current ? "font-semibold text-blue-800" : "text-slate-600"}>{title}</span>
            {i === 2 && current >= 2 && (
              <span className="ml-auto text-xs font-semibold tabular-nums text-blue-700">{percent}%</span>
            )}
          </li>
        ))}
      </ol>
      {current === 2 && (
        <progress className="mb-3 h-2 w-full accent-blue-600" aria-label="Scan transfer" max={100} value={percent} />
      )}
      <p role="status" className="text-sm leading-relaxed text-slate-700">
        {details[current]}
      </p>
      <p className="mt-2 text-xs text-slate-500">Keep this window open until analysis starts.</p>
    </section>
  );
}
