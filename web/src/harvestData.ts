import departments from "./harvestDepartments.json" with { type: "json" };
import { save } from "./analogueData";

export const crops = {
  wine: "Vigne · vins et moûts",
  wheat: "Blé tendre",
  maize: "Maïs grain",
  potato: "Pomme de terre de consommation",
  carrot: "Carotte",
};
export const indicators = {
  yield_ha: "Rendement",
  production: "Production",
  area: "Surface",
};
export type Crop = keyof typeof crops;
export type Indicator = keyof typeof indicators;
export type Values = Record<Indicator, number | null>;
export type Entry = Values & {
  department: string;
  year: number;
  source: string;
};
export type Dataset = {
  crop: Crop;
  label: string;
  publisher: string;
  url: string;
  version: string;
  units: Record<Indicator, string>;
  records: Entry[];
  sources: Record<
    string,
    { url: string; sha256: string; published: string | null; status: string }
  >;
};
export const regions = [
  ...new Map(departments.map((d) => ["r" + d.region, d.regionName])).entries(),
].sort((a, b) => a[1].localeCompare(b[1], "fr"));
export function members(zone: string) {
  return departments.filter((d) => d.code === zone || "r" + d.region === zone);
}
export function place(zone: string) {
  return (
    regions.find(([code]) => code === zone)?.[1] ??
    departments.find((d) => d.code === zone)?.name ??
    ""
  );
}
export const number = (v: number | null, digits = 2) =>
  v == null
    ? "—"
    : v.toLocaleString("fr-FR", { maximumFractionDigits: digits });
export const percent = (v: number | null) =>
  v == null ? "—" : (v > 0 ? "+" : "") + number(v, 1) + " %";

export type Season = Values & {
  year: number;
  covered: string[];
  sources: string[];
  reference: Values;
  delta: Values;
};
const blank = (): Values => ({ area: null, production: null, yield_ha: null });
const measures = Object.keys(indicators) as Indicator[];

// Use one cohort for both totals. Never fill gaps from another department or
// compute a regional yield by averaging the yields of farms of unequal size.
function aggregate(year: number, rows: Entry[], region: boolean): Season {
  const entries = region
    ? rows.filter((r) => r.area != null && r.production != null)
    : rows;
  const covered = entries.map((r) => r.department).sort();
  const values = blank();
  if (entries.length) {
    if (region) {
      values.area = entries.reduce((a, r) => a + r.area!, 0);
      values.production = entries.reduce((a, r) => a + r.production!, 0);
      values.yield_ha =
        values.area > 0 ? values.production / values.area : null;
    } else {
      for (const k of measures) values[k] = entries[0][k];
    }
  }
  return {
    ...values,
    year,
    covered,
    sources: [...new Set(entries.map((r) => r.source))],
    reference: blank(),
    delta: blank(),
  };
}

export function timeline(records: Entry[], years: number[], region: boolean) {
  const byYear = new Map<number, Entry[]>();
  for (const r of records) {
    if (!byYear.has(r.year)) byYear.set(r.year, []);
    byYear.get(r.year)!.push(r);
  }
  const series = years.map((year) =>
    aggregate(year, byYear.get(year) ?? [], region),
  );
  for (const [i, row] of series.entries()) {
    if (i < 5) continue;
    const previous = series.slice(i - 5, i);
    if (
      previous.some(
        (v, j) =>
          v.year !== row.year - 5 + j ||
          v.covered.join() !== row.covered.join(),
      )
    )
      continue;
    for (const k of measures) {
      if (previous.some((r) => r[k] === null)) continue;
      const avg = previous.reduce((a, r) => a + r[k]!, 0) / 5;
      row.reference[k] = avg;
      if (avg > 0 && row[k] != null) row.delta[k] = 100 * (row[k]! / avg - 1);
    }
  }
  return series;
}

export function histories(data: Dataset) {
  const all = data.records.map((r) => r.year),
    start = Math.min(...all),
    last = Math.max(...all);
  const years = Array.from({ length: last - start + 1 }, (_, i) => start + i);
  const entries = new Map<string, Entry[]>();
  for (const r of data.records) {
    if (!entries.has(r.department)) entries.set(r.department, []);
    entries.get(r.department)!.push(r);
  }
  const series: Record<string, Season[]> = {};
  for (const d of departments)
    series[d.code] = timeline(entries.get(d.code) ?? [], years, false);
  for (const [code] of regions)
    series[code] = timeline(
      members(code).flatMap((d) => entries.get(d.code) ?? []),
      years,
      true,
    );
  return { years, series };
}

export function harvestCSV(
  data: Dataset,
  series: Record<string, Season[]>,
  zone?: string,
) {
  const keys = zone ? [zone] : departments.map((d) => d.code);
  const header = [
    "crop",
    "territory_code",
    "territory",
    "harvest_year",
    "covered_departments",
    "expected_departments",
    "area_ha",
    "production",
    "production_unit",
    "yield",
    "yield_unit",
    ...measures.flatMap((k) => [k + "_mean_previous_5", k + "_change_pct"]),
    "publisher",
    "source_file",
    "source_sha256",
    "notice_published",
    "source_status",
    "snapshot_sha256",
  ];
  const rows = keys.flatMap((key) =>
    series[key].map((r) => {
      const sources = r.sources.map((id) => data.sources[id]);
      return [
        data.crop,
        key,
        place(key),
        r.year,
        r.covered.join("|"),
        members(key).length,
        r.area,
        r.production,
        data.units.production,
        r.yield_ha,
        data.units.yield_ha,
        ...measures.flatMap((k) => [r.reference[k], r.delta[k]]),
        data.publisher,
        ...(["url", "sha256", "published", "status"] as const).map((f) =>
          sources.map((s) => s[f]).join("|"),
        ),
        data.version,
      ];
    }),
  );
  const csv = (v: string | number | null) =>
    v == null
      ? ""
      : typeof v === "number"
        ? String(v)
        : '"' + v.replaceAll('"', '""') + '"';
  return [header, ...rows].map((row) => row.map(csv).join(",")).join("\r\n");
}
export function exportHarvest(
  data: Dataset,
  series: Record<string, Season[]>,
  zone?: string,
) {
  save(
    harvestCSV(data, series, zone),
    "orbitrisk-" + data.crop + "-" + (zone ?? "departements") + ".csv",
  );
}
