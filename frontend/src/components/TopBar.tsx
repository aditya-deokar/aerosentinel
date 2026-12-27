"use client";

import { Radio, Shield, Video } from "lucide-react";
import type { SessionInfo } from "@/lib/types";

interface TopBarProps {
  sessions: SessionInfo[];
  activeSessionId: string;
  onSelectSession: (id: string) => void;
  wsConnected: boolean;
  criticalCount: number;
}

export function TopBar({
  sessions,
  activeSessionId,
  onSelectSession,
  wsConnected,
  criticalCount,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-[#09090b]/92 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        {/* Brand */}
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-md border border-white/[0.12] bg-white/[0.04] text-zinc-100">
            <Shield className="h-3.5 w-3.5 stroke-[2]" />
          </div>
          <div className="flex items-baseline gap-2">
            <h1 className="text-sm font-semibold tracking-[-0.02em] text-zinc-50">
              AeroSentinel
            </h1>
            <span className="hidden text-xs text-zinc-500 sm:inline">
              Security Ops
            </span>
          </div>
        </div>

        {/* Session Switcher + Status */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div
            role="group"
            aria-label="Patrol session selector"
            className="flex items-center rounded-lg border border-white/[0.08] bg-white/[0.03] p-0.5"
          >
            {sessions.map((s) => {
              const active = s.id === activeSessionId;
              return (
                <button
                  key={s.id}
                  onClick={() => onSelectSession(s.id)}
                  className={`flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
                    active
                      ? "bg-zinc-100 text-zinc-950 shadow-sm"
                      : "text-zinc-400 hover:text-zinc-100"
                  }`}
                >
                  {s.mode === "aerial_video" ? (
                    <Video className="h-3 w-3" />
                  ) : (
                    <Radio className="h-3 w-3" />
                  )}
                  <span className="whitespace-nowrap">
                    {s.mode === "aerial_video" ? "Aerial Video" : "24h Patrol"}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="h-4 w-px bg-white/[0.08]" aria-hidden="true" />

          {criticalCount > 0 && (
            <span className="flex items-center gap-1.5 font-mono text-xs font-medium text-red-400 tabular-nums">
              <span className="h-1.5 w-1.5 rounded-full bg-red-500" />
              {criticalCount} Critical
            </span>
          )}

          <span
            className={`flex items-center gap-1.5 text-xs font-medium ${
              wsConnected ? "text-emerald-400" : "text-amber-400"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                wsConnected ? "bg-emerald-500" : "bg-amber-400 animate-pulse"
              }`}
            />
            {wsConnected ? "Live" : "Syncing"}
          </span>
        </div>
      </div>
    </header>
  );
}
