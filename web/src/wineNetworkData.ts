import type { Report as Fusion, Sentinel } from "./wineFusionData";
import type {
  Site as WeatherSite,
  Season as Harvest,
  Scores,
} from "./wineRisksData";

export const panels = {
  dated: "Sentinel-2 daté",
  retrospective: "Sentinel-2 rétrospectif",
  modis: "MODIS régional",
};
export const groups = {
  all: "Tout le réseau",
  initial: "Sites initiaux",
  new: "Nouveaux sites",
};
export const layers = {
  coverage: "Couverture de mai",
  ndvi: "Végétation · NDVI",
  ndmi: "Humidité du couvert · NDMI",
  ndvi_anomaly: "Écart du NDVI · MODIS",
  growth_anomaly: "Écart de croissance · MODIS",
  gap: "Écart de risque",
  multi: "Risque météo",
  satellite: "Risque météo et satellite",
  event: "Baisse observée d’au moins 10 %",
};
export const modelKeys = ["frequency", "multi", "satellite"] as const;
type Model = (typeof modelKeys)[number];
export type Panel = keyof typeof panels;
export type Scope = keyof typeof groups;
export type Layer = keyof typeof layers;
export type Result = {
  probabilities: Record<Model, number> | null;
  reason: string | null;
  train_n: number;
  last_year: number | null;
  sentinel: Sentinel | null;
};
export type Season = Omit<Harvest, "issues"> & {
  as_of: string;
  panels: Record<Panel, Result>;
  modis: {
    x: Partial<Record<"ndvi" | "ndvi_anomaly" | "growth_anomaly", number>>;
    years: number[];
  } | null;
};
export type Site = Omit<WeatherSite, "seasons"> & {
  group: Exclude<Scope, "all"> | null;
  location: string | null;
  seasons: Season[];
};
export type Score = Omit<Scores, "brier"> & {
  observed: number;
  total: number;
  brier: Record<Model, number | null>;
};
export type Report = Pick<Fusion, "crop" | "version" | "years" | "legends"> & {
  horizon: 7;
  sites: Site[];
  summary: Record<Panel, Record<Scope, Score>>;
  annual: Record<Panel, Record<number, Record<Scope, Score>>>;
  original: Score;
  paired: { n: number; previous: Score; expanded: Score };
  balanced: Record<Panel, Pick<Score, "station_years" | "brier">>;
  stability: {
    panel: Panel;
    year: number;
    n: number;
    gain_vs_multi: number | null;
    gain_vs_frequency: number | null;
  }[];
};

export const coverage = [
  { label: "Initial · observé", color: "#455ca6", dark: true },
  { label: "Nouveau · observé", color: "#008370", dark: true },
  { label: "Initial · sans mesure", color: "#c4c9f1", dark: false },
  { label: "Nouveau · sans mesure", color: "#a7e4d3", dark: false },
  { label: "Hors réseau", color: "#e5ebf3", dark: false },
];
export function supports(layer: Layer, panel: Panel) {
  if (layer === "ndmi") return panel !== "modis";
  if (layer === "ndvi_anomaly" || layer === "growth_anomaly")
    return panel === "modis";
  return true;
}
export function localGap(result: Result) {
  const p = result.probabilities;
  return p ? p.satellite - p.multi : null;
}
export function reading(
  row: Season,
  panel: Panel,
  layer: Layer,
  group: Site["group"],
) {
  const { probabilities: p, sentinel } = row.panels[panel];
  if (!group) return layer === "coverage" ? 4 : null;
  if (layer === "coverage") {
    const observed = panel === "modis" ? row.modis != null : sentinel != null;
    return (group === "new" ? 1 : 0) + (observed ? 0 : 2);
  }
  if (layer === "event") return row.actual;
  if (layer === "ndvi")
    return (
      (panel === "modis" ? row.modis?.x.ndvi : sentinel?.x.s2_ndvi) ?? null
    );
  if (layer === "ndmi") return sentinel?.x.s2_ndmi ?? null;
  if (layer === "ndvi_anomaly" || layer === "growth_anomaly")
    return row.modis?.x[layer] ?? null;
  if (!p) return null;
  return 100 * (layer === "gap" ? p.satellite - p.multi : p[layer]);
}
