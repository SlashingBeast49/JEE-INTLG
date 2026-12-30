"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Loader2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { AuthUser, useAuth } from "@/components/AuthProvider";
import { apiFetch } from "@/lib/api";

const SUBJECTS = ["Physics", "Chemistry", "Mathematics"];

export default function OnboardingPage() {
  const { user, setUser } = useAuth();
  const router = useRouter();

  const [fullName, setFullName] = useState("");
  const [targetExam, setTargetExam] = useState("both");
  const [preparationStage, setPreparationStage] = useState("class_12");
  const [academicLevel, setAcademicLevel] = useState("intermediate");
  const [preferredSubjects, setPreferredSubjects] = useState<string[]>(SUBJECTS);
  const [dailyMinutes, setDailyMinutes] = useState(180);
  const [goals, setGoals] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      if (user.profile) {
        setTargetExam(user.profile.target_exam);
        setPreparationStage(user.profile.preparation_stage);
        setAcademicLevel(user.profile.academic_level);
        setPreferredSubjects(
          user.profile.preferred_subjects?.length ? user.profile.preferred_subjects : SUBJECTS
        );
        setDailyMinutes(user.profile.daily_study_minutes || 180);
        setGoals(user.profile.preparation_goals || "");
      }
    }
  }, [user]);

  const toggleSubject = (s: string) => {
    setPreferredSubjects((prev) =>
      prev.includes(s) ? (prev.length > 1 ? prev.filter((x) => x !== s) : prev) : [...prev, s]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const updated = await apiFetch<AuthUser>("/auth/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName,
          target_exam: targetExam,
          preparation_stage: preparationStage,
          academic_level: academicLevel,
          preferred_subjects: preferredSubjects,
          daily_study_minutes: Number(dailyMinutes),
          preparation_goals: goals,
          onboarding_completed: true,
        }),
      });
      setUser(updated);
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell>
      <div className="mx-auto max-w-2xl space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Personalize your study engine</h1>
          <p className="mt-1 text-sm text-slate-400">
            Configure your target exam and study rhythm. JEE Intelligence adapts practice selection to your real progress.
          </p>
        </div>

        <form onSubmit={handleSave} className="surface-card space-y-5 p-6">
          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Full Name</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="input-field"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Target Examination</label>
              <select
                value={targetExam}
                onChange={(e) => setTargetExam(e.target.value)}
                className="input-field"
              >
                <option value="jee_main">JEE Main</option>
                <option value="jee_advanced">JEE Advanced</option>
                <option value="both">JEE Main + Advanced</option>
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Preparation Stage</label>
              <select
                value={preparationStage}
                onChange={(e) => setPreparationStage(e.target.value)}
                className="input-field"
              >
                <option value="class_11">Class 11</option>
                <option value="class_12">Class 12</option>
                <option value="dropper">Dropper / Gap Year</option>
                <option value="foundation">Foundation</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Current Academic Level</label>
              <select
                value={academicLevel}
                onChange={(e) => setAcademicLevel(e.target.value)}
                className="input-field"
              >
                <option value="building_basics">Building Fundamentals</option>
                <option value="intermediate">Intermediate (Main Ready)</option>
                <option value="advanced">Advanced Problem Solving</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs font-medium text-slate-300">Preferred Subjects</label>
            <div className="flex flex-wrap gap-2">
              {SUBJECTS.map((s) => {
                const selected = preferredSubjects.includes(s);
                return (
                  <button
                    key={s}
                    type="button"
                    onClick={() => toggleSubject(s)}
                    className={`rounded-lg border px-4 py-2 text-xs font-medium transition ${
                      selected
                        ? "border-blue-500/40 bg-blue-500/15 text-blue-300"
                        : "border-slate-700 bg-slate-900/50 text-slate-400 hover:border-slate-600"
                    }`}
                  >
                    {selected && <CheckCircle2 className="mr-1.5 inline h-3.5 w-3.5" />}
                    {s}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
              <span>Daily Study Availability</span>
              <span className="font-mono text-cyan-300">{(dailyMinutes / 60).toFixed(1)} hrs / day</span>
            </label>
            <input
              type="range"
              min={30}
              max={600}
              step={15}
              value={dailyMinutes}
              onChange={(e) => setDailyMinutes(Number(e.target.value))}
              className="w-full accent-blue-500"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Preparation Goals</label>
            <textarea
              rows={3}
              value={goals}
              onChange={(e) => setGoals(e.target.value)}
              placeholder="e.g. Eliminate calculation errors in Electrostatics and build speed in Definite Integration."
              className="input-field resize-none"
            />
          </div>

          <button type="submit" disabled={saving} className="btn-primary w-full">
            {saving && <Loader2 className="h-4 w-4 animate-spin" />}
            Save Profile &amp; Enter Dashboard
          </button>
        </form>
      </div>
    </AppShell>
  );
}
