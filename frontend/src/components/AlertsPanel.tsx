"use client";

import { useState } from "react";
import { Check, CheckCircle2, FileSearch, ShieldAlert } from "lucide-react";
import type { AlertRecord, Severity } from "@/lib/types";

interface AlertsPanelProps {
  alerts: AlertRecord[];
  onSelectAlert: (alert: AlertRecord) => void;
  onAckAlert: (alertId: string, ack: boolean) => void;
}

const BADGE_STYLE: Record<Severity, string> = {
  CRITICAL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  HIGH: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  MEDIUM: "border-amber-500/40 bg-amber-500/15 text-amber-200",
  LOW: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
};

function fmtTime(iso: string): string {
  const parts = iso.split("T");
  return parts[1] ? parts[1].slice(0, 5) : iso;
}

export function AlertsPanel({
  alerts,
  onSelectAlert,
  onAckAlert,
}: AlertsPanelProps) {
  const [filter, setFilter] = useState<string>("ALL");
  const filtered =
    filter === "ALL" ? alerts : alerts.filter((a) => a.severity === filter);
  const unackCount = alerts.filter((a) => !a.acknowledged).length;

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-800/80 bg-[#0b1222]">
      <div className="border-b border-slate-800/70 px-4 py-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-400" />
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              Alerts Queue
            </h2>
          </div>
          <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300 tabular-nums">
            {unackCount} active
          </span>
        </div>

        <div className="mt-2 flex flex-wrap gap-1">
          {["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"].map((sev) => (
            <button
              key={sev}
              onClick={() => setFilter(sev)}
              className={`rounded-md px-2 py-0.5 text-[10px] font-medium transition ${
                filter === sev
                  ? "bg-slate-700 text-slate-100"
                  : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="max-h-[420px] flex-1 space-y-2 overflow-y-auto p-3 lg:max-h-[468px]">
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-800 py-12 text-center">
            <CheckCircle2 className="h-7 w-7 text-emerald-500/70" />
            <p className="mt-2 text-xs font-medium text-slate-300">
              {filter === "ALL"
                ? "No security alerts in this view"
                : `No ${filter} alerts in this session`}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-500">
              {alerts.length === 0
                ? "All monitored zones remain clear."
                : `${alerts.length} alert${alerts.length === 1 ? "" : "s"} active at other severity levels.`}
            </p>
          </div>
        ) : (
          filtered.map((a) => (
            <div
              key={a.alert_id}
              onClick={() => onSelectAlert(a)}
              className={`group cursor-pointer rounded-lg border p-3 transition ${
                a.acknowledged
                  ? "border-slate-800/60 bg-slate-900/35 opacity-70 hover:opacity-100"
                  : "border-slate-800 bg-slate-900/80 hover:border-slate-600"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <span
                  className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${BADGE_STYLE[a.severity]}`}
                >
                  {a.severity}
                </span>
                <span className="font-mono text-[11px] text-slate-400 tabular-nums">
                  {fmtTime(a.timestamp)}
                </span>
              </div>

              <h3 className="mt-1.5 text-sm font-medium text-slate-100">
                {a.title}
              </h3>
              <p className="mt-1 line-clamp-2 text-xs text-slate-400">
                {a.explanation}
              </p>

              <div className="mt-2.5 flex items-center justify-between gap-2 text-[11px]">
                <div className="flex items-center gap-2 text-slate-400">
                  <span className="flex items-center gap-1 font-mono text-cyan-300 tabular-nums">
                    <FileSearch className="h-3 w-3" />
                    {a.evidence_frame_ids.length} frame
                    {a.evidence_frame_ids.length === 1 ? "" : "s"}
                  </span>
                  <span className="text-slate-600">·</span>
                  <span className="capitalize">
                    {a.zone.replaceAll("_", " ")}
                  </span>
                </div>

                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    onAckAlert(a.alert_id, !a.acknowledged);
                  }}
                  className={`flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-medium transition ${
                    a.acknowledged
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                  }`}
                >
                  <Check className="h-3 w-3" />
                  {a.acknowledged ? "Ack'd" : "Ack"}
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
