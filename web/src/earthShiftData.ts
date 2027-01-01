import { number } from "./harvestData";
import { sign, type Climate, type Profile } from "./observatoryData";

export type Grid = { step: number; rows: number; cols: number };
export type Location = {
  id: number;
  lat: number;
  lon: number;
  area: number;
  name: string;
  quality: number | null;
};
type Series = {
  id: number;
  windows: number[];
  temp: number[];
  rain: number[];
  slope: number;
  change50: number;
  change90: number;
  low: number;
  high: number;
  status: -1 | 0 | 1;
  zone: number | null;
};
export type Zone = {
  id: number;
  direction: -1 | 1;
  cells: number[];
  center: number;
  area: number;
  baseline: number;
  recent: number;
  change: number;
};
export type Earth = Pick<
  Climate,
  "version" | "source" | "years" | "profiles"
> & {
  checks: import("./EarthCheck").Checks;
  grid: Grid;
  cells: Location[];
  excluded: number[];
  results: Record<
    Profile,
    {
      cells: Series[];
      zones: Zone[];
      summary: Record<
        "land" | "valid" | "missing" | "gain" | "loss" | "other",
        { count: number; area: number }
      >;
    }
  >;
};

export const layers = {
  change: "Évolution du score",
  score: "Score climatique",
  persistent: "Changements persistants",
};
export type Layer = keyof typeof layers;
export const excludedColor = "#b3c2d0";
export const labels = { "1": "Progrès", "0": "Autre", "-1": "Recul" };
const loss = "#ba4725",
  gain = "#007365",
  neutral = "#f4eddd";
export const legends = {
  change: [
    [loss, "≤ −15"],
    ["#f1a173", "−15 à −5"],
    [neutral, "−5 à +5"],
    ["#63c4aa", "+5 à +15"],
    [gain, "≥ +15 pt"],
  ],
  score: [
    ["#f6ead1", "< 20"],
    ["#cddfa2", "20 à 40"],
    ["#84cca2", "40 à 60"],
    ["#2ba28a", "60 à 80"],
    ["#005955", "≥ 80 / 100"],
  ],
  persistent: [
    [loss, labels[-1]],
    [neutral, labels[0]],
    [gain, labels[1]],
  ],
} as const;

export function valueAt(r: Series, layer: Layer, index: number) {
  if (layer === "persistent") return labels[r.status];
  const score = r.windows[index];
  return layer === "score"
    ? number(score, 1) + " / 100"
    : sign(score - r.windows[0]) + " pt";
}

export function shade(r: Series, layer: Layer, index: number) {
  if (layer === "persistent") return legends.persistent[r.status + 1][0];
  const score = r.windows[index];
  if (layer === "score")
    return legends.score[Math.min(4, Math.floor(score / 20))][0];
  const d = score - r.windows[0];
  return legends.change[
    d <= -15 ? 0 : d <= -5 ? 1 : d < 5 ? 2 : d < 15 ? 3 : 4
  ][0];
}

export function coordinates(p: Location) {
  return (
    number(Math.abs(p.lat)) +
    "° " +
    (p.lat < 0 ? "S" : "N") +
    " · " +
    number(Math.abs(p.lon)) +
    "° " +
    (p.lon < 0 ? "O" : "E")
  );
}

// View coordinates use fractional columns and rows, with x=0 on the date line.
// The 360° raster repeats horizontally so a group can straddle the date line.
export type View = { x: number; y: number; zoom: number };
export function wrap(x: number, cols: number) {
  return ((x % cols) + cols) % cols;
}
export function camera(grid: Grid, x: number, y: number, zoom: number): View {
  const scale = Math.max(1, Math.min(32, zoom));
  const half = grid.rows / (2 * scale);
  return {
    x: wrap(x, grid.cols),
    y: Math.min(grid.rows - half, Math.max(half, y)),
    zoom: scale,
  };
}
export function world(grid: Grid) {
  return camera(grid, grid.cols / 2, grid.rows / 2, 1);
}
export function fit(grid: Grid, ids: number[]): View {
  const { cols, rows } = grid;
  const xs = ids.map((id) => id % cols).sort((a, b) => a - b);
  const ys = ids.map((id) => Math.floor(id / cols));
  // The largest empty longitude interval lies outside the desired view.
  let start = xs[0],
    gap = cols + start - xs.at(-1)!;
  for (let i = 1; i < xs.length; i++) {
    if (xs[i] - xs[i - 1] > gap) {
      gap = xs[i] - xs[i - 1];
      start = xs[i];
    }
  }
  const span = cols - gap + 1;
  const top = Math.min(...ys),
    bottom = Math.max(...ys) + 1;
  return camera(
    grid,
    start + span / 2,
    (top + bottom) / 2,
    Math.min(12, cols / (span + 4), rows / (bottom - top + 4)),
  );
}
export function indexCells(cells: Location[]) {
  const byId = new Map<number, Location>();
  const places = new Map<string, Location[]>();
  for (const cell of cells) {
    byId.set(cell.id, cell);
    if (!places.has(cell.name)) places.set(cell.name, []);
    places.get(cell.name)!.push(cell);
  }
  const names = [...places.keys()].sort((a, b) => a.localeCompare(b, "fr"));
  const distance = (c: Location) => (c.lat - 49) ** 2 + (c.lon + 3) ** 2;
  const initial = cells.reduce((a, b) => (distance(a) <= distance(b) ? a : b));
  return { places, byId, names, initial };
}
