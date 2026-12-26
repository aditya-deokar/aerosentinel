"use client";

import { useState } from "react";
import { Bot, Send, Sparkles, User, Wrench } from "lucide-react";
import { api } from "@/lib/api";
import type { QAResponse } from "@/lib/types";

interface AskSentinelChatProps {
  sessionId: string;
  sessionMode?: "simulated" | "aerial_video";
  onSelectFrameId: (frameId: string) => void;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citedFrameIds?: string[];
  toolsUsed?: string[];
  generatedBy?: string;
}

const SIM_SUGGESTED_PROMPTS = [
  "What objects were in the video?",
  "How many times did the blue Ford F150 enter today?",
  "Was anyone near the gate at midnight?",
  "Were there any drone battery or telemetry issues?",
  "Was a red helicopter seen?",
];

const AERIAL_SUGGESTED_PROMPTS = [
  "What objects were in the video?",
  "Were any cars seen near the perimeter fence?",
  "Were there any drone battery or telemetry issues?",
  "Was a red helicopter seen?",
];

const INITIAL_MESSAGE: ChatMessage = {
  role: "assistant",
  content:
    "I am AeroSentinel. Ask anything about this drone session — I query the indexed frame history, cross-frame entities, and alerts directly, and cite every supporting frame.",
};

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-50">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export function AskSentinelChat({
  sessionId,
  sessionMode = "simulated",
  onSelectFrameId,
}: AskSentinelChatProps) {
  const suggestedPrompts =
    sessionMode === "aerial_video" ? AERIAL_SUGGESTED_PROMPTS : SIM_SUGGESTED_PROMPTS;
  const [threadsBySession, setThreadsBySession] = useState<
    Record<string, ChatMessage[]>
  >({});
  const [input, setInput] = useState("");
  const [loadingSession, setLoadingSession] = useState<string | null>(null);

  const messages = threadsBySession[sessionId] || [INITIAL_MESSAGE];
  const loading = loadingSession === sessionId;

  const sendQuestion = async (question: string) => {
    const q = question.trim();
    if (!q || loading) return;
    const targetSession = sessionId;
    setInput("");
    setThreadsBySession((prev) => ({
      ...prev,
      [targetSession]: [
        ...(prev[targetSession] || [INITIAL_MESSAGE]),
        { role: "user", content: q },
      ],
    }));
    setLoadingSession(targetSession);
    try {
      const resp: QAResponse = await api.ask(targetSession, q);
      setThreadsBySession((prev) => ({
        ...prev,
        [targetSession]: [
          ...(prev[targetSession] || [INITIAL_MESSAGE]),
          {
            role: "assistant",
            content: resp.answer,
            citedFrameIds: resp.cited_frame_ids,
            toolsUsed: resp.tools_used,
            generatedBy: resp.generated_by,
          },
        ],
      }));
    } catch (err) {
      setThreadsBySession((prev) => ({
        ...prev,
        [targetSession]: [
          ...(prev[targetSession] || [INITIAL_MESSAGE]),
          {
            role: "assistant",
            content: `Could not reach AeroSentinel backend: ${
              err instanceof Error ? err.message : "unknown error"
            }`,
          },
        ],
      }));
    } finally {
      setLoadingSession((curr) => (curr === targetSession ? null : curr));
    }
  };

  return (
    <div className="flex min-h-[520px] flex-col overflow-hidden rounded-xl border border-slate-800/80 bg-[#0b1222]">
      <div className="flex items-center justify-between border-b border-slate-800/70 px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-cyan-400" />
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Ask Sentinel (Grounded RAG Q&A)
            </h2>
            <p className="text-[11px] text-slate-400">
              Click any cited frame pill to inspect its exact evidence & telemetry
            </p>
          </div>
        </div>
      </div>

      {/* Starter prompt chips */}
      <div className="flex flex-wrap gap-1.5 border-b border-slate-800/60 bg-slate-900/40 px-4 py-2.5">
        {suggestedPrompts.map((p) => (
          <button
            key={p}
            onClick={() => sendQuestion(p)}
            disabled={loading}
            className="rounded-full border border-slate-700/80 bg-slate-900 px-3 py-1 text-xs text-slate-300 transition hover:border-cyan-500/50 hover:text-cyan-200 disabled:opacity-50"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`flex gap-3 ${
              m.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            {m.role === "assistant" && (
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
                <Bot className="h-4 w-4" />
              </div>
            )}

            <div
              className={`max-w-[82%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed ${
                m.role === "user"
                  ? "bg-cyan-500/20 text-cyan-50 ring-1 ring-cyan-500/30"
                  : "border border-slate-800 bg-slate-900/80 text-slate-200"
              }`}
            >
              <div>{renderFormattedText(m.content)}</div>

              {m.citedFrameIds && m.citedFrameIds.length > 0 && (
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] uppercase tracking-wider text-slate-500">
                    Evidence:
                  </span>
                  {m.citedFrameIds.map((fid) => (
                    <button
                      key={fid}
                      onClick={() => onSelectFrameId(fid)}
                      className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] font-medium text-cyan-300 transition hover:bg-cyan-500/25"
                    >
                      Frame {fid}
                    </button>
                  ))}
                </div>
              )}

              {m.toolsUsed && m.toolsUsed.length > 0 && (
                <div className="mt-2 flex items-center gap-1.5 text-[10px] text-slate-500">
                  <Wrench className="h-2.5 w-2.5" />
                  <span className="font-mono">
                    {m.toolsUsed.join(", ")}
                    {m.generatedBy ? ` · ${m.generatedBy}` : ""}
                  </span>
                </div>
              )}
            </div>

            {m.role === "user" && (
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-300">
                <User className="h-4 w-4" />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Bot className="h-4 w-4 animate-pulse text-cyan-400" />
            Querying indexed frames & entity memory...
          </div>
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion(input);
        }}
        className="flex items-center gap-2 border-t border-slate-800/80 bg-slate-900/60 p-3"
      >
        <input
          id="ask-sentinel-input"
          name="question"
          aria-label="Ask a question about this drone session"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about objects, repeat vehicles, midnight events, or drone health..."
          className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/60 focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          Ask
        </button>
      </form>
    </div>
  );
}
