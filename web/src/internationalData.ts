export const globalCrops = {
  maize: "Maïs",
  wheat: "Blé",
  rice: "Riz",
  soy: "Soja",
  potato: "Pomme de terre",
};
export type GlobalCrop = keyof typeof globalCrops;
export const models = {
  baseline: "Moyenne locale",
  drift: "Tendance étrangère",
  weather: "Température et pluie",
  specific: "Météo par culture",
  pooled: "Avec le pays cible",
};
export type Method = keyof typeof models;
export const variables = {
  temp_c: "température",
  peak_c: "mois le plus chaud",
  rain_mm: "pluie",
  deficit_mm: "déficit climatique",
};
export type Variable = keyof typeof variables;
type Metrics = { mae: number; bias: number; normalized: number; wins: number };
export type Scores = {
  n: number;
  issued: number;
  countries: number;
  years: number;
  metrics: Partial<Record<Method, Metrics>>;
};
export type Row = {
  iso: string;
  year: number;
  actual: number | null;
  flag: string;
  base: number | null;
  predictions: Record<Method, number> | null;
  reason: string | null;
  as_of: string | null;
  through: string | null;
  cells: number | null;
  coverage: number | null;
  x: Record<Variable, number> | null;
  conditions: Record<Variable, number> | null;
  n?: number;
  countries?: number;
  local_n?: number;
};
type Country = {
  name: string;
  values: (number | null)[];
  mapped: boolean;
  scores: Scores;
  calendar: {
    sow: number | null;
    harvest: number;
    share: number;
    cells: number;
  } | null;
};
type Polygon = [number, number][][];
type Geometry =
  | { type: "Polygon"; coordinates: Polygon }
  | { type: "MultiPolygon"; coordinates: Polygon[] };
export type InternationalData = {
  version: string;
  international_sha256: string;
  crop: GlobalCrop;
  years: number[];
  history: number[];
  countries: Record<string, Country>;
  shapes: Record<string, Geometry>;
  flags: Record<string, string>;
  methods: Method[];
  rows: Row[];
  scores: Scores;
  official: Scores;
  annual: Record<string, Scores>;
  interactions: [Variable, Variable][];
};
export function outline(g: Geometry) {
  const parts = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
  return parts
    .flat()
    .map((ring) => "M" + ring.map(([x, y]) => x + "," + -y).join("L") + "Z")
    .join("");
}
export const layers = {
  actual: "Rendement FAO",
  estimate: "Rendement simulé",
  change: "Écart FAO / moyenne locale",
  error: "Erreur du modèle",
};
export type Layer = keyof typeof layers;
export function measure(row: Row | undefined, method: Method, layer: Layer) {
  if (!row) return null;
  const forecast = row.predictions?.[method] ?? null;
  switch (layer) {
    case "actual":
      return row.actual;
    case "estimate":
      return forecast;
    case "change":
      return row.actual != null && row.base
        ? 100 * (row.actual / row.base - 1)
        : null;
    case "error":
      return forecast != null && row.actual != null
        ? forecast - row.actual
        : null;
  }
}
