import { number } from "./harvestData";
import { months } from "./trainingData";
import type { Panel, Site as CalendarSite } from "./wineCalendarData";

export const models = {
  frequency: "Fréquence",
  logit: "Logistique",
  forest: "Forêt",
  boost: "Boosting",
};
export const modelLabels = {
  frequency: "Fréquence historique",
  logit: "Régression logistique",
  forest: "Forêt aléatoire",
  boost: "Gradient boosting",
};
export type Model = keyof typeof models;
export const modelKeys = Object.keys(models) as Model[];
export const groups: Record<string, string> = {
  temperature: "Température",
  rain: "Pluie",
  frost: "Gel",
  heat: "Chaleur",
  vegetation: "Végétation",
  moisture: "Humidité",
};
export type Forecast = {
  probabilities: Record<Model, number> | null;
  reason: string | null;
  train_n: number;
  last_year: number | null;
  x: Record<string, number>;
  effects: Partial<Record<Model, Record<string, number>>>;
  reference: Record<string, Record<string, number>>;
};
export type Issue = Record<Panel, Forecast> & {
  horizon: number;
  as_of: string;
};
export type Campaign = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  issues: Issue[];
};
export type Site = Omit<CalendarSite, "seasons"> & { seasons: Campaign[] };
export type Decision = {
  threshold: number;
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  unverified_alerts: number;
  precision: number | null;
  recall: number | null;
};
export type Method = {
  brier: number | null;
  auc: number | null;
  within_year_auc: number | null;
  mean_probability: number | null;
  station_brier: number | null;
  gain_vs_frequency: number | null;
  importance: Record<
    string,
    {
      mean_abs: number;
      brier_gain: number;
      gain_min: number | null;
      gain_max: number | null;
    }
  >;
  curve: Decision[];
};
export type Stats = {
  horizon: number | null;
  total: number;
  predicted: number;
  n: number;
  positives: number;
  methods: Record<Model, Method>;
};
type Summary = Record<
  Panel,
  Record<"all" | "common", { dates: Stats[]; season: Stats }>
>;
export type Report = {
  crop: "wine";
  version: string;
  years: number[];
  horizons: number[];
  thresholds: number[];
  sites: Site[];
  summary: Summary;
  annual: Record<string, Summary>;
};
export function verdict(
  p: number | undefined,
  actual: Campaign["actual"],
  threshold: number,
) {
  if (p == null) return "Sans prévision";
  const alert = p >= threshold / 100;
  if (actual == null) return alert ? "Alerte à vérifier" : "Sans alerte";
  if (actual) return alert ? "Baisse repérée" : "Baisse manquée";
  return alert ? "Fausse alerte" : "Pas d’alerte";
}
export const signed = (n: number, digits: number) =>
  (n > 0 ? "+" : "") + number(n, digits);
export function measurements(
  horizon: number,
): Record<string, [string, string, number]> {
  const last = months[horizon - 3];
  return {
    temp_c: ["Température moyenne de " + last, "°C", 1],
    rain_mm: ["Pluie depuis mars", "mm", 1],
    frost_days: ["Jours de gel", "j", 1],
    hot_days: ["Jours à 25 °C ou plus", "j", 1],
    hot_spell: ["Plus longue série chaude", "j", 1],
    ndvi: ["NDVI de " + last, "", 3],
    mean_ndvi: ["NDVI moyen depuis mars", "", 3],
    ndmi: ["NDMI de " + last, "", 3],
    mean_ndmi: ["NDMI moyen depuis mars", "", 3],
  };
}
