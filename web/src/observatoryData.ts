import type { InternationalData } from "./internationalData";
import type { YieldData } from "./seasonYieldData";
import type { PreharvestData } from "./preharvestData";
import type { Land } from "./landData";
import type { ReactNode } from "react";
import { type Crop } from "./harvestData";
import { models } from "./cropComparisonData";
import type { Earth } from "./earthShiftData";

export const tabs = {
  climat: "Climat mondial",
  territoires: "Territoires",
  potentiel: "Potentiel",
  parcelles: "Suivi parcellaire",
  avant: "Avant récolte",
  rendements: "Rendements",
  monde: "International",
  fiabilite: "Fiabilité des prévisions",
};
export type Tab = keyof typeof tabs;
export const climateProfiles = ["pinot", "wine", "potato", "carrot"] as const;
export type Profile = (typeof climateProfiles)[number];
export type ClimateRow = {
  score: number;
  score50: number;
  score90: number;
  temp: number;
  rain: number;
  hot: number;
  soil: number;
};
export type ClimateSite = {
  id: string;
  name: string;
  country: string;
  lon: number;
  lat: number;
  profiles: Record<
    Profile,
    {
      baseline: ClimateRow;
      recent: ClimateRow;
      change: ClimateRow;
      annual: (ClimateRow & { year: number })[];
    }
  >;
};
export type Climate = {
  version: string;
  source: string;
  years: number[];
  baseline: [number, number];
  recent: [number, number];
  profiles: Record<
    Profile,
    {
      title: string;
      season: "long" | "short";
      low: number;
      high: number;
      dry: number;
      wet: number;
      weight: number;
    }
  >;
  sites: ClimateSite[];
};
export const methods = { ...models, adaptive: "Sélection sur le passé" };
export type Method = keyof typeof methods;
export const statusLabels = {
  reference: "Référence",
  behind: "Aucun gain",
  fragile: "Gain fragile",
  stable: "Gain maintenu dans les tests",
};
type ModelSummary = {
  brier: number;
  gain: number;
  low: number;
  high: number;
  mean: number;
  bias: number;
  wins: number;
  year_min: number;
  year_max: number;
  region_min: number;
  region_max: number;
  status: keyof typeof statusLabels;
};
type Values = Record<Method, number>;
type Panel = {
  resamples: number;
  exclusions: {
    dimension: "year" | "region";
    omitted: number | string;
    gain: Values;
  }[];
  years: number[];
  n: number;
  issued: number;
  positives: number;
  regions: number;
  calibrated_n: number;
  signal_n: number;
  models: Record<Method, ModelSummary>;
  annual: {
    year: number;
    n: number;
    positives: number;
    chosen: Method;
    history: number[];
    reason: string;
    brier: Values;
    mean: Values;
    gain: Values;
  }[];
};
export type Reliability = {
  version: string;
  crop: Crop;
  panels: { retrospective: Panel; dated?: Panel };
};
export const statuses = {
  drop: "Recul du NDVI",
  rise: "Hausse du NDVI",
  stable: "Variation faible",
  rotation: "Changement de culture",
  unknown: "Culture incertaine",
  unavailable: "Images non comparables",
  initial: "Première année",
};
export type Status = keyof typeof statuses;
export type Season = {
  year: number;
  date: string;
  ndvi: number | null;
  pixels: number;
  dominant: Crop | null;
  dominant_pct: number | null;
  share_pct: number;
  previous: string | null;
  day_gap: number | null;
  common: number;
  before: number | null;
  after: number | null;
  delta: number | null;
  status: Status;
  reason: string | null;
};
export type Parcel = {
  id: string;
  code: string;
  path: string;
  total: number;
  seasons: Season[];
};
type Stats = Record<Status | "total", number>;
export type Parcels = {
  version: string;
  crop: Crop;
  years: number[];
  sites: {
    department: string;
    name: string;
    lon: number;
    lat: number;
    parcels: Parcel[];
  }[];
  summary: Stats;
  annual: Record<string, Stats>;
  legend: { value: number; color: string }[];
};

export type Study =
  | InternationalData
  | Climate
  | Earth
  | Land
  | YieldData
  | PreharvestData
  | Reliability
  | Parcels;
export type Offline = {
  reports: Record<string, Study>;
  images: Record<string, string>;
  archives: Record<string, string>;
};
export type Props<T> = {
  data: T;
  query: Query;
  update: (args: Query) => void;
  controls: ReactNode;
  download: ReactNode;
};
export type Query = Record<string, string>;
export function keyOf<T extends string>(
  keys: readonly T[],
  value: string,
  fallback: T,
): T {
  return keys.find((k) => k === value) ?? fallback;
}
export function lookup<T>(
  rows: T[],
  key: (r: T) => string | number,
  value: string,
  otherwise = rows[0],
) {
  return rows.find((r) => String(key(r)) === value) ?? otherwise;
}
export function sign(x: number | null, digits = 1) {
  if (x == null) return "—";
  const n = Number(x.toFixed(digits));
  return (
    (n > 0 ? "+" : "") +
    (n || 0).toLocaleString("fr-FR", { maximumFractionDigits: digits })
  );
}
