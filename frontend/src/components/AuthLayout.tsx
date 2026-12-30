import React from "react";
import Link from "next/link";
import { ShieldCheck, Sparkles } from "lucide-react";

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <div className="relative flex min-h-screen flex-col justify-center bg-obsidian bg-sci-grid px-4 py-10">
      <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top,rgba(59,130,246,0.08),transparent_55%)]" />
      <div className="relative mx-auto w-full max-w-md">
        <div className="mb-8 text-center">
          <Link href="/" className="inline-flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/10 text-blue-400">
              <Sparkles className="h-4 w-4" />
            </div>
            <span className="text-xl font-semibold tracking-tight text-white">
              JEE <span className="text-blue-400">Intelligence</span>
            </span>
          </Link>
          <p className="mt-2 text-xs tracking-wide text-slate-400">
            Don&apos;t just track your marks. Understand your mind.
          </p>
        </div>

        <div className="surface-card p-6 sm:p-8">
          <h1 className="text-xl font-semibold tracking-tight text-white">{title}</h1>
          <p className="mt-1.5 text-sm text-slate-400">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>

        <div className="mt-6 flex items-center justify-center gap-2 text-xs text-slate-500">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500/80" />
          <span>Protected by Argon2id hashing &amp; HTTP-only sessions</span>
        </div>
      </div>
    </div>
  );
}
