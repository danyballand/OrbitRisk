import type { Crop } from "./harvestData";
import {
  algorithms,
  variants,
  type Algorithm,
  type Variant,
} from "./signalData";

export const scopes = {
  all: "Toutes les campagnes",
  year: "Campagne étudiée",
  region: "Région étudiée",
  without: "Autres campagnes",
};
export type Scope = keyof typeof scopes;
export type Candidate = `${Algorithm}.${Variant}`;
export type Decision = {
  region: string;
  status: "issued" | "insufficient" | "weak" | "unconfirmed";
  reason: string;
  candidate: Candidate | null;
  rank_years: number[];
  rank_n: number;
  rank_positives: number;
  undated: number;
  check_year: number | null;
  check_n: number;
  check_brier: number | null;
  check_frequency: number | null;
  ranking: {
    candidate: Candidate;
    brier: number;
    gain: number;
    wins: number;
  }[];
  rank_frequency: number | null;
};
export type Row = {
  department: string;
  region: string;
  actual: 0 | 1;
  change_pct: number;
  frequency: number;
  probability: number | null;
  alert: boolean | null;
  train_n: number;
  last_year: number;
  site: string | null;
};
export type Stats = {
  n: number;
  positives: number;
  issued: number;
  coverage: number | null;
  abstentions: number;
  missed_abstaining: number;
  tp: number;
  fp: number;
  fn: number;
  precision: number | null;
  recall: number | null;
  brier: number | null;
  frequency_brier: number | null;
  combined_brier: number | null;
  overall_frequency: number | null;
  base_brier: number | null;
  unfiltered_brier: number | null;
};
export type Summary = {
  month: number;
  scores: Stats;
  annual: Record<string, Stats>;
  regional: Record<string, Stats>;
  without_year: Record<string, Stats>;
};
export type Period = {
  year: number;
  month: number;
  observed_through: string;
  rows: Row[];
  decisions: Record<string, Decision>;
};
export type Panel = {
  key: "country" | "pilot";
  periods: Period[];
  summary: Summary[];
};
export type Report = {
  crop: Crop;
  version: string;
  years: number[];
  months: number[];
  regions: Record<string, string>;
  panels: Panel[];
  policy: {
    lag: number;
    min_rank_years: number;
    min_rank_n: number;
    min_per_class: number;
    min_check_n: number;
    threshold: number;
  };
};

export const abstention = {
  label: "Abstention",
  legend: "Abstentions",
  color: "#cfc2f3",
  dark: false,
};
const alert = {
  label: "Alerte",
  legend: "Alertes",
  color: "#ab2f45",
  dark: true,
};
const below = {
  label: "Prévision sans alerte",
  legend: "Sans alerte",
  color: "#087868",
  dark: true,
};
export const decisions = [alert, below, abstention];

export function reading(row: Row) {
  return {
    value: row.probability,
    category: row.alert == null ? abstention : row.alert ? alert : below,
  };
}

export function model(candidate: Candidate) {
  const [algorithm, variant] = candidate.split(".") as [Algorithm, Variant];
  const features =
    variant === "base"
      ? variants.base
      : variant === "full" || variant === "parcel"
        ? "Météo, MODIS, anomalies, eau du sol et extrêmes météo" +
          (variant === "parcel" ? " + Sentinel-2" : "")
        : variants.base + " + " + variants[variant];
  return { algorithm, variant, label: algorithms[algorithm], features };
}
