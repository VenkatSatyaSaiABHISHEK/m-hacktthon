"use client";

import { useState } from "react";
import { ChartColumn, Table2, ChevronDown, GitMerge, AlertTriangle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CLASS_LABELS, type MlPrediction } from "@/types";
import { Card, cn } from "@/components/ui";

const models = [
  { key: "resnet18_scores", label: "ResNet18", color: "#64748b" },
  { key: "efficientnet_b0_scores", label: "EfficientNet-B0", color: "#0891b2" },
  { key: "ensemble_scores", label: "Ensemble", color: "#195ce5" },
] as const;

function formatScore(value: number | null) {
  if (value === null) return "—";
  if (value > 0 && value < 0.01) return "<0.01%";
  if (value < 100 && value > 99.99) return ">99.99%";
  return value.toFixed(2) + "%";
}

export function ModelScoreCharts({ prediction }: { prediction: MlPrediction }) {
  const [chart, setChart] = useState(false);
  const classes = [...new Set(models.flatMap(({ key }) => Object.keys(prediction[key])))];
  const data = classes
    .map((cls) => {
      const scores = models.map(({ key }) => {
        const value = prediction[key][cls];
        return Number.isFinite(value) ? value * 100 : null;
      });
      return { cls, name: CLASS_LABELS[cls] || cls, scores };
    })
    .sort((a, b) => (b.scores[2] ?? -1) - (a.scores[2] ?? -1));

  const [expanded, setExpanded] = useState(false);
  const topClass = [prediction.resnet18_class, prediction.efficientnet_b0_class, prediction.ensemble_class];
  const weights = [prediction.ensemble_weights?.resnet18, prediction.ensemble_weights?.efficientnet_b0];

  return (
    <Card className="@container">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((open) => !open)}
        className="block w-full px-4 py-3 text-left hover:bg-slate-50/60 focus-visible:outline-offset-[-3px]"
      >
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-sm font-semibold tracking-tight">Model scores</span>
          <span className="text-xs text-slate-500">Uncalibrated</span>
          <span className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-blue-700">
            {expanded ? "Hide details" : "Compare"}
            <ChevronDown size={15} className={cn("transition-transform", expanded && "rotate-180")} />
          </span>
        </span>
        <span className="mt-2.5 grid gap-2 @[520px]:grid-cols-[1.15fr_1fr_1fr] @[520px]:items-center">
          {[2, 0, 1].map((i) => {
            const model = models[i];
            const cls = topClass[i];
            const score = prediction[model.key][cls];
            return (
              <span
                key={model.key}
                className={cn(
                  "flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 px-2.5 py-1 @[520px]:block",
                  i === 2 ? "rounded-lg bg-blue-50 py-2 text-blue-800" : "text-slate-800",
                )}
              >
                <span className="flex items-center gap-1.5 text-[11px] font-medium text-slate-600">
                  <span className="size-1.5 rounded-full" style={{ background: model.color }} />
                  {model.label}
                  {weights[i] != null && <span className="text-slate-500">({weights[i]})</span>}
                </span>
                <span className="flex flex-wrap items-baseline justify-between gap-x-2 text-[13px] font-medium @[520px]:mt-1">
                  <span>{CLASS_LABELS[cls] || cls || "Unavailable"}</span>
                  <span className="font-semibold tabular-nums">
                    {formatScore(Number.isFinite(score) ? score * 100 : null)}
                  </span>
                </span>
              </span>
            );
          })}
        </span>
        <span
          className={cn(
            "mt-2 flex flex-wrap items-center gap-1.5 text-xs",
            prediction.models_agree ? "text-slate-600" : "font-semibold text-amber-800",
          )}
        >
          {prediction.models_agree ? <GitMerge size={13} /> : <AlertTriangle size={13} />}
          {prediction.models_agree ? "Models agree" : "Models disagree"}
          <span className="font-normal text-slate-500">· Scores are not diagnostic probabilities.</span>
        </span>
      </button>
      {expanded && (
        <div className="appear border-t border-slate-200 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">All classes</h3>
            <div role="group" aria-label="Score view" className="flex rounded-lg bg-slate-100 p-1">
              {[
                { label: "Table", icon: Table2, active: !chart },
                { label: "Chart", icon: ChartColumn, active: chart },
              ].map(({ label, icon: Icon, active }) => (
                <button
                  key={label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setChart(label === "Chart")}
                  className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-slate-600 aria-pressed:bg-white aria-pressed:text-blue-700 aria-pressed:shadow-sm"
                >
                  <Icon size={14} />
                  {label}
                </button>
              ))}
            </div>
          </div>
          {!data.length ? (
            <p className="py-5 text-sm text-slate-500">No model scores available.</p>
          ) : chart ? (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} angle={-30} textAnchor="end" height={68} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                  <Tooltip formatter={(v) => formatScore(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {models.map(({ label, color }, i) => (
                    <Bar
                      key={label}
                      name={label}
                      dataKey={`scores[${i}]`}
                      fill={color}
                      radius={[4, 4, 0, 0]}
                      maxBarSize={44}
                    />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div role="table" aria-label="Class scores by model" className="appear text-xs">
              <div role="row" className="hidden grid-cols-4 gap-4 px-3 pb-3 font-medium text-slate-600 @[480px]:grid">
                <span role="columnheader">Class</span>
                {models.map(({ label, color }) => (
                  <span role="columnheader" key={label} className="flex items-center gap-1.5">
                    <i className="size-2 rounded-full" style={{ background: color }} />
                    {label}
                  </span>
                ))}
              </div>
              {data.map(({ cls, name, scores }) => (
                <div
                  key={cls}
                  role="row"
                  className={cn(
                    "grid grid-cols-3 items-center gap-x-2 gap-y-2 rounded-lg px-2 py-2 hover:bg-slate-50 @[480px]:grid-cols-4 @[480px]:gap-4 @[480px]:px-3",
                    cls === prediction.ensemble_class && "bg-blue-50 hover:bg-blue-50",
                  )}
                >
                  <span role="rowheader" className="col-span-3 text-[13px] font-semibold @[480px]:col-span-1">
                    {name}
                  </span>
                  {models.map(({ label, color, key }, i) => (
                    <div key={key} role="cell" className="min-w-0">
                      <span className="mb-1 block text-[10px] text-slate-600 @[480px]:hidden">{label}</span>
                      <span className={cn("font-medium tabular-nums", i === 2 && "font-semibold text-blue-700")}>
                        {formatScore(scores[i])}
                      </span>
                      <div aria-hidden="true" className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200/80">
                        <div
                          className="h-full rounded-full"
                          style={{ background: color, width: (scores[i] ?? 0) + "%" }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
