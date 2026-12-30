"use client";

import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Brain,
  CheckCircle2,
  Flag,
  ImagePlus,
  Loader2,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MathText } from "@/components/MathText";
import { apiFetch } from "@/lib/api";

interface SolutionResponse {
  id: string;
  status: string;
  image_count: number;
  ocr_extracted_text: string;
  steps: {
    step_number: number;
    raw_text: string;
    parsed_math_expr: string | null;
    is_valid: boolean | null;
    validation_note: string;
    error_category: string | null;
    is_first_error: boolean;
  }[];
  analysis: {
    id: string;
    provider: string;
    model_name: string;
    correctness_status: string;
    mathematical_correctness: boolean | null;
    conceptual_understanding_status: string;
    confidence: number;
    primary_error_category: string;
    detected_concept_name: string;
    first_incorrect_step_number: number | null;
    student_approach_summary: string;
    principles_applied: string[];
    explanation_markdown: string;
    correct_approach_markdown: string;
    recommended_action: string;
    flagged_by_user: boolean;
  } | null;
}

function SolutionIntelligenceInner() {
  const searchParams = useSearchParams();
  const questionId = searchParams.get("question_id") || "";

  const [problem, setProblem] = useState("");
  const [expectedAns, setExpectedAns] = useState("");
  const [studentAns, setStudentAns] = useState("");
  const [explanation, setExplanation] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SolutionResponse | null>(null);
  const [flaggedMsg, setFlaggedMsg] = useState("");

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setFlaggedMsg("");
    setSubmitting(true);
    try {
      const form = new FormData();
      if (questionId) form.append("question_id", questionId);
      form.append("problem_statement", problem);
      form.append("expected_answer", expectedAns);
      form.append("student_answer", studentAns);
      form.append("typed_explanation", explanation);
      files.slice(0, 5).forEach((f) => form.append("files", f));

      const data = await apiFetch<SolutionResponse>("/solutions/analyze", {
        method: "POST",
        body: form,
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Solution analysis failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFlag = async () => {
    if (!result) return;
    try {
      const res = await apiFetch<{ message: string }>(`/solutions/${result.id}/flag`, {
        method: "POST",
        body: JSON.stringify({ reason: "Student requested human verification of automated analysis." }),
      });
      setFlaggedMsg(res.message);
    } catch (err) {
      setFlaggedMsg(err instanceof Error ? err.message : "Could not flag response.");
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Solution Intelligence</h1>
          <p className="mt-1 text-sm text-slate-400">
            Submit step-by-step typed derivations or handwritten solution photos. SymPy verifies algebraic equalities deterministically and separates mathematical correctness from conceptual understanding.
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={handleAnalyze} className="surface-card space-y-4 p-6">
            {questionId && (
              <div className="rounded-lg border border-blue-500/25 bg-blue-500/10 px-3 py-2 text-xs text-blue-300">
                Linked to verified question ID <code className="font-mono">{questionId.slice(0, 8)}...</code> (reference answer &amp; canonical derivation loaded automatically).
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                {error}
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Problem Statement (optional if linked)
              </label>
              <textarea
                rows={2}
                value={problem}
                onChange={(e) => setProblem(e.target.value)}
                placeholder="e.g. Particle starts from rest with a = 4 m/s^2. Find distance in 5 s."
                className="input-field resize-none"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Your Final Answer
                </label>
                <input
                  type="text"
                  value={studentAns}
                  onChange={(e) => setStudentAns(e.target.value)}
                  placeholder="e.g. 45"
                  className="input-field font-mono"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Expected Answer (optional)
                </label>
                <input
                  type="text"
                  value={expectedAns}
                  onChange={(e) => setExpectedAns(e.target.value)}
                  placeholder="e.g. 50"
                  className="input-field font-mono"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Step-by-Step Solution (one step per line)
              </label>
              <textarea
                rows={6}
                value={explanation}
                onChange={(e) => setExplanation(e.target.value)}
                placeholder={"u = 0\ns = 0.5 * 4 * 25\n2 * 25 = 45"}
                className="input-field font-mono text-xs"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Upload Handwritten Solution Image(s) (PNG / JPEG / WEBP, max 5)
              </label>
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-slate-700 bg-slate-950/60 px-4 py-4 text-xs text-slate-400 transition hover:border-blue-500/60 hover:text-slate-200">
                <ImagePlus className="h-4 w-4 text-cyan-400" />
                <span>
                  {files.length > 0
                    ? `${files.length} image(s) selected: ${files.map((f) => f.name).join(", ")}`
                    : "Click to select handwritten step photos"}
                </span>
                <input
                  type="file"
                  multiple
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => setFiles(Array.from(e.target.files || []).slice(0, 5))}
                />
              </label>
            </div>

            <button type="submit" disabled={submitting} className="btn-primary w-full">
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Brain className="h-4 w-4" />}
              Analyze Solution
            </button>
          </form>

          {/* Output Panel */}
          <div className="space-y-4">
            {!result || !result.analysis ? (
              <div className="surface-card flex h-full min-h-[340px] flex-col items-center justify-center p-8 text-center">
                <Brain className="mb-3 h-10 w-10 text-slate-600" />
                <h3 className="text-sm font-medium text-slate-300">Awaiting solution submission</h3>
                <p className="mt-1.5 max-w-sm text-xs text-slate-500">
                  Your structured diagnostic report will show step validation, first incorrect step, error category, and SymPy verification details.
                </p>
              </div>
            ) : (
              <div className="surface-card space-y-5 p-6">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    {result.analysis.correctness_status === "correct" ? (
                      <CheckCircle2 className="h-5 w-5 text-emerald-400" />
                    ) : result.analysis.correctness_status === "unclear" ? (
                      <AlertTriangle className="h-5 w-5 text-amber-400" />
                    ) : (
                      <XCircle className="h-5 w-5 text-rose-400" />
                    )}
                    <span className="capitalize text-white">
                      {result.analysis.correctness_status.replace("_", " ")}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px] text-slate-400">
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono">
                      {result.analysis.provider}
                    </span>
                    <span>Confidence {(result.analysis.confidence * 100).toFixed(0)}%</span>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="text-slate-500">Error Category</div>
                    <div className="mt-1 font-medium text-amber-300">
                      {result.analysis.primary_error_category.replaceAll("_", " ")}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="text-slate-500">First Incorrect Step</div>
                    <div className="mt-1 font-mono font-medium text-white">
                      {result.analysis.first_incorrect_step_number
                        ? `Step ${result.analysis.first_incorrect_step_number}`
                        : "None detected"}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="text-slate-500">Detected Concept</div>
                    <div className="mt-1 text-slate-200">{result.analysis.detected_concept_name}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                    <div className="text-slate-500">Math Verification</div>
                    <div className="mt-1 text-slate-200">
                      {result.analysis.mathematical_correctness === true
                        ? "Equivalent ✓"
                        : result.analysis.mathematical_correctness === false
                        ? "Mismatch ✗"
                        : "Inconclusive"}
                    </div>
                  </div>
                </div>

                {result.steps.length > 0 && (
                  <div>
                    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Step-by-Step Verification
                    </h3>
                    <div className="space-y-2">
                      {result.steps.map((st) => (
                        <div
                          key={st.step_number}
                          className={`rounded-lg border p-3 text-xs ${
                            st.is_first_error
                              ? "border-rose-500/50 bg-rose-500/10"
                              : st.is_valid === true
                              ? "border-emerald-500/25 bg-emerald-500/5"
                              : "border-slate-800 bg-slate-950/50"
                          }`}
                        >
                          <div className="flex items-center justify-between font-mono text-slate-200">
                            <span>
                              Step {st.step_number}: {st.raw_text}
                            </span>
                            {st.is_first_error && (
                              <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] text-rose-300">
                                FIRST ERROR
                              </span>
                            )}
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">{st.validation_note}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="rounded-lg bg-slate-950/60 p-4 text-xs">
                  <MathText text={result.analysis.explanation_markdown} />
                </div>

                <div className="rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3 text-xs text-cyan-200">
                  <strong>Recommended action:</strong> {result.analysis.recommended_action}
                </div>

                <div className="flex items-center justify-between border-t border-slate-800 pt-3">
                  <button onClick={handleFlag} className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-amber-300">
                    <Flag className="h-3.5 w-3.5" />
                    Flag inaccurate analysis
                  </button>
                  {flaggedMsg && <span className="text-xs text-amber-300">{flaggedMsg}</span>}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}

export default function SolutionIntelligencePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-obsidian" />}>
      <SolutionIntelligenceInner />
    </Suspense>
  );
}
