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
  CRITICAL: "#ef4444",
  HIGH: "#f97316",
  MEDIUM: "#eab308",
  LOW: "#22c55e",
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

  const trailPts = frames
    .slice(-16)
    .map((f) => {
      const z = zoneMap.get(f.zone);
      return z ? zoneCenter(z) : null;
    })
    .filter((p): p is { x: number; y: number } => p !== null);

  const polylineStr = trailPts.map((p) => `${p.x},${p.y}`).join(" ");

  const sevRank: Record<Severity, number> = {
    LOW: 1,
    MEDIUM: 2,
    HIGH: 3,
    CRITICAL: 4,
  };
  const worstByZone = new Map<string, Severity>();
  for (const a of alerts) {
    if (a.acknowledged) continue;
    const prev = worstByZone.get(a.zone);
    if (!prev || sevRank[a.severity] > sevRank[prev]) {
      worstByZone.set(a.zone, a.severity);
    }
  }

  const alertsByZone = new Map<string, AlertRecord[]>();
  for (const a of alerts) {
    const list = alertsByZone.get(a.zone) || [];
    list.push(a);
    alertsByZone.set(a.zone, list);
  }

  const droneZone = activeFrame
    ? zoneMap.get(activeFrame.zone)
    : zoneMap.get("dock_pad");
  const dronePos = droneZone ? zoneCenter(droneZone) : { x: 108, y: 352 };
  const heading = activeFrame?.telemetry?.heading_deg ?? 0;

  return (
    <div className="relative flex h-full flex-col overflow-hidden rounded-lg border border-white/[0.08] bg-[#111216]">
      <div className="flex flex-col gap-2 border-b border-white/[0.07] px-4 py-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xs font-semibold tracking-tight text-zinc-100">
            Site Plan
          </h2>
          <p className="text-[0.6875rem] text-zinc-500">
            Select a zone to filter frames or a pin to inspect proof
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[0.6875rem] text-zinc-400">
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-red-500" /> Critical
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-orange-500" /> High
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-yellow-500" /> Medium
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Low
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-zinc-100" /> Drone
          </span>
        </div>
      </div>

      <svg
        viewBox="0 0 640 440"
        className="block min-h-[330px] w-full flex-1 select-none bg-[#0b0c0f] sm:min-h-[396px]"
        role="group"
        aria-label="Property patrol map showing interactive zones, drone position, and security alerts"
      >
        <defs>
          <pattern
            id="dot-grid"
            width="24"
            height="24"
            patternUnits="userSpaceOnUse"
          >
            <circle cx="1" cy="1" r="0.8" fill="#ffffff" opacity="0.065" />
          </pattern>
          <pattern
            id="restricted-hatch"
            width="9"
            height="9"
            patternUnits="userSpaceOnUse"
            patternTransform="rotate(45)"
          >
            <line
              x1="0"
              y1="0"
              x2="0"
              y2="9"
              stroke="#ef4444"
              strokeWidth="1"
              opacity="0.14"
            />
          </pattern>
        </defs>

        {/* Matte drafting canvas */}
        <rect x="0" y="0" width="640" height="440" fill="#0b0c0f" />
        <rect x="0" y="0" width="640" height="440" fill="url(#dot-grid)" />

        {/* Outer property boundary */}
        <rect
          x="26"
          y="28"
          width="588"
          height="390"
          rx="8"
          fill="none"
          stroke="rgba(255,255,255,0.12)"
          strokeWidth="1"
          strokeDasharray="4 5"
        />

        {/* Subtle road & driveway geometry */}
        <path d="M 307 438 L 307 405" stroke="#18191e" strokeWidth="42" />
        <line
          x1="307"
          y1="438"
          x2="307"
          y2="405"
          stroke="rgba(255,255,255,0.18)"
          strokeWidth="1"
          strokeDasharray="4 4"
        />
        <path
          d="M 307 315 C 307 265, 185 280, 185 250"
          fill="none"
          stroke="#18191e"
          strokeWidth="16"
          strokeLinecap="round"
        />

        {/* Interactive zones */}
        {zones.map((z) => {
          const worst = worstByZone.get(z.id);
          const isRestricted = z.restricted;
          const stroke = worst
            ? SEVERITY_COLORS[worst]
            : isRestricted
            ? "rgba(239,68,68,0.5)"
            : "rgba(255,255,255,0.16)";
          const fill = worst
            ? `${SEVERITY_COLORS[worst]}12`
            : isRestricted
            ? "rgba(239,68,68,0.05)"
            : "rgba(255,255,255,0.028)";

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
                rx="6"
                fill={fill}
                stroke={stroke}
                strokeWidth={worst === "CRITICAL" ? 1.5 : 1}
              />
              {isRestricted && (
                <rect
                  x={z.map_rect.x}
                  y={z.map_rect.y}
                  width={z.map_rect.w}
                  height={z.map_rect.h}
                  rx="6"
                  fill="url(#restricted-hatch)"
                />
              )}
              <text
                x={z.map_rect.x + 11}
                y={z.map_rect.y + 19}
                fill="#f4f4f5"
                fontSize="11"
                fontWeight="600"
              >
                {z.name}
              </text>
              <text
                x={z.map_rect.x + 11}
                y={z.map_rect.y + 33}
                fill={isRestricted ? "#fca5a5" : "#71717a"}
                fontSize="9"
                fontWeight="500"
                style={{ textTransform: "uppercase", letterSpacing: "0.08em" }}
              >
                {isRestricted ? "Restricted" : z.type}
              </text>
            </g>
          );
        })}

        {/* Flight trail (non-interactive so zone clicks pass through cleanly) */}
        {trailPts.length > 1 && (
          <polyline
            points={polylineStr}
            fill="none"
            stroke="rgba(244,244,245,0.32)"
            strokeWidth="1.25"
            strokeDasharray="3 4"
            className="pointer-events-none"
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
                const px = z.map_rect.x + z.map_rect.w - 20 - col * 22;
                const py = z.map_rect.y + z.map_rect.h - 20 - row * 22;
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
                        r="7.5"
                        fill="none"
                        stroke={color}
                        strokeWidth="1.5"
                        className="alert-pulse-ring pointer-events-none"
                      />
                    )}
                    <circle
                      cx={px}
                      cy={py}
                      r="7.5"
                      fill={color}
                      fillOpacity={a.acknowledged ? 0.3 : 0.95}
                      stroke="#0b0c0f"
                      strokeWidth="2"
                    />
                    <text
                      x={px}
                      y={py + 3}
                      textAnchor="middle"
                      fill="#09090b"
                      fontSize="8.5"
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
                    x={z.map_rect.x + z.map_rect.w - 56}
                    y={z.map_rect.y + z.map_rect.h - 62}
                    width="32"
                    height="15"
                    rx="7.5"
                    fill="#18181b"
                    stroke="rgba(255,255,255,0.22)"
                    strokeWidth="1"
                  />
                  <text
                    x={z.map_rect.x + z.map_rect.w - 40}
                    y={z.map_rect.y + z.map_rect.h - 51.5}
                    textAnchor="middle"
                    fill="#f4f4f5"
                    fontSize="8.5"
                    fontWeight="600"
                  >
                    +{overflow}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Active drone reticle (pointer-events-none so underlying zone stays clickable) */}
        <g
          transform={`translate(${dronePos.x}, ${dronePos.y})`}
          className="pointer-events-none"
        >
          <g transform={`rotate(${heading})`}>
            <polygon
              points="0,-4 15,-34 -15,-34"
              fill="#f4f4f5"
              fillOpacity="0.09"
            />
          </g>
          <circle
            cx="0"
            cy="0"
            r="13"
            fill="none"
            stroke="rgba(244,244,245,0.3)"
            strokeWidth="1"
          />
          <circle
            cx="0"
            cy="0"
            r="5"
            fill="#fafafa"
            stroke="#0b0c0f"
            strokeWidth="2"
          />
          <rect
            x="-36"
            y="16"
            width="72"
            height="16"
            rx="4"
            fill="#09090b"
            fillOpacity="0.88"
            stroke="rgba(255,255,255,0.12)"
            strokeWidth="0.75"
          />
          <text
            x="0"
            y="27"
            textAnchor="middle"
            fill="#e4e4e7"
            fontSize="8.5"
            fontWeight="600"
            className="tabular-nums"
          >
            {activeFrame ? `DRONE · ${activeFrame.frame_id}` : "DRONE-1"}
          </text>
        </g>

        {/* Minimal compass */}
        <g transform="translate(592, 48)" className="pointer-events-none">
          <text
            x="0"
            y="0"
            textAnchor="middle"
            fill="#71717a"
            fontSize="8.5"
            fontWeight="600"
          >
            N
          </text>
          <path d="M 0 4 L 3.5 13 L 0 10.5 L -3.5 13 Z" fill="#71717a" />
        </g>
      </svg>
    </div>
  );
}
