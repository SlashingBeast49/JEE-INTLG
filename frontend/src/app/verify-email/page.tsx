"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { AuthLayout } from "@/components/AuthLayout";
import { apiFetch } from "@/lib/api";

function VerifyEmailContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";

  const [status, setStatus] = useState<"idle" | "verifying" | "success" | "error">(
    token ? "verifying" : "idle"
  );
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendMsg, setResendMsg] = useState("");
  const [resending, setResending] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    apiFetch<{ message: string }>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    })
      .then((res) => {
        if (!active) return;
        setStatus("success");
        setMessage(res.message);
      })
      .catch((err) => {
        if (!active) return;
        setStatus("error");
        setMessage(err instanceof Error ? err.message : "Verification failed.");
      });
    return () => {
      active = false;
    };
  }, [token]);

  const handleResend = async (e: React.FormEvent) => {
    e.preventDefault();
    setResending(true);
    setResendMsg("");
    try {
      const res = await apiFetch<{ message: string }>("/auth/resend-verification", {
        method: "POST",
        body: JSON.stringify({ email: resendEmail }),
      });
      setResendMsg(res.message);
    } catch (err) {
      setResendMsg(err instanceof Error ? err.message : "Could not resend verification email.");
    } finally {
      setResending(false);
    }
  };

  return (
    <AuthLayout
      title="Email verification"
      subtitle="Verify your address to secure password recovery and account notifications."
    >
      <div className="space-y-5">
        {status === "verifying" && (
          <div className="flex items-center justify-center gap-2 py-4 text-sm text-slate-300">
            <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
            Verifying your token...
          </div>
        )}
        {status === "success" && (
          <div className="flex items-start gap-2.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            <span>{message}</span>
          </div>
        )}
        {status === "error" && (
          <div className="flex items-start gap-2.5 rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <span>{message}</span>
          </div>
        )}

        <form onSubmit={handleResend} className="space-y-3 border-t border-slate-800/80 pt-4">
          <p className="text-xs font-medium text-slate-300">Need a new verification link?</p>
          <input
            type="email"
            required
            value={resendEmail}
            onChange={(e) => setResendEmail(e.target.value)}
            placeholder="you@example.com"
            className="input-field"
          />
          <button type="submit" disabled={resending} className="btn-secondary w-full">
            {resending && <Loader2 className="h-4 w-4 animate-spin" />}
            Resend Verification Email
          </button>
          {resendMsg && <p className="text-xs text-cyan-300">{resendMsg}</p>}
        </form>

        <Link href="/signin" className="btn-primary w-full">
          Go to Sign In
        </Link>
      </div>
    </AuthLayout>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-obsidian" />}>
      <VerifyEmailContent />
    </Suspense>
  );
}
