"use client";

import React, { useEffect, useState } from "react";
import { Bot, Loader2, Plus, Send } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MathText } from "@/components/MathText";
import { apiFetch } from "@/lib/api";

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  content_markdown: string;
  provider?: string;
}

interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
}

const QUICK_PROMPTS = [
  "Why do I repeatedly make mistakes?",
  "Which chapters should I revise today?",
  "What are my biggest conceptual weaknesses?",
  "Have I improved in mock tests?",
];

export default function MentorPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const loadConversations = async () => {
    const list = await apiFetch<ConversationSummary[]>("/mentor/conversations");
    setConversations(list);
    if (list.length > 0 && !activeId) {
      openConversation(list[0].id);
    }
  };

  const openConversation = async (id: string) => {
    setActiveId(id);
    const conv = await apiFetch<{ id: string; messages: MessageItem[] }>(`/mentor/conversations/${id}`);
    setMessages(conv.messages);
  };

  const createNew = async () => {
    const conv = await apiFetch<{ id: string; title: string }>("/mentor/conversations", {
      method: "POST",
      body: JSON.stringify({ title: "Study Mentor Session" }),
    });
    setActiveId(conv.id);
    setMessages([]);
    await loadConversations();
  };

  useEffect(() => {
    loadConversations();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSend = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text) return;
    setSending(true);
    setInput("");
    try {
      let targetId = activeId;
      if (!targetId) {
        const created = await apiFetch<{ id: string }>("/mentor/conversations", {
          method: "POST",
          body: JSON.stringify({ title: text.slice(0, 50) }),
        });
        targetId = created.id;
        setActiveId(targetId);
      }
      const res = await apiFetch<{ user_message: MessageItem; assistant_message: MessageItem }>(
        `/mentor/conversations/${targetId}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content: text }),
        }
      );
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await loadConversations();
    } finally {
      setSending(false);
    }
  };

  return (
    <AppShell>
      <div className="grid gap-5 lg:grid-cols-4">
        <div className="surface-card flex flex-col p-4 lg:col-span-1">
          <button onClick={createNew} className="btn-primary mb-4 w-full py-2 text-xs">
            <Plus className="h-3.5 w-3.5" />
            New Mentor Session
          </button>
          <div className="space-y-1.5">
            {conversations.length === 0 ? (
              <p className="text-xs text-slate-500">No conversations yet.</p>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  onClick={() => openConversation(c.id)}
                  className={`w-full truncate rounded-lg px-3 py-2 text-left text-xs transition ${
                    activeId === c.id
                      ? "bg-blue-500/15 font-medium text-blue-300"
                      : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
                  }`}
                >
                  {c.title}
                </button>
              ))
            )}
          </div>
        </div>

        <div className="surface-card flex h-[72vh] flex-col p-5 lg:col-span-3">
          <div className="mb-4 flex items-center gap-2.5 border-b border-slate-800 pb-3">
            <Bot className="h-5 w-5 text-cyan-400" />
            <div>
              <h1 className="text-sm font-semibold text-white">Personal AI Mentor</h1>
              <p className="text-[11px] text-slate-400">
                Grounded strictly in your real database records via retrieval-augmented context.
              </p>
            </div>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto pr-2">
            {messages.length === 0 ? (
              <div className="space-y-4 py-8 text-center">
                <p className="text-sm text-slate-400">
                  Ask anything about your real mastery, mistakes, or study priorities:
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      onClick={() => handleSend(q)}
                      className="rounded-lg border border-slate-700 bg-slate-900/70 px-3 py-2 text-xs text-slate-300 hover:border-blue-500/50 hover:text-white"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-xl px-4 py-3 text-sm ${
                      m.role === "user"
                        ? "bg-blue-600 text-white"
                        : "border border-slate-800 bg-slate-950/80 text-slate-200"
                    }`}
                  >
                    {m.role === "user" ? m.content_markdown : <MathText text={m.content_markdown} />}
                    {m.provider && m.role === "assistant" && (
                      <div className="mt-2 font-mono text-[10px] text-slate-500">source: {m.provider}</div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="mt-4 flex gap-2 border-t border-slate-800 pt-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about your mistakes, weak chapters, or revision plan..."
              className="input-field"
            />
            <button type="submit" disabled={sending || !input.trim()} className="btn-primary px-4">
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
          </form>
        </div>
      </div>
    </AppShell>
  );
}
