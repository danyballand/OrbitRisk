import { number } from "./harvestData";
import { days } from "./wineFrostData";

export const hazards = {
  frost: {
    label: "Gel",
    color: "#406ac0",
    metric: "frost_days",
    limits: [1, 3, 7, 14],
    threshold: "< 0 °C",
  },
  dry: {
    label: "Sécheresse météo",
    color: "#ba6c0d",
    metric: "dry_spell",
    limits: [4, 8, 14, 21],
    threshold: "< 1 mm",
  },
  heat: {
    label: "Forte chaleur",
    color: "#c33c34",
    metric: "heat_days",
    limits: [1, 3, 7, 14],
    threshold: "≥ 30 °C",
  },
  rain: {
    label: "Fortes pluies",
    color: "#00776e",
    metric: "peak5_mm",
    limits: [10, 25, 50, 100],
    threshold: "≥ 20 mm",
  },
} as const;
export type Hazard = keyof typeof hazards;
export const groups = Object.keys(hazards) as Hazard[];
export const layers = {
  risk: "Risque de baisse du rendement",
  event: "Baisse observée d’au moins 10 %",
  frost: "Jours de gel",
  dry: "Plus longue séquence sèche",
  heat: "Jours à 30 °C ou plus",
  rain: "Maximum de pluie sur cinq jours",
} as const;
export type Layer = keyof typeof layers;
export const models = {
  multi: "Multirisque",
  weather: "Météo de référence",
  frost: "Gel seul",
  frequency: "Fréquence historique",
  no_frost: "Sans gel",
  no_dry: "Sans sécheresse",
  no_heat: "Sans forte chaleur",
  no_rain: "Sans fortes pluies",
};
export type Model = keyof typeof models;
export type Scope = "summary" | "annual" | "common" | "large" | "high_coverage";
export type Scores = {
  n: number;
  issued: number;
  positives: number;
  departments: number;
  station_years: number;
  brier: Record<Model, number | null>;
};
export type Day = {
  date: string;
  tmin_c: number | null;
  tmax_c: number | null;
  rain_mm: number | null;
};
export type Observation = {
  temp_pct: number;
  rain_pct: number;
  through: string;
  rain_through: string;
  series_key: string;
  x: Record<string, number>;
  dates: Record<Hazard, string[]>;
  dry_start: string | null;
  dry_end: string | null;
  rain_start: string | null;
  rain_end: string | null;
};
export type Issue = {
  as_of: string;
  horizon: number;
  available: string | null;
  area_ha: number | null;
  area_year: number | null;
  train_n: number;
  last_year: number | null;
  reason: string | null;
  probabilities: Record<Model, number> | null;
  effects: Record<Hazard, number> | null;
  observed: Observation | null;
};
export type Season = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  issues: Issue[];
};
export type Site = {
  code: string;
  name: string;
  vineyard: boolean;
  station: string;
  station_name: string;
  distance_km: number;
  region: string;
  seasons: Season[];
};
export type Stability = {
  horizon: number;
  scope: "all" | "equal_station_year" | "only" | "except";
  year: number | null;
  n: number;
  station_years: number;
  brier_weather: number | null;
  brier_multi: number | null;
  gain_vs_weather: number | null;
};
export type Report = {
  stability?: Stability[];
  version: string;
  crop: "wine";
  years: number[];
  horizons: number[];
  sites: Site[];
  summary: Record<string, Scores>;
  common: Record<string, Scores>;
  large: Record<string, Scores>;
  high_coverage: Record<string, Scores>;
  annual: Record<string, Record<string, Scores>>;
  series: Record<string, Day[]>;
};

export function value(layer: Layer, season: Season, issue: Issue) {
  if (layer === "event") return season.actual;
  if (layer === "risk")
    return issue.probabilities == null ? null : 100 * issue.probabilities.multi;
  return issue.observed?.x[hazards[layer].metric] ?? null;
}
export function points(v: number | null | undefined) {
  if (v == null) return "—";
  const n = Math.round(1000 * v) / 10;
  return (n > 0 ? "+" : "") + number(n, 1) + " pt";
}
export function reading(day: Day) {
  const val = (v: number | null, unit: string) =>
    v == null ? "indisponible" : number(v, 1) + " " + unit;
  return [
    days(day.date),
    "Min. " + val(day.tmin_c, "°C"),
    "Max. " + val(day.tmax_c, "°C"),
    "Pluie " + val(day.rain_mm, "mm"),
  ].join(" · ");
}
