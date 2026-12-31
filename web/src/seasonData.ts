import { number } from "./harvestData";
import { months } from "./trainingData";

export const fields = {
  ndvi: "NDVI",
  ndmi: "NDMI",
  deficit_mm: "Déficit",
};
export type Field = keyof typeof fields;
export const statuses = {
  ok: "Retenue",
  cloudy: "Couverture faible",
  sparse: "Trop peu de pixels",
  no_crop: "Culture absente",
  missing: "Indisponible",
};
type Shot = {
  half: 1 | 2;
  date: string | null;
  scene_id: string | null;
  url: string | null;
  pixels: number;
  valid_pixels: number;
  coverage_pct: number | null;
  ndvi: number | null;
  ndmi: number | null;
  status: keyof typeof statuses;
};
export type Month = {
  month: number;
  ndvi: number | null;
  ndmi: number | null;
  count: 0 | 1 | 2;
  baseline_years: number;
  ndvi_delta: number | null;
  ndmi_delta: number | null;
  deficit_mm: number | null;
  deficit_delta_mm: number | null;
  deficit_baseline_years: number;
  shots: Shot[];
};
export type Campaign = { year: number; months: Month[] };
export type Site = {
  code: string;
  name: string;
  latitude: number;
  longitude: number;
  seasons: Campaign[];
};

export const models = {
  baseline: "Fréquence",
  weather: "Météo",
  last: "Dernier NDVI",
  growth: "Série NDVI",
  trajectory: "Série NDVI + NDMI",
};
export type Model = keyof typeof models;
type Score = { brier: number; tp: number; fp: number; fn: number };
type Estimate = Record<Model, number> & {
  year: number;
  department: string;
  actual: number;
  observed_months: number[];
  missing_months: number[];
};
type Contrast = {
  annual: Record<string, number>;
  years_better: number;
  min_without_year: number | null;
  max_without_year: number | null;
};
export type Backtest = {
  years: number[];
  n: number;
  positives: number;
  warning: string;
  horizons: {
    month: number;
    scores: Record<Model | "availability", Score>;
    gain: { last: number; growth: number; trajectory: number };
    comparisons: { weather: Contrast; growth: Contrast };
    folds: {
      year: number;
      train_n: number;
      train_positives: number;
      error: string | null;
    }[];
    rows: Estimate[];
  }[];
};
export type Report = {
  crop: "wheat" | "wine";
  version: string;
  legends: Record<"ndvi" | "ndmi", { color: string; value: number }[]>;
  note: string;
  sites: Site[];
  backtest: Backtest | null;
};

export function delta(m: Month, field: Field) {
  return field === "deficit_mm"
    ? m.deficit_delta_mm
    : m[field === "ndvi" ? "ndvi_delta" : "ndmi_delta"];
}
export function reference(m: Month, field: Field) {
  const value = m[field],
    diff = delta(m, field);
  return value == null || diff == null ? null : value - diff;
}

const three = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
}).format;
export function formatted(value: number | null, signed = false) {
  if (value == null) return "—";
  return (
    (signed && value >= 0.0005 ? "+" : "") +
    three(Math.abs(value) < 0.0005 ? 0 : value)
  );
}
export function reading(m: Month, field: Field, difference: boolean) {
  const value = difference ? delta(m, field) : m[field];
  if (value == null) return "—";
  if (field === "deficit_mm")
    return (
      (difference && value >= 0.5 ? "+" : "") + number(Math.round(value) || 0)
    );
  const short = value.toFixed(2).replace(".", ",");
  return (
    (difference && value >= 0.005 ? "+" : "") +
    (short === "-0,00" ? "0,00" : short)
  );
}

export const shortMonth = (month: number) =>
  months[month - 1] === "juillet" ? "juil." : months[month - 1];
export const titleMonth = (month: number) =>
  months[month - 1][0].toUpperCase() + months[month - 1].slice(1);
