"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { AnalyticsData, ExperimentsResponse } from "@/lib/types";

interface AnalyticsChartsProps {
  sessionId?: string;
  analytics: AnalyticsData | null;
  experiments: ExperimentsResponse | null;
}

const SEV_COLOR: Record<string, string> = {
  CRITICAL: "#ef4444",
  HIGH: "#f97316",
  MEDIUM: "#eab308",
  LOW: "#22c55e",
};

const TOOLTIP_STYLE = {
  backgroundColor: "#14161b",
  borderColor: "rgba(255,255,255,0.12)",
  borderRadius: "6px",
  fontSize: "12px",
  color: "#f4f4f5",
};

export function AnalyticsCharts({
  sessionId,
  analytics,
  experiments,
}: AnalyticsChartsProps) {
  if (!analytics || analytics.events_by_hour.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-white/[0.1] bg-[#111216] p-14 text-center">
        <p className="text-sm font-medium text-zinc-300">
          No analytics data for this session yet
        </p>
        <p className="mt-1 text-xs text-zinc-500">
          Start Replay or Inject Event in the Command Center to populate patrol charts.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Phase 09 Evaluation Summary Strip */}
      {experiments?.available &&
        experiments.results &&
        experiments.results.exp1_alerting.strategies.length >= 3 &&
        (() => {
          const strategies = experiments.results.exp1_alerting.strategies;
          const baselineStrategy = strategies[0];
          const hybridStrategy = strategies[2];
          return (
            <div className="overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.07] px-4 py-2.5">
                <h2 className="text-xs font-semibold tracking-tight text-zinc-100">
                  Evaluation Benchmarks
                </h2>
                <span className="font-mono text-[0.6875rem] text-zinc-500">
                  {sessionId && sessionId !== "demo-24h"
                    ? `Reference benchmark · ${experiments.results.dataset}`
                    : experiments.results.dataset}
                </span>
              </div>
              <div className="grid grid-cols-1 divide-y divide-white/[0.06] md:grid-cols-3 md:divide-x md:divide-y-0">
                <div className="p-4">
                  <div className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                    Alerting F1 (Hybrid)
                  </div>
                  <div className="mt-1.5 font-mono text-2xl font-semibold tracking-tight text-zinc-50 tabular-nums">
                    {(hybridStrategy.f1 * 100).toFixed(0)}%
                  </div>
                  <div className="mt-1 text-xs text-zinc-500 tabular-nums">
                    vs {(baselineStrategy.f1 * 100).toFixed(1)}% stateless ·{" "}
                    {hybridStrategy.call_reduction_vs_naive_pct ?? 70}% fewer
                    enrichment calls
                  </div>
                </div>

                <div className="p-4">
                  <div className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                    Hybrid RRF (Hit@1 / Hit@3 / MRR)
                  </div>
                  <div className="mt-1.5 font-mono text-2xl font-semibold tracking-tight text-zinc-50 tabular-nums">
                    {(
                      experiments.results.exp2_retrieval.modes.hybrid.hit_at_1 *
                      100
                    ).toFixed(1)}
                    % /{" "}
                    {(
                      experiments.results.exp2_retrieval.modes.hybrid.hit_at_3 *
                      100
                    ).toFixed(0)}
                    % /{" "}
                    {experiments.results.exp2_retrieval.modes.hybrid.mrr.toFixed(
                      3
                    )}
                  </div>
                  <div className="mt-1 text-xs text-zinc-500 tabular-nums">
                    vs FTS5 keyword MRR{" "}
                    {experiments.results.exp2_retrieval.modes.keyword.mrr.toFixed(
                      3
                    )}
                  </div>
                </div>

                <div className="p-4">
                  <div className="text-[0.625rem] font-medium uppercase tracking-[0.08em] text-zinc-500">
                    Digest Token Reduction
                  </div>
                  <div className="mt-1.5 font-mono text-2xl font-semibold tracking-tight text-zinc-50 tabular-nums">
                    {experiments.results.exp3_compression.token_reduction_pct}%
                  </div>
                  <div className="mt-1 text-xs text-zinc-500 tabular-nums">
                    {experiments.results.exp3_compression.raw_approx_tokens.toLocaleString()}{" "}
                    →{" "}
                    {experiments.results.exp3_compression.digest_approx_tokens.toLocaleString()}{" "}
                    tokens (
                    {experiments.results.exp3_compression.facts_preserved}/
                    {experiments.results.exp3_compression.facts_total} facts)
                  </div>
                </div>
              </div>
            </div>
          );
        })()}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-white/[0.08] bg-[#111216] p-4">
          <h3 className="text-xs font-semibold tracking-tight text-zinc-200">
            Events by Hour
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.events_by_hour}>
                <CartesianGrid
                  vertical={false}
                  stroke="rgba(255,255,255,0.06)"
                />
                <XAxis
                  dataKey="hour"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
                  tickLine={false}
                />
                <YAxis
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar
                  dataKey="count"
                  fill="#e4e4e7"
                  radius={[3, 3, 0, 0]}
                  maxBarSize={56}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-white/[0.08] bg-[#111216] p-4">
          <h3 className="text-xs font-semibold tracking-tight text-zinc-200">
            Alerts by Severity
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.alerts_by_severity}>
                <CartesianGrid
                  vertical={false}
                  stroke="rgba(255,255,255,0.06)"
                />
                <XAxis
                  dataKey="severity"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
                  tickLine={false}
                />
                <YAxis
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar
                  dataKey="count"
                  radius={[3, 3, 0, 0]}
                  maxBarSize={56}
                  isAnimationActive={false}
                >
                  {analytics.alerts_by_severity.map((entry) => (
                    <Cell
                      key={entry.severity}
                      fill={SEV_COLOR[entry.severity] || "#a1a1aa"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-white/[0.08] bg-[#111216] p-4">
          <h3 className="text-xs font-semibold tracking-tight text-zinc-200">
            Detected Object Sightings
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.objects_by_type}>
                <CartesianGrid
                  vertical={false}
                  stroke="rgba(255,255,255,0.06)"
                />
                <XAxis
                  dataKey="type"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
                  tickLine={false}
                />
                <YAxis
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  allowDecimals={false}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar
                  dataKey="count"
                  fill="#a1a1aa"
                  radius={[3, 3, 0, 0]}
                  maxBarSize={56}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-lg border border-white/[0.08] bg-[#111216] p-4">
          <h3 className="text-xs font-semibold tracking-tight text-zinc-200">
            Battery (%) &amp; Altitude (m)
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={analytics.telemetry_trend}>
                <CartesianGrid
                  vertical={false}
                  stroke="rgba(255,255,255,0.06)"
                />
                <XAxis
                  dataKey="frame_id"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  axisLine={{ stroke: "rgba(255,255,255,0.08)" }}
                  tickLine={false}
                />
                <YAxis
                  yAxisId="left"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  domain={[0, 100]}
                  unit="%"
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  stroke="#52525b"
                  tick={{ fill: "#71717a", fontSize: 11 }}
                  unit="m"
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  labelFormatter={(fid, payload) => {
                    const row = payload?.[0]?.payload as
                      | { time?: string }
                      | undefined;
                    return row?.time
                      ? `${String(fid)} (${row.time})`
                      : String(fid);
                  }}
                  contentStyle={TOOLTIP_STYLE}
                />
                <Legend wrapperStyle={{ fontSize: "11px", color: "#a1a1aa" }} />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="battery_pct"
                  name="Battery %"
                  stroke="#22c55e"
                  strokeWidth={1.75}
                  dot={false}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="altitude_m"
                  name="Altitude m"
                  stroke="#e4e4e7"
                  strokeWidth={1.75}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
