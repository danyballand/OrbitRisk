import type { Area } from "./data";
import { save } from "./analogueData";
import type { Feature, Polygon, MultiPolygon } from "geojson";
export type Study = {
  name: string;
  zone: Area;
  start: number;
  end: number;
  land: boolean;
};
export type Summary = {
  id: string;
  name: string;
  start: number;
  end: number;
  created: string;
  count: number;
  land: boolean;
};
export type Cell = Feature<
  Polygon | MultiPolygon,
  {
    id: number;
    code: string;
    km2: number;
    lat: number;
    lon: number;
    coverage?: number | null;
    samples?: number;
  }
>;
type Source = { source: string; url: string };
export type Report = {
  query: Study;
  cells: Cell[];
  years: number[];
  landYears: number[];
  km2: number;
  weather: Source;
  land: Source | null;
  layers: Record<string, (number | null)[][]>;
  warnings: string[];
};
export type Profile = {
  title: string;
  season: "long" | "short";
  low: number;
  high: number;
  dry: number;
  wet: number;
  weight: number;
  eco: number;
};
export const profiles: Profile[] = [
  {
    title: "Vigne · pinot noir",
    season: "long",
    low: 14,
    high: 16,
    dry: 700,
    wet: 850,
    weight: 70,
    eco: 2160,
  },
  {
    title: "Vigne · plage large",
    season: "long",
    low: 13,
    high: 21,
    dry: 700,
    wet: 850,
    weight: 70,
    eco: 2160,
  },
  {
    title: "Pomme de terre",
    season: "short",
    low: 15,
    high: 20,
    dry: 500,
    wet: 800,
    weight: 70,
    eco: 1971,
  },
  {
    title: "Carotte",
    season: "short",
    low: 15,
    high: 24,
    dry: 600,
    wet: 1200,
    weight: 70,
    eco: 871,
  },
];
export const metrics = {
  score: {
    name: "Compatibilité climatique",
    unit: "pts",
    middle: 2,
    cuts: [25, 45, 60, 70, 80, 90],
  },
  temp: {
    name: "Température de saison",
    unit: "°C",
    middle: 0.25,
    cuts: [10, 13, 15, 16, 17, 19],
  },
  rain: {
    name: "Pluie annuelle",
    unit: "mm",
    middle: 25,
    cuts: [400, 600, 700, 850, 1000, 1200],
  },
  deficit: {
    name: "Déficit hydrique de saison",
    unit: "mm",
    middle: 10,
    cuts: [25, 50, 100, 150, 200, 300],
  },
  crop: {
    name: "Part de cultures",
    unit: "%",
    middle: 2,
    cuts: [5, 15, 25, 40, 60, 80],
  },
  built: {
    name: "Part de bâti",
    unit: "%",
    middle: 1,
    cuts: [1, 3, 5, 10, 20, 40],
  },
  water: {
    name: "Part d’eau",
    unit: "%",
    middle: 1,
    cuts: [1, 3, 5, 10, 20, 40],
  },
};
export type Metric = keyof typeof metrics;
export const isLand = (key: Metric) => ["crop", "built", "water"].includes(key);
export const unit = (k: Metric, delta = false) =>
  delta && isLand(k) ? "pts" : metrics[k].unit;
const displayNumber = new Intl.NumberFormat("fr-FR", {
  maximumFractionDigits: 2,
});
export const format = (value: number | null, k: Metric, delta = false) => {
  if (value == null) return "—";
  const rounded = Number(value.toFixed(k === "temp" ? 2 : 1));
  return (
    (delta && rounded > 0 ? "+" : "") +
    displayNumber.format(rounded || 0) +
    " " +
    unit(k, delta)
  );
};
export const period = (first: number, span: number) =>
  span === 1 ? String(first) : first + "–" + (first + span - 1);
export const colors = [
  "#ac3d29",
  "#de7041",
  "#f5b277",
  "#f1eee0",
  "#8acabb",
  "#28988a",
  "#00605b",
];
const sequential = [
  "#f8f2c4",
  "#d6e8ac",
  "#9dd6aa",
  "#5ebba7",
  "#289a9f",
  "#226e88",
  "#1e415e",
];
const noValue = "#b4bdcb";
type Value = number | null;
export function scale(k: Metric, delta: boolean) {
  const def = metrics[k];
  const cuts = delta
    ? [-6, -3, -1, 1, 3, 6].map((v) => v * def.middle)
    : def.cuts;
  const palette = delta ? colors : sequential;
  function color(v: Value) {
    if (v == null) return noValue;
    const ix = cuts.findIndex((c) => (delta && c > 0 ? v <= c : v < c));
    return palette[ix < 0 ? cuts.length : ix];
  }
  return { cuts, palette, noValue, color };
}

