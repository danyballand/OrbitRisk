import type { Index } from "./fieldsData";
import type { Site as VineyardSite, Variable } from "./vineyardData";
import { months } from "./trainingData";
import { number } from "./harvestData";

export type Panel = "weather" | "satellite";
export const models = {
  weather: "Météo",
  vines: "Météo + vignes",
  frequency: "Fréquence",
};
type ByModel<T> = Record<"weather" | "frequency", T> & {
  vines?: T;
};
type Forecast = {
  probabilities: ByModel<number> | null;
  train_n: number;
  last_year: number | null;
  reason: string | null;
};
type Month = Record<Index, number | null> & {
  month: number;
  windows: number;
  shots: number;
  date: string | null;
  position: number | null;
};
export type Imagery = {
  mask_year: number;
  windows: number;
  eligible_windows: number;
  pixels: number;
  parcels: number;
  months: Month[];
};
export type Issue = Record<Panel, Forecast> & {
  horizon: number;
  as_of: string;
  features: Record<Variable, number> | null;
  imagery: Imagery | null;
};
export type Campaign = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  issues: Issue[];
};
export type Site = Omit<VineyardSite, "seasons"> & { seasons: Campaign[] };
type Measure = {
  tp: number;
  fp: number;
  fn: number;
  brier: number | null;
  unverified_alerts: number;
};
type Stats = {
  total: number;
  predicted: number;
  n: number;
  positives: number;
  methods: ByModel<Measure>;
};
type Score = {
  horizon: number;
  all: Stats;
  common: Stats;
  first_tp: number;
  first_fp: number;
};
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  horizons: number[];
  legends: Record<Index, { value: number; color: string }[]>;
  sites: Site[];
  summary: Record<Panel, Score[]>;
  fixed_training: Score[];
  overlap: {
    department: string;
    year: number;
    fixed: { precision: number | null };
    lagged: { precision: number | null };
  }[];
};

export const date = (horizon: number) => "1er " + months[horizon - 1];
export const rate = (n: number | null | undefined) =>
  n == null ? "—" : number(n * 100, 1) + " %";
export const mainModel = (panel: Panel) =>
  panel === "satellite" ? "vines" : "weather";
export const risk = (issue: Issue, panel: Panel) =>
  issue[panel].probabilities?.[mainModel(panel)];

export function verdict(p: number | undefined, actual: Campaign["actual"]) {
  if (p == null) return "Sans prévision";
  if (actual == null) return "Non vérifiable";
  if (actual) return p >= 0.5 ? "Baisse repérée" : "Baisse manquée";
  return p >= 0.5 ? "Fausse alerte" : "Pas d’alerte";
}

export function firstAlert(campaign: Campaign, panel: Panel) {
  const available = campaign.issues.filter((i) => risk(i, panel) != null);
  const first = available.find((i) => risk(i, panel)! >= 0.5);
  if (!available.length) return "Aucune prévision disponible";
  if (first) return "Première alerte le " + date(first.horizon);
  return (
    "Aucune alerte sur " +
    available.length +
    (available.length > 1 ? " prévisions" : " prévision")
  );
}
