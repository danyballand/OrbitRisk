import { number as n } from "./data";

export const indicators = {
  built: "Bâti",
  vegetation: "Végétation",
  trees: "Arbres",
  water: "Surfaces en eau",
  dry: "Mois secs",
  temp: "Température moyenne",
  rain: "Précipitations",
  pool: "Piscines candidates",
};
export type Key = keyof typeof indicators;
export const modes = {
  value: "Valeur",
  delta: "Écart",
  grid: "Concentration",
  split: "Avant / après",
};
export type Mode = keyof typeof modes;
export const isWeather = (k: Key) => ["dry", "temp", "rain"].includes(k);
export const isLand = (k: Key) => !isWeather(k) && k !== "pool";
export function unit(k: Key, delta = false) {
  if (isLand(k)) return delta ? "pt" : "%";
  return k === "dry"
    ? "mois"
    : k === "temp"
      ? "°C"
      : k === "rain"
        ? "mm"
        : "sites";
}
type Site = {
  x: number;
  y: number;
  values: Partial<Record<Key, Record<number, number>>>;
};
export type Town = Site & {
  name: string;
  code: string;
  path: string;
  cell: string | null;
  area?: number;
};
type Grid = {
  x: number;
  y: number;
  columns: number;
  size: number;
  cells: number[];
  areas: number[];
  changes: Partial<Record<Key, Record<string, number[]>>>;
};
export type Dataset = {
  rows: Town[];
  cells: Record<string, Site>;
  years: Partial<Record<Key, number[]>>;
  grid: Grid | null;
};
export type Settings = {
  key: Key;
  overlay: Key | "";
  mode: Mode;
  start: number;
  split: number;
  town: Town;
};
export function reading(d: Dataset, t: Town, k: Key, year: number) {
  const site = isWeather(k) ? t.cell && d.cells[t.cell] : t;
  return site ? site.values[k]?.[year] : undefined;
}
export function displayed(d: Dataset, t: Town, s: Settings, year: number) {
  const v = reading(d, t, s.key, year);
  if (s.mode !== "delta") return v;
  const before = reading(d, t, s.key, s.start);
  return v == null || before == null ? undefined : v - before;
}
export function transitions(g: Grid, key: Key, start: number, year: number) {
  return start === year
    ? g.cells.map(() => 0)
    : g.changes[key]?.[start + "-" + year];
}
const ramps = {
  green: [
    "#eff7ea",
    "#d6eecb",
    "#9ddcb4",
    "#5db899",
    "#248e79",
    "#09665d",
    "#08483f",
  ],
  blue: [
    "#eff4ff",
    "#d4e4ff",
    "#a3cef3",
    "#6ca8e5",
    "#4374c1",
    "#274d95",
    "#162d66",
  ],
  heat: [
    "#fff7dd",
    "#ffe3ae",
    "#ffbc76",
    "#f88c50",
    "#da523c",
    "#b32546",
    "#6f1941",
  ],
  change: [
    "#963941",
    "#db6843",
    "#f3ab7c",
    "#fff5dd",
    "#86d4c2",
    "#2da396",
    "#006759",
  ],
};
type Scale = { colors: string[]; cuts: number[] };
function scale(k: Key, mode: Mode): Scale {
  if (mode === "grid")
    return {
      colors: ramps.heat,
      cuts:
        k === "trees"
          ? [1, 10, 30, 60, 100, 150]
          : k === "water"
            ? [0.01, 0.1, 0.5, 1, 3, 10]
            : [0.01, 1, 3, 6, 12, 24],
    };
  if (mode === "delta") {
    const a =
      k === "dry" || k === "pool"
        ? [0.5, 2.5, 5.5]
        : k === "rain"
          ? [10, 100, 250]
          : k === "water"
            ? [0.01, 0.1, 0.5]
            : [0.1, 0.5, 1.5];
    return {
      colors: ramps.change,
      cuts: [
        ...a
          .slice()
          .reverse()
          .map((v) => -v),
        ...a,
      ],
    };
  }
  switch (k) {
    case "dry":
      return { colors: ramps.heat, cuts: [1, 2, 3, 4, 6, 9] };
    case "temp":
      return { colors: ramps.heat, cuts: [12, 12.5, 13, 13.5, 14, 15] };
    case "rain":
      return { colors: ramps.blue, cuts: [600, 700, 800, 900, 1000, 1100] };
    case "pool":
      return { colors: ramps.blue, cuts: [1, 5, 10, 15, 20, 30] };
    case "built":
      return { colors: ramps.blue, cuts: [1, 3, 5, 10, 20, 40] };
    case "water":
      return { colors: ramps.blue, cuts: [0.1, 0.5, 1, 2, 5, 10] };
    case "trees":
      return { colors: ramps.green, cuts: [5, 15, 25, 40, 60, 80] };
    case "vegetation":
      return { colors: ramps.green, cuts: [25, 50, 70, 80, 90, 95] };
  }
}
const missing = "#d6dfe8";
function fill(v: number | undefined, { colors, cuts }: Scale) {
  if (v == null) return missing;
  const i = cuts.findIndex((c) => v < c);
  return colors[i < 0 ? cuts.length : i];
}
export function geometry(d: Dataset) {
  const paths = d.rows.map((t) => new Path2D(t.path));
  const region = new Path2D();
  for (const path of paths) region.addPath(path);
  return { paths, region };
}
type Shapes = ReturnType<typeof geometry>;
// PostGIS SVG negates northing. Use the same metre grid for vectors, dots and raster cells.
function layout(w: number, h: number) {
  const pad = w < 520 ? 56 : 24;
  const z = Math.min((w - 24) / 126000, (h - pad - 72) / 154000);
  const left = (w - 126000 * z) / 2,
    top = pad + (h - pad - 72 - 154000 * z) / 2;
  return { z, x: left - 637000 * z, y: top + 5050000 * z };
}
export function hit(
  canvas: HTMLCanvasElement,
  shapes: Shapes,
  x: number,
  y: number,
) {
  const ctx = canvas.getContext("2d")!;
  const m = layout(canvas.clientWidth, canvas.clientHeight);
  ctx.save();
  ctx.resetTransform();
  const i = shapes.paths.findIndex((p) =>
    ctx.isPointInPath(p, (x - m.x) / m.z, (y - m.y) / m.z, "evenodd"),
  );
  ctx.restore();
  return { i, east: (x - m.x) / m.z, north: (m.y - y) / m.z };
}

