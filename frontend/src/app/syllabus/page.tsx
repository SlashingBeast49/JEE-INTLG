"use client";

import React, { useEffect, useState } from "react";
import { BookOpen, Loader2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

interface SyllabusSubject {
  id: string;
  code: string;
  name: string;
  description: string;
  syllabus_version: string;
  chapters: {
    id: string;
    name: string;
    topics: {
      id: string;
      name: string;
      description: string;
      concepts: { id: string; name: string; key_formulas: string[]; common_pitfalls: string[] }[];
    }[];
  }[];
}

export default function SyllabusPage() {
  const [tree, setTree] = useState<SyllabusSubject[]>([]);
  const [activeCode, setActiveCode] = useState("PHY");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<SyllabusSubject[]>("/knowledge/syllabus/tree")
      .then((res) => {
        setTree(res);
        if (res.length) setActiveCode(res[0].code);
      })
      .finally(() => setLoading(false));
  }, []);

  const current = tree.find((s) => s.code === activeCode);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">Academic Knowledge Base</h1>
            <p className="mt-1 text-sm text-slate-400">
              Configurable Subject → Chapter → Topic → Concept hierarchy for JEE Main &amp; Advanced.
            </p>
          </div>
          <div className="flex gap-2">
            {tree.map((s) => (
              <button
                key={s.code}
                onClick={() => setActiveCode(s.code)}
                className={`rounded-lg border px-4 py-2 text-xs font-medium transition ${
                  activeCode === s.code
                    ? "border-blue-500/40 bg-blue-500/15 text-blue-300"
                    : "border-slate-800 bg-slate-900/60 text-slate-400 hover:text-white"
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>

        {loading || !current ? (
          <div className="flex min-h-[40vh] items-center justify-center text-slate-400">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-blue-400" />
            Loading syllabus hierarchy...
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {current.chapters.map((ch) => (
              <div key={ch.id} className="surface-card space-y-3 p-5">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  <BookOpen className="h-4 w-4 text-cyan-400" />
                  {ch.name}
                </div>
                <div className="space-y-2.5">
                  {ch.topics.map((t) => (
                    <div key={t.id} className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
                      <div className="text-xs font-medium text-slate-200">{t.name}</div>
                      <p className="mt-1 text-[11px] text-slate-400">{t.description}</p>
                      {t.concepts.map((c) => (
                        <div key={c.id} className="mt-2 space-y-1">
                          {c.key_formulas.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {c.key_formulas.map((f) => (
                                <code
                                  key={f}
                                  className="rounded bg-blue-500/10 px-1.5 py-0.5 font-mono text-[10px] text-blue-300"
                                >
                                  {f}
                                </code>
                              ))}
                            </div>
                          )}
                          {c.common_pitfalls.length > 0 && (
                            <div className="text-[11px] text-amber-300/80">
                              Common pitfall: {c.common_pitfalls[0]}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
