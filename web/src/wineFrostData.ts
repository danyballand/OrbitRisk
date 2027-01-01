import type { Index } from "./fieldsData";
import { number } from "./harvestData";
import { months } from "./trainingData";

export type Stop = { value: number; color: string };
type Measure = {
  before: number;
  after: number;
  delta: number;
  declining_pct: number;
};
type Sample = Record<Index, Measure> & {
  pixels: number;
  matched: number;
  coverage_pct: number;
};
export type Parcel = Sample & { id: string; label: number };
type Shot = { date: string; available: string; scene_id: string };
export type Stage = "before" | "after" | "delta";
type Grid = Record<"labels" | `${Index}_${Exclude<Stage, "delta">}`, string>;
export type Pair = Sample & {
  position: number;
  lon: number;
  lat: number;
  distance_km: number;
  before: Shot;
  after: Shot;
  available: string;
  timely: boolean;
  frost_dates: string[];
  parcels: Parcel[];
  grid: Grid;
  controls?: (Record<
    Index,
    { event: number; reference: number; contrast: number }
  > & {
    year: number;
    before: string;
    after: string;
    matched: number;
  })[];
};
export type Episode = {
  start: string;
  end: string;
  days: number;
  reason: string | null;
  pairs: Pair[];
};
export type Panel = "dated" | "retrospective";
type Prediction = {
  weather: number | null;
  imagery: number | null;
  train_n: number;
  last_year: number | null;
  reason: string | null;
};
export type Season = {
  year: number;
  incomplete_months: number[];
  mask_year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  frost_dates: string[];
  episodes: Episode[];
  reason: string | null;
  predictions: Record<Panel, Prediction>;
};
export type Site = {
  code: string;
  name: string;
  station: string;
  station_name: string;
  distance_km: number;
  region: string;
  seasons: Season[];
};
type Stats = {
  predicted: number;
  n: number;
  positives: number;
  brier_weather: number | null;
  brier_imagery: number | null;
};
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  side: number;
  legends: Record<Index | "delta", Stop[]>;
  sites: Site[];
  summary: Record<Panel, Stats> & {
    seasons: number;
    with_frost: number;
    episodes: number;
    matched_episodes: number;
    pairs: number;
    parcels: number;
    matched_seasons: number;
    timely_seasons: number;
  };
};

export const days = (d: string) =>
  Number(d.slice(8)) + " " + months[Number(d.slice(5, 7)) - 1];
export function span(e: Episode) {
  if (e.start === e.end) return days(e.start);
  const a =
    e.start.slice(0, 7) === e.end.slice(0, 7)
      ? Number(e.start.slice(8))
      : days(e.start);
  return a + "–" + days(e.end);
}
export const positionName = (n: number) =>
  n === 0 ? "Centre" : "Voisine " + n;
export const delta = (n: number) => (n > 0 ? "+" : "") + number(n, 3);
export const hasPairs = (s: Season) =>
  s.episodes.some((e) => e.pairs.length > 0);
export const paired = (s: Season) =>
  [...s.episodes].reverse().find((e) => e.pairs.length) ?? s.episodes[0];

export type Raster = {
  side: number;
  labels: Uint16Array;
  before: Uint8Array;
  after: Uint8Array;
};
export function decode(grid: Grid, index: Index, side: number): Raster {
  const bytes = (key: keyof Grid) =>
    Uint8Array.from(atob(grid[key]), (c) => c.charCodeAt(0));
  const raw = bytes("labels");
  const source = new DataView(raw.buffer);
  const labels = Uint16Array.from({ length: side * side }, (_, i) =>
    source.getUint16(i * 2, true),
  );
  return {
    side,
    labels,
    before: bytes((index + "_before") as keyof Grid),
    after: bytes((index + "_after") as keyof Grid),
  };
}

export function viewport({ labels, side }: Raster, label?: number) {
  if (!label) return { x: 0, y: 0, size: side };
  let minX = side,
    maxX = -1,
    minY = side,
    maxY = -1;
  labels.forEach((v, i) => {
    if (v !== label) return;
    const x = i % side,
      y = Math.floor(i / side);
    minX = Math.min(minX, x);
    maxX = Math.max(maxX, x);
    minY = Math.min(minY, y);
    maxY = Math.max(maxY, y);
  });
  const size = Math.min(
    side,
    Math.max(18, Math.max(maxX - minX, maxY - minY) + 9),
  );
  const start = (min: number, max: number) =>
    Math.max(0, Math.min(side - size, Math.floor((min + max + 1 - size) / 2)));
  return { size, x: start(minX, maxX), y: start(minY, maxY) };
}

// Convert each ramp once per image. Index and change grids are quantized to 0.01.
function ramp(stops: Stop[]) {
  const colors = stops.map((s) => ({
    value: s.value,
    rgb: [1, 3, 5].map((i) => parseInt(s.color.slice(i, i + 2), 16)),
  }));
  return Array.from({ length: 401 }, (_, i) => {
    const value = (i - 200) / 100;
    const right = colors.findIndex((c) => c.value >= value);
    if (right < 0) return colors.at(-1)!.rgb;
    if (right === 0) return colors[0].rgb;
    const a = colors[right - 1],
      b = colors[right];
    const t = (value - a.value) / (b.value - a.value);
    return a.rgb.map((v, j) => Math.round(v + t * (b.rgb[j] - v)));
  });
}
export function paint(
  ctx: CanvasRenderingContext2D,
  raster: Raster,
  stops: Stop[],
  stage: Stage,
  label?: number,
) {
  const { before, after, labels, side } = raster;
  const { x, y, size } = viewport(raster, label);
  const img = ctx.createImageData(size, size);
  const lut = ramp(stops);
  for (let k = 0; k < size * size; k++) {
    const i = x + (k % size) + (y + Math.floor(k / size)) * side;
    const a = before[i],
      b = after[i];
    if (a === 255 || b === 255) continue;
    const value =
      stage === "delta" ? b - a : (stage === "before" ? a : b) - 100;
    const rgb = a === 254 || b === 254 ? [166, 178, 193] : lut[value + 200];
    img.data.set(rgb, k * 4);
    img.data[k * 4 + 3] = label && labels[i] !== label ? 50 : 255;
  }
  ctx.putImageData(img, 0, 0);
}
