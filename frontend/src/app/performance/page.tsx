"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, BarChart3, Loader2 } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface PerfData {
  has_data: boolean;
  total_attempts: number;
  accuracy: number;
  difficulty_adjusted_score: number;
  consistency_index: number;
  avg_time_seconds: number;
  difficulty_bands: { band: string; attempts: number; correct: number; accuracy: number; avg_time_seconds: number }[];
  forecast: {
    available: boolean;
    projected_accuracy_next_5?: number;
    lower_bound?: number;
    upper_bound?: number;
    trend_slope_per_attempt?: number;
    reason?: string;
    disclaimer: string;
  };
}

export default function PerformancePage() {
  const [data, setData] = useState<PerfData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<PerfData>("/intelligence/performance")
      .then(setData)
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Performance Intelligence</h1>
          <p className="mt-1 text-sm text-slate-400">
            Difficulty-adjusted statistical analytics with explicit uncertainty bands. No fabricated rank predictions.
          </p>
        </div>

        {loading || !data ? (
          <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-blue-400" />
            Computing statistical metrics...
          </div>
        ) : !data.has_data ? (
          <div className="surface-card flex flex-col items-center justify-center p-10 text-center">
            <BarChart3 className="mb-3 h-10 w-10 text-slate-600" />
            <h2 className="text-base font-medium text-white">Insufficient practice data</h2>
            <p className="mt-1.5 max-w-md text-xs text-slate-400">
              Attempt questions in the Practice Arena to unlock difficulty-adjusted accuracy and trend estimation.
            </p>
          </div>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Raw Accuracy</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-white">{data.accuracy}%</div>
              </div>
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Difficulty-Adjusted Score</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-cyan-300">
                  {data.difficulty_adjusted_score}%
                </div>
              </div>
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">14-Day Consistency Index</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-emerald-300">
                  {data.consistency_index}%
                </div>
              </div>
              <div className="surface-card p-5">
                <div className="text-xs text-slate-400">Average Time / Question</div>
                <div className="mt-2 font-mono text-2xl font-semibold text-white">
                  {data.avg_time_seconds}s
                </div>
              </div>
            </div>

            <div className="surface-card p-5">
              <h2 className="text-sm font-semibold text-white">Performance by Difficulty Band</h2>
              <div className="mt-4 h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.difficulty_bands}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="band" stroke="#94a3b8" fontSize={12} />
                    <YAxis stroke="#94a3b8" fontSize={12} domain={[0, 100]} />
                    <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid #1e2c4a", borderRadius: 8 }} />
                    <Bar dataKey="accuracy" name="Accuracy %" fill="#22d3ee" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="surface-card space-y-3 p-6">
              <h2 className="text-sm font-semibold text-white">Accuracy Trend Estimate (Uncertainty-Bounded)</h2>
              {data.forecast.available ? (
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
                    <div className="text-xs text-slate-400">Projected Next 5 Attempts</div>
                    <div className="mt-1 font-mono text-xl font-semibold text-white">
                      {data.forecast.projected_accuracy_next_5}%
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
                    <div className="text-xs text-slate-400">95% Uncertainty Interval</div>
                    <div className="mt-1 font-mono text-xl font-semibold text-cyan-300">
                      {data.forecast.lower_bound}% – {data.forecast.upper_bound}%
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
                    <div className="text-xs text-slate-400">Slope per Attempt</div>
                    <div className="mt-1 font-mono text-xl font-semibold text-violet-300">
                      {data.forecast.trend_slope_per_attempt}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-sm text-slate-300">{data.forecast.reason}</p>
              )}
              <div className="flex items-start gap-2 rounded-lg border border-amber-500/25 bg-amber-500/5 p-3 text-xs text-amber-200/90">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <span>{data.forecast.disclaimer}</span>
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
