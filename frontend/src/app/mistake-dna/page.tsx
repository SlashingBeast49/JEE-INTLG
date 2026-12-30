"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Dna, Loader2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface MistakeDNAData {
  has_data: boolean;
  total_mistakes: number;
  unresolved_count: number;
  note: string;
  error_distribution: { category: string; label: string; count: number }[];
  topic_heatmap: { chapter_name: string; subject_name: string; total: number; top_category: string }[];
  historical_trends: { date: string; count: number }[];
  repeated_mistakes: {
    recurring_key: string;
    chapter_name: string;
    label: string;
    occurrences: number;
    is_recurring: boolean;
  }[];
  records: {
    id: string;
    label: string;
    chapter_name: string;
    summary: string;
    severity: number;
    resolved: boolean;
    occurred_at: string;
  }[];
}

export default function MistakeDNAPage() {
  const [data, setData] = useState<MistakeDNAData | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    apiFetch<MistakeDNAData>("/intelligence/mistake-dna")
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleResolve = async (id: string) => {
    await apiFetch(`/intelligence/mistakes/${id}/resolve`, { method: "PATCH" });
    load();
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Mistake DNA</h1>
          <p className="mt-1 text-sm text-slate-400">
            {data?.note || "Longitudinal analysis of recurring error patterns to guide focused revision."}
          </p>
        </div>

        {loading || !data ? (
          <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-violet-400" />
            Analyzing error records...
          </div>
        ) : !data.has_data ? (
          <div className="surface-card flex flex-col items-center justify-center p-10 text-center">
            <Dna className="mb-3 h-10 w-10 text-slate-600" />
            <h2 className="text-base font-medium text-white">No mistakes logged yet</h2>
            <p className="mt-1.5 max-w-md text-xs text-slate-400">
              Complete practice questions or analyze your derivations in Solution Intelligence to populate your Mistake DNA profile.
            </p>
            <Link href="/practice" className="btn-primary mt-5 py-2 text-xs">
              Open Practice Arena
            </Link>
          </div>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Total Logged Mistakes</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-white">{data.total_mistakes}</div>
              </div>
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Active (Unresolved)</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-amber-300">{data.unresolved_count}</div>
              </div>
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Recurring Patterns (2+)</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-rose-300">
                  {data.repeated_mistakes.filter((r) => r.is_recurring).length}
                </div>
              </div>
            </div>

            <div className="grid gap-5 lg:grid-cols-2">
              <div className="surface-card p-5">
                <h2 className="text-sm font-semibold text-white">Error Category Distribution</h2>
                <div className="mt-4 h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.error_distribution} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis type="number" stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                      <YAxis dataKey="label" type="category" stroke="#94a3b8" fontSize={11} width={140} />
                      <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid #1e2c4a", borderRadius: 8 }} />
                      <Bar dataKey="count" fill="#8b5cf6" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="surface-card p-5">
                <h2 className="text-sm font-semibold text-white">Historical Mistake Trend</h2>
                <div className="mt-4 h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.historical_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                      <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid #1e2c4a", borderRadius: 8 }} />
                      <Line type="monotone" dataKey="count" stroke="#f43f5e" strokeWidth={2.5} dot={{ r: 4 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="surface-card p-5">
              <h2 className="text-sm font-semibold text-white">Topic Mistake Heatmap</h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {data.topic_heatmap.map((h) => (
                  <div
                    key={h.chapter_name}
                    className={`rounded-lg border p-4 ${
                      h.total >= 3
                        ? "border-rose-500/40 bg-rose-500/10"
                        : h.total === 2
                        ? "border-amber-500/40 bg-amber-500/10"
                        : "border-slate-800 bg-slate-950/60"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-white">{h.chapter_name}</span>
                      <span className="font-mono text-xs text-slate-300">{h.total}</span>
                    </div>
                    <div className="mt-1 text-xs text-slate-400">
                      {h.subject_name} · Primary: {h.top_category.replaceAll("_", " ")}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="surface-card p-5">
              <h2 className="mb-3 text-sm font-semibold text-white">Detailed Mistake Log</h2>
              <div className="space-y-2.5">
                {data.records.map((rec) => (
                  <div
                    key={rec.id}
                    className="flex flex-col justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/50 p-3.5 sm:flex-row sm:items-center"
                  >
                    <div>
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-semibold text-amber-300">{rec.label}</span>
                        <span className="text-slate-500">· {rec.chapter_name}</span>
                        {rec.resolved && (
                          <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300">
                            RESOLVED
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-300">{rec.summary}</p>
                    </div>
                    {!rec.resolved && (
                      <button
                        onClick={() => handleResolve(rec.id)}
                        className="btn-secondary shrink-0 py-1.5 text-xs"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                        Mark Resolved
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
