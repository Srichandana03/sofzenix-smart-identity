"use client";

/**
 * SVG renderer for card layout JSON (backend services/templates.py::build_layout).
 * Must stay geometrically identical to the ReportLab PDF renderer (services/pdf.py):
 * - units are millimetres, origin top-left; text y is the baseline;
 * - font sizes are points (1 pt = 25.4/72 mm); fonts are the same embedded TTF files (served by /api/v1/fonts);
 * - QR modules are drawn as merged horizontal runs inside the quiet zone.
 */
import { useId, useMemo } from "react";

import type { CardLayout, CardSide, LayoutElement } from "@/lib/types";

const PT = 25.4 / 72;

function qrPath(el: Extract<LayoutElement, { type: "qr" }>): string {
  const n = el.rows.length;
  const mod = el.size / (n + 2 * el.quiet);
  let d = "";
  el.rows.forEach((row, r) => {
    let c = 0;
    while (c < n) {
      if (row[c] === "1") {
        const start = c;
        while (c < n && row[c] === "1") c++;
        const x = el.x + (el.quiet + start) * mod;
        const y = el.y + (el.quiet + r) * mod;
        d += `M${x.toFixed(4)} ${y.toFixed(4)}h${((c - start) * mod).toFixed(4)}v${mod.toFixed(4)}h${(-(c - start) * mod).toFixed(4)}z`;
      } else c++;
    }
  });
  return d;
}

function Side({ side, layout, uid, showGuides }: { side: CardSide; layout: CardLayout; uid: string; showGuides: boolean }) {
  const { width_mm: W, height_mm: H, corner_radius_mm: R, safe_mm: S } = layout;
  return (
    <>
      <defs>
        <clipPath id={`${uid}-card`}>
          <rect x={0} y={0} width={W} height={H} rx={R} ry={R} />
        </clipPath>
        {side.elements.map((el, i) =>
          el.type === "image" && el.shape !== "rect" ? (
            <clipPath key={i} id={`${uid}-img-${i}`}>
              {el.shape === "circle" ? (
                <circle cx={el.x + el.w / 2} cy={el.y + el.h / 2} r={Math.min(el.w, el.h) / 2} />
              ) : (
                <rect x={el.x} y={el.y} width={el.w} height={el.h} rx={1.5} ry={1.5} />
              )}
            </clipPath>
          ) : null,
        )}
      </defs>
      <g clipPath={`url(#${uid}-card)`}>
        <rect x={0} y={0} width={W} height={H} fill={side.background} />
        {side.elements.map((el, i) => {
          switch (el.type) {
            case "rect":
              return <rect key={i} x={el.x} y={el.y} width={el.w} height={el.h} rx={el.r || 0} fill={el.fill} />;
            case "poly":
              return <polygon key={i} points={el.points.map((p) => p.join(",")).join(" ")} fill={el.fill} />;
            case "text":
              return (
                <text
                  key={i}
                  x={el.x}
                  y={el.y}
                  fill={el.color}
                  fontFamily={`sfx-${el.font}, sans-serif`}
                  fontSize={el.size * PT}
                  textAnchor={el.align === "center" ? "middle" : el.align === "right" ? "end" : "start"}
                  style={{ whiteSpace: "pre" }}
                >
                  {el.text}
                </text>
              );
            case "image": {
              const href = layout.asset_urls?.[el.asset_id];
              if (!href) return null;
              return (
                <image
                  key={i}
                  href={href}
                  x={el.x}
                  y={el.y}
                  width={el.w}
                  height={el.h}
                  preserveAspectRatio={el.fit === "cover" ? "xMidYMid slice" : "xMidYMid meet"}
                  clipPath={el.shape !== "rect" ? `url(#${uid}-img-${i})` : undefined}
                />
              );
            }
            case "qr":
              return (
                <g key={i}>
                  <rect x={el.x} y={el.y} width={el.size} height={el.size} fill={el.light ?? "#ffffff"} />
                  <path d={qrPath(el)} fill={el.dark} shapeRendering="crispEdges" />
                </g>
              );
          }
        })}
      </g>
      {showGuides && (
        <rect x={S} y={S} width={W - 2 * S} height={H - 2 * S} fill="none" stroke="#ef4444" strokeWidth={0.15}
              strokeDasharray="0.8 0.6" />
      )}
      <rect x={0} y={0} width={W} height={H} rx={R} ry={R} fill="none" stroke="rgba(15,23,42,0.18)" strokeWidth={0.2} />
    </>
  );
}

export function CardPreview({
  layout,
  side = "front",
  showGuides = false,
  showBleed = false,
  className,
  label,
}: {
  layout: CardLayout;
  side?: "front" | "back";
  showGuides?: boolean;
  /** Show the bleed area around the trim (background extends into it, as in the bleed PDF) and the trim line. */
  showBleed?: boolean;
  className?: string;
  label?: string;
}) {
  const raw = useId();
  const uid = useMemo(() => raw.replace(/[^a-zA-Z0-9_-]/g, ""), [raw]);
  const B = showBleed ? layout.bleed_mm : 0;
  const W = layout.width_mm + 2 * B;
  const H = layout.height_mm + 2 * B;
  return (
    <svg
      viewBox={`${-B} ${-B} ${W} ${H}`}
      role="img"
      aria-label={label ?? `Card ${side} preview, ${layout.width_mm} by ${layout.height_mm} millimetres${showBleed ? `, with ${layout.bleed_mm} mm bleed` : ""}`}
      className={className}
      style={{ width: "100%", height: "auto", aspectRatio: `${W} / ${H}`, filter: showBleed ? undefined : "drop-shadow(0 6px 14px rgba(15,23,42,.18))" }}
    >
      {showBleed && (
        <>
          <rect x={-B} y={-B} width={W} height={H} fill={layout[side].background} />
          <rect x={-B} y={-B} width={W} height={H} fill="none" stroke="#94a3b8" strokeWidth={0.15} />
        </>
      )}
      <Side side={layout[side]} layout={layout} uid={`${uid}-${side}`} showGuides={showGuides} />
      {showBleed && (
        <rect x={0} y={0} width={layout.width_mm} height={layout.height_mm} fill="none" stroke="#0ea5e9" strokeWidth={0.18}
              strokeDasharray="1 0.6" />
      )}
    </svg>
  );
}

export function CardPair({ layout, showGuides = false }: { layout: CardLayout; showGuides?: boolean }) {
  const portrait = layout.orientation === "portrait";
  return (
    <div className={portrait ? "grid grid-cols-2 gap-4 max-w-md mx-auto" : "grid gap-4 sm:grid-cols-2"}>
      <figure className="space-y-1.5">
        <CardPreview layout={layout} side="front" showGuides={showGuides} />
        <figcaption className="text-center text-xs text-muted-foreground">Front</figcaption>
      </figure>
      <figure className="space-y-1.5">
        <CardPreview layout={layout} side="back" showGuides={showGuides} />
        <figcaption className="text-center text-xs text-muted-foreground">Back</figcaption>
      </figure>
    </div>
  );
}
