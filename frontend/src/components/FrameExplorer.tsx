"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Camera, MapPin, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { IndexedFrame, SearchHit, SearchMode, ZoneDef } from "@/lib/types";

interface FrameExplorerProps {
  sessionId: string;
  sessionMode?: "simulated" | "aerial_video";
  zones: ZoneDef[];
  initialZone?: string;
  onSelectFrame: (frame: IndexedFrame) => void;
}

const SIM_SAMPLE_QUERIES = [
  "pickup truck visits",
  "suspicious intruder at night",
  "unattended bag",
  "low drone battery",
  "signal dropout",
];

const AERIAL_SAMPLE_QUERIES = [
  "dark sedan",
  "white sedan",
  "perimeter fence",
  "creek",
  "clear walkway",
];

export function FrameExplorer({
  sessionId,
  sessionMode = "simulated",
  zones,
  initialZone = "",
  onSelectFrame,
}: FrameExplorerProps) {
  const sampleQueries =
    sessionMode === "aerial_video" ? AERIAL_SAMPLE_QUERIES : SIM_SAMPLE_QUERIES;
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<SearchMode>("hybrid");
  const [zone, setZone] = useState(initialZone);
  const [objectType, setObjectType] = useState("");
  const [alertsOnly, setAlertsOnly] = useState(false);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setZone(initialZone);
  }, [initialZone]);

  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.searchFrames(sessionId, {
          q: query.trim() || undefined,
          zone: zone || undefined,
          object_type: objectType || undefined,
          alerts_only: alertsOnly,
          mode,
          top_k: 50,
        });
        if (!cancelled) setHits(res.results);
      } catch (err) {
        if (!cancelled) {
          setHits([]);
          setError(err instanceof Error ? err.message : "Search failed");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    const timer = setTimeout(run, query ? 200 : 0);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [sessionId, query, mode, zone, objectType, alertsOnly]);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="explorer-search-input"
              name="frameQuery"
              aria-label="Search indexed frames"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder='Search indexed frames (e.g. "show all truck events", "midnight gate")...'
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-sm text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/60 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Search Mode Switcher */}
            <div className="flex rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-xs">
              {(["hybrid", "keyword", "vector"] as SearchMode[]).map((m) => (
                <button
                  key={m}
                  onClick={() => setMode(m)}
                  className={`rounded-md px-2.5 py-1 capitalize transition ${
                    mode === m
                      ? "bg-cyan-500/20 font-medium text-cyan-200"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {m === "hybrid" ? "Hybrid RRF" : m}
                </button>
              ))}
            </div>

            <select
              id="explorer-zone-select"
              name="explorerZone"
              aria-label="Filter frames by zone"
              value={zone}
              onChange={(e) => setZone(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="">All zones</option>
              {zones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.name}
                </option>
              ))}
            </select>

            <select
              id="explorer-object-select"
              name="explorerObjectType"
              aria-label="Filter frames by object type"
              value={objectType}
              onChange={(e) => setObjectType(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200"
            >
              <option value="">All objects</option>
              <option value="truck">Truck</option>
              <option value="car">Car</option>
              <option value="van">Van</option>
              <option value="person">Person</option>
              <option value="backpack">Backpack</option>
            </select>

            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-300">
              <input
                id="explorer-alerts-only"
                name="alertsOnly"
                type="checkbox"
                checked={alertsOnly}
                onChange={(e) => setAlertsOnly(e.target.checked)}
                className="accent-rose-500"
              />
              Alerts only
            </label>
          </div>
        </div>

        {/* Quick query chips */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-slate-500">Try:</span>
          {sampleQueries.map((sq) => (
            <button
              key={sq}
              onClick={() => setQuery(sq)}
              className="rounded-full border border-slate-700/80 bg-slate-900 px-2.5 py-0.5 text-slate-300 transition hover:border-cyan-500/40 hover:text-cyan-200"
            >
              {sq}
            </button>
          ))}
          <span className="ml-auto font-mono text-slate-400 tabular-nums">
            {loading ? "Searching..." : `${hits.length} match${hits.length === 1 ? "" : "es"}`}
          </span>
        </div>
      </div>

      {/* Results Grid */}
      {error && !loading ? (
        <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 py-10 text-center text-sm text-rose-200">
          Could not load search results: {error}
        </div>
      ) : hits.length === 0 && !loading ? (
        <div className="rounded-xl border border-dashed border-slate-800 py-14 text-center text-sm text-slate-400">
          {!query.trim() && !zone && !objectType && !alertsOnly
            ? "No frames indexed yet — click Replay or Inject Emergency in the Command Center to populate this session."
            : "No indexed frames match those filters."}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {hits.map((hit) => {
            const f = hit.frame;
            const timeStr = f.timestamp.replace("T", " ").slice(5, 16);
            return (
              <button
                key={f.id}
                onClick={() => onSelectFrame(f)}
                className="group flex flex-col overflow-hidden rounded-xl border border-slate-800/80 bg-[#0b1222] text-left transition hover:border-cyan-500/40"
              >
                {f.image_url ? (
                  <div className="relative h-40 w-full overflow-hidden bg-slate-950">
                    <img
                      src={f.image_url}
                      alt={f.description}
                      className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                    />
                    <span className="absolute left-2 top-2 rounded bg-slate-950/85 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-cyan-300">
                      {f.frame_id}
                    </span>
                    <span className="absolute right-2 top-2 rounded bg-slate-950/85 px-1.5 py-0.5 font-mono text-[10px] text-slate-300 tabular-nums">
                      {timeStr}
                    </span>
                  </div>
                ) : (
                  <div className="flex items-center justify-between border-b border-slate-800/70 bg-slate-900/60 px-3 py-2">
                    <span className="flex items-center gap-1.5 font-mono text-xs font-semibold text-cyan-300">
                      <Camera className="h-3.5 w-3.5" />
                      {f.frame_id}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400 tabular-nums">
                      {timeStr}
                    </span>
                  </div>
                )}

                <div className="flex flex-1 flex-col p-3.5">
                  <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span className="flex items-center gap-1 capitalize">
                      <MapPin className="h-3 w-3 text-slate-500" />
                      {f.zone.replaceAll("_", " ")}
                    </span>
                    {query.trim() && (
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-emerald-300 tabular-nums">
                        {hit.match_reason} · {hit.score.toFixed(3)}
                      </span>
                    )}
                  </div>

                  <p className="mt-1.5 text-sm font-medium text-slate-100">
                    {f.summary_line}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                    {f.description}
                  </p>

                  <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-3 text-[10px]">
                    {f.objects.map((o, idx) => (
                      <span
                        key={idx}
                        className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-slate-300 capitalize"
                      >
                        {o.count > 1 ? `${o.count}x ` : ""}
                        {o.color ? `${o.color} ` : ""}
                        {o.make_model || o.object_type}
                      </span>
                    ))}
                    {f.alert_ids.length > 0 && (
                      <span className="ml-auto flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/15 px-1.5 py-0.5 font-medium text-rose-300">
                        <AlertTriangle className="h-2.5 w-2.5" />
                        Alert
                      </span>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
