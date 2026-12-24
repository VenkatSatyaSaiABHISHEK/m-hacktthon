"use client";

import { useEffect, useState } from "react";
import {
  Workflow,
  Brain,
  ScanLine,
  ShieldCheck,
  FileText,
  ListChecks,
  ChevronDown,
  RefreshCw,
  Activity,
} from "lucide-react";
import { api } from "@/lib/api";
import { CLASS_LABELS, type MlPrediction, type MriCase } from "@/types";
import { Card, StatusBadge, Button } from "./ui";
import { Elapsed } from "./ScanProgress";

const steps = [
  [Workflow, "Coordinator", "Starts the workflow and tracks the analysis."],
  [Brain, "MRI analysis", "Combines ResNet18 and EfficientNet-B0 class scores."],
  [ScanLine, "Explainability", "Creates attention maps for both models."],
  [ShieldCheck, "Evidence and safety", "Checks model agreement and uncertainty flags."],
  [FileText, "Report generation", "Writes a draft using the model results."],
  [ListChecks, "Verification", "Checks the draft for unsupported claims."],
] as const;

type History = Awaited<ReturnType<typeof api.getCaseAgents>>;

export function AnalysisPanel({
  item,
  live = false,
  snapshot,
}: {
  item: MriCase;
  live?: boolean;
  snapshot?: History & { prediction?: MlPrediction | null };
}) {
  const [history, setHistory] = useState<History | undefined>(snapshot);
  const [prediction, setPrediction] = useState<MlPrediction | undefined>(snapshot?.prediction ?? undefined);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [busy, setBusy] = useState(false);
  const { id, status } = item;
  useEffect(() => {
    if (snapshot && !retry && !live) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number;
    async function refresh() {
      if (live && document.hidden) {
        timer = window.setTimeout(refresh, 3000);
        return;
      }
      setBusy(true);
      try {
        const result = await api.getAnalysisActivity(id, signal);
        if (signal.aborted) return;
        setHistory(result);
        setPrediction(result.prediction ?? undefined);
        setFailed(false);
      } catch {
        if (!signal.aborted) setFailed(true);
      } finally {
        if (!signal.aborted) {
          setBusy(false);
          if (live) timer = window.setTimeout(refresh, 3000);
        }
      }
    }
    timer = window.setTimeout(refresh, 0);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [id, status, live, retry, snapshot]);

  const run = history?.runs[0];
  const logs = history?.logs.filter((l) => run && l.agent_run_id === run.id) || [];
  const score = prediction?.ensemble_scores[prediction.ensemble_class];
  const finished = run && ["completed", "incomplete", "failed"].includes(run.status);
  return (
    <Card className="appear">
      <div className="border-b border-slate-200 bg-linear-to-br from-blue-50 to-white p-5">
        <div className="flex items-center gap-2">
          <Activity size={19} className="text-blue-600" />
          <h2 className="mr-auto font-semibold">Analysis activity</h2>
          {live && (
            <span className="flex items-center gap-1.5 text-xs text-blue-700">
              <span className="size-2 animate-pulse rounded-full bg-blue-500" />
              Live <Elapsed />
            </span>
          )}
          <Button
            variant="ghost"
            size="sm"
            aria-label="Refresh analysis"
            disabled={busy}
            onClick={() => setRetry((n) => n + 1)}
          >
            <RefreshCw size={14} className={busy ? "animate-spin" : ""} />
          </Button>
        </div>
        <p className="mt-2 text-sm font-medium wrap-anywhere">
          {item.patient_name || "Patient"} <span className="font-mono text-xs text-slate-500">· {item.case_code}</span>
        </p>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <span>
            {item.current_stage?.replaceAll("_", " ")} {item.stage_progress}%
          </span>
          <StatusBadge status={item.status} />
        </div>
      </div>
      <div className="space-y-4 p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">Six-agent workflow</h3>
          {run && <StatusBadge status={run.status} />}
        </div>
        {failed ? (
          <p role="alert" className="text-xs text-amber-800">
            Unable to refresh agent logs. Any displayed results may be out of date.
          </p>
        ) : (
          !run && (
            <p className="text-xs text-slate-500">
              {!history ? "Loading activity…" : live ? "Waiting for agent logs…" : "No run recorded for this case."}
            </p>
          )
        )}
        <ol>
          {steps.map(([Icon, title, description], i) => {
            const log = logs.find((l) => l.step_order === i + 1);
            const state =
              (i === 5 && run?.verification_status) ||
              log?.status ||
              (!history || failed || finished || !live ? "No log" : "Waiting");
            const tone = ["verified", "completed"].includes(state)
              ? "bg-emerald-50 text-emerald-700"
              : ["failed", "flagged"].includes(state)
                ? "bg-rose-50 text-rose-700"
                : log
                  ? "bg-blue-50 text-blue-700"
                  : "bg-slate-100 text-slate-500";
            return (
              <li
                key={title}
                className="relative pb-3 last:pb-0 [&:not(:last-child)]:before:absolute [&:not(:last-child)]:before:inset-y-4 [&:not(:last-child)]:before:left-4 [&:not(:last-child)]:before:w-px [&:not(:last-child)]:before:bg-slate-200"
              >
                <details className="group">
                  <summary className="relative flex list-none items-center gap-2 rounded-lg hover:bg-slate-50">
                    <span className={"grid size-8 shrink-0 place-items-center rounded-full " + tone}>
                      <Icon size={16} />
                    </span>
                    <span className="mr-auto text-[13px] font-medium">{title}</span>
                    <span className={"rounded-md px-1.5 py-1 text-[11px] font-medium capitalize " + tone}>{state}</span>
                    <ChevronDown
                      size={14}
                      className="shrink-0 text-slate-400 transition-transform group-open:rotate-180"
                    />
                  </summary>
                  <div className="mt-2 ml-10 space-y-1 text-xs leading-relaxed wrap-anywhere text-slate-600">
                    <p>{description}</p>
                    {log && (
                      <p className="font-medium">
                        {log.summary} {log.duration_ms != null && " · " + log.duration_ms + " ms"}
                      </p>
                    )}
                    {log?.error_message && <p className="text-rose-700">{log.error_message}</p>}
                  </div>
                </details>
              </li>
            );
          })}
        </ol>
        {run?.error_message && <p className="text-xs wrap-anywhere text-rose-700">{run.error_message}</p>}
        <div className="rounded-xl bg-slate-50 p-3 text-xs">
          <div className="flex items-center justify-between gap-2 font-semibold">
            Draft checks <StatusBadge status={run?.verification_status || "Not recorded"} />
          </div>
          {run?.verification_issues?.map((issue, i) => (
            <p className="mt-2 wrap-anywhere text-amber-800" key={i}>
              {issue}
            </p>
          ))}
          <p className="mt-2 leading-relaxed text-slate-600">
            Automated checks cover the draft. A doctor reviews the clinical findings.
          </p>
        </div>
        <div className="border-t border-slate-200 pt-4 text-xs">
          <h3 className="mb-3 text-sm font-semibold">Model performance</h3>
          {prediction && (
            <>
              <div className="flex justify-between gap-2">
                <span>Case score · {CLASS_LABELS[prediction.ensemble_class] || prediction.ensemble_class}</span>
                <strong>{score == null ? "Unavailable" : (score * 100).toFixed(2) + "%"}</strong>
              </div>
              <p className="mt-1 mb-3 text-slate-500">
                {prediction.models_agree ? "Models agree" : "Models disagree"} · Uncalibrated score
              </p>
              {prediction.uncertainty_flags?.map((f) => (
                <p className="mb-2 text-amber-800" key={f}>
                  {f.replaceAll("_", " ")}
                </p>
              ))}
            </>
          )}
          {!prediction && <p className="mb-3 text-slate-500">Case score unavailable</p>}
          <div className="flex justify-between gap-2">
            Internal test accuracy <strong>99.34%</strong>
          </div>
          <p className="mt-1 leading-relaxed text-slate-500">
            Project benchmark across 758 test images. Accuracy for an individual scan is unknown.
          </p>
        </div>
      </div>
    </Card>
  );
}
