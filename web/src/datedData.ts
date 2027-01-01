import type { Crop } from "./harvestData";
import type { Index } from "./fieldsData";

export type Zone = { lat: number; lon: number; dx: number; dy: number };
type Window = {
  ndvi: number | null;
  ndmi: number | null;
  coverage_pct: number | null;
  status: string;
};
export type Shot = {
  half: 1 | 2;
  date: string | null;
  available: string | null;
  url: string | null;
  scene_id: string | null;
  visible: boolean;
  paired: boolean;
  reason: string | null;
  windows: Window[];
};
type Indicators = {
  ndvi: number;
  ndmi: number;
  ndvi_delta: number;
  ndmi_delta: number;
  alert: boolean;
};
export type Season = {
  year: number;
  as_of: string;
  shots: Shot[];
  weather: {
    temp_c: number | null;
    station: string;
    station_name: string;
    distance_km: number;
    available: string | null;
    url: string;
  };
  history: number[];
  reason: string | null;
  signal: {
    temp_delta: number;
    hot: boolean;
    single: Indicators;
    multi: Indicators;
  } | null;
  actual: 0 | 1 | null;
  change_pct: number | null;
  model_reason: string | null;
  model: {
    train_n: number;
    p_single: number;
    p_multi: number;
    p_frequency: number;
    last_year: number;
  } | null;
};
export type Site = {
  code: string;
  name: string;
  region: string;
  zones: Zone[];
  seasons: Season[];
};
export const methods = {
  hot: "Météo seule",
  single: "+ 1 zone",
  multi: "+ 3 zones",
};
export type Method = keyof typeof methods;
export type Stats = {
  n: number;
  positives: number;
  eligible: number;
  total: number;
  methods: Record<Method, { tp: number; fp: number; fn: number }>;
  model_n: number;
  brier: Record<"single" | "multi" | "frequency", number | null>;
};
export type Report = {
  version: string;
  crop: Crop;
  years: number[];
  legends: Record<Index, { value: number; color: string }[]>;
  sites: Site[];
  summary: Stats;
  annual: Record<string, Stats>;
  policy: {
    min_clear: number;
    min_history: number;
    hot_c: number;
    decline: number;
  };
};
