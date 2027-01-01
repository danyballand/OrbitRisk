import { useEffect, useRef, useState } from "react";
import countries from "./analogCountries.txt?raw";
import "./analogMap.css";

type Station = {
  id: string;
  name: string;
  lat: number;
  lon: number;
  score: number | null;
};
type Props = {
  changes?: boolean;
  points: Station[];
  reference: string;
  selected: string;
  onSelect: (id: string) => void;
};
type Marker = Station & { x: number; y: number; ox: number; oy: number };
const clamp = (x: number, min: number, max: number) =>
  Math.min(max, Math.max(min, x));

// Centre the equirectangular view on the shortest longitude span, including
// station pairs on either side of the date line.
function layout(points: Station[], width: number, height: number) {
  const lons = points.map((p) => p.lon).sort((a, b) => a - b);
  let west = lons[0],
    gap = 360 + west - lons[lons.length - 1];
  for (let i = 1; i < lons.length; i++) {
    if (lons[i] - lons[i - 1] > gap) {
      gap = lons[i] - lons[i - 1];
      west = lons[i];
    }
  }
  // With sites on most continents, keep the Atlantic and Eurasia together.
  if (360 - gap > 200) {
    west = lons[0];
    gap = 360 - (lons[lons.length - 1] - west);
  }
  const lats = points.map((p) => p.lat);
  const north = Math.max(...lats),
    south = Math.min(...lats);
  const mid = (north + south) / 2;
  const aspect = Math.max(0.2, Math.cos((mid * Math.PI) / 180));
  const sy = Math.min(
    (width - 48) / Math.max(1, (360 - gap) * aspect),
    (height - 52) / Math.max(1, north - south),
    100,
  );
  const sx = sy * aspect;
  const tx = width / 2 - sx * (west + (360 - gap) / 2),
    ty = height / 2 + sy * mid;
  const markers: Marker[] = [];
  // Keep the true position at the end of a leader when nearby sites collide.
  // Stable ID order avoids jumping markers when the ranking changes.
  for (const p of [...points].sort((a, b) => a.id.localeCompare(b.id))) {
    const ox = tx + sx * (p.lon < west ? p.lon + 360 : p.lon);
    const oy = ty - sy * p.lat;
    let x = ox,
      y = oy;
    for (let i = 0; i < 32; i++) {
      const overlap = markers.find(
        (m) => (m.x - x) ** 2 + (m.y - y) ** 2 < 20 ** 2,
      );
      if (!overlap) break;
      // First try to preserve the bearing of a close pair. In denser groups
      // explore a small spiral around the original coordinates.
      const angle =
        i === 0 ? Math.atan2(oy - overlap.y, ox - overlap.x) : i * 2.4;
      const r = i === 0 ? 20.1 : 6 * Math.sqrt(i + 1);
      x = clamp(
        (i === 0 ? overlap.x : ox) + r * Math.cos(angle),
        12,
        width - 12,
      );
      y = clamp(
        (i === 0 ? overlap.y : oy) + r * Math.sin(angle),
        12,
        height - 12,
      );
    }
    markers.push({ ...p, x, y, ox, oy });
  }
  return { markers, tx, ty, sx, sy };
}

function description(p: Station, reference: string, changes?: boolean) {
  if (changes && p.score !== null)
    return (
      (p.score > 0 ? "+" : "") +
      p.score.toLocaleString("fr-FR", { maximumFractionDigits: 2 }) +
      " pt"
    );
  if (p.id === reference) return "Référence";
  return p.score === null
    ? "Non classée"
    : p.score.toLocaleString("fr-FR", { maximumFractionDigits: 2 }) + " / 100";
}

