"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, MapPin, Scan, Search } from "lucide-react";
import { AnnotatedFrame } from "@/components/AnnotatedFrame";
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
  "blue Ford F150",
  "unattended backpack",
  "restricted warehouse",
  "night intruder",
  "low battery",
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
  const [showBoxes, setShowBoxes] = useState(true);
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
      <div className="rounded-lg border border-white/[0.08] bg-[#111216] p-4">
        <div className="flex flex-col gap-2.5 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
            <input
              id="explorer-search-input"
              name="frameQuery"
              aria-label="Search indexed frames"
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder='Search indexed frames (e.g. "truck events", "midnight gate")…'
              className="w-full rounded-md border border-white/[0.1] bg-[#0c0d10] py-2 pl-9 pr-3 text-sm text-zinc-100 placeholder:text-zinc-500 transition-colors focus:border-white/[0.28]"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Search mode"
              className="flex rounded-md border border-white/[0.08] bg-[#0c0d10] p-0.5 text-xs"
            >
              {(["hybrid", "keyword", "vector"] as SearchMode[]).map((m) => (
                <button
                  key={m}
                  onClick={() => setMode(m)}
                  className={`rounded px-2.5 py-1 capitalize transition-colors duration-150 ${
                    mode === m
                      ? "bg-zinc-100 font-medium text-zinc-950"
                      : "text-zinc-500 hover:text-zinc-200"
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
              className="rounded-md border border-white/[0.1] bg-[#0c0d10] px-2.5 py-1.5 text-xs text-zinc-200 transition-colors hover:border-white/[0.18]"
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
              className="rounded-md border border-white/[0.1] bg-[#0c0d10] px-2.5 py-1.5 text-xs text-zinc-200 transition-colors hover:border-white/[0.18]"
            >
              <option value="">All objects</option>
              <option value="truck">Truck</option>
              <option value="car">Car</option>
              <option value="van">Van</option>
              <option value="person">Person</option>
              <option value="backpack">Backpack</option>
            </select>

            <label className="flex cursor-pointer items-center gap-1.5 rounded-md border border-white/[0.1] bg-[#0c0d10] px-2.5 py-1.5 text-xs text-zinc-300 transition-colors hover:border-white/[0.18]">
              <input
                id="explorer-alerts-only"
                name="alertsOnly"
                type="checkbox"
                checked={alertsOnly}
                onChange={(e) => setAlertsOnly(e.target.checked)}
                className="accent-red-500"
              />
              Alerts only
            </label>

            {sessionMode === "aerial_video" && (
              <button
                type="button"
                onClick={() => setShowBoxes((v) => !v)}
                aria-pressed={showBoxes}
                className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                  showBoxes
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-white/[0.1] bg-[#0c0d10] text-zinc-400 hover:border-white/[0.18] hover:text-zinc-200"
                }`}
              >
                <Scan className="h-3 w-3" />
                Boxes
              </button>
            )}
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[0.6875rem]">
          <span className="mr-1 text-zinc-500">Suggested:</span>
          {sampleQueries.map((sq) => (
            <button
              key={sq}
              onClick={() => setQuery(sq)}
              className="rounded border border-white/[0.08] bg-white/[0.02] px-2 py-0.5 text-zinc-300 transition-colors hover:border-white/[0.2] hover:text-zinc-100"
            >
              {sq}
            </button>
          ))}
          <span className="ml-auto font-mono text-zinc-500 tabular-nums">
            {loading
              ? "Searching…"
              : `${hits.length} match${hits.length === 1 ? "" : "es"}`}
          </span>
        </div>
      </div>

      {error && !loading ? (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 py-10 text-center text-sm text-red-300">
          Could not load search results: {error}
        </div>
      ) : hits.length === 0 && !loading ? (
        <div className="rounded-lg border border-dashed border-white/[0.1] py-14 text-center text-sm text-zinc-500">
          {!query.trim() && !zone && !objectType && !alertsOnly
            ? "No frames indexed yet — click Replay or Inject Event in the Command Center to populate this session."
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
                className="group flex flex-col overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216] text-left transition-colors duration-150 hover:border-white/[0.2]"
              >
                {f.image_url ? (
                  <div className="relative aspect-video w-full overflow-hidden bg-[#0b0c0f]">
                    <AnnotatedFrame
                      src={f.image_url}
                      alt={f.description}
                      objects={f.objects}
                      showBoxes={showBoxes}
                      hasAlert={f.alert_ids.length > 0}
                      imgClassName="h-full w-full object-cover transition-transform duration-300 ease-out group-hover:scale-[1.02]"
                    />
                    <span className="absolute left-2 top-2 rounded bg-black/75 px-1.5 py-0.5 font-mono text-[0.625rem] font-semibold text-zinc-100 backdrop-blur-sm">
                      {f.frame_id}
                    </span>
                    <span className="absolute right-2 top-2 rounded bg-black/75 px-1.5 py-0.5 font-mono text-[0.625rem] text-zinc-300 tabular-nums backdrop-blur-sm">
                      {timeStr}
                    </span>
                  </div>
                ) : (
                  <div className="flex items-center justify-between border-b border-white/[0.06] bg-white/[0.02] px-3.5 py-2">
                    <span className="font-mono text-xs font-semibold text-zinc-200">
                      {f.frame_id}
                    </span>
                    <span className="font-mono text-[0.6875rem] text-zinc-500 tabular-nums">
                      {timeStr}
                    </span>
                  </div>
                )}

                <div className="flex flex-1 flex-col p-3.5">
                  <div className="flex items-center justify-between gap-2 text-[0.6875rem] text-zinc-500">
                    <span className="flex items-center gap-1 capitalize">
                      <MapPin className="h-3 w-3" />
                      {f.zone.replaceAll("_", " ")}
                    </span>
                    {query.trim() && (
                      <span className="font-mono text-[0.625rem] text-zinc-400 tabular-nums">
                        {hit.match_reason} · {hit.score.toFixed(3)}
                      </span>
                    )}
                  </div>

                  <p className="mt-1.5 line-clamp-2 text-[0.8125rem] font-medium leading-snug text-zinc-100">
                    {f.summary_line}
                  </p>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-zinc-400">
                    {f.description}
                  </p>

                  <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-3 text-[0.625rem]">
                    {f.objects.map((o, idx) => (
                      <span
                        key={idx}
                        className="rounded border border-white/[0.08] bg-white/[0.03] px-1.5 py-0.5 capitalize text-zinc-300"
                      >
                        {o.count > 1 ? `${o.count}× ` : ""}
                        {o.color ? `${o.color} ` : ""}
                        {o.make_model || o.object_type}
                      </span>
                    ))}
                    {f.alert_ids.length > 0 && (
                      <span className="ml-auto inline-flex items-center gap-1 font-mono font-medium text-red-400">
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
