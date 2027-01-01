import { EarthCheck } from "./EarthCheck";
import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import {
  Crosshair,
  Earth as Globe,
  Minus,
  Pause,
  Play,
  Plus,
} from "lucide-react";
import countries from "./analogCountries.txt?raw";
import { number } from "./harvestData";
import {
  climateProfiles,
  keyOf,
  lookup,
  sign,
  type Props,
} from "./observatoryData";
import {
  camera,
  coordinates,
  excludedColor,
  fit,
  indexCells,
  labels,
  layers,
  legends,
  shade,
  valueAt,
  world,
  wrap,
  type Earth,
  type Layer,
  type Location,
  type View,
  type Zone,
} from "./earthShiftData";
import "./earthShift.css";

type Result = Earth["results"]["pinot"];
type Series = Result["cells"][number];
const area = (value: number) => number(value, 0) + " km²";
const period = (year: number) => String(year - 9) + "–" + year;
const recent = (s: Series) => s.windows.at(-1)! - s.windows[0];

export function WorldGrid({
  data,
  values,
  title,
  legend,
  selected,
  chosen,
  view,
  move,
  select,
  byId,
}: {
  data: Pick<Earth, "grid" | "excluded">;
  values: Map<number, { color: string; text: string }>;
  title: string;
  legend: readonly (readonly [string, string])[];
  selected: Location;
  chosen?: Zone;
  view: View;
  move: (v: View) => void;
  select: (id: number) => void;
  byId: Map<number, Location>;
}) {
  const { grid } = data;
  const { cols, rows, step } = grid;
  const canvas = useRef<HTMLCanvasElement>(null);
  const drag = useRef<{
    x: number;
    y: number;
    view: View;
    moved: boolean;
  } | null>(null);
  const [hover, inspect] = useState<{
    id: number;
    x: number;
    y: number;
  } | null>(null);
  const [{ width, height }, resize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect));
    observer.observe(canvas.current!);
    return () => observer.disconnect();
  }, []);
  // One logical pixel per grid cell. Never interpolate a score over the sea
  // or turn an excluded cell into an observation when magnifying the map.
  const layerImage = useMemo(() => {
    const image = document.createElement("canvas");
    image.width = cols;
    image.height = rows;
    const ctx = image.getContext("2d")!;
    function paint(id: number) {
      ctx.fillRect(id % cols, Math.floor(id / cols), 1, 1);
    }
    ctx.fillStyle = excludedColor;
    data.excluded.forEach(paint);
    for (const [id, entry] of values) {
      ctx.fillStyle = entry.color;
      paint(id);
    }
    return image;
  }, [data, cols, rows, values]);
  const outlines = useMemo(() => new Path2D(countries), []);
  const sx = (width * view.zoom) / cols;
  const sy = (height * view.zoom) / rows;
  const west = view.x - cols / 2 / view.zoom;
  const north = view.y - rows / 2 / view.zoom;
  const zone = chosen;
  useEffect(() => {
    if (!width || !height) return;
    const el = canvas.current!;
    const ratio = window.devicePixelRatio || 1;
    el.width = Math.round(width * ratio);
    el.height = Math.round(height * ratio);
    const ctx = el.getContext("2d")!;
    ctx.scale(ratio, ratio);
    ctx.imageSmoothingEnabled = false;
    for (const shift of [-cols, 0, cols]) {
      const left = (shift - west) * sx;
      if (left >= width || left + sx * cols <= 0) continue;
      ctx.drawImage(layerImage, left, -north * sy, sx * cols, sy * rows);
      // Natural Earth rings use hundredths of degrees, positive north.
      ctx.save();
      ctx.translate(left + (cols / 2) * sx, (rows / 2 - north) * sy);
      ctx.scale(sx / (100 * step), -sy / (100 * step));
      ctx.lineWidth = (100 * step * 0.65) / sx;
      ctx.strokeStyle = "#1730476b";
      ctx.stroke(outlines);
      ctx.restore();
      if (sx >= 14) {
        ctx.beginPath();
        for (let col = 0; col <= cols; col++) {
          const x = left + col * sx;
          if (x < 0 || x > width) continue;
          ctx.moveTo(x, 0);
          ctx.lineTo(x, height);
        }
        for (let row = 0; row <= rows; row++) {
          const y = (row - north) * sy;
          if (y < 0 || y > height) continue;
          ctx.moveTo(left, y);
          ctx.lineTo(left + cols * sx, y);
        }
        ctx.strokeStyle = "#18345026";
        ctx.lineWidth = 0.6;
        ctx.stroke();
      }
      if (zone) {
        const members = new Set(zone.cells);
        ctx.beginPath();
        for (const id of zone.cells) {
          const x = left + (id % cols) * sx,
            y = (Math.floor(id / cols) - north) * sy;
          if (!members.has(id - cols)) {
            ctx.moveTo(x, y);
            ctx.lineTo(x + sx, y);
          }
          if (!members.has(id + cols)) {
            ctx.moveTo(x, y + sy);
            ctx.lineTo(x + sx, y + sy);
          }
          if (!members.has(id % cols === 0 ? id + cols - 1 : id - 1)) {
            ctx.moveTo(x, y);
            ctx.lineTo(x, y + sy);
          }
          if (!members.has(id % cols === cols - 1 ? id - cols + 1 : id + 1)) {
            ctx.moveTo(x + sx, y);
            ctx.lineTo(x + sx, y + sy);
          }
        }
        ctx.strokeStyle = "#132f4d";
        ctx.lineWidth = 2;
        ctx.stroke();
      }
      const x = left + ((selected.id % cols) + 0.5) * sx,
        y = (Math.floor(selected.id / cols) + 0.5 - north) * sy;
      ctx.beginPath();
      if (sx < 14) ctx.arc(x, y, 6, 0, Math.PI * 2);
      else ctx.rect(x - sx / 2, y - sy / 2, sx, sy);
      ctx.lineWidth = 5;
      ctx.strokeStyle = "white";
      ctx.stroke();
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = "#122a4b";
      ctx.stroke();
    }
  }, [
    width,
    height,
    cols,
    rows,
    sx,
    sy,
    west,
    north,
    step,
    selected,
    layerImage,
    outlines,
    zone,
  ]);
  function pick(e: PointerEvent<HTMLCanvasElement>) {
    const bounds = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - bounds.left,
      y = e.clientY - bounds.top;
    const col = wrap(Math.floor(west + x / sx), cols);
    const id = Math.floor(north + y / sy) * cols + col;
    return { id, x, y };
  }
  function pan(e: PointerEvent<HTMLCanvasElement>) {
    const start = drag.current;
    if (!start) {
      inspect(pick(e));
      return;
    }
    const dx = e.clientX - start.x,
      dy = e.clientY - start.y;
    if (Math.hypot(dx, dy) > 4) start.moved = true;
    if (start.moved)
      move(
        camera(grid, start.view.x - dx / sx, start.view.y - dy / sy, view.zoom),
      );
  }
  function zoom(multiplier: number) {
    const first = view.zoom === 1 && multiplier > 1;
    move(
      camera(
        grid,
        first ? (selected.id % cols) + 0.5 : view.x,
        first ? Math.floor(selected.id / cols) + 0.5 : view.y,
        view.zoom * multiplier,
      ),
    );
  }
  const point = hover && byId.get(hover.id);
  const preview = hover && values.get(hover.id);
  return (
    <>
      <div className="esChart">
        <canvas
          ref={canvas}
          aria-label={"Carte mondiale · " + title}
          aria-description="Cliquez sur une maille ou utilisez les flèches pour sélectionner une autre maille. Faites glisser la carte pour la déplacer."
          tabIndex={0}
          onPointerDown={(e) => {
            if (!e.isPrimary || e.button !== 0) return;
            inspect(null);
            e.currentTarget.setPointerCapture(e.pointerId);
            drag.current = { x: e.clientX, y: e.clientY, view, moved: false };
          }}
          onPointerLeave={() => inspect(null)}
          onPointerMove={(e) => {
            if (e.isPrimary) pan(e);
          }}
          onPointerCancel={() => {
            drag.current = null;
          }}
          onPointerUp={(e) => {
            if (!e.isPrimary || !drag.current) return;
            if (!drag.current.moved) {
              const p = pick(e);
              if (byId.has(p.id)) select(p.id);
              else inspect(p);
            }
            drag.current = null;
          }}
          onKeyDown={(e) => {
            const arrows: Record<string, number[]> = {
              ArrowLeft: [-1, 0],
              ArrowRight: [1, 0],
              ArrowUp: [0, -1],
              ArrowDown: [0, 1],
            };
            if (!Object.hasOwn(arrows, e.key)) return;
            e.preventDefault();
            inspect(null);
            const [dx, dy] = arrows[e.key];
            for (let i = 1; i < (dx ? cols : rows); i++) {
              const x = wrap((selected.id % cols) + i * dx, cols);
              const y = Math.floor(selected.id / cols) + i * dy;
              const id = y * cols + x;
              if (!byId.has(id)) continue;
              select(id);
              if (view.zoom > 1)
                move(camera(grid, x + 0.5, y + 0.5, view.zoom));
              break;
            }
          }}
        />
        <div className="esZoom">
          <button
            aria-label="Zoom avant"
            disabled={view.zoom >= 32}
            onClick={() => zoom(2)}
          >
            <Plus />
          </button>
          <button
            aria-label="Zoom arrière"
            disabled={view.zoom <= 1}
            onClick={() => zoom(0.5)}
          >
            <Minus />
          </button>
          <button aria-label="Vue mondiale" onClick={() => move(world(grid))}>
            <Globe />
          </button>
        </div>
        {hover && (preview || data.excluded.includes(hover.id)) && (
          <div
            className="esTip"
            style={{
              left: Math.max(108, Math.min(width - 108, hover.x)),
              top: hover.y > 39 ? hover.y - 24 : hover.y + 24,
            }}
          >
            {point && preview
              ? point.name + " · " + preview.text
              : "Données insuffisantes"}
          </div>
        )}
        <span className="esCredit">Natural Earth</span>
      </div>
      <div className="esLegend">
        {legend.map(([color, label]) => (
          <span key={color}>
            <i style={{ background: color }} />
            {label}
          </span>
        ))}
        <span>
          <i style={{ background: excludedColor }} />
          Exclue
        </span>
      </div>
    </>
  );
}

