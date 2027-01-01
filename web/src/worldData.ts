import type { Model } from "./analogueData";

export type Place = { name: string; lat: number; lon: number };
export type Study = {
  sites: Place[];
  start: number;
  end: number;
  month: number | null;
};
export type Job = {
  id: string;
  state?: "running" | "saving" | "finished" | "cancelled" | "error";
  report?: string;
  step: number;
  total: number;
  detail: string;
  stopping?: boolean;
};
export type Summary = {
  id: string;
  query: Study;
  scenes: number;
  created: string;
};
export type Dataset = {
  csv_data: string;
  count: number;
  model?: Model;
  included: string[];
};
type Weather = { temp: number; rain: number; hot: number; soil: number };
type Scene = {
  date: string;
  item: string;
  image: string;
  coverage: number;
  ndvi: number;
  ndmi: number;
  url: string;
  sha256: string;
};
export type Observation = {
  year: number;
  annual?: Weather;
  monthly?: Weather;
  scene?: Scene;
  scene_error?: string;
};
export type Series = Place & {
  id: string;
  weather_error?: string;
  weather?: { source: string; url: string; sha256: string };
  years: Observation[];
};
export type Report = {
  id: string;
  created: string;
  query: Study;
  sites: Series[];
  annual: Dataset;
  mixed?: Dataset;
};

export const initial: Study = {
  sites: [
    { name: "Bordelais", lat: 44.85, lon: -0.08 },
    { name: "Pays de Dinard", lat: 48.58, lon: -2.08 },
    { name: "Serra Gaúcha", lat: -29.17, lon: -51.52 },
  ],
  start: 2019,
  end: 2023,
  month: 7,
};
export const months = [
  "Année entière",
  "Janvier",
  "Février",
  "Mars",
  "Avril",
  "Mai",
  "Juin",
  "Juillet",
  "Août",
  "Septembre",
  "Octobre",
  "Novembre",
  "Décembre",
];
export const fields = {
  ndvi: ["Végétation · NDVI", ""],
  ndmi: ["Humidité · NDMI", ""],
  temp: ["Température moyenne", "°C"],
  rain: ["Précipitations", "mm"],
  soil: ["Saturation du sol", ""],
  hot: ["Jours ≥ 30 °C", "j"],
};
export type Field = keyof typeof fields;
export function reading(row: Observation, key: Field, mixed: boolean) {
  if (key === "ndvi" || key === "ndmi") return row.scene?.[key];
  return (mixed ? row.monthly : row.annual)?.[key];
}
export function dateLabel(iso: string) {
  return new Date(iso + "T00:00:00Z").toLocaleDateString("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}
export function url(scene: Scene) {
  return "data:image/png;base64," + scene.image;
}
export async function api<T>(
  token: string,
  path: string,
  signal: AbortSignal,
  init: RequestInit = {},
  scope:
    | "world"
    | "atlas"
    | "season"
    | "alerts"
    | "reliability"
    | "signals"
    | "selection"
    | "phenology"
    | "fields"
    | "dated"
    | "spring"
    | "coverage"
    | "vineyards"
    | "wine-calendar"
    | "wine-models"
    | "wine-calibration"
    | "wine-local"
    | "wine-frost"
    | "wine-stations"
    | "wine-fusion"
    | "wine-network"
    | "crop-comparison"
    | "observatory"
    | "wine-risks" = "world",
): Promise<T> {
  const res = await fetch("/v2/" + scope + "/" + path, {
    ...init,
    signal,
    headers: { "X-API-Key": token, "Content-Type": "application/json" },
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    if (typeof data.detail === "string") throw Error(data.detail);
    if (res.status === 429)
      throw Error("Trop de requêtes. Réessayez dans une minute.");
    throw Error(
      data.detail?.[0]?.msg?.replace(/^Value error, /, "") ||
        "Données indisponibles.",
    );
  }
  return res.json();
}
