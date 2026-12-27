"use client";

import { useState } from "react";
import { Check, CheckCircle2, FileText, SlidersHorizontal } from "lucide-react";
import type { AlertRecord, PoliciesResponse, Severity } from "@/lib/types";

interface AlertsPanelProps {
  alerts: AlertRecord[];
  policies?: PoliciesResponse | null;
  onSelectAlert: (alert: AlertRecord) => void;
  onAckAlert: (alertId: string, ack: boolean) => void;
}

const SEV_TEXT: Record<Severity, string> = {
  CRITICAL: "text-red-400",
  HIGH: "text-orange-400",
  MEDIUM: "text-yellow-400",
  LOW: "text-emerald-400",
};

const SEV_BAR: Record<Severity, string> = {
  CRITICAL: "bg-red-500",
  HIGH: "bg-orange-500",
  MEDIUM: "bg-yellow-500",
  LOW: "bg-emerald-500",
};

function fmtTime(iso: string): string {
  const parts = iso.split("T");
  return parts[1] ? parts[1].slice(0, 5) : iso;
}

export function AlertsPanel({
  alerts,
  policies,
  onSelectAlert,
  onAckAlert,
}: AlertsPanelProps) {
  const [filter, setFilter] = useState<string>("ALL");
  const [showPolicies, setShowPolicies] = useState(false);
  const filtered =
    filter === "ALL" ? alerts : alerts.filter((a) => a.severity === filter);
  const unackCount = alerts.filter((a) => !a.acknowledged).length;

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
      <div className="border-b border-white/[0.07] px-4 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold tracking-tight text-zinc-100">
            Alerts Queue
          </h2>
          <div className="flex items-center gap-2">
            {policies && (
              <button
                type="button"
                onClick={() => setShowPolicies((v) => !v)}
                aria-expanded={showPolicies}
                className={`flex items-center gap-1 rounded border px-1.5 py-0.5 text-[0.625rem] font-medium transition-colors ${
                  showPolicies
                    ? "border-zinc-200/50 bg-white/[0.08] text-zinc-100"
                    : "border-white/[0.08] text-zinc-400 hover:border-white/[0.2] hover:text-zinc-200"
                }`}
              >
                <SlidersHorizontal className="h-2.5 w-2.5" />
                Policies
              </button>
            )}
            <span className="font-mono text-[0.6875rem] text-zinc-400 tabular-nums">
              <span className="text-zinc-100">{unackCount}</span> active
            </span>
          </div>
        </div>

        {showPolicies && policies && (
          <div className="mt-2.5 rounded-md border border-white/[0.08] bg-[#0c0d10] p-2.5 text-[0.6875rem]">
            <div className="mb-1.5 flex items-center justify-between text-[0.625rem] uppercase tracking-[0.06em] text-zinc-500">
              <span>Active Security Policies</span>
              <span className="font-mono tabular-nums">
                cooldown {policies.cooldown_seconds}s
              </span>
            </div>
            <div className="divide-y divide-white/[0.05]">
              {policies.policies.map((p) => (
                <div key={p.rule_id} className="flex items-start justify-between gap-2 py-1">
                  <span className="font-medium text-zinc-200">{p.name}</span>
                  <span className="text-right font-mono text-[0.625rem] text-zinc-400">
                    {p.threshold}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="mt-2 flex flex-wrap gap-1">
          {["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW"].map((sev) => (
            <button
              key={sev}
              onClick={() => setFilter(sev)}
              className={`rounded px-2 py-0.5 text-[0.625rem] font-medium tracking-[0.04em] transition-colors duration-150 ${
                filter === sev
                  ? "bg-zinc-100 text-zinc-950"
                  : "text-zinc-500 hover:bg-white/[0.05] hover:text-zinc-200"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="max-h-[420px] flex-1 divide-y divide-white/[0.06] overflow-y-auto lg:max-h-[456px]">
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center px-4 py-14 text-center">
            <CheckCircle2 className="h-6 w-6 text-zinc-600" />
            <p className="mt-2.5 text-xs font-medium text-zinc-300">
              {filter === "ALL"
                ? "No security alerts in this view"
                : `No ${filter} alerts in this session`}
            </p>
            <p className="mt-1 text-[0.6875rem] text-zinc-500">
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
              className={`group relative cursor-pointer px-4 py-3 transition-colors duration-150 hover:bg-white/[0.03] ${
                a.acknowledged ? "opacity-55 hover:opacity-90" : ""
              }`}
            >
              {/* Left-edge severity indicator */}
              {!a.acknowledged && (
                <span
                  aria-hidden="true"
                  className={`absolute inset-y-2 left-0 w-[2px] rounded-r ${SEV_BAR[a.severity]}`}
                />
              )}

              <div className="flex items-center justify-between gap-2">
                <span
                  className={`font-mono text-[0.625rem] font-semibold uppercase tracking-[0.07em] ${SEV_TEXT[a.severity]}`}
                >
                  {a.severity}
                </span>
                <span className="font-mono text-[0.6875rem] text-zinc-500 tabular-nums">
                  {fmtTime(a.timestamp)}
                </span>
              </div>

              <h3 className="mt-1 text-[0.8125rem] font-medium leading-snug text-zinc-100">
                {a.title}
              </h3>
              <p className="mt-0.5 line-clamp-2 text-xs leading-relaxed text-zinc-400">
                {a.explanation}
              </p>

              <div className="mt-2 flex items-center justify-between gap-2 text-[0.6875rem]">
                <div className="flex items-center gap-2 text-zinc-500">
                  <span className="flex items-center gap-1 font-mono text-zinc-300 tabular-nums">
                    <FileText className="h-3 w-3 text-zinc-500" />
                    {a.evidence_frame_ids.length} frame
                    {a.evidence_frame_ids.length === 1 ? "" : "s"}
                  </span>
                  <span aria-hidden="true">·</span>
                  <span className="capitalize">
                    {a.zone.replaceAll("_", " ")}
                  </span>
                </div>

                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    onAckAlert(a.alert_id, !a.acknowledged);
                  }}
                  className={`flex items-center gap-1 rounded px-2 py-0.5 text-[0.625rem] font-medium transition-colors duration-150 ${
                    a.acknowledged
                      ? "bg-emerald-500/15 text-emerald-400"
                      : "border border-white/[0.1] bg-transparent text-zinc-300 hover:bg-white/[0.07]"
                  }`}
                >
                  <Check className="h-2.5 w-2.5" />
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
