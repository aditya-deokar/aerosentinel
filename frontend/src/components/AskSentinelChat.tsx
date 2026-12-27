"use client";

import { useState } from "react";
import { ArrowUp, Wrench } from "lucide-react";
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
  "How many times did the blue Ford F150 enter today?",
  "Was anyone in the restricted warehouse at night?",
  "Were there any drone battery or telemetry issues?",
  "Was a red helicopter seen?",
];

const INITIAL_MESSAGE: ChatMessage = {
  role: "assistant",
  content:
    "Ask anything about this patrol session. Every reply is grounded directly in the indexed frame database, cross-frame entity memory, and alert records, with clickable frame citations.",
};

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-zinc-50">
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
    sessionMode === "aerial_video"
      ? AERIAL_SUGGESTED_PROMPTS
      : SIM_SUGGESTED_PROMPTS;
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
    <div className="flex min-h-[540px] flex-col overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-5 py-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-zinc-100">
            Ask Sentinel
          </h2>
          <p className="text-xs text-zinc-500">
            Grounded Q&amp;A over indexed frames, entities, and alerts
          </p>
        </div>
      </div>

      {/* Starter prompts */}
      <div className="flex flex-wrap gap-1.5 border-b border-white/[0.06] bg-white/[0.015] px-5 py-2.5">
        {suggestedPrompts.map((p) => (
          <button
            key={p}
            onClick={() => sendQuestion(p)}
            disabled={loading}
            className="rounded border border-white/[0.08] bg-[#0c0d10] px-2.5 py-1 text-xs text-zinc-300 transition-colors hover:border-white/[0.2] hover:text-zinc-100 disabled:opacity-50"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`flex ${
              m.role === "user" ? "justify-end" : "justify-start"
            }`}
          >
            {m.role === "user" ? (
              <div className="max-w-[78%] rounded-lg bg-zinc-800 px-3.5 py-2.5 text-sm leading-relaxed text-zinc-100">
                {m.content}
              </div>
            ) : (
              <div className="max-w-[85%] border-l border-white/[0.14] pl-4 text-sm leading-relaxed text-zinc-200">
                <div>{renderFormattedText(m.content)}</div>

                {m.citedFrameIds && m.citedFrameIds.length > 0 && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5">
                    <span className="mr-1 text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                      Citations
                    </span>
                    {m.citedFrameIds.map((fid) => (
                      <button
                        key={fid}
                        onClick={() => onSelectFrameId(fid)}
                        className="rounded border border-white/[0.12] bg-white/[0.03] px-1.5 py-0.5 font-mono text-[0.6875rem] font-medium text-zinc-200 transition-colors hover:border-zinc-200 hover:bg-white/[0.08]"
                      >
                        {fid}
                      </button>
                    ))}
                  </div>
                )}

                {m.toolsUsed && m.toolsUsed.length > 0 && (
                  <div className="mt-2 flex items-center gap-1.5 font-mono text-[0.625rem] text-zinc-500">
                    <Wrench className="h-2.5 w-2.5" />
                    <span>
                      {m.toolsUsed.join(", ")}
                      {m.generatedBy ? ` · ${m.generatedBy}` : ""}
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="border-l border-white/[0.14] pl-4 text-xs text-zinc-500">
            Querying indexed frames and entity memory…
          </div>
        )}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion(input);
        }}
        className="flex items-center gap-2 border-t border-white/[0.07] bg-[#0c0d10] p-3"
      >
        <input
          id="ask-sentinel-input"
          name="question"
          aria-label="Ask a question about this drone session"
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about objects, repeat vehicles, midnight events, or drone health…"
          className="flex-1 rounded-md border border-white/[0.1] bg-[#111216] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 transition-colors focus:border-white/[0.28]"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          aria-label="Send question"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-zinc-100 text-zinc-950 transition-opacity hover:bg-white active:scale-[0.97] disabled:opacity-40"
        >
          <ArrowUp className="h-4 w-4" />
        </button>
      </form>
    </div>
  );
}
