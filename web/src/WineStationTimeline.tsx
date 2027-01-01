import { type PointerEvent, useState } from "react";
import { number } from "./harvestData";
import { months } from "./trainingData";
import { days } from "./wineFrostData";
import {
  calendar,
  freezing,
  matchForDate,
  variant,
  type Variant,
  type Match,
  type Vineyard,
} from "./wineStationsData";

const left = 2.5;
const step = 5;
const x = (n: number) => left + n * step;

// Use one x coordinate for the temperatures, the two types of weather records
// and the images. Gaps in measured minima start a new segment.
export function WineStationTimeline({
  site,
  year,
  match,
  enriched,
  change,
  day,
}: {
  site: Vineyard;
  year: number;
  match?: Match;
  enriched: boolean;
  day?: string | null;
  change: (v: Variant, episode?: string) => void;
}) {
  const dates = calendar(year);
  const minima = site.local?.minima ?? {};
  const measured = Object.values(minima);
  const low = Math.min(-5, Math.floor(Math.min(...measured) / 5) * 5);
  const high = Math.max(10, Math.ceil(Math.max(...measured) / 5) * 5);
  const y = (t: number) => 6 + ((high - t) * 70) / (high - low);
  const start = dates.indexOf(match?.before ?? "");
  const end = dates.indexOf(match?.after ?? "");
  const differing = dates.filter((d) => {
    const a = freezing(site.synop, d);
    const b = freezing(site.local, d);
    return a != null && b != null && a !== b;
  });
  const [offset, setOffset] = useState(() =>
    Math.max(
      0,
      dates.indexOf(
        (day && dates.includes(day) ? day : null) ??
          differing[0] ??
          match?.frost_dates[0] ??
          site.local?.frost_dates[0] ??
          site.synop.frost_dates[0],
      ),
    ),
  );
  function point(e: PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    setOffset(
      Math.max(
        0,
        Math.min(
          dates.length - 1,
          Math.floor(((e.clientX - box.left) * dates.length) / box.width),
        ),
      ),
    );
  }
  const iso = dates[offset];
  const synop = freezing(site.synop, iso);
  const local = freezing(site.local, iso);
  const shots = site.shots.filter(
    (s) => s.date === iso && (enriched || !s.extra),
  );
  const readout = [
    days(iso),
    minima[iso] == null
      ? "Minimum indisponible"
      : (minima[iso] > 0 ? "+" : "") +
        number(minima[iso], 1) +
        " °C à proximité" +
        (local == null ? " (mois exclu)" : ""),
    synop == null
      ? "SYNOP incomplet"
      : synop
        ? "Gel SYNOP"
        : "Pas de gel relevé par SYNOP",
    ...shots.map(
      (s) =>
        (s.extra ? "Image ajoutée" : "Image initiale") +
        " · " +
        number(s.valid_pixels, 0) +
        " cellules claires",
    ),
  ].join(" · ");
  const jump = [false, true].find((isLocal) => {
    const target = matchForDate(site, variant(isLocal, enriched), iso);
    return (
      target && (target.id !== match?.id || !match?.frost_dates.includes(iso))
    );
  });
  const line = dates
    .map((d, i) =>
      minima[d] == null
        ? ""
        : (minima[dates[i - 1]] == null ? "M" : "L") +
          x(i) +
          " " +
          y(minima[d]),
    )
    .join(" ");
  return (
    <div className="wsTimeline">
      <div className="wsAxis">
        <span>{high} °C</span>
        <span style={{ top: y(0) - 7 }}>0 °C</span>
        <span>{low} °C</span>
        <b>SYNOP</b>
        <b>Proximité</b>
        <b>Sentinel-2</b>
      </div>
      <div
        className="wsGraph"
        role="slider"
        aria-label="Observations du 1er mars au 30 juin"
        tabIndex={0}
        aria-valuemin={1}
        aria-valuemax={dates.length}
        aria-valuenow={offset + 1}
        aria-valuetext={readout}
        onKeyDown={(e) => {
          const positions: Record<string, number> = {
            ArrowRight: offset + 1,
            ArrowUp: offset + 1,
            ArrowDown: offset - 1,
            ArrowLeft: offset - 1,
            Home: 0,
            End: dates.length - 1,
            PageUp: offset + 7,
            PageDown: offset - 7,
          };
          if (!(e.key in positions)) return;
          e.preventDefault();
          setOffset(Math.max(0, Math.min(dates.length - 1, positions[e.key])));
        }}
        onPointerDown={point}
        onPointerMove={(e) => {
          if (e.buttons) point(e);
        }}
      >
        <svg
          viewBox="0 0 610 136"
          width="100%"
          height="136"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <rect y={y(0)} width="610" height={80 - y(0)} fill="#f1f5ff" />
          {[86, 103, 120].map((v) => (
            <rect y={v} key={v} height="11" width="610" fill="#eef2f6" />
          ))}
          {[31, 61, 92].map((i) => (
            <path key={i} d={"M" + i * step + " 0v134"} stroke="#d1dbe5" />
          ))}
          {match && (
            <rect
              x={x(start) - 2}
              width={(end - start) * step + 4}
              height="134"
              fill="#cdf2ea"
              opacity=".7"
            />
          )}
          <path
            d={"M0 " + y(0) + "H610"}
            stroke="#7990a8"
            strokeDasharray="4 3"
          />
          <path
            d={line}
            fill="none"
            stroke="#007666"
            strokeWidth="1.65"
            vectorEffect="non-scaling-stroke"
          />
          {dates.map((d, i) => (
            <g key={d}>
              {[site.synop, site.local].map((s, track) => {
                const frost = freezing(s, d);
                return frost === false ? null : (
                  <rect
                    key={track}
                    x={x(i) - 2}
                    y={86 + 17 * track}
                    width="4"
                    height="11"
                    fill={
                      frost == null ? "#adb9c7" : track ? "#007666" : "#4d65bb"
                    }
                  />
                );
              })}
            </g>
          ))}
          {site.shots
            .filter((s) => enriched || !s.extra)
            .map((shot) => {
              const selected = [match?.before, match?.after].includes(
                shot.date,
              );
              return (
                <rect
                  key={shot.scene_id}
                  x={x(dates.indexOf(shot.date)) - 2.3}
                  width="4.6"
                  y="120"
                  height="11"
                  fill={shot.extra ? "#d07216" : "#33485e"}
                  stroke={selected ? "#111d36" : "none"}
                  strokeWidth="1.6"
                />
              );
            })}
          <path
            d={"M" + x(offset) + " 0v134"}
            stroke="#162b49"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {!measured.length && (
          <span className="wsNoLine">Pas de minimum quotidien disponible</span>
        )}
        {minima[iso] != null && (
          <span
            className="wsPoint"
            style={{ left: (x(offset) * 100) / 610 + "%", top: y(minima[iso]) }}
          />
        )}
        <div className="wsMonths">
          {months.slice(2, 6).map((m) => (
            <span key={m}>{m}</span>
          ))}
        </div>
      </div>
      <div className="wsReadout">
        <output>{readout}</output>
        {jump !== undefined && (
          <button onClick={() => change(variant(jump, enriched), iso)}>
            Voir la paire {jump ? "de proximité" : "SYNOP"} →
          </button>
        )}
        {differing.length > 0 &&
          (differing.length > 1 || iso !== differing[0]) && (
            <button
              onClick={() =>
                setOffset(
                  dates.indexOf(differing.find((d) => d > iso) ?? differing[0]),
                )
              }
            >
              {differing.length > 1
                ? "Prochain désaccord →"
                : "Jour en désaccord →"}
            </button>
          )}
      </div>
      <div className="wsHint">
        <span>Gel par station</span>
        <span>Incomplet</span>
        <span>Image initiale</span>
        {enriched && <span>Ajout</span>}
        {match && <span className="wsRange">Période étudiée</span>}
      </div>
    </div>
  );
}
