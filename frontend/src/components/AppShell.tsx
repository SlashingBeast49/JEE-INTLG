"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  Brain,
  Dna,
  LayoutDashboard,
  LogOut,
  Menu,
  Shield,
  Sparkles,
  Target,
  UserCheck,
  X,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Intelligence Dashboard", icon: LayoutDashboard },
  { href: "/practice", label: "Practice Arena", icon: Target },
  { href: "/solution-intelligence", label: "Solution Intelligence", icon: Brain },
  { href: "/mistake-dna", label: "Mistake DNA", icon: Dna },
  { href: "/performance", label: "Performance Intel", icon: BarChart3 },
  { href: "/mentor", label: "Personal AI Mentor", icon: Bot },
  { href: "/syllabus", label: "Knowledge Base", icon: BookOpen },
  { href: "/settings", label: "Account & Security", icon: UserCheck },
];

export function AppShell({
  children,
  requireAdmin = false,
}: {
  children: React.ReactNode;
  requireAdmin?: boolean;
}) {
  const { user, loading, signOut } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace(`/signin?next=${encodeURIComponent(pathname || "/dashboard")}`);
    } else if (!loading && requireAdmin && user && user.role !== "admin") {
      router.replace("/dashboard");
    }
  }, [loading, user, requireAdmin, pathname, router]);

  if (loading || !user || (requireAdmin && user.role !== "admin")) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian">
        <div className="flex items-center gap-3 text-slate-400">
          <Activity className="h-5 w-5 animate-pulse text-blue-400" />
          <span className="text-sm font-medium">Verifying secure session...</span>
        </div>
      </div>
    );
  }

  const handleSignOut = async () => {
    await signOut();
    router.replace("/signin");
  };

  const navContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
        <Link href="/dashboard" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-100">
              JEE <span className="text-blue-400">Intelligence</span>
            </div>
            <div className="text-[10px] tracking-wide text-slate-500">RESEARCH PLATFORM</div>
          </div>
        </Link>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-lg p-1 text-slate-400 hover:text-slate-100 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                active
                  ? "border border-blue-500/25 bg-blue-500/10 text-blue-300"
                  : "border border-transparent text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <Icon className={`h-4 w-4 ${active ? "text-blue-400" : "text-slate-500"}`} />
              {item.label}
            </Link>
          );
        })}

        {user.role === "admin" && (
          <Link
            href="/admin"
            onClick={() => setMobileOpen(false)}
            className={`mt-4 flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
              pathname.startsWith("/admin")
                ? "border border-violet-500/30 bg-violet-500/10 text-violet-300"
                : "border border-transparent text-violet-400/80 hover:bg-violet-500/10 hover:text-violet-200"
            }`}
          >
            <Shield className="h-4 w-4" />
            Admin Console
          </Link>
        )}
      </nav>

      <div className="border-t border-slate-800/80 p-4">
        <div className="mb-3 rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
          <div className="truncate text-xs font-semibold text-slate-100">{user.full_name}</div>
          <div className="truncate text-[11px] text-slate-400">{user.email}</div>
          <div className="mt-2 flex items-center gap-1.5">
            <span
              className={`inline-block h-1.5 w-1.5 rounded-full ${
                user.email_verified ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            <span className="text-[11px] text-slate-400">
              {user.email_verified ? "Email verified" : "Verification pending"}
            </span>
          </div>
        </div>
        <button
          onClick={handleSignOut}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-obsidian text-slate-100">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-800/80 bg-[#080d19] lg:block">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 h-full w-64 border-r border-slate-800 bg-[#080d19]">
            {navContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-800/80 bg-[#070b15]/85 px-4 backdrop-blur-md lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-300 hover:text-white lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="hidden text-xs text-slate-400 sm:block">
              Don&apos;t just track your marks. <span className="text-slate-200">Understand your mind.</span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {!user.profile?.onboarding_completed && (
              <Link
                href="/onboarding"
                className="rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-300 hover:bg-amber-500/20"
              >
                Complete Onboarding
              </Link>
            )}
            <Link
              href="/solution-intelligence"
              className="hidden rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-300 transition hover:bg-cyan-500/20 sm:inline-flex"
            >
              Analyze Solution
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}
