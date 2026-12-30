import type {
  FeatureCollection,
  Feature,
  Polygon,
  MultiPolygon,
  Position,
} from "geojson";
export type Area = Feature<Polygon | MultiPolygon>;
export type Layer = "batiments" | "parcelles";
export type Kind = "gain" | "loss" | "excluded";
export type Mode = "before" | "changes" | "after";
export const dates = ["2020-01-01", "2022-01-01", "2024-01-01", "2025-12-01"];
export const labels = ["Janv. 2020", "Janv. 2022", "Janv. 2024", "Déc. 2025"];
export const cities = [
  {
    name: "Mérignac",
    code: "33281",
    center: [-0.67448, 44.83911] as [number, number],
    zoom: 15.65,
  },
  {
    name: "Saint-Julien-Beychevelle",
    code: "33423",
    center: [-0.74, 45.1444] as [number, number],
    zoom: 17.65,
  },
];
export type City = (typeof cities)[number];
export const number = (n: number, digits = 0) =>
  n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
export const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "");
export type Change = Feature<Polygon, { kind: Kind; area_m2: number }>;
export type Report = FeatureCollection<Polygon, Change["properties"]> & {
  metadata: {
    before_m2: number;
    after_m2: number;
    gain_m2: number;
    loss_m2: number;
    net_m2: number;
    compared_m2: number;
    excluded_m2: number;
    sources: {
      edition: string;
      layer: string;
      source_url: string;
      repaired: number;
    }[];
  };
};
export type Selection = { area: Area; label: string; detail: string };
export function centerOf(f: Area): [number, number] {
  const points = (
    f.geometry.type === "Polygon"
      ? f.geometry.coordinates
      : f.geometry.coordinates.flat()
  ).flat();
  let w = 180,
    e = -180,
    n = -90,
    s = 90;
  for (const [x, y] of points) {
    w = Math.min(x, w);
    e = Math.max(x, e);
    n = Math.max(y, n);
    s = Math.min(y, s);
  }
  return [(w + e) / 2, (s + n) / 2];
}
export const empty: FeatureCollection = {
  type: "FeatureCollection",
  features: [],
};
export function polygon(points: Position[]): Area {
  return {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [[...points, points[0]]] },
  };
}
export const defaultKey = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? "dev-orbitrisk-key"
  : "";
export async function api(
  endpoint: string,
  key: string,
  signal?: AbortSignal,
  body?: object,
) {
  const r = await fetch("/v2/cadastre/" + endpoint, {
    signal,
    headers: { "X-API-Key": key, "Content-Type": "application/json" },
    method: body ? "POST" : "GET",
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    const errors: Record<number, string> = {
      401: "Clé API requise",
      403: "Clé API invalide",
      409: "Couverture commune absente ou incomplète.",
      413: "Zoomez pour afficher les contours.",
      422: "Zone invalide. Vérifiez le tracé du polygone.",
      429: "Limite atteinte. Réessayez dans une minute.",
      503: "Base PostGIS indisponible.",
      504: "Calcul trop long. Réduisez la zone.",
    };
    throw new Error(errors[r.status] || "Échec de la requête cadastrale.");
  }
  return r;
}
