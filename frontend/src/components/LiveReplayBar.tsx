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
  color: string;
}[] = [
  {
    kind: "midnight_intruder",
    label: "Midnight Intruder",
    desc: "3 pacing frames at Main Gate (00:15)",
    icon: UserX,
    color: "text-rose-400",
  },
  {
    kind: "warehouse_breach",
    label: "Warehouse Breach",
    desc: "Person enters restricted polygon",
    icon: ShieldAlert,
    color: "text-rose-400",
  },
  {
    kind: "repeat_truck",
    label: "Repeat Blue Ford F150",
    desc: "Triggers next visit count live",
    icon: Truck,
    color: "text-amber-300",
  },
  {
    kind: "low_battery",
    label: "Low Battery (15%)",
    desc: "In-flight battery anomaly + RTH",
    icon: BatteryWarning,
    color: "text-orange-400",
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

  useEffect(() => {
    if (replayState.speed) {
      setSpeed(replayState.speed);
    }
  }, [replayState.session_id, replayState.speed]);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-slate-900/75 px-3 py-2.5">
      {/* Playback Controls */}
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          onClick={() => onReplay(isRunning ? "pause" : "start", speed)}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-lg border border-cyan-500/30 bg-cyan-500/15 px-3 py-1.5 text-xs font-medium text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
        >
          {isRunning ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          <span>{isRunning ? "Pause" : "Replay"}</span>
        </button>

        <button
          onClick={() => onReplay("step", speed)}
          disabled={busy || isRunning}
          title="Step 1 frame"
          className="rounded-lg border border-slate-700/80 bg-slate-800/70 p-1.5 text-slate-300 transition hover:bg-slate-700 disabled:opacity-40"
        >
          <SkipForward className="h-3.5 w-3.5" />
        </button>

        <button
          onClick={() => onReplay("reset", speed)}
          disabled={busy}
          title="Reset session"
          className="rounded-lg border border-slate-700/80 bg-slate-800/70 p-1.5 text-slate-300 transition hover:bg-slate-700 disabled:opacity-40"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>

        <select
          id="replay-speed-select"
          name="replaySpeed"
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
          aria-label="Replay speed"
          className="ml-1 rounded-lg border border-slate-700/80 bg-slate-950 px-2 py-1.5 text-xs text-slate-300 tabular-nums focus:border-cyan-500/50 focus:outline-none"
        >
          <option value={1}>1x</option>
          <option value={2}>2x</option>
          <option value={4}>4x</option>
          <option value={5}>5x</option>
        </select>

        <span className="ml-2 font-mono text-xs text-slate-400 tabular-nums">
          {replayState.index}/{replayState.total} frames
          {injectedCount > 0 ? ` (+${injectedCount} injected)` : ""}
        </span>
      </div>

      {/* Inject Emergency Menu */}
      <div className="relative">
        <button
          onClick={() => setMenuOpen((o) => !o)}
          disabled={busy}
          className="flex items-center gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-50"
        >
          <Zap className="h-3.5 w-3.5" />
          <span>Inject Emergency</span>
          <ChevronDown className="h-3.5 w-3.5" />
        </button>

        {menuOpen && (
          <>
            <div
              className="fixed inset-0 z-20"
              onClick={() => setMenuOpen(false)}
            />
            <div className="absolute right-0 z-30 mt-2 w-64 overflow-hidden rounded-xl border border-slate-700/90 bg-slate-900 shadow-2xl">
              <div className="border-b border-slate-800 px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Live Pipeline Injection
              </div>
              {INJECT_OPTIONS.map((opt) => {
                const Icon = opt.icon;
                return (
                  <button
                    key={opt.kind}
                    onClick={() => {
                      setMenuOpen(false);
                      onInject(opt.kind);
                    }}
                    className="flex w-full items-start gap-2.5 px-3 py-2.5 text-left transition hover:bg-slate-800/90"
                  >
                    <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${opt.color}`} />
                    <div>
                      <div className="text-xs font-medium text-slate-100">
                        {opt.label}
                      </div>
                      <div className="text-[11px] text-slate-400">{opt.desc}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
