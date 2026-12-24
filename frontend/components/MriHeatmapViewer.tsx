"use client";

import React, { useState } from "react";
import { Download, Maximize2, Minimize2, ZoomIn, ZoomOut, RotateCcw, AlertTriangle, ChevronDown } from "lucide-react";
import { getAuthorizedAssetUrl } from "@/lib/api";
import type { HeatmapRecord } from "@/types";
import { Button, Card, cn } from "@/components/ui";
import { Elapsed } from "./ScanProgress";

type ViewMode = "original" | "resnet18_overlay" | "efficientnet_overlay" | "combined";

function ScanLayer({ url, opacity }: { url: string; opacity?: number }) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [attempt, setAttempt] = useState(0);
  const overlay = opacity !== undefined;
  const name = overlay ? "attention map" : "MRI scan";
  return (
    <>
      <img
        key={attempt}
        fetchPriority={overlay ? "auto" : "high"}
        src={url}
        onLoad={() => setState("ready")}
        onError={() => setState("failed")}
        alt={overlay ? "Grad-CAM Attention Overlay" : "Original MRI Scan"}
        className={cn("h-full w-full object-contain select-none", overlay && "pointer-events-none absolute inset-0")}
        style={{ opacity: state === "ready" ? (opacity ?? 100) / 100 : 0 }}
      />
      {state !== "ready" && (
        <div
          className={cn(
            "absolute inset-x-0 z-10 flex justify-center",
            overlay ? "bottom-4" : "top-1/2 -translate-y-1/2",
          )}
        >
          <div
            role="status"
            className="flex items-center gap-3 rounded-xl bg-slate-900/95 px-4 py-3 text-sm text-white"
          >
            {state === "loading" ? (
              <>
                <span className="size-4 rounded-full border-2 border-blue-300 border-t-transparent motion-safe:animate-spin" />
                Loading {name}
                <Elapsed />
              </>
            ) : (
              <>
                Could not load {name}.{" "}
                <button
                  type="button"
                  className="underline"
                  onClick={() => {
                    setState("loading");
                    setAttempt((n) => n + 1);
                  }}
                >
                  Retry
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}

export function MriHeatmapViewer(props: { caseId: string; heatmaps: HeatmapRecord[]; allowDownload?: boolean }) {
  return <Viewer key={props.caseId} {...props} />;
}

function Viewer({
  caseId,
  heatmaps,
  allowDownload = true,
}: {
  caseId: string;
  heatmaps: HeatmapRecord[];
  allowDownload?: boolean;
}) {
  const targetClass = heatmaps[0]?.target_class || "N/A";
  const isNoTumor = targetClass.toLowerCase() === "notumor";
  const [selectedMode, setMode] = useState<ViewMode | null>(null);
  const mode = !heatmaps.length ? "original" : (selectedMode ?? (isNoTumor ? "original" : "efficientnet_overlay"));
  const [opacity, setOpacity] = useState<number>(85);
  const [zoom, setZoom] = useState<number>(1);
  const [fullscreen, setFullscreen] = useState<boolean>(false);

  const originalUrl = getAuthorizedAssetUrl(`/api/v1/cases/${caseId}/image`);

  const getOverlayUrl = (): string | null => {
    if (mode === "original") return null;
    if (mode === "resnet18_overlay") {
      return getAuthorizedAssetUrl(`/api/v1/cases/${caseId}/heatmap-file/resnet18/overlay`);
    }
    if (mode === "efficientnet_overlay") {
      return getAuthorizedAssetUrl(`/api/v1/cases/${caseId}/heatmap-file/efficientnet_b0/overlay`);
    }
    return getAuthorizedAssetUrl(`/api/v1/cases/${caseId}/heatmap-file/ensemble/combined`);
  };

  const overlayUrl = getOverlayUrl();
  const disclaimer =
    heatmaps[0]?.disclaimer ||
    "Grad-CAM shows where the model focused. It cannot confirm tumour boundaries, segmentation, size, stage, location, or severity.";

  const viewerContent = (
    <div className="flex h-full min-h-0 flex-col gap-2.5">
      {/* Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-nowrap gap-1">
          {[
            { id: "original", label: "Original" },
            { id: "resnet18_overlay", label: "ResNet18" },
            { id: "efficientnet_overlay", label: "EfficientNet" },
            { id: "combined", label: "Combined" },
          ].map((btn) => (
            <button
              key={btn.id}
              disabled={!heatmaps.length && btn.id !== "original"}
              aria-pressed={mode === btn.id}
              onClick={() => setMode(btn.id as ViewMode)}
              className={cn(
                "disabled:opacity-50 rounded-md px-2 py-1 text-[11px] font-semibold transition-colors cursor-pointer whitespace-nowrap",
                mode === btn.id ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200",
              )}
            >
              {btn.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <Button
            aria-label="Zoom out"
            variant="outline"
            size="sm"
            onClick={() => setZoom((z) => Math.max(1, +(z - 0.25).toFixed(2)))}
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
          <span className="min-w-12 text-center text-xs font-mono">{Math.round(zoom * 100)}%</span>
          <Button
            aria-label="Zoom in"
            variant="outline"
            size="sm"
            onClick={() => setZoom((z) => Math.min(3, +(z + 0.25).toFixed(2)))}
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
          <Button aria-label="Reset zoom" variant="outline" size="sm" onClick={() => setZoom(1)}>
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
          <Button aria-label="Toggle full screen" variant="outline" size="sm" onClick={() => setFullscreen((f) => !f)}>
            {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </Button>
          {allowDownload && (
            <a
              aria-label="Download image"
              href={overlayUrl || originalUrl}
              download={`MarsShotX_${caseId}_${mode}.png`}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </div>

      {/* Canvas */}
      <div className="relative flex min-h-[240px] flex-1 items-center justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-950 dark:border-slate-800">
        <div
          className="relative h-full w-full transition-transform duration-150"
          style={{ transform: `scale(${zoom})`, transformOrigin: "center" }}
        >
          <ScanLayer url={originalUrl} />
          {overlayUrl && <ScanLayer key={mode} url={overlayUrl} opacity={opacity} />}
        </div>
      </div>

      {/* Opacity Slider & Target Class */}
      <div className="flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600 dark:text-slate-400">
        <div className="flex items-center gap-3">
          <span className="font-medium">Heatmap Opacity:</span>
          <input
            aria-label="Heatmap opacity"
            type="range"
            min={0}
            max={100}
            value={opacity}
            onChange={(e) => setOpacity(Number(e.target.value))}
            disabled={mode === "original"}
            className="w-32 accent-blue-600"
          />
          <span className="font-mono">{opacity}%</span>
        </div>
        <div>
          Target Class: <span className="font-semibold text-slate-900 dark:text-white capitalize">{targetClass}</span>
        </div>
      </div>

      {isNoTumor && (
        <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-2.5 text-[11px] text-blue-900">
          <strong>No Tumour Predicted:</strong> Defaulting to Original MRI. Switching to Grad-CAM shows normal brain
          regions the model used to support the <em>No Tumour</em> class — not a lesion.
        </div>
      )}

      <details className="group rounded-lg bg-amber-50 text-xs text-amber-900">
        <summary className="flex min-h-10 list-none items-center gap-2 rounded-lg px-3 py-2 font-medium hover:bg-amber-100/60 [&::-webkit-details-marker]:hidden">
          <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-amber-700" />
          AI attention map only. Clinical verification required.
          <ChevronDown
            aria-hidden="true"
            className="ml-auto size-4 shrink-0 transition-transform group-open:rotate-180"
          />
        </summary>
        <p className="pr-3 pb-3 pl-9 leading-relaxed">{disclaimer}</p>
      </details>
    </div>
  );

  if (fullscreen) {
    return (
      <div className="full-scan fixed inset-0 z-[80] flex flex-col bg-white p-6 dark:bg-slate-950 overflow-auto">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-base font-semibold">Full-Screen MRI & Dual Grad-CAM Viewer</h3>
          <Button aria-label="Toggle full screen" variant="outline" size="sm" onClick={() => setFullscreen(false)}>
            Close Full-Screen
          </Button>
        </div>
        {viewerContent}
      </div>
    );
  }

  return <Card className="flex h-full min-h-0 flex-col p-3.5">{viewerContent}</Card>;
}
