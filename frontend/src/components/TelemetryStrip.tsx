"use client";

import {
  Battery,
  Compass,
  Gauge,
  Navigation,
  PlaneLanding,
  Wifi,
  WifiOff,
} from "lucide-react";
import type { IndexedFrame } from "@/lib/types";

interface TelemetryStripProps {
  frame: IndexedFrame | null;
}

export function TelemetryStrip({ frame }: TelemetryStripProps) {
  const tel = frame?.telemetry;
  const stale = frame?.telemetry_stale ?? false;
  const batLow = tel ? tel.battery_pct < 20 : false;

  const cards = [
    {
      label: "Altitude",
      value: tel ? `${tel.altitude_m.toFixed(1)} m` : "—",
      icon: Navigation,
      tone: "text-cyan-400",
    },
    {
      label: "Speed",
      value: tel ? `${tel.speed_ms.toFixed(1)} m/s` : "—",
      icon: Gauge,
      tone: "text-sky-400",
    },
    {
      label: "Battery",
      value: tel ? `${tel.battery_pct.toFixed(0)}%` : "—",
      icon: Battery,
      tone: batLow ? "text-rose-400" : "text-emerald-400",
      warn: batLow,
    },
    {
      label: "Heading",
      value: tel ? `${tel.heading_deg.toFixed(0)}°` : "—",
      icon: Compass,
      tone: "text-indigo-400",
    },
    {
      label: "Dock / Flight",
      value: tel ? `${tel.flight_status.replace("_", " ")}` : "—",
      icon: PlaneLanding,
      tone: "text-slate-300",
    },
    {
      label: "Telemetry Link",
      value: stale ? "STALE GAP" : frame ? "Synced" : "—",
      icon: stale ? WifiOff : Wifi,
      tone: stale ? "text-amber-400" : "text-emerald-400",
      warn: stale,
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div
            key={c.label}
            className={`rounded-xl border px-3 py-2.5 ${
              c.warn
                ? "border-amber-500/40 bg-amber-500/10"
                : "border-slate-800/80 bg-slate-900/70"
            }`}
          >
            <div className="flex items-center justify-between text-[11px] text-slate-400">
              <span>{c.label}</span>
              <Icon className={`h-3.5 w-3.5 ${c.tone}`} />
            </div>
            <div
              className={`mt-1 truncate font-mono text-sm font-semibold capitalize tabular-nums ${
                c.warn ? "text-amber-200" : "text-slate-100"
              }`}
            >
              {c.value}
            </div>
          </div>
        );
      })}
    </div>
  );
}
