"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Brain,
  CheckCircle2,
  Clock,
  Flame,
  Loader2,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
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
import { useAuth } from "@/components/AuthProvider";
import { apiFetch } from "@/lib/api";

interface DashboardData {
  is_new_student: boolean;
  summary: {
    overall_mastery: number;
    total_attempts: number;
    correct_attempts: number;
    accuracy: number;
    avg_time_seconds: number;
    active_days_last_14: number;
    solutions_analyzed: number;
    unresolved_mistakes: number;
  };
  subject_performance: {
    subject_id: string;
    code: string;
    name: string;
    attempts: number;
    correct: number;
    accuracy: number;
    avg_mastery: number;
  }[];
  chapter_mastery: {
    chapter_id: string;
    chapter_name: string;
    subject_name: string;
    attempts: number;
    accuracy: number;
    mastery_score: number;
  }[];
  weakest_concepts: { chapter_id: string; chapter_name: string; subject_name: string; mastery_score: number; accuracy: number; attempts: number }[];
  strongest_concepts: { chapter_id: string; chapter_name: string; subject_name: string; mastery_score: number; accuracy: number; attempts: number }[];
  learning_trends: { date: string; attempts: number; correct: number; accuracy: number }[];
  recent_mistakes: { id: string; error_category: string; summary: string; chapter_name: string; occurred_at: string }[];
  recent_tests: { id: string; title: string; score_awarded: number; max_score: number; accuracy: number }[];
  recommendations: { id: string; priority: number; title: string; rationale: string; action_url: string }[];
  milestones: { title: string; achieved: boolean; progress: number; target: number }[];
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<DashboardData>("/intelligence/dashboard")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard."))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell>
      {loading ? (
        <div className="flex min-h-[50vh] items-center justify-center text-slate-400">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-blue-400" />
          Loading your intelligence profile...
        </div>
      ) : error || !data ? (
        <div className="surface-card p-6 text-sm text-rose-300">{error || "Unable to load data."}</div>
      ) : (
        <div className="space-y-6">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-white">
                Welcome back, {user?.full_name.split(" ")[0]}
              </h1>
              <p className="mt-1 text-sm text-slate-400">
                Every metric below is computed strictly from your recorded attempts, solutions, and tests.
              </p>
            </div>
            <div className="flex gap-2.5">
              <Link href="/practice" className="btn-primary py-2 text-xs">
                <Target className="h-3.5 w-3.5" />
                Adaptive Practice
              </Link>
              <Link href="/solution-intelligence" className="btn-secondary py-2 text-xs">
                <Brain className="h-3.5 w-3.5" />
                Solution Lab
              </Link>
            </div>
          </div>

          {data.is_new_student ? (
            <div className="surface-card border-blue-500/25 p-8">
              <div className="flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
                <div className="max-w-xl">
                  <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-300">
                    <Sparkles className="h-3.5 w-3.5" />
                    Clean Student Baseline
                  </div>
                  <h2 className="text-xl font-semibold text-white">No practice records yet</h2>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">
                    JEE Intelligence never displays fabricated charts or dummy scores. Complete a quick
                    diagnostic set or analyze your first solution derivation to unlock chapter mastery,
                    Mistake DNA heatmaps, and personalized daily recommendations.
                  </p>
                </div>
                <div className="flex flex-col gap-2.5 sm:flex-row">
                  <Link href="/practice" className="btn-primary">
                    Start Diagnostic Practice
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                  <Link href="/solution-intelligence" className="btn-secondary">
                    Try Solution Intelligence
                  </Link>
                </div>
              </div>
            </div>
          ) : (
            <>
              {/* KPI cards */}
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="surface-card p-5">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Overall Mastery</span>
                    <TrendingUp className="h-4 w-4 text-blue-400" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-semibold text-white">
                    {data.summary.overall_mastery.toFixed(1)}
                    <span className="text-sm font-normal text-slate-500"> / 100</span>
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    Across {data.chapter_mastery.length} practiced chapter(s)
                  </div>
                </div>

                <div className="surface-card p-5">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Accuracy</span>
                    <Activity className="h-4 w-4 text-emerald-400" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-semibold text-white">
                    {data.summary.accuracy.toFixed(1)}%
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    {data.summary.correct_attempts} correct of {data.summary.total_attempts} attempts
                  </div>
                </div>

                <div className="surface-card p-5">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Avg Solve Speed</span>
                    <Clock className="h-4 w-4 text-cyan-400" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-semibold text-white">
                    {data.summary.avg_time_seconds.toFixed(0)}s
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    {data.summary.solutions_analyzed} solution(s) analyzed in Lab
                  </div>
                </div>

                <div className="surface-card p-5">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Consistency (14d)</span>
                    <Flame className="h-4 w-4 text-amber-400" />
                  </div>
                  <div className="mt-2 font-mono text-2xl font-semibold text-white">
                    {data.summary.active_days_last_14}
                    <span className="text-sm font-normal text-slate-500"> days</span>
                  </div>
                  <div className="mt-1 text-xs text-slate-400">
                    {data.summary.unresolved_mistakes} active mistake(s) tracked
                  </div>
                </div>
              </div>

              {/* Charts Row */}
              <div className="grid gap-5 lg:grid-cols-2">
                <div className="surface-card p-5">
                  <h2 className="text-sm font-semibold text-white">Subject-Wise Performance</h2>
                  <p className="mb-4 text-xs text-slate-400">Actual accuracy (%) and mastery score by subject</p>
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.subject_performance}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                        <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 100]} />
                        <Tooltip
                          contentStyle={{ background: "#0b1120", border: "1px solid #1e2c4a", borderRadius: 8 }}
                        />
                        <Bar dataKey="accuracy" name="Accuracy %" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                        <Bar dataKey="avg_mastery" name="Mastery" fill="#22d3ee" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="surface-card p-5">
                  <h2 className="text-sm font-semibold text-white">Learning Trend (Last 14 Days)</h2>
                  <p className="mb-4 text-xs text-slate-400">Daily accuracy progression across recorded practice dates</p>
                  <div className="h-60 w-full">
                    {data.learning_trends.length === 0 ? (
                      <div className="flex h-full items-center justify-center text-xs text-slate-500">
                        More practice days are needed to display a daily trend line.
                      </div>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={data.learning_trends}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                          <XAxis dataKey="date" stroke="#94a3b8" fontSize={11} />
                          <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 100]} />
                          <Tooltip
                            contentStyle={{ background: "#0b1120", border: "1px solid #1e2c4a", borderRadius: 8 }}
                          />
                          <Line type="monotone" dataKey="accuracy" name="Accuracy %" stroke="#8b5cf6" strokeWidth={2.5} dot={{ r: 4 }} />
                        </LineChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                </div>
              </div>

              {/* Weak / Strong & Mistakes */}
              <div className="grid gap-5 lg:grid-cols-3">
                <div className="surface-card p-5">
                  <h3 className="text-sm font-semibold text-white">Weakest Chapters</h3>
                  <div className="mt-3 space-y-2.5">
                    {data.weakest_concepts.length === 0 ? (
                      <p className="text-xs text-slate-500">No chapter mastery recorded yet.</p>
                    ) : (
                      data.weakest_concepts.map((c) => (
                        <div key={c.chapter_id} className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
                          <div className="flex items-center justify-between text-xs font-medium text-slate-200">
                            <span className="truncate">{c.chapter_name}</span>
                            <span className="font-mono text-rose-400">{c.mastery_score.toFixed(0)}</span>
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {c.subject_name} · {c.accuracy.toFixed(0)}% across {c.attempts} attempt(s)
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="surface-card p-5">
                  <h3 className="text-sm font-semibold text-white">Strongest Chapters</h3>
                  <div className="mt-3 space-y-2.5">
                    {data.strongest_concepts.length === 0 ? (
                      <p className="text-xs text-slate-500">Practice more topics to identify strengths.</p>
                    ) : (
                      data.strongest_concepts.map((c) => (
                        <div key={c.chapter_id} className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
                          <div className="flex items-center justify-between text-xs font-medium text-slate-200">
                            <span className="truncate">{c.chapter_name}</span>
                            <span className="font-mono text-emerald-400">{c.mastery_score.toFixed(0)}</span>
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {c.subject_name} · {c.accuracy.toFixed(0)}% across {c.attempts} attempt(s)
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="surface-card p-5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">Recent Mistakes</h3>
                    <Link href="/mistake-dna" className="text-xs text-blue-400 hover:text-blue-300">
                      Mistake DNA →
                    </Link>
                  </div>
                  <div className="mt-3 space-y-2.5">
                    {data.recent_mistakes.length === 0 ? (
                      <p className="text-xs text-slate-500">No mistakes logged.</p>
                    ) : (
                      data.recent_mistakes.slice(0, 4).map((m) => (
                        <div key={m.id} className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
                          <div className="text-xs font-medium text-amber-300">
                            {m.error_category.replaceAll("_", " ")}
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">{m.summary}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </>
          )}

          {/* Recommendations & Milestones */}
          <div className="grid gap-5 lg:grid-cols-3">
            <div className="surface-card p-5 lg:col-span-2">
              <h2 className="text-sm font-semibold text-white">Recommended Next Actions</h2>
              <div className="mt-3 space-y-3">
                {data.recommendations.map((rec) => (
                  <div
                    key={rec.id}
                    className="flex flex-col justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/50 p-4 sm:flex-row sm:items-center"
                  >
                    <div>
                      <div className="text-sm font-medium text-slate-100">{rec.title}</div>
                      <p className="mt-1 text-xs text-slate-400">{rec.rationale}</p>
                    </div>
                    <Link href={rec.action_url} className="btn-secondary shrink-0 py-1.5 text-xs">
                      Open
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                ))}
              </div>
            </div>

            <div className="surface-card p-5">
              <h2 className="text-sm font-semibold text-white">Learning Milestones</h2>
              <div className="mt-3 space-y-3">
                {data.milestones.map((ms) => (
                  <div key={ms.title} className="rounded-lg border border-slate-800/80 bg-slate-950/50 p-3">
                    <div className="flex items-center justify-between text-xs">
                      <span className={ms.achieved ? "font-medium text-emerald-300" : "text-slate-300"}>
                        {ms.achieved && <CheckCircle2 className="mr-1.5 inline h-3.5 w-3.5" />}
                        {ms.title}
                      </span>
                      <span className="font-mono text-slate-400">
                        {ms.progress}/{ms.target}
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 rounded-full bg-slate-800">
                      <div
                        className={`h-full rounded-full ${ms.achieved ? "bg-emerald-500" : "bg-blue-500"}`}
                        style={{ width: `${Math.min(100, (ms.progress / ms.target) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
