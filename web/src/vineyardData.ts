import type { Index } from "./fieldsData";

export const variables = {
  temp_c: ["Température de mai", "°C"],
  rain_mm: ["Pluie cumulée", "mm"],
  frost_days: ["Jours de gel", "j"],
  hot_days: ["Jours à 25 °C ou plus", "j"],
  hot_spell: ["Plus longue série chaude", "j"],
};
export const methods = {
  frequency: "Fréquence historique",
  raw: "Météo mesurée",
  anomaly: "Écarts locaux",
  both: "Météo et écarts",
  zone: "Avec zone entière",
  vineyard: "Avec vignes de 2018",
};
export type Panel = "weather" | "vineyard";
export type Variable = keyof typeof variables;
type Method = keyof typeof methods;
type Values = Partial<Record<Variable, number>>;
type Indices = Record<Index, number | null>;
type Measurement = Indices & { coverage_pct: number | null };
export type Shot = {
  half: number;
  date: string | null;
  available: string | null;
  url: string | null;
  visible: boolean;
  paired: boolean;
  reason: string | null;
  zone: Measurement;
  vineyard: Measurement;
};
export type Month = {
  month: number;
  count: number;
  zone: Indices;
  vineyard: Indices;
  shots: Shot[];
};
type Slopes = Record<"ndvi_slope" | "ndmi_slope", number | null>;
export type Imagery = {
  pixels: number;
  current_pixels: number;
  intersection_pixels: number;
  months: Month[];
  zone: Slopes;
  vineyard: Slopes;
};
export type Season = {
  year: number;
  as_of: string;
  actual: 0 | 1 | null;
  change_pct: number | null;
  climate: {
    x: Values;
    reference: Values;
    delta: Values;
    years: number[];
    reason: string | null;
  };
  forecasts: Record<
    Panel,
    {
      train_n: number;
      last_year: number | null;
      reason: string | null;
      probabilities: Record<Method, number> | null;
    }
  >;
  imagery: Imagery | null;
};
export type Site = {
  code: string;
  name: string;
  region: string;
  anchor: string;
  station: string;
  station_name: string;
  distance_km: number;
  vineyard: boolean;
  seasons: Season[];
};
type Stats = {
  total: number;
  n: number;
  predicted: number;
  positives: number;
  methods: Record<
    Method,
    {
      brier: number | null;
      tp: number;
      fp: number;
      fn: number;
      gain_vs_frequency: number | null;
      gain_range: [number, number] | null;
    }
  >;
};
export type Report = {
  version: string;
  crop: "wine";
  years: number[];
  legends: Record<Index, { value: number; color: string }[]>;
  sites: Site[];
  summary: Record<Panel, Stats>;
  annual: Record<string, Record<Panel, Stats>>;
};

export function defaultShot(months: Month[]) {
  const candidates = months
    .slice()
    .reverse()
    .flatMap((m) => m.shots.map((s) => ({ month: m.month, ...s })));
  return (
    candidates.find((s) => s.paired) ??
    candidates.find((s) => s.visible) ??
    candidates[0]
  );
}
