import { number } from "./harvestData";
import { months } from "./trainingData";
import type { Site as WineSite } from "./wineModelsData";

export const panels = {
  dated: "Météo datée",
  extended: "Sol et satellite",
};
export const labels = {
  raw: "Météo brute",
  anomaly: "Écarts météo",
  frost: "Gel",
  local: "Météo locale",
  soil: "Eau du sol",
  vegetation: "Végétation",
  combined: "Ensemble",
};
export const descriptions = {
  raw: "Température, pluie, jours de gel, jours chauds et plus longue série chaude.",
  anomaly:
    "Météo brute et écarts de température, de pluie et de chaleur aux printemps précédents.",
  frost:
    "Météo brute, écart des jours de gel, gel depuis avril, durée de la plus longue série et date du dernier gel.",
  local: "Météo brute, écarts locaux et épisodes de gel.",
  soil: "Météo locale, réserve d’eau du sol et saturation racinaire, avec leurs écarts.",
  vegetation:
    "Météo locale et écarts de végétation MODIS, en niveau et en évolution mensuelle.",
  combined: "Météo locale, eau du sol et écarts de végétation MODIS.",
};
export type Model = keyof typeof labels;
export type Panel = keyof typeof panels;
type Forecast = {
  train_n: number;
  last_year: number | null;
  probabilities: Partial<Record<Model, number>> | null;
  reason: string | null;
};
export type Issue = Record<Panel, Forecast> & {
  as_of: string;
  horizon: number;
  available: string | null;
  years: number[];
  frost_dates: string[];
  ndvi_years: number[];
  x: Record<string, number | null | undefined>;
};
export type Season = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
  issues: Issue[];
};
type Neighbor = { code: string; km: number; same_station: boolean };
type Site = Pick<
  WineSite,
  "code" | "name" | "station" | "station_name" | "region"
> & {
  seasons: Season[];
  neighbors: Neighbor[];
};
type Method = {
  brier: number | null;
  within_year_auc: number | null;
  near_auc: number | null;
  wins: number;
  losses: number;
  ties: number;
  gain_vs_raw: number | null;
  mean_probability: number | null;
};
type Stats = {
  horizon: number;
  total: number;
  predicted: number;
  n: number;
  positives: number;
  pairs: number;
  same_station: number;
  same_outcome: number;
  departments: number;
  methods: Record<Model, Method>;
};
type Summary = Record<Panel, Stats[]>;
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  horizons: number[];
  radius_km: number;
  models: Record<Panel, Model[]>;
  sites: Site[];
  summary: Summary;
  annual: Record<string, Summary>;
};

export function assessment(
  site: Site,
  year: number,
  horizon: number,
  panel: Panel,
  model: Model,
) {
  const season = site.seasons.find((r) => r.year === year)!;
  const issue = season.issues.find((i) => i.horizon === horizon)!;
  const risk = issue[panel].probabilities?.[model];
  return { site, season, issue, risk };
}
export type Assessment = ReturnType<typeof assessment>;
export function verdict(a: Assessment, b: Assessment) {
  if (a.site.station === b.site.station) return "Même station météo";
  if (a.risk == null || b.risk == null) return "Prévision manquante";
  if (a.season.actual == null || b.season.actual == null)
    return "Résultat inconnu";
  if (a.season.actual === b.season.actual)
    return a.season.actual
      ? "Deux baisses d’au moins 10 %"
      : "Aucune baisse d’au moins 10 %";
  if (Math.abs(a.risk - b.risk) <= 1e-12) return "Égalité";
  return a.risk > b.risk === (a.season.actual === 1)
    ? "Classement correct"
    : "Classement inversé";
}
export const ranked = (v: ReturnType<typeof verdict>) =>
  v === "Classement correct" || v === "Classement inversé" || v === "Égalité";

export function indicators(horizon: number, panel: Panel) {
  type Item = {
    key: string;
    label: string;
    unit: string;
    precision?: number;
    delta?: string;
    deltaUnit?: string;
  };
  const items: Item[] = [
    {
      key: "temp_c",
      label: "Température de " + months[horizon - 3],
      unit: "°C",
      delta: "delta_temp_c",
    },
    {
      key: "rain_mm",
      label: "Pluie cumulée",
      unit: "mm",
      delta: "delta_rain_mm",
    },
    {
      key: "hot_days",
      label: "Jours à 25 °C ou plus",
      unit: "j",
      delta: "delta_hot_days",
    },
    {
      key: "hot_spell",
      label: "Série chaude maximale",
      unit: "j",
      delta: "delta_hot_spell",
    },
    {
      key: "frost_days",
      label: "Jours de gel",
      unit: "j",
      delta: "delta_frost_days",
    },
    { key: "frost_spell", label: "Série de gel maximale", unit: "j" },
    { key: "last_frost", label: "Dernier gel", unit: "" },
  ];
  if (horizon > 5)
    items.push({ key: "late_frost", label: "Gel depuis avril", unit: "j" });
  if (panel === "extended") {
    items.push(
      {
        key: "soil_mm",
        label: "Réserve d’eau du sol",
        unit: "mm",
        delta: "soil_anomaly",
      },
      {
        key: "root_pct",
        label: "Saturation racinaire",
        unit: "%",
        delta: "root_anomaly",
        deltaUnit: "pt",
      },
      {
        key: "ndvi",
        label: "Végétation (NDVI)",
        unit: "",
        precision: 3,
        delta: "ndvi_anomaly",
      },
      {
        key: "growth_anomaly",
        label: "Écart de croissance du NDVI",
        unit: "",
        precision: 3,
      },
    );
  }
  return items;
}
export function reading(
  issue: Issue,
  item: ReturnType<typeof indicators>[number],
  delta = false,
) {
  const x = issue.x[delta && item.delta ? item.delta : item.key];
  if (x == null) return "—";
  if (item.key === "last_frost") {
    const last = issue.frost_dates.at(-1);
    if (!last) return x === 0 ? "Aucun" : "—";
    return Number(last.slice(8)) + " " + months[Number(last.slice(5, 7)) - 1];
  }
  const unit = delta ? (item.deltaUnit ?? item.unit) : item.unit;
  return (
    ((delta || item.key === "growth_anomaly") && x > 0 ? "+" : "") +
    number(x, item.precision ?? 1) +
    (unit ? " " + unit : "")
  );
}
