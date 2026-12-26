"use client";

import { useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Radio,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Video,
} from "lucide-react";
import type { SessionInfo, SessionSummary } from "@/lib/types";

interface TopBarProps {
  sessions: SessionInfo[];
  activeSessionId: string;
  onSelectSession: (id: string) => void;
  summary: SessionSummary | null;
  onRefreshSummary: () => void;
  refreshingSummary: boolean;
  wsConnected: boolean;
  criticalCount: number;
}

export function TopBar({
  sessions,
  activeSessionId,
  onSelectSession,
  summary,
  onRefreshSummary,
  refreshingSummary,
  wsConnected,
  criticalCount,
}: TopBarProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <header className="border-b border-slate-800/80 bg-[#0b1120]/95 backdrop-blur">
      <div className="mx-auto max-w-[1440px] px-4 py-3 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-semibold tracking-tight text-slate-50">
                  AeroSentinel
                </h1>
                <span className="rounded border border-slate-700/80 bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-slate-300">
                  Drone Security Analyst
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Cross-frame memory · Deterministic rules + AI context · Evidence search
              </p>
            </div>
          </div>

          {/* Session Switcher + Live Status */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900/90 p-0.5">
              {sessions.map((s) => {
                const active = s.id === activeSessionId;
                return (
                  <button
                    key={s.id}
                    onClick={() => onSelectSession(s.id)}
                    className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? "bg-slate-800 text-slate-50 shadow-sm ring-1 ring-slate-700"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {s.mode === "aerial_video" ? (
                      <Video className="h-3.5 w-3.5 text-cyan-400" />
                    ) : (
                      <Radio className="h-3.5 w-3.5 text-emerald-400" />
                    )}
                    <span className="whitespace-nowrap">
                      {s.mode === "aerial_video"
                        ? "Aerial Video (sample-1)"
                        : "24h Patrol (Sim)"}
                    </span>
                  </button>
                );
              })}
            </div>

            {criticalCount > 0 && (
              <span className="flex items-center gap-1.5 rounded-full border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 text-xs font-medium text-rose-300 tabular-nums">
                <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />
                {criticalCount} Critical
              </span>
            )}

            <span
              className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                wsConnected
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  wsConnected ? "bg-emerald-400" : "bg-amber-400 animate-pulse"
                }`}
              />
              {wsConnected ? "Live" : "Reconnecting"}
            </span>
          </div>
        </div>

        {/* 1-Sentence AI Summary Banner */}
        {summary && (
          <div className="mt-3 rounded-lg border border-slate-800/90 bg-slate-900/75 px-3.5 py-2.5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-3">
              <div className="flex items-start gap-2.5">
                <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
                <div className="min-w-0">
                  <span className="mr-2 text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                    AI Summary
                  </span>
                  <span className="text-sm text-slate-100">
                    {summary.one_sentence_summary}
                  </span>
                </div>
              </div>
              <div className="flex shrink-0 items-center justify-end gap-1">
                <button
                  onClick={onRefreshSummary}
                  disabled={refreshingSummary}
                  title="Regenerate summary"
                  className="rounded-md p-1 text-slate-400 transition hover:bg-slate-800 hover:text-slate-200 disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${refreshingSummary ? "animate-spin" : ""}`}
                  />
                </button>
                <button
                  onClick={() => setExpanded((v) => !v)}
                  className="flex items-center gap-1 rounded-md px-2 py-1 text-xs text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
                >
                  <span>Briefing</span>
                  {expanded ? (
                    <ChevronUp className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            </div>

            {expanded && summary.briefing_bullets.length > 0 && (
              <ul className="mt-2.5 space-y-1 border-t border-slate-800/80 pt-2.5 pl-6 text-xs text-slate-300">
                {summary.briefing_bullets.map((b, i) => (
                  <li key={i} className="list-disc">
                    {b}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
