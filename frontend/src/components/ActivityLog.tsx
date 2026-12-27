"use client";

import { useState } from "react";
import { AlertTriangle, Clock, MapPin, Repeat, ShieldCheck } from "lucide-react";
import type { EntityRecord, EventRecord, IndexedFrame, Severity, ZoneDef } from "@/lib/types";

interface ActivityLogProps {
  frames: IndexedFrame[];
  entities: EntityRecord[];
  events: EventRecord[];
  zones: ZoneDef[];
  onSelectFrame: (frame: IndexedFrame) => void;
  onSelectFrameId: (frameId: string) => void;
}

const SEV_BADGE: Record<Severity, string> = {
  CRITICAL: "border-red-500/30 bg-red-500/10 text-red-400",
  HIGH: "border-orange-500/30 bg-orange-500/10 text-orange-400",
  MEDIUM: "border-yellow-500/30 bg-yellow-500/10 text-yellow-300",
  LOW: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
};

function fmtDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

export function ActivityLog({
  frames,
  entities,
  events,
  zones: zoneDefs,
  onSelectFrame,
  onSelectFrameId,
}: ActivityLogProps) {
  const [view, setView] = useState<"events" | "frames">("events");
  const [zoneFilter, setZoneFilter] = useState("all");
  const zones = Array.from(
    new Set([...frames.map((f) => f.zone), ...events.map((e) => e.zone)])
  );
  const zoneNames = new Map(zoneDefs.map((z) => [z.id, z.name]));
  const entityMap = new Map(entities.map((e) => [e.entity_id, e]));
  const activeZoneFilter = zones.includes(zoneFilter) ? zoneFilter : "all";

  const filteredFrames =
    activeZoneFilter === "all"
      ? frames
      : frames.filter((f) => f.zone === activeZoneFilter);

  const filteredEvents =
    activeZoneFilter === "all"
      ? events
      : events.filter(
          (e) =>
            e.zone === activeZoneFilter ||
            e.zones_visited.includes(activeZoneFilter)
        );

  return (
    <div className="overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-zinc-100">
            Activity Log
          </h2>
          <p className="text-xs text-zinc-500 tabular-nums">
            {view === "events"
              ? `${filteredEvents.length} aggregated lifecycle event${filteredEvents.length === 1 ? "" : "s"}`
              : `${filteredFrames.length} chronological observation${filteredFrames.length === 1 ? "" : "s"}`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Activity log view mode"
            className="flex rounded-md border border-white/[0.08] bg-[#0c0d10] p-0.5 text-xs"
          >
            <button
              onClick={() => setView("events")}
              className={`rounded px-2.5 py-1 transition-colors duration-150 ${
                view === "events"
                  ? "bg-zinc-100 font-medium text-zinc-950"
                  : "text-zinc-500 hover:text-zinc-200"
              }`}
            >
              Events
            </button>
            <button
              onClick={() => setView("frames")}
              className={`rounded px-2.5 py-1 transition-colors duration-150 ${
                view === "frames"
                  ? "bg-zinc-100 font-medium text-zinc-950"
                  : "text-zinc-500 hover:text-zinc-200"
              }`}
            >
              Frames
            </button>
          </div>

          <select
            id="activity-zone-filter"
            name="activityZone"
            aria-label="Filter activity log by zone"
            value={activeZoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            className="rounded-md border border-white/[0.1] bg-[#0c0d10] px-2.5 py-1.5 text-xs text-zinc-200 transition-colors hover:border-white/[0.18]"
          >
            <option value="all">All zones</option>
            {zones.map((z) => (
              <option key={z} value={z}>
                {zoneNames.get(z) || z.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
      </div>

      {view === "events" ? (
        <div className="divide-y divide-white/[0.06]">
          {filteredEvents.length === 0 ? (
            <div className="px-4 py-14 text-center text-xs text-zinc-500">
              No lifecycle events recorded in this view.
            </div>
          ) : (
            filteredEvents.map((ev) => {
              const tStart = ev.started_at.split("T")[1]?.slice(0, 5) || ev.started_at;
              const tEnd = ev.ended_at.split("T")[1]?.slice(0, 5) || ev.ended_at;
              const isMulti = tStart !== tEnd;
              const dateStr = ev.started_at.split("T")[0].slice(5);

              return (
                <div
                  key={ev.event_id}
                  className="flex flex-col gap-2 px-4 py-3 transition-colors hover:bg-white/[0.02] sm:flex-row sm:items-start sm:gap-4"
                >
                  <div className="w-24 shrink-0 pt-0.5 font-mono text-xs tabular-nums">
                    <div className="text-zinc-200">
                      {isMulti ? `${tStart} → ${tEnd}` : tStart}
                    </div>
                    <div className="text-[0.625rem] text-zinc-500">{dateStr}</div>
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[0.8125rem] font-medium text-zinc-100">
                        {ev.title}
                      </span>
                      {ev.severity_hint ? (
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[0.625rem] font-semibold uppercase ${SEV_BADGE[ev.severity_hint]}`}
                        >
                          <AlertTriangle className="h-2.5 w-2.5" />
                          {ev.severity_hint}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded border border-emerald-500/20 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[0.625rem] text-emerald-400">
                          <ShieldCheck className="h-2.5 w-2.5" />
                          Normal
                        </span>
                      )}
                      {ev.duration_sec > 0 && (
                        <span className="inline-flex items-center gap-1 font-mono text-[0.6875rem] text-zinc-400 tabular-nums">
                          <Clock className="h-2.5 w-2.5" />
                          {fmtDuration(ev.duration_sec)}
                        </span>
                      )}
                    </div>

                    <p className="mt-1 text-xs leading-relaxed text-zinc-300">
                      {ev.summary}
                    </p>
                    {ev.pattern_note && (
                      <p className="mt-1 text-[0.6875rem] text-amber-300/90">
                        {ev.pattern_note}
                      </p>
                    )}

                    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[0.6875rem] text-zinc-500">
                      <span className="flex items-center gap-1 capitalize">
                        <MapPin className="h-3 w-3" />
                        {ev.zones_visited
                          .map((z) => z.replaceAll("_", " "))
                          .join(" → ")}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="capitalize">
                        {ev.track_status}
                      </span>
                      <span aria-hidden="true">·</span>
                      {ev.frame_ids.slice(0, 6).map((fid) => (
                        <button
                          key={fid}
                          onClick={() => onSelectFrameId(fid)}
                          className="rounded border border-white/[0.1] bg-white/[0.025] px-1.5 py-0.5 font-mono text-[0.625rem] text-zinc-300 transition-colors hover:border-zinc-200 hover:bg-white/[0.08]"
                        >
                          {fid}
                        </button>
                      ))}
                      {ev.frame_ids.length > 6 && (
                        <span className="font-mono text-[0.625rem] text-zinc-500">
                          +{ev.frame_ids.length - 6}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      ) : (
        <div className="divide-y divide-white/[0.06]">
          {filteredFrames.length === 0 ? (
            <div className="px-4 py-14 text-center text-xs text-zinc-500">
              No activity frames recorded in this view.
            </div>
          ) : (
            filteredFrames.map((f) => {
              const repeatEnt = f.entity_ids
                .map((id) => entityMap.get(id))
                .find((e) => e && e.visit_count >= 2);
              const hasAlert = f.alert_ids.length > 0;
              const timeStr =
                f.timestamp.split("T")[1]?.slice(0, 5) || f.timestamp;
              const dateStr = f.timestamp.split("T")[0];

              return (
                <button
                  key={f.id}
                  onClick={() => onSelectFrame(f)}
                  className="flex w-full items-start gap-4 px-4 py-3 text-left transition-colors duration-150 hover:bg-white/[0.03]"
                >
                  <div className="w-14 shrink-0 pt-0.5 font-mono text-xs tabular-nums">
                    <div className="text-zinc-200">{timeStr}</div>
                    <div className="text-[0.625rem] text-zinc-500">
                      {dateStr.slice(5)}
                    </div>
                  </div>

                  <div className="relative min-w-0 flex-1 pl-4">
                    <span
                      aria-hidden="true"
                      className={`absolute left-0 top-2 h-1.5 w-1.5 rounded-full ${
                        hasAlert ? "bg-red-500" : "bg-zinc-600"
                      }`}
                    />
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="font-mono text-[0.6875rem] font-medium text-zinc-400">
                        {f.frame_id}
                      </span>
                      <span className="text-[0.8125rem] font-medium text-zinc-100">
                        {f.summary_line}
                      </span>
                      {repeatEnt && (
                        <span className="inline-flex items-center gap-1 rounded border border-amber-500/25 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[0.625rem] font-medium text-amber-300">
                          <Repeat className="h-2.5 w-2.5" />
                          {repeatEnt.visit_count} visits
                        </span>
                      )}
                      {hasAlert && (
                        <span className="inline-flex items-center rounded border border-red-500/25 bg-red-500/10 px-1.5 py-0.5 font-mono text-[0.625rem] font-medium text-red-400">
                          {f.alert_ids.length} alert
                          {f.alert_ids.length === 1 ? "" : "s"}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 max-w-[90ch] text-xs leading-relaxed text-zinc-400">
                      {f.description}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.6875rem] text-zinc-500">
                      <span className="flex items-center gap-1 capitalize">
                        <MapPin className="h-3 w-3" />
                        {f.zone.replaceAll("_", " ")}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span className="capitalize">
                        {f.activity.replaceAll("_", " ")}
                      </span>
                      {f.telemetry && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="font-mono tabular-nums">
                            {f.telemetry.altitude_m.toFixed(0)}m AGL ·{" "}
                            {f.telemetry.battery_pct.toFixed(0)}% bat
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