export function AnalogMap({
  points,
  reference,
  selected,
  onSelect,
  changes,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [{ width, height }, resize] = useState({ width: 0, height: 0 });
  const [inspect, preview] = useState("");
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect));
    observer.observe(container.current!);
    return () => observer.disconnect();
  }, []);
  const valid = points.length > 0 && width > 54 && height > 54;
  const scene = valid ? layout(points, width, height) : null;
  const markers = scene?.markers ?? [];
  const active =
    markers.find((m) => m.id === inspect) ??
    markers.find((m) => m.id === selected) ??
    markers.find((m) => m.id === reference);
  const labelWidth = Math.min(
    220,
    width - 12,
    96 + 7 * (active?.name.length ?? 0),
  );
  const labelX = clamp(
    active?.x ?? 0,
    labelWidth / 2 + 6,
    width - labelWidth / 2 - 6,
  );
  const label =
    active &&
    [-28, 28, -52, 52]
      .map((dy) => ({ y: active.y + dy, x: labelX }))
      .filter((p) => p.y >= 14 && p.y <= height - 14)
      .map((p) => ({
        ...p,
        count: markers.filter(
          (m) =>
            Math.abs(m.x - p.x) < labelWidth / 2 + 6 &&
            Math.abs(m.y - p.y) < 23,
        ).length,
      }))
      .sort((a, b) => a.count - b.count)[0];
  return (
    <div className="analogMap" role="group" aria-label="Carte des stations">
      <div className="amCanvas" ref={container}>
        {scene && (
          <svg aria-hidden="true">
            {/* Natural Earth admin 0, 1:50m, v5.1.1 (public domain).
              Simplified country rings in hundredths of degrees, positive north.
              https://www.naturalearthdata.com/downloads/50m-cultural-vectors/50m-admin-0-countries-2/ */}
            <g
              transform={`translate(${scene.tx} ${scene.ty}) scale(${scene.sx / 100} ${-scene.sy / 100})`}
            >
              {[-360, 0, 360].map(
                (offset) =>
                  (offset + 180) * scene.sx + scene.tx >= 0 &&
                  (offset - 180) * scene.sx + scene.tx <= width && (
                    <path
                      key={offset}
                      transform={`translate(${offset * 100})`}
                      d={countries}
                      fillRule="evenodd"
                      vectorEffect="non-scaling-stroke"
                    />
                  ),
              )}
            </g>
            {markers.map(
              (m) =>
                (m.x !== m.ox || m.y !== m.oy) && (
                  <line key={m.id} x1={m.ox} y1={m.oy} x2={m.x} y2={m.y} />
                ),
            )}
            {active && label && (
              <line
                x1={active.x}
                y1={active.y}
                x2={label.x}
                y2={label.y}
                strokeDasharray="3,3"
              />
            )}
          </svg>
        )}
        {markers.map((m) => {
          const ref = m.id === reference;
          const tone = ref
            ? "ref"
            : m.score === null
              ? "off"
              : changes
                ? m.score >= 5
                  ? "good"
                  : m.score <= -5
                    ? "fair"
                    : "off"
                : m.score >= 80
                  ? "good"
                  : "fair";
          return (
            <button
              type="button"
              className="amDot"
              key={m.id}
              style={{ left: m.x, top: m.y }}
              data-tone={tone}
              aria-label={m.name + " · " + description(m, reference, changes)}
              aria-pressed={m.id === selected}
              onMouseEnter={() => preview(m.id)}
              onMouseLeave={() => preview("")}
              onFocus={() => preview(m.id)}
              onBlur={() => preview("")}
              onClick={() => {
                if (!ref && m.score !== null) onSelect(m.id);
                else preview(m.id);
              }}
            />
          );
        })}
        {active && label && (
          <div
            className="amBubble"
            style={{
              left: label.x,
              top: label.y,
              maxWidth: labelWidth,
            }}
          >
            <span>{active.name}</span>
            <b>{description(active, reference, changes)}</b>
          </div>
        )}
        <span className="amCredit">Natural Earth</span>
      </div>
      <div className="amKey">
        {reference && <span data-tone="ref">Référence</span>}
        <span data-tone="good">{changes ? "≥ +5 pt" : "≥ 80"}</span>
        {changes && <span data-tone="off">Entre −5 et +5 pt</span>}
        <span data-tone="fair">{changes ? "≤ −5 pt" : "< 80"}</span>
        {points.some((p) => p.score === null && p.id !== reference) && (
          <span data-tone="off">Non classée</span>
        )}
      </div>
    </div>
  );
}
