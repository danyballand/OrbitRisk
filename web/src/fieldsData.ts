import type { Crop } from "./harvestData";
import type { statuses } from "./seasonData";

export type Index = "ndvi" | "ndmi";
export const methods = {
  weather: "Météo",
  modis: "+ MODIS",
  zone: "+ Zone entière",
  crop: "+ Parcelles",
};
export type Method = keyof typeof methods;
type Indices = Record<Index, number | null>;
type Measurement = Indices & {
  pixels: number;
  valid_pixels: number;
  coverage_pct: number | null;
  status: keyof typeof statuses;
};
export type Shot = {
  half: 1 | 2;
  date: string | null;
  scene_id: string | null;
  url: string | null;
  paired: boolean;
  zone: Measurement;
  crop: Measurement;
};
export type Month = {
  month: number;
  shots: Shot[];
  count: number;
  zone: Indices;
  crop: Indices;
  forecast: {
    month: number;
    actual: 0 | 1;
    change_pct: number;
    frequency: number;
    train_n: number;
    last_year: number;
    predictions: Record<Method, number>;
  } | null;
  reason: string | null;
};
export type Season = {
  year: number;
  pixels: number;
  parcels: number;
  months: Month[];
};
export type Site = {
  code: string;
  name: string;
  region: string;
  seasons: Season[];
};
type Stats = {
  n: number;
  positives: number;
  frequency_brier: number | null;
  gain: number | null;
  methods: Record<
    Method,
    { brier: number | null; tp: number; fp: number; fn: number }
  >;
};
export type Summary = {
  month: number;
  scores: Stats;
  annual: Record<string, Stats>;
  without_year: Record<string, Stats>;
  regional: Record<string, Stats>;
};
export type Report = {
  version: string;
  crop: Crop;
  years: number[];
  months: number[];
  regions: Record<string, string>;
  legends: Record<Index, { value: number; color: string }[]>;
  sites: Site[];
  note: string;
  summary: Summary[];
};

export function bestShot(shots: Shot[]) {
  return shots.find((s) => s.paired) ?? shots.find((s) => s.date) ?? shots[0];
}
