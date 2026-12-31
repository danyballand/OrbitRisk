import { crops, number, percent, type Crop } from "./harvestData";

export const targets = {
  yield_ha: "Rendement",
  change_pct: "Écart à la moyenne",
  drop_10: "Baisse d’au moins 10 %",
};
export const packs = {
  all: "Toutes les variables",
  weather: "Météo seule",
  satellite: "Météo et végétation",
  site: "Météo, sol et relief",
};
export const groups = {
  weather: "Météo",
  ndvi: "Végétation · satellite",
  soil: "Sol · 0 à 5 cm",
  terrain: "Relief",
};
export const splits = {
  train: "Apprentissage",
  validation: "Validation",
  test: "Test",
  excluded: "Écartées",
};
export const months = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
];
export type Options = {
  crop: Crop;
  as_of: number;
  target: keyof typeof targets;
  features: keyof typeof packs;
  test_from: number;
};
export type Group = keyof typeof groups;
export type Row = {
  id: string;
  department: string;
  year: number;
  as_of: string;
  observed_through: string;
  eligible: boolean;
  split: "train" | "validation" | "test";
  reasons: string[];
  coverage: Partial<Record<Group, number | null>>;
  x: Record<string, number | null>;
  y: number | null;
  outcomes: Record<
    "yield_ha" | "area" | "reference" | "change_pct",
    number | null
  >;
  small_area: boolean;
  harvest_source: string;
};
export type Dataset = {
  options: Options;
  version: string;
  years: number[];
  counts: Record<keyof typeof splits | "total" | "eligible", number>;
  features: { key: string; label: string; unit: string; group: Group }[];
  reasons: Record<string, number>;
  reason_labels: Record<string, string>;
  sources: Partial<
    Record<
      Group | "boundaries",
      { source: string; url: string; method?: string; attribution?: string }
    >
  > & { harvest: Record<string, { url: string }> };
  limitations: string;
  diagnostics: { small_areas: number; late_notices_before_test_split: number };
  yield_unit: string;
  rows: Row[];
};

export function defaults(): Options {
  const params = new URLSearchParams(location.search);
  function param<T extends string>(
    name: string,
    choices: Record<T, string>,
    fallback: T,
  ) {
    const value = params.get(name);
    return value && Object.hasOwn(choices, value) ? (value as T) : fallback;
  }
  function within(name: string, min: number, max: number, fallback: number) {
    const value = Number(params.get(name));
    return Number.isInteger(value) && value >= min && value <= max
      ? value
      : fallback;
  }
  return {
    crop: param("crop", crops, "wine"),
    target: param("target", targets, "yield_ha"),
    features: param("features", packs, "all"),
    as_of: within("as_of", 4, 8, 7),
    test_from: within("test_from", 2019, 2025, 2023),
  };
}
export function displayTarget(data: Dataset, row?: Row) {
  if (row?.y == null) return "—";
  if (data.options.target === "drop_10") return row.y ? "1 · Oui" : "0 · Non";
  return data.options.target === "change_pct"
    ? percent(row.y)
    : number(row.y) + " " + data.yield_unit;
}

export type Selection = {
  code: string;
  picked: number;
  select: (code: string) => void;
  choose: (year: number) => void;
};

export async function download(
  token: string,
  query: string,
  data: { options: Pick<Options, "crop" | "target">; version: string },
  scope: "forecast" | "training" | "backtest" = "training",
) {
  const response = await fetch("/v2/atlas/" + scope + ".zip?" + query, {
    headers: { "X-API-Key": token },
  });
  if (!response.ok)
    throw Error("Téléchargement impossible. Réessaie dans un instant.");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await response.blob());
  a.download =
    (scope === "forecast"
      ? "orbitrisk-modeles-"
      : scope === "backtest"
        ? "orbitrisk-backtest-"
        : "orbitrisk-") +
    data.options.crop +
    "-" +
    data.options.target +
    "-" +
    data.version.slice(0, 10) +
    ".zip";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