function History({
  years,
  series,
  index,
}: {
  years: number[];
  series: Series;
  index: number;
}) {
  const values = series.windows;
  const x = (i: number) => 30 + (400 * i) / (years.length - 1);
  const y = (v: number) => 116 - v;
  return (
    <svg
      className="obLines"
      viewBox="0 0 450 140"
      role="img"
      aria-label="Score de la maille sur dix saisons, par année de fin"
    >
      {[0, 25, 50, 75, 100].map((n) => (
        <g key={n}>
          <text x="23" y={y(n) + 4} textAnchor="end">
            {n}
          </text>
          <line x1="30" x2="430" y1={y(n)} y2={y(n)} />
        </g>
      ))}
      {years.map(
        (year, i) =>
          (i === 0 ||
            i === years.length - 1 ||
            (year % 10 === 0 && i > 4 && i < years.length - 4)) && (
            <text key={year} x={x(i)} y="136" textAnchor="middle">
              {year}
            </text>
          ),
      )}
      <line
        className="obGuide"
        x1="30"
        x2="430"
        y1={y(values[0])}
        y2={y(values[0])}
      />
      <line className="obGuide" x1={x(index)} x2={x(index)} y1="8" y2="116" />
      <polyline
        style={{ color: "#007565" }}
        points={values.map((v, i) => [x(i), y(v)].join(",")).join(" ")}
      />
      <circle cx={x(index)} cy={y(values[index])} r="4.5" fill="#007565" />
    </svg>
  );
}

