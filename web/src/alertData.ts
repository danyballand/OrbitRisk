import { number, type Crop } from "./harvestData";

export const methods = {
  raw: "Standard · 50 %",
  balanced: "Pondérée · 50 %",
  calibrated: "Calibrée · 50 %",
  alert: "Calibrée · seuil historique",
};
export type Method = keyof typeof methods;
export const rules = Object.keys(methods) as Method[];

export type Counts = {
  n: number;
  positives: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  recall: number | null;
  precision: number | null;
  fpr: number | null;
};
type Stats = Counts & { f2: number | null; brier: number | null };
export type Scores = Record<Method, Stats>;
export type Summary = {
  month: number;
  years: number[];
  scores: Scores;
  abstentions: number;
  annual: Record<string, Scores>;
  without_year?: Record<string, Scores>;
  early: Counts & { first_tp: number; first_fp: number; no_decisions: number };
};
export type Row = {
  department: string;
  year: number;
  month: number;
  actual: 0 | 1;
  change_pct: number;
  raw: number;
  balanced: number;
  calibrated: number | null;
  threshold: number | null;
  alert: boolean | null;
  paired: boolean;
};
export type Period = {
  year: number;
  month: number;
  observed_through: string;
  train_n: number;
  train_positives: number;
  error?: string | null;
  calibration: {
    status: "ok" | "insufficient" | "abstain";
    reason: string | null;
    years: number[];
    n: number;
    positives: number;
    undated: number;
    threshold: number | null;
    historical: Stats | null;
  };
  scores: Scores;
  rows: Row[];
};
export type Report = {
  crop: Crop;
  version: string;
  years: number[];
  months: number[];
  pilot_codes: string[];
  periods: Period[];
  summary: Summary[];
  pilot?: {
    horizons: {
      month: number;
      abstentions: number;
      scores: Scores & { sentinel: Stats };
    }[];
  } | null;
};

const outcomes = {
  tp: {
    label: "Baisse détectée",
    legend: "Détections",
    color: "#057b69",
    dark: true,
  },
  fn: {
    label: "Baisse manquée",
    legend: "Baisses manquées",
    color: "#bd3855",
    dark: true,
  },
  fp: {
    label: "Fausse alerte",
    legend: "Fausses alertes",
    color: "#ffb655",
    dark: false,
  },
  tn: {
    label: "Sans baisse ni alerte",
    legend: "Sans baisse ni alerte",
    color: "#d4eee6",
    dark: false,
  },
  abstain: {
    label: "Sans décision",
    legend: "Sans décision",
    color: "#ddd5f7",
    dark: false,
  },
};
export const categories = Object.values(outcomes);
export function reading(row: Row, method: Method) {
  const value = method === "alert" ? row.calibrated : row[method];
  const threshold =
    method === "alert" ? row.threshold : value == null ? null : 0.5;
  // Retain the server's decision even at a boundary rounded for display.
  const alert =
    method === "alert" ? row.alert : value == null ? null : value >= 0.5;
  return { value, threshold, ...outcome(row.actual, alert) };
}
export function outcome(actual: 0 | 1, alert: boolean | null) {
  const kind =
    alert == null
      ? "abstain"
      : actual
        ? alert
          ? "tp"
          : "fn"
        : alert
          ? "fp"
          : "tn";
  return { kind, category: outcomes[kind] };
}
export function pct(v: number | null, digits = 1) {
  return v == null ? "—" : number(v * 100, digits) + " %";
}