export function inspect(
  d: Dataset,
  s: Settings,
  year: number,
  point: ReturnType<typeof hit>,
) {
  const t = d.rows[point.i];
  if (!t) return;
  const head = t.name + " · " + year;
  if (s.mode === "grid" && d.grid) {
    const g = d.grid;
    const cell =
      Math.floor((g.y - point.north) / g.size) * g.columns +
      Math.floor((point.east - g.x) / g.size);
    const i = g.cells.indexOf(cell);
    const count = transitions(g, s.key, s.start, year)?.[i];
    return {
      head,
      detail:
        count == null
          ? "Couverture insuffisante"
          : n(count / 100, 2) +
            " ha modifiés sur " +
            n(g.areas[i] / 100, 2) +
            " ha dans le carré",
    };
  }
  const v = displayed(d, t, s, year);
  const extra = s.overlay ? reading(d, t, s.overlay, year) : undefined;
  const suffix =
    s.overlay && extra != null
      ? " · " +
        indicators[s.overlay] +
        " " +
        n(extra, 2) +
        " " +
        unit(s.overlay)
      : "";
  return {
    head,
    detail:
      (v == null
        ? "Sans donnée"
        : n(v, 2) + " " + unit(s.key, s.mode === "delta")) + suffix,
  };
}
export function credits(k: Key, extra: Key | "") {
  const keys = extra ? [k, extra] : [k];
  return [
    keys.some(isLand) ? "Impact Observatory (CC BY 4.0)" : "",
    keys.some(isWeather) ? "ERA5 via Open-Meteo (CC BY 4.0)" : "",
    keys.includes("pool") ? "IGN · BD ORTHO" : "",
    "Contours · geo.api.gouv.fr",
  ]
    .filter(Boolean)
    .join(" · ");
}
const symbolMax: Record<Key, number> = {
  dry: 12,
  temp: 20,
  rain: 1500,
  pool: 40,
  built: 100,
  trees: 100,
  water: 100,
  vegetation: 100,
};
export function overlayLabel(k: Key) {
  return indicators[k] + " · " + n(symbolMax[k]) + " " + unit(k);
}
export function drawMap(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  d: Dataset,
  shapes: Shapes,
  s: Settings,
  year: number,
) {
  const { mode, key, overlay, town } = s;
  const m = layout(w, h);
  const small = w < 520;
  const palette = scale(key, mode);
  const split = mode === "split";
  const divider = (w * s.split) / 100;
  const ink = "#182e50";
  function text(
    str: string,
    x: number,
    y: number,
    size: number,
    weight = 500,
    align: CanvasTextAlign = "left",
    color = ink,
  ) {
    ctx.font = weight + " " + size + 'px "Inter Variable", sans-serif';
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.fillText(str, x, y);
  }
  function circle(
    x: number,
    y: number,
    r: number,
    color: string,
    stroke = "white",
  ) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1;
    ctx.stroke();
  }
  ctx.fillStyle = "#f1f5fa";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#dbe4ef";
  for (let x = 10; x < w; x += 20)
    for (let y = 10; y < h - 50; y += 20) ctx.fillRect(x, y, 1, 1);
  function layer(date: number) {
    ctx.save();
    ctx.translate(m.x, m.y);
    ctx.scale(m.z, m.z);
    if (mode === "grid" && d.grid) {
      const g = d.grid,
        values = transitions(g, key, s.start, date);
      ctx.fillStyle = missing;
      ctx.fill(shapes.region, "evenodd");
      ctx.clip(shapes.region, "evenodd");
      if (values)
        g.cells.forEach((cell, i) => {
          ctx.fillStyle = fill(values[i] / 100, palette);
          ctx.fillRect(
            g.x + (cell % g.columns) * g.size,
            -g.y + Math.floor(cell / g.columns) * g.size,
            g.size,
            g.size,
          );
        });
    } else {
      ctx.strokeStyle = "#ffffffb0";
      ctx.lineWidth = 0.55 / m.z;
      d.rows.forEach((t, i) => {
        ctx.fillStyle = fill(displayed(d, t, s, date), palette);
        ctx.fill(shapes.paths[i], "evenodd");
        ctx.stroke(shapes.paths[i]);
      });
    }
    ctx.restore();
    if (overlay) {
      const weather = isWeather(overlay);
      const sites = weather ? Object.values(d.cells) : d.rows;
      for (const site of sites) {
        const v = site.values[overlay]?.[date];
        if (v == null || v <= 0) continue;
        const radius =
          (weather || overlay === "pool" ? 17 : 5) *
          Math.sqrt(v / symbolMax[overlay]);
        circle(
          m.x + site.x * m.z,
          m.y - site.y * m.z,
          radius,
          "#5729bfc4",
          "#ffffffad",
        );
      }
    }
    if (key === "pool") {
      d.rows.forEach((t) => {
        const v = displayed(d, t, s, date);
        if (v != null)
          circle(m.x + t.x * m.z, m.y - t.y * m.z, 6, fill(v, palette), ink);
      });
    }
  }
  layer(year);
  if (split) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, divider, h);
    ctx.clip();
    ctx.fillStyle = "#f1f5fa";
    ctx.fillRect(0, 0, divider, h);
    layer(s.start);
    ctx.restore();
    ctx.fillStyle = ink;
    ctx.fillRect(divider - 1, 10, 2, h - 68);
    circle(divider, h * 0.45, 14, ink);
    text("‹ ›", divider, h * 0.45 + 5, 16, 700, "center", "white");
  }
  const i = d.rows.indexOf(town);
  ctx.save();
  ctx.translate(m.x, m.y);
  ctx.scale(m.z, m.z);
  ctx.lineJoin = "round";
  ctx.strokeStyle = "white";
  ctx.lineWidth = 3.5 / m.z;
  ctx.stroke(shapes.paths[i]);
  ctx.strokeStyle = ink;
  ctx.lineWidth = 1.8 / m.z;
  ctx.stroke(shapes.paths[i]);
  ctx.restore();
  const tx = m.x + town.x * m.z,
    ty = m.y - town.y * m.z;
  circle(tx, ty, 3, ink);
  if (!small && !split) {
    const label = town.name;
    ctx.font = '600 12px "Inter Variable", sans-serif';
    const len = ctx.measureText(label).width + 18;
    const lx = tx + len + 18 < w ? tx + 12 : Math.max(4, tx - 12 - len);
    ctx.fillStyle = ink;
    ctx.beginPath();
    ctx.roundRect(lx, ty - 13, len, 25, 6);
    ctx.fill();
    text(label, lx + 9, ty + 4, 12, 600, "left", "white");
  }
  const from = mode === "delta" || mode === "grid";
  text(
    split ? String(s.start) : String(year),
    16,
    small ? 30 : 43,
    small ? 25 : 36,
    750,
  );
  if (split)
    text(String(year), w - 16, small ? 30 : 43, small ? 25 : 36, 750, "right");
  if (!split)
    text(
      from ? "Depuis " + s.start : "Gironde",
      16,
      small ? 48 : 62,
      12,
      600,
      "left",
      "#465e7e",
    );
  const legendUnit = mode === "grid" ? "ha" : unit(key, mode === "delta");
  const width = Math.min(385, w - 48),
    x = (w - width) / 2;
  text(
    (mode === "grid"
      ? "Gains + pertes"
      : mode === "delta"
        ? "Variation"
        : indicators[key]) +
      " (" +
      legendUnit +
      ")",
    w / 2,
    h - 41,
    12,
    650,
    "center",
  );
  palette.colors.forEach((c, j) => {
    ctx.fillStyle = c;
    ctx.fillRect(x + (j * width) / 7, h - 32, width / 7 + 0.2, 9);
  });
  palette.cuts.forEach((v, j) =>
    text(n(v, 2), x + ((j + 1) * width) / 7, h - 8, 11, 550, "center"),
  );
}