export function suitability(temp: Value, rain: Value, p: Profile): Value {
  if ((temp == null && p.weight > 0) || (rain == null && p.weight < 100))
    return null;
  const temperature = Math.max(p.low - (temp ?? 0), (temp ?? 0) - p.high, 0);
  const precipitation = Math.max(p.dry - (rain ?? 0), (rain ?? 0) - p.wet, 0);
  return (
    Math.max(0, 1 - temperature / 4) * p.weight +
    Math.max(0, 1 - precipitation / 400) * (100 - p.weight)
  );
}
export function annual(report: Report, k: Metric, profile: Profile) {
  const layers = report.layers;
  const series =
    k === "score"
      ? layers["temp_" + profile.season].map((line, i) =>
          line.map((temp, j) => suitability(temp, layers.rain[i][j], profile)),
        )
      : layers[k === "temp" || k === "deficit" ? k + "_" + profile.season : k];
  const years = isLand(k) ? report.landYears : report.years;
  // A cell with incomplete observations is never reintroduced midway through an animation.
  const ids = report.cells.map((c, i) =>
    series.every((line) => line[i] != null) ? c.properties.km2 : 0,
  );
  const area = ids.reduce((a, b) => a + b, 0);
  const mean = series.map((line) =>
    area
      ? line.reduce<number>((s, v, i) => s + (v ?? 0) * ids[i], 0) / area
      : null,
  );
  return { years, series, ids, area, mean };
}
export function average(values: Value[], start: number, span: number): Value {
  let sum = 0;
  for (let j = start; j < start + span; j++) {
    const v = values[j];
    if (v == null) return null;
    sum += v;
  }
  return sum / span;
}
export function windowValues(
  series: Value[][],
  index: number,
  start: number,
  span: number,
) {
  let sum = 0;
  for (let j = start; j < start + span; j++) {
    const v = series[j]?.[index];
    if (v == null) return null;
    sum += v;
  }
  return sum / span;
}
export const diff = (a: Value, b: Value) =>
  a == null || b == null ? null : b - a;
export function compare(
  data: ReturnType<typeof annual>,
  k: Metric,
  from: number,
  to: number,
  span: number,
) {
  let gain = 0,
    loss = 0;
  const threshold = metrics[k].middle;
  const rows = data.ids.map((area, i) => {
    const before = area ? windowValues(data.series, i, from, span) : null;
    const after = area ? windowValues(data.series, i, to, span) : null;
    const change = diff(before, after);
    if (change != null) {
      if (change > threshold) gain += area;
      if (change < -threshold) loss += area;
    }
    return { before, after, change };
  });
  const before = average(data.mean, from, span);
  const after = average(data.mean, to, span);
  return {
    rows,
    gain,
    loss,
    area: data.area,
    before,
    after,
    change: diff(before, after),
  };
}

export function exportAtlas(
  type: "csv" | "geojson",
  report: Report,
  key: Metric,
  profile: Profile,
  data: ReturnType<typeof annual>,
  summary: ReturnType<typeof compare>,
  from: number,
  to: number,
  span: number,
) {
  const source = isLand(key) ? report.land : report.weather;
  const a = data.years.length === 1 ? "" : period(data.years[from], span),
    b = period(data.years[to], span);
  const method = {
    metric: key,
    unit: unit(key),
    change_unit: unit(key, true),
    reference: a,
    comparison: b,
    profile,
    source,
    years: data.years,
    method:
      "Moyenne des valeurs annuelles sur les mailles complètes. Écart = comparaison − référence.",
    score:
      "Pénalités linéaires plafonnées à 4 °C et 400 mm. Valeur indicative sur 100.",
    threshold: metrics[key].middle,
    area_km2: summary.area,
  };
  const clean = (v: Value) => (v == null ? null : Number(v.toFixed(5)));
  const rows = report.cells.map((c, i) => {
    const row = summary.rows[i];
    return {
      ...c.properties,
      reference_value: a ? clean(row.before) : null,
      comparison_value: clean(row.after),
      change: a ? clean(row.change) : null,
    };
  });
  if (type === "geojson") {
    const collection = {
      type: "FeatureCollection",
      metadata: { ...method, query: report.query },
      features: report.cells.map((c, i) => ({
        ...c,
        properties: {
          ...rows[i],
          annual: data.series.map((line) => clean(line[i])),
        },
      })),
    };
    save(JSON.stringify(collection), "orbitrisk-atlas-" + key + ".geojson");
    return;
  }
  const keys = [
    "code",
    "lat",
    "lon",
    "km2",
    "samples",
    "coverage",
    "reference_value",
    "comparison_value",
    "change",
  ] as const;
  const fields = [
    "region",
    "metric",
    "unit",
    "change_unit",
    "reference",
    "comparison",
    "profile",
    "season",
    "temperature_min",
    "temperature_max",
    "rain_min",
    "rain_max",
    "temperature_weight",
    "source",
  ];
  const prefix = [
    '"' +
      report.query.name.replace(/^[=+@-]/, "'$&").replaceAll('"', '""') +
      '"',
    key,
    method.unit,
    method.change_unit,
    a,
    b,
    profile.title,
    profile.season,
    profile.low,
    profile.high,
    profile.dry,
    profile.wet,
    profile.weight,
    source?.url,
  ];
  const lines = rows.map((row, i) =>
    [
      ...keys.map((k) => row[k]),
      ...prefix,
      ...data.series.map((line) => clean(line[i])),
    ].join(","),
  );
  save(
    [[...keys, ...fields, ...data.years].join(","), ...lines].join("\r\n"),
    "orbitrisk-atlas-" + key + ".csv",
  );
}
