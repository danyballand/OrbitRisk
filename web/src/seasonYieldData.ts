import type { Crop } from "./harvestData";

export const cohorts = {
  microwave: "Sol + satellite · rétrospectif",
  reserve: "Sol · rétrospectif",
  dated: "Éditions datées · vigne",
};
export const methods = {
  baseline: "Moyenne locale",
  water: "Météo",
  anomaly: "+ Anomalies",
  soil: "+ Réserve du sol",
  satellite: "+ Humidité ESA",
  nonlinear: "Non linéaire",
};
export const layers = {
  change: "Variation estimée",
  estimate: "Rendement estimé",
  actual: "Rendement observé",
  error: "Erreur signée",
  moisture: "Humidité de surface",
  soil: "Écart de réserve du sol",
  rain: "Écart de pluie",
  temperature: "Écart de température",
};
export type Panel = keyof typeof cohorts;
export type Method = keyof typeof methods;
export type Layer = keyof typeof layers;
type Run = {
  reason: string | null;
  history: number[];
  n?: number;
  years?: number[];
  latest?: string;
  predictions: Partial<Record<Method, number>> | null;
};
export type Trial = Record<Panel, Run> & {
  code: string;
  year: number;
  month: number;
  as_of: string;
  actual: number | null;
  climate: {
    x: {
      temp_anomaly_c: number;
      rain_anomaly_mm: number;
      dry_anomaly_days: number;
      frost_anomaly_days: number;
    };
    years: number[];
    available: string;
    through: string;
  } | null;
  ground: {
    soil_mm: number | null;
    soil_anomaly_mm: number | null;
    soil_n: number;
    moisture: number | null;
    moisture_days: number | null;
    moisture_coverage: number | null;
  };
};
type Removal = { omitted: number | string; gain: number } | null;
type Score = {
  n: number;
  issued: number;
  regions: number;
  years: number;
  metrics: Partial<
    Record<
      Method,
      {
        mae: number;
        gain: number;
        bias: number;
        wins: number;
        without_region: Removal;
        without_year: Removal;
      }
    >
  >;
};
export type YieldData = {
  version: string;
  seasons_sha256: string;
  crop: Crop;
  unit: string;
  sites: Record<
    string,
    { name: string; station: string; station_name: string; region: string }
  >;
  years: number[];
  months: number[];
  panels: Record<Panel, Method[]>;
  rows: Trial[];
  summaries: Record<
    Panel,
    Record<number, { all: Score; paired: Score; annual: Record<number, Score> }>
  >;
};

export function valueOf(r: Trial, panel: Panel, method: Method, layer: Layer) {
  const p = r[panel].predictions;
  const v = p?.[method];
  switch (layer) {
    case "change":
      return v != null && p?.baseline ? (v / p.baseline - 1) * 100 : null;
    case "estimate":
      return v ?? null;
    case "actual":
      return r.actual;
    case "error":
      return v != null && r.actual != null ? v - r.actual : null;
    case "moisture":
      return r.ground.moisture == null ? null : 100 * r.ground.moisture;
    case "soil":
      return r.ground.soil_anomaly_mm;
    case "rain":
      return r.climate?.x.rain_anomaly_mm ?? null;
    case "temperature":
      return r.climate?.x.temp_anomaly_c ?? null;
  }
}
