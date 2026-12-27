"use client";

import type { IndexedFrame } from "@/lib/types";

interface TelemetryStripProps {
  frame: IndexedFrame | null;
}

export function TelemetryStrip({ frame }: TelemetryStripProps) {
  const tel = frame?.telemetry;
  const stale = frame?.telemetry_stale ?? false;
  const batLow = tel ? tel.battery_pct < 20 : false;

  const metrics: {
    label: string;
    value: string;
    sub?: string;
    tone?: string;
    warn?: boolean;
  }[] = [
    {
      label: "Altitude",
      value: tel ? `${tel.altitude_m.toFixed(1)}` : "—",
      sub: tel ? "m AGL" : undefined,
    },
    {
      label: "Ground Speed",
      value: tel ? `${tel.speed_ms.toFixed(1)}` : "—",
      sub: tel ? "m/s" : undefined,
    },
    {
      label: "Battery",
      value: tel ? `${tel.battery_pct.toFixed(0)}%` : "—",
      sub: batLow ? "Low — RTH" : tel ? "nominal" : undefined,
      tone: batLow ? "text-red-400" : "text-zinc-100",
      warn: batLow,
    },
    {
      label: "Heading",
      value: tel ? `${tel.heading_deg.toFixed(0)}°` : "—",
      sub: tel ? "true" : undefined,
    },
    {
      label: "Flight State",
      value: tel ? tel.flight_status.replaceAll("_", " ") : "—",
      sub: tel ? tel.dock_status : undefined,
      tone: "text-zinc-100 capitalize",
    },
    {
      label: "Datalink",
      value: stale ? "STALE" : frame ? "Synced" : "—",
      sub: stale ? "packet gap" : frame ? frame.frame_id : undefined,
      tone: stale ? "text-amber-400" : frame ? "text-emerald-400" : "text-zinc-100",
      warn: stale,
    },
  ];

  return (
    <div className="overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
      <div className="grid grid-cols-2 divide-y divide-white/[0.06] sm:grid-cols-3 sm:divide-y-0 lg:grid-cols-6 lg:divide-x">
        {metrics.map((m) => (
          <div
            key={m.label}
            className={`px-4 py-3 ${
              m.warn ? "bg-amber-500/[0.05]" : ""
            }`}
          >
            <div className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
              {m.label}
            </div>
            <div className="mt-1 flex items-baseline gap-1.5">
              <span
                className={`font-mono text-base font-semibold tracking-tight tabular-nums ${
                  m.tone || "text-zinc-100"
                }`}
              >
                {m.value}
              </span>
              {m.sub && (
                <span className="truncate text-[0.6875rem] text-zinc-500">
                  {m.sub}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
