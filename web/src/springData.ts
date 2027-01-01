import type { Crop } from "./harvestData";
import type { Index } from "./fieldsData";

export const cohorts = {
  weather: "Météo",
  satellite: "Météo et satellite",
};

export type Cohort = keyof typeof cohorts;
export const models = {
  frequency: "Fréquence historique",
  temp: "Température de mai",
  rain: "Température et pluie",
  frost: "Température et gel",
  heat: "Température et chaleur",
  weather: "Météo complète",
  may: "Température et indices de mai",
  combined: "Météo et indices de mai",
  trajectory: "Météo et trajectoire",
};

export type Model = keyof typeof models;

export const lists: Record<Cohort, Model[]> = {
  weather: ["frequency", "temp", "rain", "frost", "heat", "weather"],
  satellite: ["frequency", "weather", "may", "combined", "trajectory"],
};

type Indices = Record<Index, number | null>;
export type Shot = Indices & {
  half: number;
  date: string | null;
  available: string | null;
  visible: boolean;
  usable: boolean;
  reason: string | null;
  coverage_pct: number | null;
  url: string | null;
};

type Observations = {
  rain_mm: number | null;
  frost_days: number | null;
  hot_days: number | null;
};
export type Month = Indices &
  Observations & {
    month: number;
    temp_c: number | null;
    shots: Shot[];
  };

type Forecast = {
  reason: string | null;
  train_n: number;
  last_year: number | null;
  probabilities: Record<string, number> | null;
};

export type Season = Observations & {
  year: number;
  as_of: string;
  station_name: string;
  distance_km: number;
  available: string | null;
  hot_spell: number | null;
  rain_coverage_pct: number | null;
  rain_complete: boolean;
  ndvi_slope: number | null;
  ndmi_slope: number | null;
  actual: 0 | 1 | null;
  change_pct: number | null;
  forecasts: Record<Cohort, Forecast>;
  months: Month[];
};

type Stats = {
  n: number;
  predicted: number;
  total: number;
  positives: number;
  methods: Record<
    string,
    {
      brier: number | null;
      tp: number;
      fp: number;
      fn: number;
      gain_range?: number[] | null;
      gain_vs_frequency?: number | null;
    }
  >;
};

export type Report = {
  version: string;
  crop: Crop;
  years: number[];
  legends: Record<Index, { value: number; color: string }[]>;
  sites: {
    code: string;
    name: string;
    region: string;
    lon: number;
    lat: number;
    seasons: Season[];
  }[];
  summary: Record<Cohort, Stats>;
  annual: Record<string, Record<Cohort, Stats>>;
  policy: { hot_c: number };
};
