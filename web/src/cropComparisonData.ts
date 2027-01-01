import type { Crop } from "./harvestData";
import { number, percent } from "./harvestData";
import { scales } from "./wineFusionData";

export const models = {
  frequency: "Fréquence historique",
  weather: "Météo seule",
  logistic: "Logistique enrichie",
  calibrated: "Logistique recalibrée",
  trees: "ExtraTrees",
  boosting: "Gradient Boosting",
};
export const layers = {
  risk: "Risque de baisse",
  gap: "Effet du recalibrage",
  event: "Baisse observée ≥ 10 %",
  change: "Variation du rendement",
  rain_anomaly: "Pluie · mars à mai",
  temp_anomaly: "Température · mars à mai",
  ndvi_anomaly: "NDVI · mai",
  soil_anomaly: "Eau du sol · mai",
};

export const anomalies = {
  rain_anomaly: { unit: "mm", cuts: [-60, -20, 20, 60] },
  temp_anomaly: { unit: "°C", cuts: [-2, -0.5, 0.5, 2] },
  ndvi_anomaly: scales.ndvi_anomaly,
  soil_anomaly: scales.soil_anomaly,
} as const;
export type Model = keyof typeof models;
export type Layer = keyof typeof layers;
export type Anomaly = keyof typeof anomalies;
export type Score = {
  n: number;
  issued: number;
  positives: number;
  calibrated_n: number;
  signal_n: number;
  brier: Record<Model, number | null>;
  mean: Record<Model, number | null>;
};
export type Season = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  probabilities: Record<Model, number> | null;
  features: Record<string, number | null>;
  reason: string | null;
  reference_ha: number | null;
  area_ha: number | null;
  train_n: number;
  last_year: number | null;
  calibrated: boolean;
  calibration_n: number;
  calibration_weight: number | null;
  calibration_reason: string | null;
};
export type Site = {
  code: string;
  name: string;
  region: string;
  seasons: Season[];
};
export type Report = {
  version: string;
  crop: Crop;
  years: number[];
  labels: Record<string, string>;
  sites: Site[];
  summary: Score;
  adjusted: Score;
  without_year: Record<string, Score>;
  annual: Record<string, Score>;
  dated: Score | null;
};

export function reading(row: Season, layer: Layer, model: Model) {
  switch (layer) {
    case "risk":
      return row.probabilities == null ? null : row.probabilities[model] * 100;
    case "gap":
      return row.calibrated && row.probabilities
        ? 100 * (row.probabilities.calibrated - row.probabilities.logistic)
        : null;
    case "event":
      return row.actual;
    case "change":
      return row.change_pct;
    default:
      return row.features[layer] ?? null;
  }
}

export function formatted(value: number | null, layer: Layer) {
  if (value == null) return "—";
  switch (layer) {
    case "risk":
      return number(value, 1) + " %";
    case "gap": {
      const n = Math.round(value * 10) / 10;
      return (n > 0 ? "+" : "") + number(n, 1) + " pt";
    }
    case "event":
      return value ? "Oui" : "Non";
    case "change":
      return percent(value);
    default: {
      const unit = anomalies[layer].unit;
      const n = Number(value.toFixed(unit === "NDVI" ? 3 : 2));
      return (
        (n > 0 ? "+" : "") + number(n, 3) + (unit === "NDVI" ? "" : " " + unit)
      );
    }
  }
}