function Areas({
  result,
  chosen,
  byId,
  show,
  first,
  end,
}: {
  result: Result;
  chosen?: Zone;
  byId: Map<number, Location>;
  show: (z: Zone) => void;
  first: string;
  end: number;
}) {
  const [direction, setDirection] = useState(1);
  const last = period(end);
  const zones = result.zones.filter((z) => z.direction === direction);
  const { summary } = result;
  const total = direction === 1 ? summary.gain : summary.loss;
  const percent = (100 * total.area) / summary.valid.area;
  return (
    <article>
      <header>
        <h3>Zones de changement persistant</h3>
        <div className="atSwitch">
          {[1, -1].map((n) => (
            <button
              key={n}
              aria-pressed={n === direction}
              onClick={() => setDirection(n)}
            >
              {n === 1 ? "Progrès" : "Recul"}
            </button>
          ))}
        </div>
      </header>
      <p>
        Avec 50, 70 et 90 % de poids pour la température, le score évolue d’au
        moins 5 points dans le même sens en {period(end - 10)} et {last} par
        rapport à {first}. Seules les mailles qui partagent un côté sont
        reliées.
      </p>
      <p>
        <b>
          {zones.length} zones · {area(total.area)}
        </b>{" "}
        · {number(percent, 1)} % de la surface étudiée. Classement par surface.
        L’écart moyen concerne {last}, avec un poids de 70 % pour la
        température.
      </p>
      <div className="obList esZones">
        {zones.map((z, i) => (
          <button
            key={z.id}
            aria-pressed={z.id === chosen?.id}
            onClick={() => show(z)}
          >
            <span>
              {i + 1}. {byId.get(z.center)!.name}
              <small>
                {coordinates(byId.get(z.center)!)} · {z.cells.length}{" "}
                {z.cells.length === 1 ? "maille" : "mailles"}
              </small>
            </span>
            <b>
              {sign(z.change, 2)} pt<small>{area(z.area)}</small>
            </b>
          </button>
        ))}
      </div>
      <p>
        Le nom situe la maille centrale. Une zone peut traverser plusieurs pays.
      </p>
    </article>
  );
}

