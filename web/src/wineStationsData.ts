import type {
  Pair,
  Panel,
  Report as Frost,
  Season as FrostSeason,
} from "./wineFrostData";

export const variants = {
  base: "SYNOP · initiales",
  dense: "SYNOP · enrichies",
  near: "Proximité · initiales",
  combined: "Proximité · enrichies",
} as const;
export type Variant = keyof typeof variants;
export const choices = Object.keys(variants) as Variant[];
export const nearby = (v: Variant) => v === "near" || v === "combined";
export const enhanced = (v: Variant) => v === "combined" || v === "dense";
export const variant = (local: boolean, extra: boolean): Variant =>
  local ? (extra ? "combined" : "near") : extra ? "dense" : "base";

export type Station = {
  id: string;
  name: string;
  distance_km: number;
  frost_dates: string[];
  missing_months: number[];
  minima: Record<string, number> | null;
};
export type Shot = {
  date: string;
  extra: boolean;
  scene_id: string;
  available: string;
  valid_pixels: number;
};
export type Match = Pick<
  Pair,
  "matched" | "coverage_pct" | "frost_dates" | "ndvi" | "ndmi"
> & {
  id: string;
  before: string;
  after: string;
  extra: boolean;
  timely: boolean | null;
};
export type Vineyard = {
  position: number;
  lon: number;
  lat: number;
  synop: Station;
  local: Station | null;
  shots: Shot[];
  pairs: Record<Variant, Match[]>;
  contrasts?: { synop: Contrast[]; local: Contrast[] };
};
type Scores = Omit<Frost["summary"]["dated"], "predicted">;
type Panels<T> = Record<Panel, T | null> & { retrospective: T };
export type Summary = Panels<Scores> & {
  seasons: number;
  windows: number;
  shots: number;
  pairs: number;
  extra_pairs: number;
  matched_seasons: number;
  timely_seasons: number | null;
};
export type Season = Pick<
  FrostSeason,
  "year" | "mask_year" | "actual" | "change_pct"
> & {
  windows: Vineyard[];
  predictions: Record<Variant, Panels<FrostSeason["predictions"]["dated"]>>;
};
export type Site = {
  code: string;
  name: string;
  region: string;
  seasons: Season[];
};
export type Report = Pick<
  Frost,
  "crop" | "years" | "version" | "side" | "legends"
> & {
  summary: Record<Variant, Summary>;
  sites: Site[];
  comparison: {
    locations: number;
    complete: number;
    different: number;
    nearer: number;
    synop_median_km: number | null;
    local_median_km: number | null;
  };
};

export function calendar(year: number) {
  const first = Date.UTC(year, 2, 1);
  return Array.from({ length: 122 }, (_, i) =>
    new Date(first + i * 86400000).toISOString().slice(0, 10),
  );
}
export function freezing(station: Station | null, iso: string) {
  if (!station || station.missing_months.includes(Number(iso.slice(5, 7))))
    return null;
  return station.frost_dates.includes(iso);
}
type Change = { initial: number; enriched: number };
type Contrast = {
  start: string;
  end: string;
  initial: string | null;
  enriched: string | null;
  common: number | null;
  ndvi: Change | null;
  ndmi: Change | null;
};

// A pair can bracket other frosts in addition to the one it was chosen for.
export function matchForDate(site: Vineyard, selection: Variant, iso: string) {
  const events = site.contrasts?.[nearby(selection) ? "local" : "synop"];
  if (!events)
    return site.pairs[selection].find((p) => p.frost_dates.includes(iso));
  const event = events.find((c) => c.start <= iso && iso <= c.end);
  const id = event?.[enhanced(selection) ? "enriched" : "initial"];
  return site.pairs[selection].find((p) => p.id === id);
}

export function episodeStart(site: Vineyard, selection: Variant, match: Match) {
  return (
    site.contrasts?.[nearby(selection) ? "local" : "synop"].find(
      (c) => c[enhanced(selection) ? "enriched" : "initial"] === match.id,
    )?.start ?? match.frost_dates[0]
  );
}
