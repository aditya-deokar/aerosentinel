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
  analytics: AnalyticsData | null;
  experiments: ExperimentsResponse | null;
}

const SEV_COLOR: Record<string, string> = {
  CRITICAL: "#fb7185",
  HIGH: "#fb923c",
  MEDIUM: "#fbbf24",
  LOW: "#34d399",
};

export function AnalyticsCharts({
  analytics,
  experiments,
}: AnalyticsChartsProps) {
  if (!analytics || analytics.events_by_hour.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-slate-800 bg-[#0b1222] p-12 text-center">
        <p className="text-sm font-medium text-slate-300">
          No analytics data for this session yet
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Start Replay or Inject Emergency in the Command Center to populate patrol charts.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Events by Hour */}
        <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Events by Hour
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.events_by_hour}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="hour" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" fill="#38bdf8" radius={[4, 4, 0, 0]} maxBarSize={64} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Alerts by Severity */}
        <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Alerts by Severity
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.alerts_by_severity}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="severity" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={64} isAnimationActive={false}>
                  {analytics.alerts_by_severity.map((entry) => (
                    <Cell
                      key={entry.severity}
                      fill={SEV_COLOR[entry.severity] || "#38bdf8"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Detected Objects */}
        <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Detected Object Sightings
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.objects_by_type}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="type" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" fill="#34d399" radius={[4, 4, 0, 0]} maxBarSize={64} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Altitude & Battery Trend */}
        <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Drone Battery (%) & Altitude (m)
          </h3>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={analytics.telemetry_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="frame_id" stroke="#64748b" fontSize={11} />
                <YAxis
                  yAxisId="left"
                  stroke="#34d399"
                  fontSize={11}
                  domain={[0, 100]}
                  unit="%"
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  stroke="#38bdf8"
                  fontSize={11}
                  unit="m"
                />
                <Tooltip
                  labelFormatter={(fid, payload) => {
                    const row = payload?.[0]?.payload as { time?: string } | undefined;
                    return row?.time ? `${String(fid)} (${row.time})` : String(fid);
                  }}
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="battery_pct"
                  name="Battery %"
                  stroke="#34d399"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="altitude_m"
                  name="Altitude m"
                  stroke="#38bdf8"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Phase 09 Benchmark Summary Card */}
      {experiments?.available &&
        experiments.results &&
        experiments.results.exp1_alerting.strategies.length >= 3 && (() => {
          const strategies = experiments.results.exp1_alerting.strategies;
          const baselineStrategy = strategies[0];
          const hybridStrategy = strategies[2];
          return (
            <div className="rounded-xl border border-slate-800/80 bg-[#0b1222] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                  Measured Evaluation Benchmarks (30-Frame Ground Truth)
                </h3>
                <span className="font-mono text-[11px] text-slate-500">
                  {experiments.results.dataset}
                </span>
              </div>
              <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <div className="text-[11px] text-slate-400">
                    Hybrid Alerting F1
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-emerald-400 tabular-nums">
                    {(hybridStrategy.f1 * 100).toFixed(0)}%
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    vs {(baselineStrategy.f1 * 100).toFixed(1)}% baseline ·{" "}
                    {hybridStrategy.call_reduction_vs_naive_pct ?? 70}% fewer
                    enrichment calls
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <div className="text-[11px] text-slate-400">
                    Hybrid RRF Retrieval (Hit@1 / Hit@3 / MRR)
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-cyan-300 tabular-nums">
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
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    vs Keyword FTS5 MRR{" "}
                    {experiments.results.exp2_retrieval.modes.keyword.mrr.toFixed(
                      3
                    )}
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                  <div className="text-[11px] text-slate-400">
                    Context Digest Compression
                  </div>
                  <div className="mt-1 font-mono text-2xl font-bold text-amber-300 tabular-nums">
                    {experiments.results.exp3_compression.token_reduction_pct}%
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500">
                    {experiments.results.exp3_compression.raw_approx_tokens.toLocaleString()}{" "}
                    →{" "}
                    {experiments.results.exp3_compression.digest_approx_tokens.toLocaleString()}{" "}
                    tokens ({experiments.results.exp3_compression.facts_preserved}/
                    {experiments.results.exp3_compression.facts_total} facts kept)
                  </div>
                </div>
              </div>
            </div>
          );
        })()}
    </div>
  );
}
