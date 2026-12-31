import { combine, fixedMetric, provider, rules, type Rules } from "./siteData";
import type { Area } from "./data";
import { save } from "./analogueData";
import type { Feature, Polygon, MultiPolygon } from "geojson";
export type Study = {
  name: string;
  zone: Area;
  start: number;
  end: number;
  land: boolean;
  site?: boolean;
};
export type Summary = {
  id: string;
  name: string;
  start: number;
  end: number;
  created: string;
  count: number;
  land: boolean;
  site?: boolean;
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
type Source = { source: string; url: string; attribution?: string };
export type Site = {
  solar?: Source;
  terrain?: Source;
  soil?: Source;
  values: Record<string, (number | null)[]>;
  min_samples?: number;
  min_coverage?: number;
};
export type Report = {
  query: Study;
  site?: Site;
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
  rules?: Rules;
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
  combined: {
    name: "Compatibilité multicritère",
    unit: "pts",
    middle: 2,
    cuts: [25, 45, 60, 70, 80, 90],
  },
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
  solar: {
    name: "Rayonnement de saison",
    unit: "kWh/m²/j",
    middle: 0.1,
    cuts: [2, 3, 4, 4.5, 5, 5.5],
  },
  ph: {
    name: "pH du sol",
    unit: "pH",
    middle: 0,
    cuts: [4.5, 5, 5.5, 6, 6.5, 7.5],
  },
  clay: { name: "Argile", unit: "%", middle: 0, cuts: [5, 10, 15, 20, 30, 40] },
  sand: { name: "Sable", unit: "%", middle: 0, cuts: [15, 25, 35, 45, 55, 70] },
  silt: {
    name: "Limons",
    unit: "%",
    middle: 0,
    cuts: [15, 25, 35, 45, 55, 70],
  },
  soc: {
    name: "Carbone organique",
    unit: "g/kg",
    middle: 0,
    cuts: [5, 10, 15, 20, 30, 50],
  },
  elevation: {
    name: "Altitude",
    unit: "m",
    middle: 0,
    cuts: [25, 50, 100, 200, 500, 1000],
  },
  slope: { name: "Pente", unit: "°", middle: 0, cuts: [1, 2, 4, 8, 15, 30] },
  exposure: {
    name: "Versants vers l’équateur",
    unit: "%",
    middle: 0,
    cuts: [5, 10, 20, 30, 40, 50],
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
  const rounded = Number(
    value.toFixed(["temp", "ph", "solar"].includes(k) ? 2 : 1),
  );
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
// Use the two extreme windows to keep the local colour scale fixed when playing.
// Discard collapsed quantiles instead of displaying equal labels on adjacent bins.
export function localCuts(data: ReturnType<typeof annual>, span: number) {
  const values: number[] = [];
  const last = data.series.length - span;
  for (let i = 0; i < data.ids.length; i++) {
    if (!data.ids[i]) continue;
    values.push(windowValues(data.series, i, 0, span)!);
    if (last > 0) values.push(windowValues(data.series, i, last, span)!);
  }
  if (values.length < 7) return;
  values.sort((a, b) => a - b);
  const cuts = Array.from({ length: 6 }, (_, i) =>
    Number(values[Math.floor(((i + 1) * values.length) / 7)].toFixed(2)),
  );
  return new Set(cuts).size === 6 ? cuts : undefined;
}

export function scale(k: Metric, delta: boolean, local?: number[]) {
  const def = metrics[k];
  const cuts = delta
    ? [-6, -3, -1, 1, 3, 6].map((v) => v * def.middle)
    : (local ?? def.cuts);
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
  let series: Value[][];
  if (fixedMetric(k)) series = [report.site!.values[k]];
  else if (k === "score" || k === "combined") {
    const climate = layers["temp_" + profile.season].map((line, i) =>
      line.map((temp, j) => suitability(temp, layers.rain[i][j], profile)),
    );
    series = k === "combined" ? combine(report, profile, climate) : climate;
  } else
    series =
      layers[
        ["solar", "temp", "deficit"].includes(k) ? k + "_" + profile.season : k
      ];
  const years = fixedMetric(k)
    ? []
    : isLand(k)
      ? report.landYears
      : report.years;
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
  const site = report.site;
  const fixed = fixedMetric(key);
  const source = fixed
    ? site![provider(key)]
    : isLand(key)
      ? report.land
      : key === "solar"
        ? site?.solar
        : report.weather;
  const a = data.years.length < 2 ? "" : period(data.years[from], span),
    b = fixed ? "" : period(data.years[to], span);
  const model = key === "combined" ? rules(profile) : undefined;
  const staticKeys = Object.keys(site?.values ?? {});
  const method = {
    metric: key,
    unit: unit(key),
    source,
    area_km2: summary.area,
    ...(site && {
      site: {
        soil: site.soil,
        terrain: site.terrain,
        solar: site.solar,
        min_coverage: site.min_coverage,
        min_samples: site.min_samples,
        fixed: staticKeys,
      },
    }),
    ...(fixed
      ? {
          method:
            "Référence fixe. Moyenne des centres valides dans la maille découpée.",
        }
      : {
          change_unit: unit(key, true),
          reference: a,
          comparison: b,
          profile: model ? { ...profile, rules: model } : profile,
          years: data.years,
          method:
            "Moyenne des valeurs annuelles sur les mailles complètes. Écart = comparaison − référence.",
          score:
            "Climat sur 100, pénalités linéaires plafonnées à 4 °C et 400 mm.",
          ...(model && {
            combined:
              "Moyenne pondérée des notes annuelles sur 100. Chaque note décroît linéairement de 100 à 0 sur la tolérance hors plage. Toute valeur active manquante exclut la maille.",
          }),
          threshold: metrics[key].middle,
        }),
  };
  const clean = (v: Value) => (v == null ? null : Number(v.toFixed(5)));
  const rows = report.cells.map(
    (c, i): Record<string, Value | string | undefined> => {
      const row = summary.rows[i];
      return {
        ...c.properties,
        ...Object.fromEntries(staticKeys.map((k) => [k, site!.values[k][i]])),
        ...(fixed
          ? { value: clean(row.after) }
          : {
              reference_value: a ? clean(row.before) : null,
              comparison_value: clean(row.after),
              change: a ? clean(row.change) : null,
            }),
      };
    },
  );
  if (type === "geojson") {
    const collection = {
      type: "FeatureCollection",
      metadata: { ...method, query: report.query },
      features: report.cells.map((c, i) => ({
        ...c,
        properties: {
          ...rows[i],
          ...(!fixed && { annual: data.series.map((line) => clean(line[i])) }),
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
    ...staticKeys,
    ...(fixed ? ["value"] : ["reference_value", "comparison_value", "change"]),
  ];
  const quote = (s: string) =>
    '"' + s.replace(/^[=+@-]/, "'$&").replaceAll('"', '""') + '"';
  const fields = {
    region: quote(report.query.name),
    metric: key,
    unit: method.unit,
    ...(!fixed && {
      change_unit: unit(key, true),
      reference: a,
      comparison: b,
      profile: profile.title,
      season: profile.season,
      temperature_min: profile.low,
      temperature_max: profile.high,
      rain_min: profile.dry,
      rain_max: profile.wet,
      temperature_weight: profile.weight,
    }),
    source: source?.url,
    ...(site && {
      soil_source: site.soil?.url,
      terrain_source: site.terrain?.url,
      terrain_attribution: quote(site.terrain?.attribution ?? ""),
      solar_source: site.solar?.url,
      min_samples: site.min_samples,
      min_coverage: site.min_coverage,
    }),
    ...(model &&
      Object.fromEntries(
        Object.entries(model).flatMap(([k, r]) =>
          Object.entries(r).map(([field, v]) => [k + "_" + field, v]),
        ),
      )),
  };
  const prefix = Object.values(fields);
  const lines = rows.map((row, i) =>
    [
      ...keys.map((k) => row[k]),
      ...prefix,
      ...(fixed ? [] : data.series.map((line) => clean(line[i]))),
    ].join(","),
  );
  save(
    [[...keys, ...Object.keys(fields), ...data.years].join(","), ...lines].join(
      "\r\n",
    ),
    "orbitrisk-atlas-" + key + ".csv",
  );
}
