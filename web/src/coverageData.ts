export const scenarios = {
  pilot: "30 sites · depuis 2018",
  history: "30 sites · depuis 2014",
  wide: "96 sites · depuis 2018",
  full: "96 sites · depuis 2014",
  isolated: "96 sites · stations exclues",
};
export const methods = {
  frequency: "Fréquence historique",
  ...scenarios,
  trajectory: "Trajectoire satellite",
  blend: "Réseau et trajectoire",
};
export const scopes = {
  national: "96 départements",
  pilot: "30 sites pilotes",
  satellite: "Pilotes avec images",
};

export type Scenario = keyof typeof scenarios;
export type Method = keyof typeof methods;
export type Scope = keyof typeof scopes;
export type WeatherMethod = Scenario | "frequency";

type Forecast = {
  train_n: number;
  last_year: number | null;
  reason: string | null;
  probability: number | null;
  frequency: number | null;
};

export type Season = {
  year: number;
  as_of: string;
  actual: 0 | 1 | null;
  change_pct: number | null;
  area_ha: number | null;
  area_year: number | null;
  temp_c: number | null;
  rain_mm: number | null;
  frost_days: number | null;
  hot_days: number | null;
  hot_spell: number | null;
  rain_coverage_pct: number | null;
  reason: string | null;
  forecasts: Record<Scenario, Forecast>;
  trajectory: number | null;
  blend: number | null;
};

export type Site = {
  code: string;
  name: string;
  region: string;
  pilot: boolean;
  anchor: string;
  station: string;
  station_name: string;
  distance_km: number;
  seasons: Season[];
};
type Score = {
  brier: number | null;
  station_brier: number | null;
  tp_station_years: number;
  unverified_alerts: number;
  gain_vs_frequency: number | null;
  gain_range: [number, number] | null;
  tp: number;
  fp: number;
  fn: number;
};
type Stats = {
  n: number;
  station_years: number;
  predicted: number;
  total: number;
  positives: number;
  methods: Record<WeatherMethod, Score> &
    Partial<Record<"trajectory" | "blend", Score>>;
};

export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  sites: Site[];
  summary: Record<Scope, Stats>;
  annual: Record<string, Record<Scope, Stats>>;
};

export function probability(row: Season, method: WeatherMethod) {
  return method === "frequency"
    ? row.forecasts.full.frequency
    : row.forecasts[method].probability;
}
