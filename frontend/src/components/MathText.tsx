"use client";

import React, { useMemo } from "react";
import katex from "katex";

interface MathTextProps {
  text: string;
  className?: string;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderInlineFormatting(raw: string): string {
  let out = escapeHtml(raw);
  // Bold
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong class="font-semibold text-slate-100">$1</strong>');
  // Italic
  out = out.replace(/(^|\s)_([^_]+)_/g, '$1<em class="text-slate-400 italic">$2</em>');
  // Inline code
  out = out.replace(
    /`([^`]+)`/g,
    '<code class="rounded bg-slate-800/80 px-1.5 py-0.5 font-mono text-[0.88em] text-cyan-300">$1</code>'
  );
  return out;
}

export function MathText({ text, className = "" }: MathTextProps) {
  const html = useMemo(() => {
    if (!text) return "";
    // Split on display math $$...$$ and inline math $...$
    const segments = text.split(/(\$\$[\s\S]+?\$\$|\$[^$\n]+\$)/g);
    return segments
      .map((seg) => {
        if (seg.startsWith("$$") && seg.endsWith("$$") && seg.length > 4) {
          const expr = seg.slice(2, -2).trim();
          try {
            return katex.renderToString(expr, { displayMode: true, throwOnError: false });
          } catch {
            return escapeHtml(seg);
          }
        }
        if (seg.startsWith("$") && seg.endsWith("$") && seg.length > 2) {
          const expr = seg.slice(1, -1).trim();
          try {
            return katex.renderToString(expr, { displayMode: false, throwOnError: false });
          } catch {
            return escapeHtml(seg);
          }
        }
        // Simple block/line formatting
        return renderInlineFormatting(seg)
          .replace(/^###\s+(.+)$/gm, '<h3 class="mt-4 mb-1.5 text-sm font-semibold text-slate-100">$1</h3>')
          .replace(/^-\s+(.+)$/gm, '<div class="flex gap-2 my-1"><span class="text-cyan-400">•</span><span>$1</span></div>')
          .replace(/\n\n/g, '<div class="h-2.5"></div>')
          .replace(/\n/g, "<br/>");
      })
      .join("");
  }, [text]);

  return <div className={`leading-relaxed text-slate-300 ${className}`} dangerouslySetInnerHTML={{ __html: html }} />;
}
