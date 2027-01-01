import { signed, type Site as WineSite } from "./wineModelsData";

export const labels = {
  frequency: "Fréquence",
  raw: "Brute",
  calibrated: "Corrigée",
  network: "Réseau",
  blended: "Mixte",
};
export type Model = keyof typeof labels;

export type Issue = Record<Model, number | null> & {
  as_of: string;
  horizon: number;
  weight: number | null;
  offset: number | null;
  history_n: number;
  history_years: number[];
  history_available: string | null;
  network_n: number;
  reason: string | null;
};
export type Campaign = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  issues: Issue[];
};
export type Site = Pick<
  WineSite,
  "code" | "name" | "region" | "station_name"
> & {
  seasons: Campaign[];
};
export type Method = {
  mean_probability: number | null;
  brier: number | null;
  bias: number | null;
  level_error: number | null;
  local_error: number | null;
  within_year_auc: number | null;
  tp_50: number | null;
  fp_50: number | null;
  station_brier: number | null;
  bins: {
    low: number;
    high: number;
    n: number;
    mean_probability: number | null;
    observed: number | null;
  }[];
};
export type Stats = {
  horizon: number;
  total: number;
  issued: number;
  predicted: number;
  n: number;
  positives: number;
  observed: number | null;
  methods: Record<Model, Method>;
};
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  horizons: number[];
  models: Model[];
  sites: Site[];
  summary: Stats[];
  annual: Record<string, Stats[]>;
};

export const points = (v: number | null) =>
  v == null ? "—" : signed(Math.abs(v) < 0.0005 ? 0 : v * 100, 1) + " pt";
