"use client";

import { useState } from "react";
import { AlertCircle, MapPin, Repeat } from "lucide-react";
import type { EntityRecord, IndexedFrame, ZoneDef } from "@/lib/types";

interface ActivityLogProps {
  frames: IndexedFrame[];
  entities: EntityRecord[];
  zones: ZoneDef[];
  onSelectFrame: (frame: IndexedFrame) => void;
}

export function ActivityLog({
  frames,
  entities,
  zones: zoneDefs,
  onSelectFrame,
}: ActivityLogProps) {
  const [zoneFilter, setZoneFilter] = useState("all");
  const zones = Array.from(new Set(frames.map((f) => f.zone)));
  const zoneNames = new Map(zoneDefs.map((z) => [z.id, z.name]));
  const entityMap = new Map(entities.map((e) => [e.entity_id, e]));
  const activeZoneFilter = zones.includes(zoneFilter) ? zoneFilter : "all";

  const filtered =
    activeZoneFilter === "all"
      ? frames
      : frames.filter((f) => f.zone === activeZoneFilter);

  return (
    <div className="rounded-xl border border-slate-800/80 bg-[#0b1222]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/70 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">
            Activity Timeline Log
          </h2>
          <p className="text-xs text-slate-400">
            {filtered.length} chronological observations with entity visit continuity
          </p>
        </div>

        <select
          id="activity-zone-filter"
          name="activityZone"
          aria-label="Filter activity log by zone"
          value={activeZoneFilter}
          onChange={(e) => setZoneFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500/50 focus:outline-none"
        >
          <option value="all">All zones</option>
          {zones.map((z) => (
            <option key={z} value={z}>
              {zoneNames.get(z) || z.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </div>

      <div className="divide-y divide-slate-800/70">
        {filtered.length === 0 ? (
          <div className="px-4 py-12 text-center text-xs text-slate-400">
            No activity frames recorded in this view.
          </div>
        ) : (
          filtered.map((f) => {
          const repeatEnt = f.entity_ids
            .map((id) => entityMap.get(id))
            .find((e) => e && e.visit_count >= 2);
          const hasAlert = f.alert_ids.length > 0;
          const timeStr = f.timestamp.split("T")[1]?.slice(0, 5) || f.timestamp;
          const dateStr = f.timestamp.split("T")[0];

          return (
            <button
              key={f.id}
              onClick={() => onSelectFrame(f)}
              className="flex w-full items-start gap-4 px-4 py-3 text-left transition hover:bg-slate-800/40"
            >
              <div className="w-16 shrink-0 pt-0.5 font-mono text-xs text-slate-400 tabular-nums">
                <div className="text-slate-200">{timeStr}</div>
                <div className="text-[10px] text-slate-500">{dateStr.slice(5)}</div>
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[11px] font-semibold text-cyan-300">
                    {f.frame_id}
                  </span>
                  <span className="text-sm font-medium text-slate-100">
                    {f.summary_line}
                  </span>
                  {repeatEnt && (
                    <span className="flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-200">
                      <Repeat className="h-2.5 w-2.5" />
                      {repeatEnt.visit_count} visits
                    </span>
                  )}
                  {hasAlert && (
                    <span className="flex items-center gap-1 rounded-full border border-rose-500/30 bg-rose-500/15 px-2 py-0.5 text-[10px] font-medium text-rose-300">
                      <AlertCircle className="h-2.5 w-2.5" />
                      {f.alert_ids.length} alert{f.alert_ids.length === 1 ? "" : "s"}
                    </span>
                  )}
                </div>
                <p className="mt-0.5 text-xs text-slate-400">{f.description}</p>
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                  <span className="flex items-center gap-1 capitalize">
                    <MapPin className="h-3 w-3" />
                    {f.zone.replaceAll("_", " ")}
                  </span>
                  <span>·</span>
                  <span className="capitalize">{f.activity.replaceAll("_", " ")}</span>
                  {f.telemetry && (
                    <>
                      <span>·</span>
                      <span className="font-mono tabular-nums">
                        alt {f.telemetry.altitude_m.toFixed(0)}m · bat{" "}
                        {f.telemetry.battery_pct.toFixed(0)}%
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
    </div>
  );
}
