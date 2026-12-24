"use client";

import React, { useEffect, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import { LogOut } from "lucide-react";
import { clearAuthSession, getStoredUser } from "@/lib/api";
import type { AuthUser, UserRole } from "@/types";
import { Brand } from "./Brand";
import { Button } from "@/components/ui";

function subscribeToSession(refresh: () => void) {
  window.addEventListener("storage", refresh);
  return () => window.removeEventListener("storage", refresh);
}

export interface TopNavTab {
  id: string;
  label: string;
  icon?: React.ReactNode;
}

export function AppShell({
  requiredRole,
  title,
  subtitle,
  tabs,
  activeTab,
  onTabChange,
  headerActions,
  children,
}: {
  requiredRole: UserRole;
  title: string;
  subtitle?: string;
  tabs?: TopNavTab[];
  activeTab?: string;
  onTabChange?: (tabId: string) => void;
  headerActions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const session = useSyncExternalStore(
    subscribeToSession,
    () => JSON.stringify(getStoredUser()),
    () => undefined,
  );
  const user: AuthUser | null = session ? JSON.parse(session) : null;

  useEffect(() => {
    if (session !== undefined && user?.role !== requiredRole) router.replace("/login");
  }, [session, user?.role, requiredRole, router]);

  const handleLogout = () => {
    clearAuthSession();
    // Discard retained portal and login state at the session boundary.
    window.location.replace("/login");
  };

  if (!user || user.role !== requiredRole) {
    return (
      <div className="min-h-dvh w-full bg-[#f4f7fc] px-[4vw] py-6">
        <div className="mb-6 flex items-center justify-between border-b border-slate-200/80 pb-4">
          <div className="space-y-2">
            <div className="h-7 w-56 animate-pulse rounded-lg bg-slate-200/80" />
            <div className="h-3.5 w-80 animate-pulse rounded bg-slate-200/60" />
          </div>
          <div className="flex items-center gap-2 text-xs font-medium text-blue-700">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
            Loading portal…
          </div>
        </div>
        <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-2xl border border-slate-200/70 bg-white" />
          ))}
        </div>
        <div className="h-96 animate-pulse rounded-2xl border border-slate-200/70 bg-white" />
      </div>
    );
  }

  return (
    <div className="portal min-h-dvh w-full bg-[#f4f7fc] text-slate-900">
      <main className="px-[4vw] py-5 xl:py-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-4">
          <div className="flex flex-wrap items-center gap-4">
            <div>
              <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{title}</h1>
              {subtitle && <p className="mt-0.5 text-xs text-slate-600">{subtitle}</p>}
            </div>
            {tabs && onTabChange && (
              <nav className="flex flex-wrap items-center gap-1 rounded-full border border-slate-200 bg-white p-1 shadow-xs">
                {tabs.map((t) => (
                  <button
                    key={t.id}
                    aria-current={activeTab === t.id ? "page" : undefined}
                    onClick={() => onTabChange(t.id)}
                    className="flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium text-slate-600 transition cursor-pointer hover:text-blue-700 aria-[current]:bg-blue-600 aria-[current]:text-white [&_svg]:size-3.5"
                  >
                    {t.icon}
                    {t.label}
                  </button>
                ))}
              </nav>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {headerActions}
            <Button
              variant="outline"
              size="sm"
              className="rounded-full"
              aria-label="Sign out"
              title={`Sign out (${user.full_name})`}
              onClick={handleLogout}
            >
              <LogOut size={15} />
              <span>Sign out</span>
            </Button>
          </div>
        </div>
        {children}
      </main>
    </div>
  );
}
