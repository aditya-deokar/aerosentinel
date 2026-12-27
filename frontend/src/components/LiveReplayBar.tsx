"use client";

import { useEffect, useState } from "react";
import {
  BatteryWarning,
  ChevronDown,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  SkipForward,
  Truck,
  UserX,
  Zap,
} from "lucide-react";
import type { InjectKind, ReplayState } from "@/lib/types";

interface LiveReplayBarProps {
  replayState: ReplayState;
  frameCount: number;
  onReplay: (action: "start" | "pause" | "step" | "reset", speed: number) => void;
  onInject: (kind: InjectKind) => void;
  busy: boolean;
}

const INJECT_OPTIONS: {
  kind: InjectKind;
  label: string;
  desc: string;
  icon: typeof UserX;
  tone: string;
}[] = [
  {
    kind: "midnight_intruder",
    label: "Midnight Intruder",
    desc: "3 pacing frames at Main Gate (00:15)",
    icon: UserX,
    tone: "text-red-400",
  },
  {
    kind: "warehouse_breach",
    label: "Warehouse Breach",
    desc: "Person enters restricted polygon",
    icon: ShieldAlert,
    tone: "text-red-400",
  },
  {
    kind: "repeat_truck",
    label: "Repeat Blue Ford F150",
    desc: "Triggers next visit count live",
    icon: Truck,
    tone: "text-amber-400",
  },
  {
    kind: "low_battery",
    label: "Low Battery (15%)",
    desc: "In-flight battery anomaly + RTH",
    icon: BatteryWarning,
    tone: "text-orange-400",
  },
];

export function LiveReplayBar({
  replayState,
  frameCount,
  onReplay,
  onInject,
  busy,
}: LiveReplayBarProps) {
  const [speed, setSpeed] = useState(replayState.speed || 2);
  const [menuOpen, setMenuOpen] = useState(false);
  const isRunning = replayState.status === "running";
  const injectedCount =
    replayState.status !== "running" && frameCount > replayState.total
      ? frameCount - replayState.total
      : 0;
  const pct =
    replayState.total > 0
      ? Math.min(100, (replayState.index / replayState.total) * 100)
      : 0;

  useEffect(() => {
    if (replayState.speed) {
      setSpeed(replayState.speed);
    }
  }, [replayState.session_id, replayState.speed]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <div className="relative flex flex-wrap items-center justify-between gap-2 overflow-visible rounded-lg border border-white/[0.08] bg-[#111216] px-3 py-2">
      {/* Playback Controls */}
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          onClick={() => onReplay(isRunning ? "pause" : "start", speed)}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-950 transition-opacity duration-150 hover:bg-white active:scale-[0.98] disabled:opacity-50"
        >
          {isRunning ? (
            <Pause className="h-3 w-3 fill-current" />
          ) : (
            <Play className="h-3 w-3 fill-current" />
          )}
          <span>{isRunning ? "Pause" : "Replay"}</span>
        </button>

        <button
          onClick={() => onReplay("step", speed)}
          disabled={busy || isRunning}
          title="Step 1 frame"
          aria-label="Step 1 frame"
          className="rounded-md border border-white/[0.08] bg-white/[0.02] p-1.5 text-zinc-300 transition-colors duration-150 hover:bg-white/[0.07] hover:text-zinc-100 disabled:opacity-35"
        >
          <SkipForward className="h-3.5 w-3.5" />
        </button>

        <button
          onClick={() => onReplay("reset", speed)}
          disabled={busy}
          title="Reset session"
          aria-label="Reset session"
          className="rounded-md border border-white/[0.08] bg-white/[0.02] p-1.5 text-zinc-300 transition-colors duration-150 hover:bg-white/[0.07] hover:text-zinc-100 disabled:opacity-35"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>

        <div className="mx-1 h-4 w-px bg-white/[0.08]" aria-hidden="true" />

        <select
          id="replay-speed-select"
          name="replaySpeed"
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
          aria-label="Replay speed"
          className="rounded-md border border-white/[0.08] bg-[#0c0d10] px-2 py-1 text-xs font-medium text-zinc-300 tabular-nums transition-colors hover:border-white/[0.16]"
        >
          <option value={1}>1x</option>
          <option value={2}>2x</option>
          <option value={4}>4x</option>
          <option value={5}>5x</option>
        </select>

        <span className="ml-1.5 font-mono text-xs text-zinc-400 tabular-nums">
          <span className="text-zinc-100">{replayState.index}</span>/
          {replayState.total} frames
          {injectedCount > 0 && (
            <span className="ml-1.5 text-amber-400">
              (+{injectedCount} injected)
            </span>
          )}
        </span>
      </div>

      {/* Inject Emergency Menu */}
      <div className="relative">
        <button
          onClick={() => setMenuOpen((o) => !o)}
          disabled={busy}
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          className="flex items-center gap-1.5 rounded-md border border-red-500/30 bg-red-500/[0.08] px-3 py-1.5 text-xs font-medium text-red-300 transition-colors duration-150 hover:border-red-500/50 hover:bg-red-500/[0.14] active:scale-[0.98] disabled:opacity-50"
        >
          <Zap className="h-3 w-3" />
          <span>Inject Event</span>
          <ChevronDown
            className={`h-3 w-3 transition-transform duration-150 ${
              menuOpen ? "rotate-180" : ""
            }`}
          />
        </button>

        {menuOpen && (
          <>
            <div
              className="fixed inset-0 z-20"
              onClick={() => setMenuOpen(false)}
            />
            <div
              role="menu"
              aria-label="Inject emergency scenario"
              className="dropdown-panel absolute right-0 z-30 mt-2 w-72 overflow-hidden rounded-lg border border-white/[0.12] bg-[#14161b] shadow-[0_18px_50px_rgba(0,0,0,0.65)]"
            >
              <div className="border-b border-white/[0.07] px-3 py-2 text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                Simulate Live Scenario
              </div>
              <div className="p-1">
                {INJECT_OPTIONS.map((opt) => {
                  const Icon = opt.icon;
                  return (
                    <button
                      key={opt.kind}
                      role="menuitem"
                      onClick={() => {
                        setMenuOpen(false);
                        onInject(opt.kind);
                      }}
                      className="flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors hover:bg-white/[0.06]"
                    >
                      <Icon className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${opt.tone}`} />
                      <div>
                        <div className="text-xs font-medium text-zinc-100">
                          {opt.label}
                        </div>
                        <div className="text-[0.6875rem] text-zinc-500">
                          {opt.desc}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </div>

      {/* Slim linear playback progress rail */}
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 h-[2px] overflow-hidden rounded-b-lg bg-white/[0.04]"
        aria-hidden="true"
      >
        <div
          className="h-full bg-zinc-200/70 transition-transform duration-300 ease-linear origin-left"
          style={{ transform: `scaleX(${pct / 100})` }}
        />
      </div>
    </div>
  );
}
