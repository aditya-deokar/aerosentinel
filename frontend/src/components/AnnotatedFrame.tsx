"use client";

import type { DetectedObject } from "@/lib/types";

interface AnnotatedFrameProps {
  src: string;
  alt: string;
  objects: DetectedObject[];
  showBoxes: boolean;
  hasAlert?: boolean;
  imgClassName?: string;
}

function boxColor(obj: DetectedObject, hasAlert: boolean): string {
  if (obj.whitelisted) return "#22c55e";
  if (hasAlert) return "#ef4444";
  return "#eab308";
}

function boxLabel(obj: DetectedObject): string {
  const base = obj.make_model
    ? `${obj.color ? `${obj.color} ` : ""}${obj.make_model}`
    : `${obj.color ? `${obj.color} ` : ""}${obj.object_type}`;
  return `${base} ${Math.round(obj.confidence * 100)}%`;
}

export function AnnotatedFrame({
  src,
  alt,
  objects,
  showBoxes,
  hasAlert = false,
  imgClassName = "h-full w-full object-cover",
}: AnnotatedFrameProps) {
  const boxes = showBoxes
    ? objects.filter((o): o is DetectedObject & { bbox_norm: [number, number, number, number] } =>
        Array.isArray(o.bbox_norm) && o.bbox_norm.length === 4
      )
    : [];

  return (
    <div className="relative h-full w-full overflow-hidden bg-[#0b0c0f]">
      <img src={src} alt={alt} className={imgClassName} />

      {boxes.length > 0 && (
        <svg
          viewBox="0 0 1000 562.5"
          preserveAspectRatio="none"
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        >
          {boxes.map((obj, idx) => {
            const [x1, y1, x2, y2] = obj.bbox_norm;
            const px = x1 * 1000;
            const py = y1 * 562.5;
            const pw = Math.max(8, (x2 - x1) * 1000);
            const ph = Math.max(8, (y2 - y1) * 562.5);
            const color = boxColor(obj, hasAlert);
            const footX = (px + px + pw) / 2;
            const footY = py + ph;
            const label = boxLabel(obj);
            const tagW = Math.min(240, label.length * 6.8 + 14);
            const tagX = Math.max(4, Math.min(1000 - tagW - 4, px));
            const tagY = py > 28 ? py - 24 : Math.min(538, py + ph + 4);

            return (
              <g key={idx}>
                <rect
                  x={px}
                  y={py}
                  width={pw}
                  height={ph}
                  fill={`${color}18`}
                  stroke={color}
                  strokeWidth="2.5"
                  rx="2"
                />
                {/* Ground-plane contact point */}
                <circle
                  cx={footX}
                  cy={footY}
                  r="4.5"
                  fill={color}
                  stroke="#09090b"
                  strokeWidth="1.5"
                />
                <rect
                  x={tagX}
                  y={tagY}
                  width={tagW}
                  height="20"
                  rx="3"
                  fill="#09090be6"
                  stroke={color}
                  strokeWidth="1"
                />
                <text
                  x={tagX + 7}
                  y={tagY + 13.5}
                  fill={color}
                  fontSize="11.5"
                  fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                  fontWeight="600"
                >
                  {label}
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
