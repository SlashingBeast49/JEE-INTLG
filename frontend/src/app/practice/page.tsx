"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Brain,
  CheckCircle2,
  Clock,
  Loader2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MathText } from "@/components/MathText";
import { apiFetch } from "@/lib/api";

interface SubjectItem {
  id: string;
  code: string;
  name: string;
}

interface QuestionItem {
  id: string;
  question_code: string;
  question_type: "mcq_single" | "mcq_multi" | "numerical" | "subjective";
  exam_level: string;
  difficulty: number;
  expected_time_seconds: number;
  prompt_markdown: string;
  is_ai_generated: boolean;
  subject: { id: string; name: string };
  chapter: { id: string; name: string };
  topic: { id: string; name: string };
  source: { name: string; source_type: string };
  options: { id: string; label: string; content_markdown: string }[];
  selection_reason?: string;
}

interface AttemptFeedback {
  is_correct: boolean;
  score_awarded: number;
  max_score: number;
  expected_answer: string;
  canonical_solution_markdown: string;
  mistake_category_logged: string | null;
  updated_mastery: { chapter_name: string; mastery_score: number; accuracy: number; attempts_count: number };
}

export default function PracticePage() {
  const [subjects, setSubjects] = useState<SubjectItem[]>([]);
  const [subjectFilter, setSubjectFilter] = useState("");
  const [examFilter, setExamFilter] = useState("");
  const [queue, setQueue] = useState<QuestionItem[]>([]);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [loading, setLoading] = useState(true);

  const [singleAns, setSingleAns] = useState("");
  const [multiAns, setMultiAns] = useState<string[]>([]);
  const [numAns, setNumAns] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<AttemptFeedback | null>(null);
  const [error, setError] = useState("");

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({ limit: "12" });
      if (subjectFilter) qs.set("subject_id", subjectFilter);
      if (examFilter) qs.set("exam_level", examFilter);
      const data = await apiFetch<QuestionItem[]>(`/practice/adaptive-queue?${qs.toString()}`);
      setQueue(data);
      setCurrentIdx(0);
      setFeedback(null);
      setSingleAns("");
      setMultiAns([]);
      setNumAns("");
      setElapsed(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load practice queue.");
    } finally {
      setLoading(false);
    }
  }, [subjectFilter, examFilter]);

  useEffect(() => {
    apiFetch<SubjectItem[]>("/knowledge/subjects").then(setSubjects).catch(() => {});
  }, []);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    if (feedback || loading || !queue.length) return;
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [feedback, loading, queue.length]);

  const currentQ = queue[currentIdx];

  const handleSubmit = async () => {
    if (!currentQ) return;
    const answer =
      currentQ.question_type === "mcq_single"
        ? singleAns
        : currentQ.question_type === "mcq_multi"
        ? multiAns
        : numAns;
    if (!answer || (Array.isArray(answer) && answer.length === 0)) {
      setError("Please select or enter an answer before submitting.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      const fb = await apiFetch<AttemptFeedback>("/practice/attempts", {
        method: "POST",
        body: JSON.stringify({
          question_id: currentQ.id,
          submitted_answer: answer,
          time_spent_seconds: elapsed,
        }),
      });
      setFeedback(fb);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleNext = () => {
    setFeedback(null);
    setSingleAns("");
    setMultiAns([]);
    setNumAns("");
    setElapsed(0);
    setCurrentIdx((i) => (i + 1) % Math.max(queue.length, 1));
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">Adaptive Practice Arena</h1>
            <p className="mt-1 text-sm text-slate-400">
              Verified original problems ranked by mastery deficit, active mistakes, and difficulty alignment.
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <select
              value={subjectFilter}
              onChange={(e) => setSubjectFilter(e.target.value)}
              className="input-field w-auto py-2 text-xs"
            >
              <option value="">All Subjects</option>
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <select
              value={examFilter}
              onChange={(e) => setExamFilter(e.target.value)}
              className="input-field w-auto py-2 text-xs"
            >
              <option value="">Main + Advanced</option>
              <option value="jee_main">JEE Main</option>
              <option value="jee_advanced">JEE Advanced</option>
            </select>
            <button onClick={loadQueue} className="btn-secondary py-2 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Queue
            </button>
          </div>
        </div>

        {loading ? (
          <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-blue-400" />
            Ranking adaptive questions for your profile...
          </div>
        ) : !currentQ ? (
          <div className="surface-card p-8 text-center text-sm text-slate-400">
            No verified questions match these filters. Try clearing your filter selection.
          </div>
        ) : (
          <div className="surface-card space-y-5 p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-4">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-md bg-blue-500/15 px-2.5 py-1 font-medium text-blue-300">
                  {currentQ.subject.name}
                </span>
                <span className="rounded-md bg-slate-800 px-2.5 py-1 text-slate-300">
                  {currentQ.chapter.name}
                </span>
                <span className="rounded-md border border-slate-700 px-2.5 py-1 uppercase text-slate-400">
                  {currentQ.exam_level.replace("_", " ")}
                </span>
                <span className="text-slate-500">
                  {currentQ.is_ai_generated ? "AI-Generated" : "Original Curated"} · Diff {currentQ.difficulty}/5
                </span>
              </div>
              <div className="flex items-center gap-2 font-mono text-xs text-cyan-300">
                <Clock className="h-3.5 w-3.5" />
                {Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, "0")}
                <span className="text-slate-500">
                  ({currentIdx + 1}/{queue.length})
                </span>
              </div>
            </div>

            {currentQ.selection_reason && (
              <div className="rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2 text-xs text-violet-300">
                <strong>Why selected:</strong> {currentQ.selection_reason}
              </div>
            )}

            <div className="text-base leading-relaxed text-slate-100">
              <MathText text={currentQ.prompt_markdown} />
            </div>

            {error && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                {error}
              </div>
            )}

            {/* Answer Controls */}
            {currentQ.question_type === "mcq_single" && (
              <div className="grid gap-2.5">
                {currentQ.options.map((opt) => {
                  const active = singleAns === opt.label;
                  return (
                    <button
                      key={opt.id}
                      disabled={!!feedback}
                      onClick={() => setSingleAns(opt.label)}
                      className={`flex items-start gap-3 rounded-lg border p-3.5 text-left text-sm transition ${
                        active
                          ? "border-blue-500 bg-blue-500/10 text-white"
                          : "border-slate-800 bg-slate-950/50 text-slate-300 hover:border-slate-600"
                      }`}
                    >
                      <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-slate-700 font-mono text-xs">
                        {opt.label}
                      </span>
                      <MathText text={opt.content_markdown} />
                    </button>
                  );
                })}
              </div>
            )}

            {currentQ.question_type === "mcq_multi" && (
              <div className="space-y-2">
                <p className="text-xs text-slate-400">Select all correct options:</p>
                <div className="grid gap-2.5">
                  {currentQ.options.map((opt) => {
                    const active = multiAns.includes(opt.label);
                    return (
                      <button
                        key={opt.id}
                        disabled={!!feedback}
                        onClick={() =>
                          setMultiAns((prev) =>
                            prev.includes(opt.label)
                              ? prev.filter((x) => x !== opt.label)
                              : [...prev, opt.label]
                          )
                        }
                        className={`flex items-start gap-3 rounded-lg border p-3.5 text-left text-sm transition ${
                          active
                            ? "border-cyan-500 bg-cyan-500/10 text-white"
                            : "border-slate-800 bg-slate-950/50 text-slate-300 hover:border-slate-600"
                        }`}
                      >
                        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-slate-700 font-mono text-xs">
                          {opt.label}
                        </span>
                        <MathText text={opt.content_markdown} />
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {(currentQ.question_type === "numerical" || currentQ.question_type === "subjective") && (
              <div className="max-w-sm">
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Numerical / Symbolic Answer (verified via SymPy)
                </label>
                <input
                  type="text"
                  disabled={!!feedback}
                  value={numAns}
                  onChange={(e) => setNumAns(e.target.value)}
                  placeholder="e.g. 50, 1/2, or 3.2"
                  className="input-field font-mono"
                />
              </div>
            )}

            {!feedback ? (
              <div className="flex flex-wrap gap-3 pt-2">
                <button onClick={handleSubmit} disabled={submitting} className="btn-primary">
                  {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                  Submit Answer
                </button>
                <Link
                  href={`/solution-intelligence?question_id=${currentQ.id}`}
                  className="btn-secondary"
                >
                  <Brain className="h-4 w-4" />
                  Submit Step-by-Step in Solution Lab
                </Link>
              </div>
            ) : (
              <div
                className={`space-y-4 rounded-xl border p-5 ${
                  feedback.is_correct
                    ? "border-emerald-500/30 bg-emerald-500/5"
                    : "border-rose-500/30 bg-rose-500/5"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold">
                    {feedback.is_correct ? (
                      <>
                        <CheckCircle2 className="h-5 w-5 text-emerald-400" />
                        <span className="text-emerald-300">Correct (+{feedback.score_awarded} marks)</span>
                      </>
                    ) : (
                      <>
                        <XCircle className="h-5 w-5 text-rose-400" />
                        <span className="text-rose-300">
                          Incorrect ({feedback.score_awarded} marks) · Expected: {feedback.expected_answer}
                        </span>
                      </>
                    )}
                  </div>
                  <span className="text-xs text-slate-400">
                    Updated mastery: {feedback.updated_mastery.mastery_score.toFixed(1)}/100
                  </span>
                </div>

                <div className="rounded-lg bg-slate-950/70 p-4 text-sm">
                  <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Canonical Solution
                  </div>
                  <MathText text={feedback.canonical_solution_markdown} />
                </div>

                <div className="flex flex-wrap gap-3">
                  <button onClick={handleNext} className="btn-primary py-2 text-xs">
                    Next Adaptive Question
                  </button>
                  {!feedback.is_correct && (
                    <Link
                      href={`/solution-intelligence?question_id=${currentQ.id}`}
                      className="btn-secondary py-2 text-xs"
                    >
                      Diagnose My Steps in Solution Lab
                    </Link>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
