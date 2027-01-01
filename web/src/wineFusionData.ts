import type { Index } from "./fieldsData";
import type {
  Site as WeatherSite,
  Season as Harvest,
  Scores,
} from "./wineRisksData";

export const panels = {
  regional: "Sol et MODIS",
  dated: "Sentinel-2 daté",
  combined: "Toutes les sources",
};
export const methods = {
  multi: "Multirisque",
  soil: "+ Sol",
  vegetation: "+ MODIS",
  sentinel: "+ Sentinel-2",
  environment: "+ Sol et MODIS",
  fusion: "+ Sol, MODIS et Sentinel-2",
};
export const layers = {
  gap: "Écart de risque",
  risk: "Risque avec les ajouts",
  multi: "Risque multirisque",
  event: "Baisse observée d’au moins 10 %",
  soil_mm: "Eau du sol · TerraClimate",
  root_pct: "Saturation racinaire · NASA POWER",
  ndvi: "Végétation · MODIS",
  soil_anomaly: "Écart du stock d’eau",
  root_anomaly: "Écart de saturation racinaire",
  ndvi_anomaly: "Écart du NDVI · MODIS",
  growth_anomaly: "Écart de croissance · MODIS",
  s2_ndvi: "Végétation · Sentinel-2",
  s2_ndmi: "Humidité du couvert · Sentinel-2",
};
export const scales = {
  soil_mm: { unit: "mm", cuts: [50, 100, 150, 200] },
  root_pct: { unit: "%", cuts: [20, 40, 60, 80] },
  ndvi: { unit: "NDVI", cuts: [0.2, 0.4, 0.6, 0.8] },
  soil_anomaly: { unit: "mm", cuts: [-30, -10, 10, 30] },
  root_anomaly: { unit: "pt", cuts: [-10, -3, 3, 10] },
  ndvi_anomaly: { unit: "NDVI", cuts: [-0.05, -0.01, 0.01, 0.05] },
  growth_anomaly: { unit: "NDVI", cuts: [-0.05, -0.01, 0.01, 0.05] },
  s2_ndvi: { unit: "NDVI", cuts: [0.2, 0.4, 0.6, 0.8] },
  s2_ndmi: { unit: "NDMI", cuts: [-0.2, 0, 0.2, 0.4] },
} as const;
export type Layer = keyof typeof layers;
export type Panel = keyof typeof panels;
export type Method = keyof typeof methods;
export type Scope = "summary" | "annual" | "common";
type Model = Method | "frequency";
export type Score = Omit<Scores, "brier"> & {
  brier: Record<Model, number | null>;
};
export type Sentinel = {
  x: { s2_ndvi: number; s2_ndmi: number };
  dates: string[];
  available: string;
  windows: number;
  mask_year: number;
  preview: {
    date: string;
    available: string;
    coverage_pct: number;
    valid_pixels: number;
    ndvi: number;
    ndmi: number;
    scene_id: string;
  };
};
type Environment = {
  x: Partial<
    Record<
      | "soil_mm"
      | "soil_anomaly"
      | "root_pct"
      | "root_anomaly"
      | "ndvi"
      | "ndvi_anomaly"
      | "growth_anomaly",
      number | null
    >
  >;
  years: number[];
};
export type Result = {
  probabilities: Record<Model, number> | null;
  reason: string | null;
  train_n: number;
  last_year: number | null;
  sentinel: Sentinel | null;
};
export type Issue = {
  horizon: number;
  as_of: string;
  weather_available: string | null;
  environment: Environment;
  panels: Record<Panel, Result>;
};
export type Season = Omit<Harvest, "issues"> & { issues: Issue[] };
export type Site = Omit<WeatherSite, "seasons"> & { seasons: Season[] };
type Summary = Record<number, Score>;
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  horizons: number[];
  models: Record<Panel, Partial<Record<Model, string[]>>>;
  legends: Record<Index, { value: number; color: string }[]>;
  summary: Record<Panel, Summary>;
  common: Record<Panel, Summary>;
  annual: Record<Panel, Record<number, Summary>>;
  sites: Site[];
  stability: {
    panel: Panel;
    horizon: number;
    model: Model;
    except_year: number | null;
    n: number;
    gain_vs_multi: number | null;
  }[];
};

export const defaultMethod = {
  regional: "environment",
  dated: "sentinel",
  combined: "fusion",
} as const;

export function gap(result: Result, method: Method) {
  const p = result.probabilities;
  return p ? p[method] - p.multi : null;
}

export function inPanel(layer: Layer, panel: Panel) {
  if (layer === "s2_ndvi" || layer === "s2_ndmi") return panel !== "regional";
  if (Object.hasOwn(scales, layer)) return panel !== "dated";
  return true;
}

export function mapValue(
  row: Season,
  month: number,
  panel: Panel,
  method: Method,
  layer: Layer,
) {
  if (layer === "event") return row.actual;
  if (!inPanel(layer, panel)) return null;
  const issue = row.issues.find((i) => i.horizon === month)!;
  const result = issue.panels[panel];
  if (layer === "s2_ndvi" || layer === "s2_ndmi")
    return result.sentinel?.x[layer] ?? null;
  if (layer !== "multi" && layer !== "risk" && layer !== "gap")
    return issue.environment.x[layer] ?? null;
  if (!result.probabilities) return null;
  if (layer === "gap") return 100 * gap(result, method)!;
  return 100 * result.probabilities[layer === "risk" ? method : "multi"];
}
