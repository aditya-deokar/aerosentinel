"use client";

import { useEffect } from "react";
import {
  AlertTriangle,
  Camera,
  Check,
  Clock,
  MapPin,
  ShieldCheck,
  X,
} from "lucide-react";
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

const BADGE_STYLE: Record<Severity, string> = {
  CRITICAL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  HIGH: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  MEDIUM: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  LOW: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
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
        className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm"
        onClick={onClose}
      />

      <aside
        role="dialog"
        aria-modal="true"
        aria-label={alert ? `Evidence for ${alert.title}` : `Evidence for frame ${primaryFrame?.frame_id || ""}`}
        className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-slate-800 bg-[#0b1120] shadow-2xl"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div className="min-w-0">
            {alert ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${BADGE_STYLE[alert.severity]}`}
                  >
                    {alert.severity}
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    {alert.rule_id}
                  </span>
                </div>
                <h2 className="mt-1.5 text-base font-semibold text-slate-50">
                  {alert.title}
                </h2>
              </>
            ) : (
              <>
                <div className="flex items-center gap-2 text-xs text-cyan-400">
                  <Camera className="h-3.5 w-3.5" />
                  <span className="font-mono">{primaryFrame?.frame_id}</span>
                </div>
                <h2 className="mt-1 text-base font-semibold text-slate-50">
                  {primaryFrame?.summary_line || "Frame Evidence"}
                </h2>
              </>
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Close evidence drawer"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {alert && (
            <>
              <section>
                <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Why It Triggered
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-200">
                  {alert.explanation}
                </p>
              </section>

              <section className="rounded-lg border border-cyan-500/25 bg-cyan-500/10 p-3.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Recommended Action
                </div>
                <p className="mt-1 text-sm text-cyan-50">
                  {alert.recommended_action}
                </p>
              </section>
            </>
          )}

          {/* Entity Context */}
          {linkedEntities.length > 0 && (
            <section>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Cross-Frame Entity Memory
              </h3>
              <div className="mt-2 space-y-2">
                {linkedEntities.map((e) => (
                  <div
                    key={e.entity_id}
                    className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">
                        {e.display_name}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ${
                          e.visit_count >= 2
                            ? "bg-amber-500/20 text-amber-200"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {e.visit_count} visit{e.visit_count === 1 ? "" : "s"}
                      </span>
                    </div>
                    <p className="mt-1 text-slate-400">
                      Seen {e.frame_ids.length} frames ·{" "}
                      {fmtTime(e.first_seen)} → {fmtTime(e.last_seen)} · Zones:{" "}
                      {e.zones_visited.map((z) => z.replaceAll("_", " ")).join(", ")}
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Supporting Evidence Frames */}
          <section>
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Supporting Evidence ({evidenceFrames.length} frame
              {evidenceFrames.length === 1 ? "" : "s"})
            </h3>
            <div className="mt-2 space-y-2.5">
              {evidenceFrames.map((f) => (
                <button
                  key={f.frame_id}
                  onClick={() => onSelectFrameId(f.frame_id)}
                  className={`w-full overflow-hidden rounded-lg border text-left transition ${
                    primaryFrame?.frame_id === f.frame_id
                      ? "border-cyan-500/50 bg-slate-900"
                      : "border-slate-800 bg-slate-900/60 hover:border-slate-700"
                  }`}
                >
                  {f.image_url && (
                    <img
                      src={f.image_url}
                      alt={f.description}
                      className="h-44 w-full object-cover"
                    />
                  )}
                  <div className="p-3">
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono font-semibold text-cyan-300">
                        Frame {f.frame_id}
                      </span>
                      <span className="flex items-center gap-1 font-mono text-slate-400 tabular-nums">
                        <Clock className="h-3 w-3" />
                        {fmtTime(f.timestamp)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-200">{f.description}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px]">
                      <span className="flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-slate-300 capitalize">
                        <MapPin className="h-2.5 w-2.5" />
                        {f.zone.replaceAll("_", " ")}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300 capitalize">
                        {f.activity.replaceAll("_", " ")}
                      </span>
                      {f.telemetry_stale && (
                        <span className="flex items-center gap-1 rounded bg-amber-500/20 px-1.5 py-0.5 text-amber-200">
                          <AlertTriangle className="h-2.5 w-2.5" />
                          Stale telemetry
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </section>

          {/* Telemetry Snapshot */}
          {tel && (
            <section>
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Telemetry Snapshot
              </h3>
              <div className="mt-2 grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-slate-900/60 p-3 font-mono text-xs tabular-nums">
                <div>
                  <span className="text-slate-500">Lat/Lon</span>
                  <div className="text-slate-200">
                    {tel.lat.toFixed(5)}, {tel.lon.toFixed(5)}
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Altitude / Speed</span>
                  <div className="text-slate-200">
                    {tel.altitude_m.toFixed(1)} m · {tel.speed_ms.toFixed(1)} m/s
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Battery</span>
                  <div
                    className={
                      tel.battery_pct < 20 ? "text-rose-400" : "text-emerald-300"
                    }
                  >
                    {tel.battery_pct.toFixed(1)}%
                  </div>
                </div>
                <div>
                  <span className="text-slate-500">Status</span>
                  <div className="capitalize text-slate-200">
                    {tel.flight_status.replace("_", " ")} / {tel.dock_status}
                  </div>
                </div>
              </div>
            </section>
          )}
        </div>

        {/* Footer */}
        {alert && (
          <div className="border-t border-slate-800 px-5 py-3">
            <button
              onClick={() => onAckAlert(alert.alert_id, !alert.acknowledged)}
              className={`flex w-full items-center justify-center gap-2 rounded-lg py-2 text-xs font-semibold transition ${
                alert.acknowledged
                  ? "border border-emerald-500/30 bg-emerald-500/15 text-emerald-200"
                  : "bg-cyan-500 text-slate-950 hover:bg-cyan-400"
              }`}
            >
              <Check className="h-4 w-4" />
              {alert.acknowledged ? "Acknowledged (Click to Reopen)" : "Acknowledge Alert"}
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
