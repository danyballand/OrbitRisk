import { number, percent, regions } from "./harvestData";
import { type Options } from "./trainingData";

export type Method = "forest" | "linear";
export type Specs = Pick<
  Options,
  "crop" | "features" | "target" | "test_from"
> & {
  holdout: string;
  lag: number;
  dated_only: boolean;
  match_features: boolean;
};
export type Metrics = Record<Method | "baseline", Record<string, number>>;
export type Horizon = {
  month: number;
  available: number;
  scores: Metrics;
  comparisons: Record<
    Method,
    {
      improvement_pct: number | null;
      years_better: number;
      repeated: boolean;
      gain_without_year: Record<string, number>;
    }
  >;
  calibration: Record<
    Method,
    Array<{
      lower: number;
      upper: number;
      n: number;
      mean_prediction: number | null;
      observed_rate: number | null;
      positives: number;
    }>
  >;
  annual: Record<string, Metrics>;
  rows: {
    year: number;
    department: string;
    predictions: Record<Method | "baseline", number>;
    actual: number;
    outside: string[];
    small_area: boolean;
  }[];
};
export type Result = {
  options: Specs;
  crop_label: string;
  yield_unit: string;
  primary_metric: "brier" | "mae";
  version: string;
  counts: { paired: number; published: number; excluded: number };
  years: number[];
  horizons: Horizon[];
  reference: string;
  limitations: string;
  folds: {
    month: number;
    year: number;
    last_year: number | null;
    train_n: number;
    unknown_included: number;
    late: number;
    paired_n: number;
    error: string | null;
  }[];
  calendar: null | {
    label: string;
    name: string;
    records: {
      year: number;
      date: string;
      url: string;
      page: number;
      days: Record<string, number>;
    }[];
  };
};
export function settings(options: Options): Specs {
  const p = new URLSearchParams(location.search);
  const region = p.get("holdout") ?? "all";
  return {
    crop: options.crop,
    features: options.features,
    target: options.target,
    test_from: p.has("test_from") ? options.test_from : 2019,
    holdout: regions.some(([k]) => k === "r" + region) ? region : "all",
    lag: p.get("lag") === "1" ? 1 : 2,
    dated_only: p.get("dated_only") === "true",
    match_features:
      options.features !== "all" && p.get("match_features") === "true",
  };
}
export const asQuery = (s: Specs) =>
  new URLSearchParams(
    Object.entries(s).map(([k, v]) => [k, String(v)]),
  ).toString();
export function showValue(v: number, r: Result, actual = false) {
  if (r.primary_metric === "brier")
    return actual ? (v ? "Oui" : "Non") : number(v * 100, 1) + " %";
  return r.options.target === "yield_ha"
    ? number(v) + " " + r.yield_unit
    : percent(v);
}
