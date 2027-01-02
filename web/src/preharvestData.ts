export const approaches = {
  baseline: "Moyenne publiée",
  thermal: "Températures",
  water: "Températures + pluie",
  satellite: "Météo + Sentinel-2",
};
export const panels = {
  station: "Stations météo",
  image: "Stations + Sentinel-2",
};
export const layers = {
  change: "Variation prévue",
  value: "Rendement estimé",
  risk: "Risque de baisse ≥ 10 %",
};
export const dates: Record<number, string> = {
  5: "1er mai",
  6: "1er juin",
  7: "1er juillet",
};
export const periods: Record<number, string> = {
  5: "mars",
  6: "avril",
  7: "mai",
};
export type Panel = keyof typeof panels;
export type Method = keyof typeof approaches;
export type Layer = keyof typeof layers;
export type Prediction = {
  value: number;
  change: number;
  risk: number;
  low: number;
  high: number;
};
type Run =
  | {
      n: number;
      years: number[];
      latest: string;
      predictions: Record<Method, Prediction>;
      reason: null;
    }
  | { reason: string; predictions: null };
type Shot = {
  date: string;
  available: string;
  ndvi: number;
  ndmi: number;
  scene_id: string;
  valid_pixels: number;
};
export type Issue = Record<Panel, Run> & {
  code: string;
  month: number;
  year: number;
  as_of: string;
  square: string | null;
  weather: {
    x: Record<string, number>;
    temp_pct: number;
    rain_pct: number;
    through: string;
    available: string;
  } | null;
  shots: Shot[];
  history: { year: number; available: string; value: number }[];
  base: number | null;
  actual: number | null;
  change: number | null;
  drop: number | null;
  release: string | null;
};
export type Score = {
  possible: number;
  n: number;
  emitted: number;
  drops: number;
  scores: Partial<
    Record<
      Method,
      { mae: number; bias: number; brier: number; coverage: number }
    >
  >;
};
export type PreharvestData = {
  version: string;
  issued_sha256: string;
  months: number[];
  years: number[];
  rows: Issue[];
  sites: Record<
    string,
    { name: string; station_name: string; station: string; distance_km: number }
  >;
  pictures: Record<string, { ndvi: string; ndmi: string }>;
  panels: Record<Panel, Method[]>;
  summaries: Record<
    Panel,
    Record<number, { all: Score; paired: Score; annual: Record<number, Score> }>
  >;
};
export const day = (iso: string) => iso.split("-").reverse().join("/");