export function EarthShift({ data, query, update, download }: Props<Earth>) {
  const { grid, profiles, years } = data;
  const { places, byId, names, initial } = useMemo(
    () => indexCells(data.cells),
    [data.cells],
  );
  const profile = keyOf(climateProfiles, query.profile, "pinot");
  const p = profiles[profile];
  const result = data.results[profile];
  const { summary } = result;
  const validShare = (100 * summary.valid.area) / summary.land.area;
  const selected = byId.get(Number(query.cell)) ?? initial;
  const series = result.cells.find((c) => c.id === selected.id)!;
  const zone = result.zones.find((z) => z.id === series.zone);
  const layer = keyOf(Object.keys(layers) as Layer[], query.layer, "change");
  const fixed = layer === "persistent";
  const target = useRef<HTMLDivElement>(null);
  const [view, move] = useState(() => world(grid));
  const [playing, toggle] = useState(false);
  const chartYears = years.slice(9);
  const periods = chartYears.slice(10);
  const end = periods.at(-1)!;
  const year = fixed ? end : lookup(periods, (y) => y, query.year, end);
  const index = chartYears.indexOf(year);
  const values = useMemo(
    () =>
      new Map(
        result.cells.map((c) => [
          c.id,
          { color: shade(c, layer, index), text: valueAt(c, layer, index) },
        ]),
      ),
    [result, layer, index],
  );
  const first = period(chartYears[0]),
    current = period(year),
    last = period(end);
  const startScore = series.windows[0],
    score = series.windows[index];
  const season =
    selected.lat < 0
      ? p.season === "long"
        ? "octobre à avril"
        : "octobre à janvier"
      : p.season === "long"
        ? "avril à octobre"
        : "avril à juillet";
  function focus(ids: number[]) {
    move(fit(grid, ids));
  }
  function show(id: number, z?: Zone, compare = false) {
    toggle(false);
    const cell = String(id);
    if (z || compare)
      update({ cell, layer: z ? "persistent" : "change", year: String(end) });
    else update({ cell });
    focus(z?.cells ?? [id]);
    target.current?.scrollIntoView({ block: "start" });
  }
  function choose(y: number) {
    toggle(false);
    update({ year: String(y) });
  }
  useEffect(() => {
    if (!playing) return;
    if (year === end || fixed) {
      toggle(false);
      return;
    }
    const t = window.setTimeout(() => update({ year: String(year + 1) }), 850);
    return () => window.clearTimeout(t);
  }, [playing, year, end, fixed, update]);
  return (
    <>
      <div className="obTools" ref={target}>
        <label>
          Profil climatique
          <select
            value={profile}
            onChange={(e) => update({ profile: e.target.value })}
          >
            {climateProfiles.map((k) => (
              <option key={k} value={k}>
                {profiles[k].title}
              </option>
            ))}
          </select>
        </label>
        <label>
          Indicateur
          <select
            value={layer}
            onChange={(e) => {
              toggle(false);
              update(
                e.target.value === "persistent"
                  ? { layer: e.target.value, year: String(end) }
                  : { layer: e.target.value },
              );
            }}
          >
            {Object.entries(layers).map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Pays de repère
          <select
            value={selected.name}
            onChange={(e) => {
              const cells = places.get(e.target.value)!;
              focus(cells.map((c) => c.id));
              update({ cell: String(cells[Math.floor(cells.length / 2)].id) });
            }}
          >
            {names.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          Centre de la maille
          <select
            value={selected.id}
            onChange={(e) => show(Number(e.target.value))}
          >
            {places.get(selected.name)!.map((c) => (
              <option key={c.id} value={c.id}>
                {coordinates(c)}
              </option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid esGrid">
        <div className="obCol">
          <article>
            <header>
              <h3>{layers[layer]}</h3>
              <span>
                {number(summary.valid.count)} mailles · {grid.step}° ×{" "}
                {grid.step}°
              </span>
            </header>
            <WorldGrid
              {...{ data, values, view, move, selected, byId }}
              title={layers[layer]}
              legend={legends[layer]}
              chosen={fixed ? zone : undefined}
              select={(id) => update({ cell: String(id) })}
            />
            {fixed ? (
              <p>
                Deux décennies comparées à {first} ·{" "}
                <b>
                  {period(end - 10)} et {last}.
                </b>{" "}
                {zone ? (
                  <>
                    La zone encadrée couvre {area(zone.area)}. Son score moyen
                    passe de {number(zone.baseline)} à {number(zone.recent)}{" "}
                    entre {first} et {last} ({sign(zone.change, 2)} pt).
                  </>
                ) : (
                  "Cette maille ne fait partie d’aucune zone de changement persistant."
                )}
              </p>
            ) : (
              <div className="obPeriod">
                <button
                  aria-label={playing ? "Suspendre" : "Lire les décennies"}
                  onClick={() => {
                    if (!playing && year === end) choose(periods[0]);
                    toggle(!playing);
                  }}
                >
                  {playing ? <Pause /> : <Play />}
                </button>
                <label>
                  <span>
                    Référence {first}
                    <b>{current}</b>
                  </span>
                  <input
                    type="range"
                    min={periods[0]}
                    max={end}
                    value={year}
                    aria-label="Dernière année de la décennie"
                    onChange={(e) => choose(Number(e.target.value))}
                  />
                </label>
              </div>
            )}
            <p>
              <b>
                {number(validShare, 1)} % de la surface terrestre du jeu de
                données
              </b>{" "}
              est couverte. En gris, {number(summary.missing.count)} mailles
              sans données complètes. Sélectionne une maille colorée pour lire
              sa série.
            </p>
          </article>
          <Areas
            result={result}
            chosen={zone}
            byId={byId}
            first={first}
            end={end}
            show={(z) => show(z.center, z)}
          />
        </div>
        <div className="obCol">
          <article>
            <header>
              <h3>
                {selected.name} · {coordinates(selected)}
              </h3>
              <button
                aria-label="Centrer sur la maille"
                onClick={() => focus([selected.id])}
              >
                <Crosshair /> Centrer
              </button>
            </header>
            <div className="obMetrics">
              <div>
                {first}
                <strong>{number(startScore)}</strong>
              </div>
              <div>
                {current}
                <strong>{number(score)}</strong>
              </div>
              <div data-status={score < startScore ? "behind" : undefined}>
                Écart<strong>{sign(score - startScore, 2)} pt</strong>
              </div>
            </div>
            <div className="obLegend">
              <b>Score sur 100 · dix saisons glissantes</b>
            </div>
            <History years={chartYears} series={series} index={index} />
            <table>
              <caption>Conditions climatiques · {season}</caption>
              <thead>
                <tr>
                  <th>Mesure</th>
                  <th>{first}</th>
                  <th>{current}</th>
                  <th>Écart</th>
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ["temp", "Température (°C)"],
                    ["rain", "Pluie annuelle (mm)"],
                  ] as const
                ).map(([k, label]) => (
                  <tr key={k}>
                    <th>{label}</th>
                    <td>{number(series[k][0], 1)}</td>
                    <td>{number(series[k][index], 1)}</td>
                    <td>{sign(series[k][index] - series[k][0])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              La température de saison compte pour 70 % du score, la pluie
              annuelle pour 30 %. Les plages visées sont de {p.low} à {p.high}{" "}
              °C et de {p.dry} à {p.wet} mm. Ce score ne prédit pas le
              rendement.
            </p>
          </article>
          <article>
            <header>
              <h3>Stabilité du changement</h3>
              <span>
                {years[0]}–{end}
              </span>
            </header>
            <p>
              <b>
                {series.status === 0
                  ? "Critère de persistance non atteint"
                  : labels[series.status] + " persistant"}
              </b>{" "}
              · Sur les six comparaisons des deux dernières décennies avec{" "}
              {first}, les écarts vont de {sign(series.low, 2)} à{" "}
              {sign(series.high, 2)} pt.
            </p>
            <p>Écart en {last} selon le poids de la température</p>
            <div className="obMetrics esWeights">
              {[series.change50, recent(series), series.change90].map(
                (v, i) => (
                  <div key={i}>
                    {50 + 20 * i} %<strong>{sign(v, 2)} pt</strong>
                  </div>
                ),
              )}
            </div>
            <p>
              La tendance du score annuel sur les {years.length} saisons est de{" "}
              {sign(series.slope, 2)} pt par décennie. Ces comparaisons sont
              descriptives.
            </p>
            <details>
              <summary>Source et couverture de la maille</summary>
              <p>
                {data.source} · {area(selected.area)} retenus
                {selected.quality !== null
                  ? " soit " +
                    number(selected.quality, 1) +
                    " % de la surface terrestre de cette maille"
                  : ""}
                . Le pays indiqué sert de repère. Les mailles peuvent traverser
                une frontière ou le littoral.
              </p>
              <p>
                Seuls les pixels de 0,5° avec une station contributrice pour
                chaque mois requis sont retenus. Les données sont agrégées par
                maille de {grid.step}°. La pluie couvre l’année civile. Le score
                est calculé par saison, puis moyenné sur dix ans. Deux fenêtres
                successives ont neuf saisons en commun.
              </p>
            </details>
          </article>
        </div>
      </div>
      <EarthCheck
        data={data}
        profile={profile}
        onSelect={(id) => show(id, undefined, true)}
      />
    </>
  );
}
