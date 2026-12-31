import type { Crop } from "./harvestData";

export const algorithms = {
  forest: "Forêt aléatoire",
  logit: "Régression logistique",
};

export type Algorithm = keyof typeof algorithms;
export const variants = {
  base: "Météo + MODIS",
  anomaly: "Anomalies MODIS",
  water: "Eau du sol",
  events: "Extrêmes météo",
  full: "Tous les ajouts",
  parcel: "Parcelles Sentinel-2",
};
export type Variant = keyof typeof variants;

type Stats = {
  n: number;
  positives: number;
  tp: number;
  fp: number;
  brier: number;
  gain: number | null;
};

export type Scores = Partial<
  Record<Algorithm, Partial<Record<Variant | "frequency", Stats>>>
>;
export type Summary = {
  month: number;
  scores: Scores;
  annual: Record<string, Scores>;
  regional: Record<string, Scores>;
  without_year: Record<string, Scores>;
};

export type Row = {
  department: string;
  region: string;
  actual: 0 | 1;
  change_pct: number;
  train_n: number;
  last_year: number;
  x: Record<string, number>;
  predictions: Record<Algorithm, Record<Variant, number>>;
  frequency: number;
  lat: number;
  lon: number;
  ndvi_years: string;
  site: string | null;
};

export type Panel = {
  key: "country" | "pilot";
  methods: Variant[];
  fields: Record<Variant, string[]>;
  periods: {
    month: number;
    year: number;
    observed_through: string;
    rows: Row[];
  }[];
  summary: Summary[];
};

export type Report = {
  crop: Crop;
  version: string;
  years: number[];
  months: number[];
  regions: Record<string, string>;
  features: { key: string; label: string; unit: string; group: string }[];
  panels: Panel[];
};

export const impacts = [
  {
    label: "Erreur réduite",
    legend: "Erreur réduite",
    color: "#087868",
    dark: true,
  },
  {
    label: "Erreur identique",
    legend: "Identique",
    color: "#ffedc9",
    dark: false,
  },
  {
    label: "Erreur accrue",
    legend: "Erreur accrue",
    color: "#c14437",
    dark: true,
  },
];

export function compare(
  row: Row,
  algorithm: Algorithm,
  reference: Variant,
  variant: Variant,
) {
  const values = row.predictions[algorithm];
  const base = values[reference];
  const value = values[variant];
  const gain = (base - row.actual) ** 2 - (value - row.actual) ** 2;
  const category = impacts[gain > 0 ? 0 : gain < 0 ? 2 : 1];
  return { base, value, gain, category };
}

const formatter = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 4,
  maximumFractionDigits: 4,
});

export function brier(n?: number | null) {
  return n == null ? "—" : formatter.format(n);
}

export function changeLabel(n?: number | null) {
  if (n == null) return "—";
  if (n !== 0 && Math.abs(n) < 0.00005)
    return n > 0 ? "< +0,0001" : "> −0,0001";
  return (n > 0 ? "+" : "") + brier(n);
}
