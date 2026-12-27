"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Camera,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  GitBranch,
  MapPin,
  Scan,
  ShieldCheck,
  X,
} from "lucide-react";
import { AnnotatedFrame } from "@/components/AnnotatedFrame";
import type {
  AlertRecord,
  EntityRecord,
  IndexedFrame,
  Severity,
} from "@/lib/types";

interface EvidenceDrawerProps {
  open: boolean;
  onClose: () => void;
  alert: AlertRecord | null;
  frame: IndexedFrame | null;
  allFrames: IndexedFrame[];
  entities: EntityRecord[];
  onSelectFrameId: (frameId: string) => void;
  onAckAlert: (alertId: string, ack: boolean) => void;
}

const SEV_TEXT: Record<Severity, string> = {
  CRITICAL: "text-red-400 border-red-500/30 bg-red-500/10",
  HIGH: "text-orange-400 border-orange-500/30 bg-orange-500/10",
  MEDIUM: "text-yellow-300 border-yellow-500/30 bg-yellow-500/10",
  LOW: "text-emerald-400 border-emerald-500/30 bg-emerald-500/10",
};

function fmtTime(iso: string): string {
  return iso.replace("T", " ").slice(0, 16);
}

export function EvidenceDrawer({
  open,
  onClose,
  alert,
  frame,
  allFrames,
  entities,
  onSelectFrameId,
  onAckAlert,
}: EvidenceDrawerProps) {
  const [traceOpen, setTraceOpen] = useState(false);
  const [showBoxes, setShowBoxes] = useState(true);

  useEffect(() => {
    setTraceOpen(false);
  }, [alert?.alert_id, frame?.frame_id]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const frameMap = new Map(allFrames.map((f) => [f.frame_id, f]));
  const evidenceFrames = alert
    ? alert.evidence_frame_ids
        .map((id) => frameMap.get(id))
        .filter((f): f is IndexedFrame => Boolean(f))
    : frame
    ? [frame]
    : [];

  const linkedEntities = entities.filter((e) => {
    if (alert?.entity_id && e.entity_id === alert.entity_id) return true;
    if (frame && frame.entity_ids.includes(e.entity_id)) return true;
    return false;
  });

  const primaryFrame = frame || evidenceFrames[0] || null;
  const tel = primaryFrame?.telemetry;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="absolute inset-0 bg-black/65 backdrop-blur-[2px]"
        onClick={onClose}
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-label={
          alert
            ? `Evidence for ${alert.title}`
            : `Evidence for frame ${primaryFrame?.frame_id || ""}`
        }
        className="drawer-panel relative z-10 flex h-full w-full max-w-lg flex-col border-l border-white/[0.1] bg-[#0f1014] shadow-[0_0_60px_rgba(0,0,0,0.75)]"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-white/[0.08] px-5 py-3">
          <div className="min-w-0">
            {alert ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-[0.625rem] font-semibold uppercase tracking-[0.06em] ${SEV_TEXT[alert.severity]}`}
                  >
                    {alert.severity}
                  </span>
                  <span className="font-mono text-[0.6875rem] text-zinc-500">
                    {alert.rule_id}
                  </span>
                </div>
                <h2 className="mt-2 text-base font-semibold tracking-tight text-zinc-50">
                  {alert.title}
                </h2>
              </>
            ) : (
              <>
                <div className="flex items-center gap-1.5 font-mono text-xs text-zinc-400">
                  <Camera className="h-3.5 w-3.5" />
                  <span>{primaryFrame?.frame_id}</span>
                </div>
                <h2 className="mt-1.5 text-base font-semibold tracking-tight text-zinc-50">
                  {primaryFrame?.summary_line || "Frame Evidence"}
                </h2>
              </>
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Close evidence drawer"
            className="rounded-md p-1.5 text-zinc-400 transition-colors hover:bg-white/[0.07] hover:text-zinc-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {alert && (
            <>
              <section>
                <h3 className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                  Why It Triggered
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-zinc-200">
                  {alert.explanation}
                </p>
              </section>

              <section className="border-l-2 border-zinc-200 bg-white/[0.025] py-2 pl-3 pr-3">
                <div className="flex items-center gap-1.5 text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-400">
                  <ShieldCheck className="h-3.5 w-3.5 text-zinc-200" />
                  Recommended Action
                </div>
                <p className="mt-1 text-sm leading-relaxed text-zinc-100">
                  {alert.recommended_action}
                </p>
              </section>
            </>
          )}

          {linkedEntities.length > 0 && (
            <section>
              <h3 className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                Cross-Frame Entity Memory
              </h3>
              <div className="mt-2 divide-y divide-white/[0.07] rounded-md border border-white/[0.08] bg-white/[0.02]">
                {linkedEntities.map((e) => (
                  <div key={e.entity_id} className="p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-zinc-100">
                        {e.display_name}
                      </span>
                      <span className="font-mono text-[0.6875rem] text-zinc-400 tabular-nums">
                        {e.visit_count} visit{e.visit_count === 1 ? "" : "s"}
                      </span>
                    </div>
                    <p className="mt-1 text-zinc-400 tabular-nums">
                      {e.frame_ids.length} frames · {fmtTime(e.first_seen)} →{" "}
                      {fmtTime(e.last_seen)} ·{" "}
                      {e.zones_visited
                        .map((z) => z.replaceAll("_", " "))
                        .join(", ")}
                      {e.is_temporary_id && (
                        <span className="ml-1.5 text-zinc-500">
                          (temp track ID)
                        </span>
                      )}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section>
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                Supporting Evidence ({evidenceFrames.length} frame
                {evidenceFrames.length === 1 ? "" : "s"})
              </h3>
              {evidenceFrames.some((ef) => Boolean(ef.image_url)) && (
                <button
                  type="button"
                  onClick={() => setShowBoxes((v) => !v)}
                  aria-pressed={showBoxes}
                  className={`flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[0.625rem] transition-colors ${
                    showBoxes
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                      : "border-white/[0.1] text-zinc-500 hover:text-zinc-200"
                  }`}
                >
                  <Scan className="h-2.5 w-2.5" />
                  {showBoxes ? "Boxes on" : "Boxes off"}
                </button>
              )}
            </div>
            <div className="mt-2 space-y-2">
              {evidenceFrames.map((f) => {
                const selected = primaryFrame?.frame_id === f.frame_id;
                return (
                  <button
                    key={f.frame_id}
                    onClick={() => onSelectFrameId(f.frame_id)}
                    className={`w-full overflow-hidden rounded-md border text-left transition-colors duration-150 ${
                      selected
                        ? "border-zinc-200/70 bg-white/[0.04]"
                        : "border-white/[0.08] bg-white/[0.015] hover:border-white/[0.18]"
                    }`}
                  >
                    {f.image_url && (
                      <div className="h-40 w-full">
                        <AnnotatedFrame
                          src={f.image_url}
                          alt={f.description}
                          objects={f.objects}
                          showBoxes={showBoxes}
                          hasAlert={Boolean(alert) || f.alert_ids.length > 0}
                          imgClassName="h-40 w-full object-cover"
                        />
                      </div>
                    )}
                    <div className="p-2.5">
                      <div className="flex items-center justify-between gap-2 text-[0.6875rem]">
                        <span className="font-mono font-semibold text-zinc-100">
                          Frame {f.frame_id}
                        </span>
                        <span className="flex items-center gap-1 font-mono text-zinc-500 tabular-nums">
                          <Clock className="h-3 w-3" />
                          {fmtTime(f.timestamp)}
                        </span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-zinc-300">
                        {f.description}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[0.6875rem] text-zinc-500">
                        <span className="flex items-center gap-1 capitalize">
                          <MapPin className="h-2.5 w-2.5" />
                          {f.zone.replaceAll("_", " ")}
                        </span>
                        <span aria-hidden="true">·</span>
                        <span className="capitalize">
                          {f.activity.replaceAll("_", " ")}
                        </span>
                        {f.telemetry_stale && (
                          <span className="flex items-center gap-1 text-amber-400">
                            <AlertTriangle className="h-2.5 w-2.5" />
                            Stale telemetry
                          </span>
                        )}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {alert?.decision_trace && (
            <section className="overflow-hidden rounded-md border border-white/[0.08] bg-white/[0.015]">
              <button
                type="button"
                onClick={() => setTraceOpen((v) => !v)}
                aria-expanded={traceOpen}
                className="flex w-full items-center justify-between px-3 py-2 text-left transition-colors hover:bg-white/[0.04]"
              >
                <span className="flex items-center gap-1.5 text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-400">
                  <GitBranch className="h-3 w-3 text-sky-400" />
                  Analysis Trace
                </span>
                {traceOpen ? (
                  <ChevronUp className="h-3.5 w-3.5 text-zinc-500" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
                )}
              </button>
              {traceOpen && (
                <div className="space-y-2 border-t border-white/[0.06] px-3 py-2.5 text-[0.6875rem] font-mono">
                  <div className="flex justify-between gap-2">
                    <span className="text-zinc-500">Perception</span>
                    <span className="text-right text-zinc-200">
                      {alert.decision_trace.perception?.source || "fallback"} ·{" "}
                      {alert.decision_trace.perception?.object_count ?? 0} obj
                      {alert.decision_trace.perception?.has_image_input
                        ? " · image"
                        : ""}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-zinc-500">Temporal</span>
                    <span className="text-right text-zinc-200 tabular-nums">
                      dwell {alert.decision_trace.temporal?.dwell_sec ?? 0}s
                      {alert.decision_trace.temporal?.path_linearity != null
                        ? ` · lin ${Number(alert.decision_trace.temporal.path_linearity).toFixed(2)}`
                        : ""}
                      {alert.decision_trace.temporal?.visit_count != null
                        ? ` · v${alert.decision_trace.temporal.visit_count}`
                        : ""}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-zinc-500">Policy</span>
                    <span className="text-right text-zinc-200">
                      {alert.decision_trace.policy?.rule_id} ·{" "}
                      {alert.decision_trace.policy?.severity}
                      {alert.decision_trace.policy?.after_hours
                        ? " · curfew"
                        : ""}
                      {alert.decision_trace.policy?.in_restricted_zone
                        ? " · restricted"
                        : ""}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-zinc-500">Action</span>
                    <span className="text-right text-emerald-400">
                      {alert.decision_trace.action?.route || "escalate_alert"} ·{" "}
                      {alert.decision_trace.action?.frame_count ?? 1} frame
                      {(alert.decision_trace.action?.frame_count ?? 1) === 1
                        ? ""
                        : "s"}
                      {alert.decision_trace.action?.dedup_merged
                        ? " (merged)"
                        : ""}
                    </span>
                  </div>
                </div>
              )}
            </section>
          )}

          {tel && (
            <section>
              <h3 className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                Telemetry Snapshot
              </h3>
              <div className="mt-1.5 grid grid-cols-2 divide-x divide-y divide-white/[0.06] overflow-hidden rounded-md border border-white/[0.08] bg-white/[0.02] font-mono text-xs tabular-nums">
                <div className="p-2.5">
                  <div className="text-[0.625rem] text-zinc-500">Lat / Lon</div>
                  <div className="mt-0.5 text-zinc-200">
                    {tel.lat.toFixed(5)}, {tel.lon.toFixed(5)}
                  </div>
                </div>
                <div className="p-2.5">
                  <div className="text-[0.625rem] text-zinc-500">
                    Altitude / Speed
                  </div>
                  <div className="mt-0.5 text-zinc-200">
                    {tel.altitude_m.toFixed(1)} m · {tel.speed_ms.toFixed(1)} m/s
                  </div>
                </div>
                <div className="p-2.5">
                  <div className="text-[0.625rem] text-zinc-500">Battery</div>
                  <div
                    className={`mt-0.5 ${
                      tel.battery_pct < 20
                        ? "text-red-400"
                        : "text-emerald-400"
                    }`}
                  >
                    {tel.battery_pct.toFixed(1)}%
                  </div>
                </div>
                <div className="p-2.5">
                  <div className="text-[0.625rem] text-zinc-500">Status</div>
                  <div className="mt-0.5 capitalize text-zinc-200">
                    {tel.flight_status.replaceAll("_", " ")} / {tel.dock_status}
                  </div>
                </div>
              </div>
            </section>
          )}
        </div>

        {/* Footer */}
        {alert && (
          <div className="border-t border-white/[0.08] px-5 py-3.5">
            <button
              onClick={() => onAckAlert(alert.alert_id, !alert.acknowledged)}
              className={`flex w-full items-center justify-center gap-2 rounded-md py-2 text-xs font-medium transition-colors duration-150 ${
                alert.acknowledged
                  ? "border border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/15"
                  : "bg-zinc-100 text-zinc-950 hover:bg-white"
              }`}
            >
              <Check className="h-3.5 w-3.5" />
              {alert.acknowledged
                ? "Acknowledged — Reopen Alert"
                : "Acknowledge Alert"}
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
