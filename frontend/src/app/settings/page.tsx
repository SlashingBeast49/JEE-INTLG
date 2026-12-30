"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AuthUser, useAuth } from "@/components/AuthProvider";
import { apiFetch } from "@/lib/api";

interface SessionItem {
  id: string;
  remember_me: boolean;
  ip_address: string | null;
  user_agent: string | null;
  last_seen_at: string;
  is_current: boolean;
}

export default function SettingsPage() {
  const { user, setUser, signOut } = useAuth();
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [consent, setConsent] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    setConsent(Boolean(user?.profile?.data_training_consent));
    apiFetch<SessionItem[]>("/auth/sessions").then(setSessions).catch(() => {});
  }, [user]);

  const toggleConsent = async () => {
    const next = !consent;
    setConsent(next);
    const updated = await apiFetch<AuthUser>("/auth/profile", {
      method: "PATCH",
      body: JSON.stringify({ data_training_consent: next }),
    });
    setUser(updated);
    setStatusMsg("Privacy consent preference updated.");
  };

  const handleRevokeAll = async () => {
    await apiFetch("/auth/sessions/revoke-all", { method: "POST" });
    await signOut();
    router.replace("/signin");
  };

  const handleDeleteAccount = async () => {
    const ok = window.confirm(
      "Permanently delete your account and all academic records? This action cannot be undone."
    );
    if (!ok) return;
    await apiFetch("/auth/account", { method: "DELETE" });
    setUser(null);
    router.replace("/");
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Account &amp; Security</h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage active sessions, privacy consent, and account data retention.
          </p>
        </div>

        {statusMsg && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200">
            {statusMsg}
          </div>
        )}

        <div className="surface-card space-y-4 p-6">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Privacy &amp; Model Training Consent
          </div>
          <label className="flex cursor-pointer items-start gap-3 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={consent}
              onChange={toggleConsent}
              className="mt-0.5 rounded border-slate-700 bg-slate-900 text-blue-500"
            />
            <span>
              Allow my anonymized academic submissions to be used for future educational model research.
              (Disabled by default — your records remain strictly private.)
            </span>
          </label>
        </div>

        <div className="surface-card space-y-4 p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Active Authenticated Sessions</h2>
            <button onClick={handleRevokeAll} className="btn-secondary py-1.5 text-xs">
              Sign Out All Devices
            </button>
          </div>
          <div className="space-y-2">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs"
              >
                <div>
                  <div className="font-medium text-slate-200">
                    {s.is_current ? "Current Session" : "Other Active Session"}{" "}
                    {s.remember_me && <span className="text-cyan-400">(Remember me)</span>}
                  </div>
                  <div className="text-[11px] text-slate-500">
                    IP: {s.ip_address || "unknown"} · Last seen: {new Date(s.last_seen_at).toLocaleString()}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="surface-card space-y-3 border-rose-500/25 p-6">
          <h2 className="text-sm font-semibold text-rose-300">Delete Account &amp; Personal Data</h2>
          <p className="text-xs text-slate-400">
            Permanently remove your profile, attempts, submitted solutions, Mistake DNA history, and active sessions.
          </p>
          <button
            onClick={handleDeleteAccount}
            className="inline-flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2 text-xs font-medium text-rose-200 hover:bg-rose-500/20"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Permanently Delete Account
          </button>
        </div>
      </div>
    </AppShell>
  );
}
