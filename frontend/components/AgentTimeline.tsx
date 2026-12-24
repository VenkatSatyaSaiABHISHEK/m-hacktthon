"use client";

import React from "react";
import { CheckCircle2, Clock, XCircle, SkipForward } from "lucide-react";
import type { AgentExecutionLog, AgentRun } from "@/types";
import { Card, StatusBadge } from "@/components/ui";

export function AgentTimeline({
  runs,
  logs,
}: {
  runs: AgentRun[];
  logs: AgentExecutionLog[];
}) {
  const latestRun = runs[0];

  return (
    <Card className="p-4">
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Google ADK Multi-Agent Execution
          </h3>
          <p className="text-[11px] text-slate-500">
            {latestRun?.model_used || "Model information unavailable"}
          </p>
        </div>
        {latestRun && <StatusBadge status={latestRun.status} />}
      </div>

      {latestRun?.verification_status && (
        <div className="mb-3 flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs dark:bg-slate-800/60">
          <span className="font-medium">Deterministic Verification:</span>
          <StatusBadge status={latestRun.verification_status} />
        </div>
      )}

      <div className="space-y-3">
        {logs.map((log) => (
          <div key={log.id} className="flex items-start gap-2.5 text-xs">
            {log.status === "completed" && <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />}
            {log.status === "started" && <Clock className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />}
            {log.status === "failed" && <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />}
            {log.status === "skipped" && <SkipForward className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />}
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-900 dark:text-slate-100">{log.agent_name}</span>
                {log.duration_ms != null && (
                  <span className="font-mono text-[10px] text-slate-400">{Math.round(log.duration_ms)} ms</span>
                )}
              </div>
              <p className="mt-0.5 text-slate-600 dark:text-slate-400">{log.summary}</p>
              {log.error_message && (
                <p className="mt-0.5 text-[11px] text-rose-600 dark:text-rose-400">{log.error_message}</p>
              )}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
