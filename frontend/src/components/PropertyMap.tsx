"use client";

import type { AlertRecord, IndexedFrame, Severity, ZoneDef } from "@/lib/types";

interface PropertyMapProps {
  zones: ZoneDef[];
  frames: IndexedFrame[];
  alerts: AlertRecord[];
  activeFrame: IndexedFrame | null;
  onSelectAlert: (alert: AlertRecord) => void;
  onSelectZone: (zoneId: string) => void;
}

const SEVERITY_COLORS: Record<Severity, string> = {
  CRITICAL: "#fb7185",
  HIGH: "#fb923c",
  MEDIUM: "#fbbf24",
  LOW: "#34d399",
};

function zoneCenter(z: ZoneDef): { x: number; y: number } {
  return {
    x: z.map_rect.x + z.map_rect.w / 2,
    y: z.map_rect.y + z.map_rect.h / 2,
  };
}

export function PropertyMap({
  zones,
  frames,
  alerts,
  activeFrame,
  onSelectAlert,
  onSelectZone,
}: PropertyMapProps) {
  const zoneMap = new Map(zones.map((z) => [z.id, z]));

  // Build patrol trail points using resolved zone centers
  const trailPts = frames
    .slice(-16)
    .map((f) => {
      const z = zoneMap.get(f.zone);
      return z ? zoneCenter(z) : null;
    })
    .filter((p): p is { x: number; y: number } => p !== null);

  const polylineStr = trailPts.map((p) => `${p.x},${p.y}`).join(" ");

  // Worst severity per zone for subtle zone tinting
  const sevRank: Record<Severity, number> = { LOW: 1, MEDIUM: 2, HIGH: 3, CRITICAL: 4 };
  const worstByZone = new Map<string, Severity>();
  for (const a of alerts) {
    if (a.acknowledged) continue;
    const prev = worstByZone.get(a.zone);
    if (!prev || sevRank[a.severity] > sevRank[prev]) {
      worstByZone.set(a.zone, a.severity);
    }
  }

  // Group alert pins neatly inside each zone so overlapping pins stay clickable
  const alertsByZone = new Map<string, AlertRecord[]>();
  for (const a of alerts) {
    const list = alertsByZone.get(a.zone) || [];
    list.push(a);
    alertsByZone.set(a.zone, list);
  }

  const droneZone = activeFrame ? zoneMap.get(activeFrame.zone) : zoneMap.get("dock_pad");
  const dronePos = droneZone ? zoneCenter(droneZone) : { x: 108, y: 352 };
  const heading = activeFrame?.telemetry?.heading_deg ?? 0;

  return (
    <div className="relative flex h-full flex-col overflow-hidden rounded-xl border border-slate-800/80 bg-[#0b1222]">
      <div className="flex flex-col gap-2 border-b border-slate-800/70 px-4 py-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Property Tactical Map
          </h2>
          <p className="text-[11px] text-slate-500">
            Click a zone to filter frames · Click an alert pin for proof
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-rose-400" /> Critical
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-orange-400" /> High
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-amber-400" /> Medium
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-400" /> Low
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-cyan-400" /> Drone
          </span>
        </div>
      </div>

      <svg
        viewBox="0 0 640 440"
        className="block min-h-[330px] w-full flex-1 select-none sm:min-h-[380px]"
        role="group"
        aria-label="Property patrol map showing interactive zones, drone position, and security alerts"
      >
        <defs>
          <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">
            <path
              d="M 32 0 L 0 0 0 32"
              fill="none"
              stroke="#1e293b"
              strokeWidth="0.6"
              opacity="0.55"
            />
          </pattern>
          <pattern
            id="restricted-hatch"
            width="10"
            height="10"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <line
              x1="0"
              y1="0"
              x2="0"
              y2="10"
              stroke="#fb7185"
              strokeWidth="1.2"
              opacity="0.22"
            />
          </pattern>
        </defs>

        {/* Background grid & outer property boundary */}
        <rect x="0" y="0" width="640" height="440" fill="#070d19" />
        <rect x="0" y="0" width="640" height="440" fill="url(#grid)" />
        <rect
          x="24"
          y="28"
          width="592"
          height="390"
          rx="14"
          fill="none"
          stroke="#334155"
          strokeWidth="1.5"
          strokeDasharray="6 6"
        />

        {/* Road leading into Main Gate */}
        <path
          d="M 307 438 L 307 405"
          stroke="#1e293b"
          strokeWidth="44"
        />
        <line
          x1="307"
          y1="438"
          x2="307"
          y2="405"
          stroke="#475569"
          strokeWidth="1.5"
          strokeDasharray="5 5"
        />

        {/* Driveway connector */}
        <path
          d="M 307 315 C 307 265, 185 280, 185 250"
          fill="none"
          stroke="#1e293b"
          strokeWidth="18"
          strokeLinecap="round"
        />

        {/* Zones */}
        {zones.map((z) => {
          const worst = worstByZone.get(z.id);
          const isRestricted = z.restricted;
          const stroke = worst
            ? SEVERITY_COLORS[worst]
            : isRestricted
            ? "#fb7185"
            : z.type === "dock"
            ? "#34d399"
            : "#38bdf8";
          const fill = worst
            ? `${SEVERITY_COLORS[worst]}18`
            : isRestricted
            ? "rgba(251, 113, 133, 0.08)"
            : "rgba(30, 41, 59, 0.45)";

          return (
            <g
              key={z.id}
              role="button"
              tabIndex={0}
              aria-label={`Filter frames in ${z.name}${worst ? ` (${worst} alert)` : ""}`}
              className="cursor-pointer transition-opacity hover:opacity-90 focus:outline-none"
              onClick={() => onSelectZone(z.id)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelectZone(z.id);
                }
              }}
            >
              <rect
                x={z.map_rect.x}
                y={z.map_rect.y}
                width={z.map_rect.w}
                height={z.map_rect.h}
                rx="10"
                fill={fill}
                stroke={stroke}
                strokeWidth={worst === "CRITICAL" ? 2.2 : 1.4}
                strokeOpacity={worst ? 0.9 : 0.45}
              />
              {isRestricted && (
                <rect
                  x={z.map_rect.x}
                  y={z.map_rect.y}
                  width={z.map_rect.w}
                  height={z.map_rect.h}
                  rx="10"
                  fill="url(#restricted-hatch)"
                />
              )}
              <text
                x={z.map_rect.x + 10}
                y={z.map_rect.y + 18}
                fill="#e2e8f0"
                fontSize="11"
                fontWeight="600"
              >
                {z.name}
              </text>
              <text
                x={z.map_rect.x + 10}
                y={z.map_rect.y + 32}
                fill={isRestricted ? "#fda4af" : "#64748b"}
                fontSize="9.5"
                style={{ textTransform: "uppercase", letterSpacing: "0.06em" }}
              >
                {isRestricted ? "Restricted Polygon" : z.type}
              </text>
            </g>
          );
        })}

        {/* Patrol trail */}
        {trailPts.length > 1 && (
          <polyline
            points={polylineStr}
            fill="none"
            stroke="#38bdf8"
            strokeWidth="2"
            strokeDasharray="5 5"
            strokeOpacity="0.55"
          />
        )}

        {/* Alert pins */}
        {Array.from(alertsByZone.entries()).map(([zid, zAlerts]) => {
          const z = zoneMap.get(zid);
          if (!z) return null;
          const visible = zAlerts.slice(0, 4);
          const overflow = zAlerts.length - visible.length;
          return (
            <g key={`pins-${zid}`}>
              {visible.map((a, idx) => {
                const col = idx % 2;
                const row = Math.floor(idx / 2);
                const px = z.map_rect.x + z.map_rect.w - 22 - col * 24;
                const py = z.map_rect.y + z.map_rect.h - 22 - row * 24;
                const color = SEVERITY_COLORS[a.severity];
                return (
                  <g
                    key={a.alert_id}
                    role="button"
                    tabIndex={0}
                    aria-label={`${a.severity} alert: ${a.title}`}
                    className="cursor-pointer focus:outline-none"
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectAlert(a);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        e.stopPropagation();
                        onSelectAlert(a);
                      }
                    }}
                  >
                    <title>{`${a.severity}: ${a.title}`}</title>
                    {!a.acknowledged && a.severity === "CRITICAL" && (
                      <circle
                        cx={px}
                        cy={py}
                        r="8"
                        fill="none"
                        stroke={color}
                        strokeWidth="2"
                        className="alert-pulse-ring"
                      />
                    )}
                    <circle
                      cx={px}
                      cy={py}
                      r="8"
                      fill={color}
                      fillOpacity={a.acknowledged ? 0.35 : 0.92}
                      stroke="#0f172a"
                      strokeWidth="2"
                    />
                    <text
                      x={px}
                      y={py + 3.5}
                      textAnchor="middle"
                      fill="#090d16"
                      fontSize="9"
                      fontWeight="800"
                    >
                      !
                    </text>
                  </g>
                );
              })}
              {overflow > 0 && (
                <g
                  role="button"
                  tabIndex={0}
                  aria-label={`View ${overflow} more alerts in ${z.name}`}
                  className="cursor-pointer focus:outline-none"
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectZone(zid);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      e.stopPropagation();
                      onSelectZone(zid);
                    }
                  }}
                >
                  <title>{`${overflow} more alert(s) in ${z.name}`}</title>
                  <rect
                    x={z.map_rect.x + z.map_rect.w - 60}
                    y={z.map_rect.y + z.map_rect.h - 68}
                    width="34"
                    height="16"
                    rx="8"
                    fill="#0f172a"
                    stroke="#64748b"
                    strokeWidth="1"
                  />
                  <text
                    x={z.map_rect.x + z.map_rect.w - 43}
                    y={z.map_rect.y + z.map_rect.h - 57}
                    textAnchor="middle"
                    fill="#e2e8f0"
                    fontSize="9"
                    fontWeight="700"
                  >
                    +{overflow}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Active drone marker + heading cone */}
        <g transform={`translate(${dronePos.x}, ${dronePos.y})`}>
          <g transform={`rotate(${heading})`}>
            <polygon
              points="0,-4 16,-34 -16,-34"
              fill="#38bdf8"
              fillOpacity="0.14"
            />
          </g>
          <circle
            cx="0"
            cy="0"
            r="14"
            fill="#0ea5e9"
            fillOpacity="0.18"
            stroke="#38bdf8"
            strokeWidth="1.2"
          />
          <circle cx="0" cy="0" r="6" fill="#38bdf8" stroke="#0f172a" strokeWidth="2" />
          <text
            x="0"
            y="26"
            textAnchor="middle"
            fill="#7dd3fc"
            fontSize="9.5"
            fontWeight="600"
            className="tabular-nums"
          >
            {activeFrame ? `DRONE · ${activeFrame.frame_id}` : "DRONE-1"}
          </text>
        </g>

        {/* Subtle north arrow */}
        <g transform="translate(595, 50)">
          <text x="0" y="0" textAnchor="middle" fill="#64748b" fontSize="9" fontWeight="600">
            N
          </text>
          <path d="M 0 4 L 4 14 L 0 11 L -4 14 Z" fill="#64748b" />
        </g>
      </svg>
    </div>
  );
}
