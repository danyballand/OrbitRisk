import type { Crop } from "./harvestData";

export const methods = {
  base: "Météo + MODIS",
  calendar: "Calendrier météo",
  trajectory: "Calendrier + MODIS",
  blend: "Modèle mixte",
};
export type Method = keyof typeof methods;
export const descriptions = {
  base: "Météo depuis janvier et derniers indices de végétation.",
  calendar: "Météo et état hydrique selon la fenêtre de la culture.",
  trajectory: "Calendrier météo et évolution mensuelle de la végétation.",
  blend: "25 % du score Calendrier + MODIS et 75 % de la fréquence historique.",
};
export type Point = {
  month: number;
  ndvi: number | null;
  normal: number | null;
  years: number;
  active: boolean;
};
export type Row = {
  department: string;
  region: string;
  actual: 0 | 1;
  change_pct: number;
  frequency: number;
  train_n: number;
  last_year: number;
  series: Point[];
  x: {
    heat: number | null;
    heat_anomaly: number | null;
    water_anomaly: number | null;
    rain_anomaly: number | null;
  };
  predictions: Record<Method, number>;
  selected: Record<Method, boolean>;
};
export type Period = {
  year: number;
  month: number;
  observed_through: string;
  rows: Row[];
  budget: number;
};
type Stats = {
  n: number;
  positives: number;
  frequency_brier: number | null;
  methods: Record<
    Method,
    {
      brier: number | null;
      tp: number;
      fp: number;
      fn: number;
      precision: number | null;
      recall: number | null;
      selected: number;
      expected: number;
    }
  >;
};
export type Summary = {
  month: number;
  scores: Stats;
  annual: Record<string, Stats>;
  regional: Record<string, Stats>;
  recent: Stats;
};
export type Report = {
  version: string;
  crop: Crop;
  years: number[];
  months: number[];
  regions: Record<string, string>;
  calendar: { start: number; label: string; base_c: number };
  periods: Period[];
  summary: Summary[];
};
