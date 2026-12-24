"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import {
  ScanLine,
  Calendar,
  Clock3,
  FileCheck2,
  AlertTriangle,
  Users,
  Stethoscope,
  Mail,
  Activity,
  AlertCircle,
  CheckCircle2,
  Info,
  X,
} from "lucide-react";

export function cn(...classes: Array<string | false | null | undefined>) {
  return classes.filter(Boolean).join(" ");
}

export function Card({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "min-w-0 relative overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_3px_10px_#162e5406] transition-shadow",
        className,
      )}
    >
      {children}
    </div>
  );
}

const metricIcons = {
  scan: [ScanLine, "bg-blue-50 text-blue-600"],
  waiting: [Clock3, "bg-amber-50 text-amber-700"],
  complete: [FileCheck2, "bg-emerald-50 text-emerald-700"],
  flagged: [AlertTriangle, "bg-rose-50 text-rose-600"],
  calendar: [Calendar, "bg-violet-50 text-violet-600"],
  people: [Users, "bg-indigo-50 text-indigo-600"],
  doctor: [Stethoscope, "bg-teal-50 text-teal-700"],
  mail: [Mail, "bg-sky-50 text-sky-700"],
  processing: [Activity, "bg-violet-50 text-violet-600"],
} as const;

export function Metric({
  icon,
  label,
  value,
  detail,
}: {
  icon: keyof typeof metricIcons;
  label: string;
  value: number | string;
  detail?: string;
}) {
  const [Icon, tone] = metricIcons[icon];
  return (
    <Card className="p-4 xl:p-5 hover:border-blue-200 hover:shadow-md">
      <span className={cn("mb-3 grid size-10 place-items-center rounded-xl", tone)}>
        <Icon size={21} />
      </span>
      <p className="text-sm font-medium text-slate-600">{label}</p>
      <p className="mt-2 text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </Card>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  disabled,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "outline" | "danger" | "ghost";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary: "bg-blue-600 text-white hover:bg-blue-700 shadow-xs",
    secondary: "bg-slate-900 text-white hover:bg-slate-800",
    outline: "border border-slate-200 bg-white text-slate-700 hover:bg-blue-50/60 hover:border-blue-200",
    danger: "bg-rose-600 text-white hover:bg-rose-700",
    ghost: "text-slate-600 hover:bg-slate-100",
  };
  const sizes = {
    sm: "px-3 py-2 text-[13px]",
    md: "px-4 py-2 text-sm",
    lg: "px-5 py-2.5 text-sm",
  };
  return (
    <button
      disabled={disabled}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-all focus:outline-none focus:ring-2 focus:ring-blue-500/30 disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer",
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15",
        className,
      )}
      {...props}
    />
  );
}

export function Select({ className, children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15",
        className,
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let tone = "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700";
  if (["healthy", "available", "configured", "approved", "completed", "verified", "sent", "scheduled"].includes(s)) {
    tone =
      "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800";
  } else if (["pending", "awaiting_review", "draft", "preview", "rescheduled", "in_review"].includes(s)) {
    tone = "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800";
  } else if (
    ["uploaded", "validating", "preprocessing", "inferring", "gradcam", "agent_analysis", "running"].includes(s)
  ) {
    tone = "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/60 dark:text-sky-300 dark:border-sky-800";
  } else if (["offline", "error", "access_denied", "model_missing", "missing_credentials", "failed", "rejected", "cancelled", "expired", "flagged", "ai_incomplete"].includes(s)) {
    tone = "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800";
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 before:size-1.5 before:rounded-full before:bg-current py-0.5 text-xs font-medium capitalize",
        tone,
      )}
    >
      {s === "ai_incomplete" ? "AI draft incomplete" : status.replace(/_/g, " ")}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "animate-pulse rounded-2xl border border-slate-200/70 bg-gradient-to-r from-slate-100 via-blue-50/40 to-slate-100",
        className,
      )}
    />
  );
}

export function EmptyState({
  icon,
  title,
  description,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 p-10 text-center dark:border-slate-700">
      <div className="mb-3 rounded-full bg-slate-100 p-3 text-slate-500 dark:bg-slate-800 dark:text-slate-400">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
      <p className="mt-1 max-w-sm text-xs text-slate-500 dark:text-slate-400">{description}</p>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const dialog = React.useRef<HTMLDialogElement>(null);
  React.useEffect(() => {
    if (open) dialog.current?.showModal();
    else dialog.current?.close();
  }, [open]);
  return (
    <dialog
      aria-label={title}
      ref={dialog}
      onCancel={onCancel}
      className="m-auto w-[min(92vw,480px)] rounded-2xl backdrop:bg-slate-950/50 backdrop:backdrop-blur-xs"
    >
      <Card className="w-full max-w-md p-6">
        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">{description}</p>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <Button variant="outline" onClick={onCancel}>
            Cancel
          </Button>
          <Button onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </Card>
    </dialog>
  );
}

interface ToastItem {
  id: number;
  type: "success" | "error" | "info";
  message: string;
}

const ToastContext = createContext<{ toast: (message: string, type?: "success" | "error" | "info") => void }>({
  toast: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);

  const toast = useCallback((message: string, type: "success" | "error" | "info" = "info") => {
    const id = Date.now() + Math.random();
    setItems((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setItems((prev) => prev.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div className="fixed right-4 bottom-4 z-[100] flex max-w-sm flex-col gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            className={cn(
              "appear flex items-center gap-2.5 rounded-lg border px-4 py-3 text-sm shadow-lg",
              item.type === "success" && "border-emerald-200 bg-emerald-50 text-emerald-900",
              item.type === "error" && "border-rose-200 bg-rose-50 text-rose-900",
              item.type === "info" && "border-slate-200 bg-white text-slate-900",
            )}
          >
            {item.type === "success" && <CheckCircle2 className="h-4 w-4 text-emerald-600" />}
            {item.type === "error" && <AlertCircle className="h-4 w-4 text-rose-600" />}
            {item.type === "info" && <Info className="h-4 w-4 text-teal-600" />}
            <span className="flex-1">{item.message}</span>
            <button
              onClick={() => setItems((prev) => prev.filter((x) => x.id !== item.id))}
              className="text-slate-400 hover:text-slate-600"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
