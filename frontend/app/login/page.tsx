"use client";

import { Brand } from "@/components/Brand";
import "./login.css";
import Link from "next/link";
import React, { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, CheckCircle2, Mail, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, ErrorBanner, Input, useToast } from "@/components/ui";

import { DoctorCharacter as LoginCharacter } from "@/components/DoctorCharacter";

function SixDigitPinBoxes({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (next: string) => void;
  disabled?: boolean;
}) {
  const refs = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length: 6 }, (_, i) => value[i] || "");

  const updateAt = (index: number, char: string) => {
    const clean = char.replace(/\D/g, "");
    if (!clean) {
      const arr = digits.slice();
      arr[index] = "";
      onChange(arr.join(""));
      return;
    }
    if (clean.length > 1) {
      const pasted = clean.slice(0, 6);
      onChange(pasted);
      const focusIdx = Math.min(pasted.length, 5);
      refs.current[focusIdx]?.focus();
      return;
    }
    const arr = digits.slice();
    arr[index] = clean;
    onChange(arr.join(""));
    if (index < 5) {
      refs.current[index + 1]?.focus();
    }
  };

  const handleKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !digits[index] && index > 0) {
      refs.current[index - 1]?.focus();
    } else if (e.key === "ArrowLeft" && index > 0) {
      refs.current[index - 1]?.focus();
    } else if (e.key === "ArrowRight" && index < 5) {
      refs.current[index + 1]?.focus();
    }
  };

  return (
    <div className="grid grid-cols-6 gap-1.5 sm:gap-2.5">
      {digits.map((d, idx) => (
        <span key={idx} className="pin-slot" data-filled={Boolean(d)}>
          <input
            ref={(el) => {
              refs.current[idx] = el;
            }}
            type="password"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            disabled={disabled}
            value={d}
            onFocus={(e) => e.target.select()}
            onChange={(e) => updateAt(idx, e.target.value)}
            onKeyDown={(e) => handleKeyDown(idx, e)}
            aria-label={`PIN digit ${idx + 1}`}
            className="h-12 w-full rounded-xl border text-center"
          />
          {d && <span className="pin-dot" aria-hidden="true" />}
        </span>
      ))}
    </div>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const { toast } = useToast();

  const [mode, setMode] = useState<"login" | "change_pin">("login");
  const [email, setEmail] = useState("");
  const [pin, setPin] = useState("");
  const [newPin, setNewPin] = useState("");
  const [verifiedUser, setVerifiedUser] = useState<{ full_name: string; role: string } | null>(null);
  const [wrongPinEntered, setWrongPinEntered] = useState(false);
  const [loading, setLoading] = useState(false);
  const [redirecting, setRedirecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resetSignIn = () => {
    setPin("");
    setNewPin("");
    setEmail("");
    setVerifiedUser(null);
    setWrongPinEntered(false);
    setMode("login");
    setError(null);
  };

  const roleLabel = (role: string) => {
    if (role === "super_admin") return "Super Admin";
    if (role === "technician") return "MRI Team";
    if (role === "doctor") return "Doctor";
    return "Staff";
  };

  const handleContinueEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setWrongPinEntered(false);
    setLoading(true);
    try {
      const res = await api.lookupEmail(email.trim());
      if (res.role === "patient") {
        setVerifiedUser(null);
        setError("Staff login only (MRI Team, Doctor, Admin). Patients can view reports directly in CareSync Assistant.");
        return;
      }
      setVerifiedUser({ full_name: res.full_name, role: res.role });
      setPin("");
    } catch (err) {
      setVerifiedUser(null);
      setError(err instanceof Error ? err.message : "Account not found for this email.");
    } finally {
      setLoading(false);
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(pin)) {
      setError("Please enter all 6 digits of your PIN.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.login(email.trim(), pin);
      setRedirecting(true);
      toast(`Welcome, ${res.user.full_name}`, "success");
      if (res.user.role === "super_admin") router.replace("/admin");
      else if (res.user.role === "technician") router.replace("/technician");
      else if (res.user.role === "doctor") router.replace("/doctor");
      else router.replace("/");
    } catch (err) {
      setPin("");
      setWrongPinEntered(true);
      setError(err instanceof Error ? err.message : "Invalid 6-digit PIN.");
    } finally {
      setLoading(false);
    }
  };

  const handleResetPinSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(pin) || !/^\d{6}$/.test(newPin)) {
      setError("Please enter both your current and new 6-digit numeric PINs.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.changePin(email.trim(), pin, newPin);
      toast(res.message, "success");
      setPin("");
      setNewPin("");
      setWrongPinEntered(false);
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset PIN.");
    } finally {
      setLoading(false);
    }
  };

  const stage = useRef<HTMLDivElement>(null);
  const exit = (event: { preventDefault(): void }) => {
    resetSignIn();
    const panel = stage.current;
    if (!panel || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    event.preventDefault();
    if (panel.inert) return;
    panel.inert = true;
    const slide = panel.animate(
      [
        { opacity: 1, transform: "none" },
        { opacity: 0, transform: "translateY(32px) scale(.96)" },
      ],
      { duration: 230, easing: "ease-in", fill: "forwards" },
    );
    slide.onfinish = () => window.location.replace("/");
  };

  if (redirecting) {
    return (
      <div className="min-h-dvh w-full bg-[#f4f7fc] px-[4vw] py-6">
        <div className="mb-6 flex items-center justify-between border-b border-slate-200/80 pb-4">
          <div className="space-y-2">
            <div className="h-7 w-56 animate-pulse rounded-lg bg-slate-200/80" />
            <div className="h-3.5 w-80 animate-pulse rounded bg-slate-200/60" />
          </div>
          <div className="flex items-center gap-2 text-xs font-medium text-blue-700">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
            Opening workspace…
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
    <main className="signin">
      <header className="absolute inset-x-0 top-0 z-10 flex items-center justify-between px-[4vw] py-5">
        <Link href="/" onNavigate={exit} className="inline-flex">
          <Brand />
        </Link>
        <Link href="/" onNavigate={exit} aria-label="Exit sign in and return home" className="signin-exit">
          Exit <X size={17} />
        </Link>
      </header>
      <svg className="pulse-line" viewBox="0 0 1440 180" fill="none" aria-hidden="true">
        <path
          id="signin-trace"
          pathLength="100"
          d="M0 95H128 Q142 95 149 82 T170 95 H208 L226 120 L247 12 L271 164 L289 78 L305 95 H335 Q358 51 382 95 H1050 Q1070 95 1084 82 T1106 95 H1142 L1158 120 L1180 12 L1204 164 L1222 78 L1238 95 H1270 Q1293 51 1317 95 H1440"
        />
        <use href="#signin-trace" />
      </svg>
      <div ref={stage} className="signin-stage relative w-full max-w-[460px]">
        <div className="doctor-guide">
          <LoginCharacter />
          <div className="doctor-message" role="status" aria-atomic="true">
            <p key={mode + Boolean(verifiedUser) + wrongPinEntered}>
              {mode === "change_pin" ? (
                <>
                  <strong>Let’s reset your PIN.</strong>Enter your current PIN, then choose a new one.
                </>
              ) : wrongPinEntered ? (
                <>
                  <strong>Let’s try again.</strong>Check your PIN or use the reset option below.
                </>
              ) : verifiedUser ? (
                <>
                  <strong className="wrap-anywhere">
                    <CheckCircle2 aria-hidden="true" className="mr-1.5 inline size-4 align-[-2px]" />
                    {verifiedUser.full_name}
                  </strong>
                  <span className="block text-xs wrap-anywhere text-slate-600">{email.trim()}</span>
                  {verifiedUser.full_name.trim().toLowerCase() !== roleLabel(verifiedUser.role).toLowerCase() && (
                    <span className="mt-2 inline-block rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                      {roleLabel(verifiedUser.role)}
                    </span>
                  )}
                </>
              ) : (
                <>
                  <strong>Hi there!</strong>Enter your email address to sign in.
                </>
              )}
            </p>
          </div>
        </div>
        <div className="signin-card relative rounded-[26px] p-6 sm:p-10">
          <div key={mode + Boolean(verifiedUser)} className="mb-7 text-center">
            <h1 className="text-[26px] font-semibold tracking-tight text-slate-900">
              {mode === "login" && !verifiedUser && "Staff sign in"}
              {mode === "login" && verifiedUser && "Enter security PIN"}
              {mode === "change_pin" && "Reset your 6-digit PIN"}
            </h1>
          </div>

          {error && (
            <div className="mb-5 space-y-2">
              <ErrorBanner message={error} />
              {mode === "login" && wrongPinEntered && (
                <div className="text-right">
                  <button
                    type="button"
                    onClick={() => {
                      setError(null);
                      setPin("");
                      setNewPin("");
                      setMode("change_pin");
                    }}
                    className="text-xs font-semibold text-blue-600 hover:underline cursor-pointer"
                  >
                    Wrong PIN? Reset PIN &rarr;
                  </button>
                </div>
              )}
            </div>
          )}

          {mode === "login" && !verifiedUser && (
            <form autoComplete="off" onSubmit={handleContinueEmail} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Email Address</label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute top-3.5 left-3.5 h-4 w-4 text-slate-400" />
                  <Input
                    type="email"
                    required
                    autoFocus
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@hospital.org"
                    className="h-11 rounded-xl border-slate-200 bg-slate-50/40 pl-10 focus:bg-white"
                  />
                </div>
              </div>
              <Button
                type="submit"
                disabled={loading || !email.includes("@")}
                className="h-11 w-full rounded-xl bg-blue-600 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
              >
                {loading ? "Verifying..." : "Continue with Email"}
                {!loading && <ArrowRight className="h-4 w-4" />}
              </Button>
            </form>
          )}

          {mode === "login" && verifiedUser && (
            <form autoComplete="off" onSubmit={handleLoginSubmit} className="space-y-5">
              <div>
                <label className="mb-2 block text-xs font-medium text-slate-700">6-Digit PIN</label>
                <SixDigitPinBoxes value={pin} onChange={setPin} disabled={loading} />
              </div>

              <div className="flex gap-2.5">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setVerifiedUser(null);
                    setPin("");
                    setError(null);
                    setWrongPinEntered(false);
                  }}
                  className="h-11 rounded-xl"
                >
                  <ArrowLeft aria-label="Back" className="h-4 w-4" />
                </Button>
                <Button
                  type="submit"
                  disabled={loading || pin.length !== 6}
                  className="h-11 flex-1 rounded-xl bg-blue-600 text-sm font-semibold text-white shadow-sm hover:bg-blue-700"
                >
                  {loading ? "Signing in..." : "Sign In"}
                </Button>
              </div>
            </form>
          )}

          {mode === "change_pin" && (
            <form autoComplete="off" onSubmit={handleResetPinSubmit} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Email Address</label>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@hospital.org"
                  className="h-11 rounded-xl border-slate-200"
                />
              </div>

              <div>
                <label className="mb-2 block text-xs font-medium text-slate-700">Current 6-Digit PIN</label>
                <SixDigitPinBoxes value={pin} onChange={setPin} disabled={loading} />
              </div>

              <div>
                <label className="mb-2 block text-xs font-medium text-slate-700">New 6-Digit PIN</label>
                <SixDigitPinBoxes value={newPin} onChange={setNewPin} disabled={loading} />
              </div>

              <div className="flex gap-2.5 pt-1">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setError(null);
                    setPin("");
                    setNewPin("");
                    setMode("login");
                  }}
                  className="h-11 rounded-xl"
                >
                  <ArrowLeft aria-label="Back" className="h-4 w-4" />
                </Button>
                <Button
                  type="submit"
                  disabled={loading}
                  className="h-11 flex-1 rounded-xl bg-blue-600 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  {loading ? "Updating..." : "Update 6-Digit PIN"}
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}
