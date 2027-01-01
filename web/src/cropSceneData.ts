import { type Crop } from "./harvestData";
import { api } from "./worldData";

export type Parcel = {
  id: string;
  code: string;
  path: string;
  pixels: number;
  total: number;
  ndvi: number | null;
};

export type Scene = {
  year: number;
  date: string | null;
  scene_id: string | null;
  source_url: string | null;
  rpg_url: string;
  clear_pct: number | null;
  ndvi: number | null;
  crop_ndvi: number | null;
  pixels: number;
  total: number;
  eligible: boolean;
  reason: string | null;
  parcels: Parcel[];
};

export type Site = {
  department: string;
  name: string;
  lon: number;
  lat: number;
  scenes: Scene[];
};

export const methods = {
  baseline: "Fréquence historique",
  weather: "Météo seule",
  department: "+ MODIS départemental",
  local: "+ Sentinel-2 sur la zone",
  crop: "+ Sentinel-2 sur la culture",
};
type Score = { brier: number; tp: number; fp: number; fn: number };
export type Comparison = {
  years: number[];
  n: number;
  positives: number;
  scores: Record<keyof typeof methods, Score>;
  rows: {
    year: number;
    department: string;
    actual: number;
    baseline: number;
    weather: number;
    department_ndvi: number;
    local: number;
    crop: number;
  }[];
};
export type Data = {
  version: string;
  crop: Crop;
  crop_label: string;
  crops: Crop[];
  years: number[];
  sites: Site[];
  legend: { value: number; color: string }[];
  backtest: Comparison | null;
  note?: string;
};

export function scenes(token: string, crop: Crop, signal: AbortSignal) {
  return api<Data>(token, "parcel-scenes?crop=" + crop, signal, {}, "atlas");
}

export async function pilotImage(
  token: string,
  path: string,
  signal: AbortSignal,
) {
  const response = await fetch("/v2/" + path, {
    headers: { "X-API-Key": token },
    signal,
  });
  if (
    !response.ok ||
    !response.headers.get("Content-Type")?.startsWith("image/png")
  )
    throw Error("Image Sentinel-2 indisponible.");
  return response.blob();
}

export async function archive(
  token: string,
  data: Pick<Data, "crop" | "version">,
  view:
    | "parcelles"
    | "saison"
    | "alertes"
    | "fiabilite"
    | "signaux"
    | "selection"
    | "calendrier"
    | "cultures"
    | "adate"
    | "printemps"
    | "reseau"
    | "vignes"
    | "echeances"
    | "seuils"
    | "calibration"
    | "voisins"
    | "gel"
    | "stations"
    | "fusion"
    | "reseau-vigne"
    | "comparateur"
    | "multirisque" = "parcelles",
) {
  const endpoint = {
    cultures: "fields",
    adate: "dated",
    printemps: "spring",
    reseau: "coverage",
    vignes: "vineyards",
    echeances: "wine-calendar",
    seuils: "wine-models",
    calibration: "wine-calibration",
    voisins: "wine-local",
    gel: "wine-frost",
    stations: "wine-stations",
    fusion: "wine-fusion",
    "reseau-vigne": "wine-network",
    comparateur: "crop-comparison",
    multirisque: "wine-risks",
  } as const;
  const url =
    view === "parcelles"
      ? "/v2/atlas/parcel-scenes.zip?crop=" + data.crop
      : "/v2/" +
        {
          saison: "season",
          alertes: "alerts",
          fiabilite: "reliability",
          signaux: "signals",
          selection: "selection",
          calendrier: "phenology",
          ...endpoint,
        }[view] +
        "/" +
        data.crop +
        "/export";
  const response = await fetch(url, { headers: { "X-API-Key": token } });
  if (!response.ok)
    throw Error("Téléchargement impossible. Réessaie dans un instant.");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await response.blob());
  a.download =
    "orbitrisk-" +
    (view === "comparateur" ||
    view === "cultures" ||
    view === "adate" ||
    view === "printemps" ||
    view === "reseau" ||
    view === "vignes" ||
    view === "echeances" ||
    view === "seuils" ||
    view === "calibration" ||
    view === "voisins" ||
    view === "gel" ||
    view === "stations" ||
    view === "fusion" ||
    view === "reseau-vigne" ||
    view === "multirisque"
      ? endpoint[view]
      : view) +
    (view === "calibration" ||
    view === "voisins" ||
    view === "gel" ||
    view === "stations" ||
    view === "fusion" ||
    view === "reseau-vigne" ||
    view === "multirisque"
      ? ""
      : "-" + data.crop) +
    "-" +
    data.version.slice(0, 10) +
    ".zip";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
