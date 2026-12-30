import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  Bot,
  Brain,
  CheckCircle2,
  Dna,
  Lock,
  Sparkles,
  Target,
} from "lucide-react";

const MODULES = [
  {
    icon: Brain,
    title: "Solution Intelligence",
    desc: "Submit typed derivations or handwritten photos. Every algebraic step is checked deterministically with SymPy to isolate your first incorrect step.",
    accent: "text-cyan-400 border-cyan-500/20 bg-cyan-500/10",
  },
  {
    icon: Dna,
    title: "Mistake DNA",
    desc: "Longitudinal classification across 10 error categories—separating conceptual misunderstandings from calculation slips and formula selection errors.",
    accent: "text-violet-400 border-violet-500/20 bg-violet-500/10",
  },
  {
    icon: Target,
    title: "Adaptive Question Engine",
    desc: "Curated Physics, Chemistry, and Mathematics practice ranked dynamically by mastery deficit, active mistakes, and difficulty alignment.",
    accent: "text-blue-400 border-blue-500/20 bg-blue-500/10",
  },
  {
    icon: BarChart3,
    title: "Performance Intelligence",
    desc: "Difficulty-adjusted scoring, consistency tracking, and uncertainty-bounded trend estimates built strictly from real recorded attempts.",
    accent: "text-emerald-400 border-emerald-500/20 bg-emerald-500/10",
  },
  {
    icon: Bot,
    title: "Personal AI Mentor",
    desc: "Retrieval-augmented guidance grounded in your actual attempt history, Mistake DNA, and chapter mastery—zero fabricated statistics.",
    accent: "text-amber-400 border-amber-500/20 bg-amber-500/10",
  },
  {
    icon: Lock,
    title: "Privacy & Security First",
    desc: "Email/password authentication with Argon2id hashing, single-use expiring recovery tokens, HTTP-only sessions, and private academic records.",
    accent: "text-slate-300 border-slate-600/30 bg-slate-800/40",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-obsidian bg-sci-grid text-slate-100">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top_center,rgba(59,130,246,0.09),transparent_55%)]" />

      <header className="relative z-10 border-b border-slate-800/70 bg-[#060911]/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
              <Sparkles className="h-4 w-4" />
            </div>
            <span className="text-base font-semibold tracking-tight text-white">
              JEE <span className="text-blue-400">Intelligence</span>
            </span>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/signin"
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-slate-300 transition hover:text-white"
            >
              Sign In
            </Link>
            <Link href="/signup" className="btn-primary py-2">
              Create Account
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      <main className="relative z-10">
        {/* Hero */}
        <section className="mx-auto max-w-7xl px-4 pb-20 pt-20 sm:px-6 lg:px-8 lg:pt-28">
          <div className="mx-auto max-w-3xl text-center">
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-blue-500/25 bg-blue-500/10 px-3.5 py-1 text-xs font-medium text-blue-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Built for JEE Main &amp; JEE Advanced Aspirants
            </div>
            <h1 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl lg:text-6xl">
              Don&apos;t just track your marks.{" "}
              <span className="bg-gradient-to-r from-blue-400 via-cyan-300 to-violet-400 bg-clip-text text-transparent">
                Understand your mind.
              </span>
            </h1>
            <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-slate-400 sm:text-lg">
              An educational intelligence ecosystem that inspects how you solve Physics, Chemistry,
              and Mathematics problems, verifies math deterministically with SymPy, maps recurring
              error patterns, and adapts every practice step to real performance records.
            </p>
            <div className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row">
              <Link href="/signup" className="btn-primary w-full px-6 py-3 sm:w-auto">
                Start Free Preparation
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link href="/signin" className="btn-secondary w-full px-6 py-3 sm:w-auto">
                Sign In to Dashboard
              </Link>
            </div>
          </div>
        </section>

        {/* Architecture Grid */}
        <section className="mx-auto max-w-7xl px-4 pb-24 sm:px-6 lg:px-8">
          <div className="mb-10 flex flex-col items-start justify-between gap-4 border-b border-slate-800/80 pb-6 sm:flex-row sm:items-end">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight text-white">
                Six Integrated Intelligence Systems
              </h2>
              <p className="mt-1 text-sm text-slate-400">
                Real database persistence. Zero fabricated statistics. Verifiable academic tooling.
              </p>
            </div>
          </div>
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {MODULES.map((m) => {
              const Icon = m.icon;
              return (
                <div key={m.title} className="surface-card p-6 transition hover:border-slate-700">
                  <div className={`mb-4 inline-flex h-10 w-10 items-center justify-center rounded-lg border ${m.accent}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-base font-semibold text-white">{m.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">{m.desc}</p>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-slate-800/80 bg-[#05080f] py-8">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 px-4 text-xs text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <span>JEE Intelligence — Educational AI &amp; Research Platform</span>
          <span>Email &amp; Password Auth Only · Argon2id · SymPy Verification</span>
        </div>
      </footer>
    </div>
  );
}
