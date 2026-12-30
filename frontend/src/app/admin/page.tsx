"use client";

import React, { useEffect, useState } from "react";
import { Loader2, Play, Shield } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface AdminOverview {
  total_users: number;
  total_questions: number;
  total_attempts: number;
  total_solutions: number;
  flagged_ai_responses: number;
  total_ai_cost_usd: number;
  system_status: string;
}

interface EvalRow {
  id: string;
  evaluation_name: string;
  task_type: string;
  sample_count: number;
  metrics: Record<string, unknown>;
  limitations_note: string;
  created_at: string;
}

export default function AdminPage() {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [evals, setEvals] = useState<EvalRow[]>([]);
  const [running, setRunning] = useState<string>("");

  const load = () => {
    apiFetch<AdminOverview>("/admin/overview").then(setOverview).catch(() => {});
    apiFetch<EvalRow[]>("/admin/evaluations").then(setEvals).catch(() => {});
  };

  useEffect(() => {
    load();
  }, []);

  const runEval = async (task_type: "math_answer" | "error_classification") => {
    setRunning(task_type);
    try {
      await apiFetch("/admin/evaluations/run", {
        method: "POST",
        body: JSON.stringify({ task_type }),
      });
      load();
    } finally {
      setRunning("");
    }
  };

  return (
    <AppShell requireAdmin>
      <div className="space-y-6">
        <div className="flex items-center gap-2.5">
          <Shield className="h-6 w-6 text-violet-400" />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">Administration &amp; Evaluation</h1>
            <p className="text-sm text-slate-400">
              Monitor system health, AI usage cost, flagged responses, and live evaluation benchmarks.
            </p>
          </div>
        </div>

        {overview && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Users</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-white">{overview.total_users}</div>
            </div>
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Question Bank</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-white">{overview.total_questions}</div>
            </div>
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Flagged AI Analyses</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-amber-300">
                {overview.flagged_ai_responses}
              </div>
            </div>
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Attempts Logged</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-white">{overview.total_attempts}</div>
            </div>
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Solutions Analyzed</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-white">{overview.total_solutions}</div>
            </div>
            <div className="surface-card p-5">
              <div className="text-xs text-slate-400">Recorded AI Cost (USD)</div>
              <div className="mt-1 font-mono text-2xl font-semibold text-emerald-300">
                ${overview.total_ai_cost_usd.toFixed(4)}
              </div>
            </div>
          </div>
        )}

        <div className="surface-card space-y-4 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-white">Reproducible Model Evaluation Runs</h2>
              <p className="text-xs text-slate-400">Compare predictions live against internal expert-labelled ground truth.</p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => runEval("math_answer")}
                disabled={!!running}
                className="btn-primary py-1.5 text-xs"
              >
                {running === "math_answer" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                Run SymPy Eval
              </button>
              <button
                onClick={() => runEval("error_classification")}
                disabled={!!running}
                className="btn-secondary py-1.5 text-xs"
              >
                {running === "error_classification" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                Run Error Class Eval
              </button>
            </div>
          </div>

          <div className="space-y-2.5">
            {evals.map((ev) => (
              <div key={ev.id} className="rounded-lg border border-slate-800 bg-slate-950/60 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-100">{ev.evaluation_name}</span>
                  <span className="font-mono text-cyan-300">
                    n={ev.sample_count} · {String(ev.metrics.accuracy_pct ?? "not run")}%
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-400">{ev.limitations_note}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
