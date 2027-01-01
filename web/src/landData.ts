import { excludedColor, type Grid, type Location } from "./earthShiftData";
import { number } from "./harvestData";
import { sign, type Climate, type Profile } from "./observatoryData";

export type LandCell = Location & {
  ph: number;
  clay: number;
  slope: number;
  awc: number | null;
  elevation: number;
  crop: number[];
  gap_short: number[];
  gap_long: number[];
};
export const methods = {
  baseline: "Moyenne des 5 ans précédents",
  climate: "Climat",
  water: "Climat + eau",
  terrain: "Climat + eau + sol et pente",
};
export type Method = keyof typeof methods;
type Estimates = Record<Method, number>;
type Errors = Estimates & { n: number; departments: number };
type Row = Estimates & {
  code: string;
  name: string;
  year: number;
  coverage: number;
  actual: number;
  train: number;
  gap: number;
  score: number;
};
export type Land = Pick<
  Climate,
  "version" | "source" | "years" | "profiles"
> & {
  grid: Grid;
  excluded: number[];
  cells: LandCell[];
  epochs: number[];
  periods: number[];
  caps: number[];
  minimum: number;
  site: Record<Profile, { ph: number[]; clay: number[]; slope: number }>;
  summary: {
    cells: number;
    pixels: number;
    initial: number;
    area: number;
    land: number;
    climate: number;
    excluded: number;
  };
  results: Record<
    Profile,
    {
      unit: string;
      crop: string;
      shares: number[][][];
      backtest: {
        summary: Errors;
        annual: (Errors & { year: number })[];
        rows: Row[];
      };
    }
  >;
};

const greens = ["#faf0da", "#c6e2af", "#77c9a5", "#239983", "#005b54"];
const brown = ["#f7f0db", "#e9ce93", "#da9e5e", "#ae6236", "#773c28"];
export const layers = {
  share: {
    title: "Part après les quatre filtres",
    unit: "%",
    breaks: [0.01, 10, 30, 60],
    colors: greens,
  },
  change: {
    title: "Évolution depuis 1982–1991",
    unit: "pt",
    breaks: [-20, -5, 5, 20],
    colors: ["#b74529", "#f29f6a", "#f4eddd", "#66c5ab", "#007365"],
  },
  gap: {
    title: "Déficit saisonnier",
    unit: "mm",
    breaks: [100, 200, 300, 400],
    colors: ["#3780ac", "#8ecac8", "#f4e3a9", "#ea9355", "#af3e24"],
  },
  crop: {
    title: "Cultures herbacées observées",
    unit: "%",
    breaks: [0.01, 10, 30, 60],
    colors: greens,
  },
  ph: {
    title: "pH de surface",
    unit: "",
    breaks: [5, 6, 7, 8],
    colors: ["#b14b32", "#eda270", "#eee6bc", "#80cabb", "#297c90"],
  },
  clay: { title: "Argile", unit: "%", breaks: [10, 20, 30, 40], colors: brown },
  awc: {
    title: "Capacité de rétention indicative",
    unit: "mm",
    breaks: [50, 100, 150, 180],
    colors: ["#f3e7d2", "#b7e0da", "#70bdc7", "#3784ac", "#274a7a"],
  },
  elevation: {
    title: "Altitude moyenne",
    unit: "m",
    breaks: [100, 300, 800, 1500],
    colors: brown,
  },
  slope: {
    title: "Pente moyenne",
    unit: "°",
    breaks: [1, 3, 5, 10],
    colors: brown,
  },
};
export type Layer = keyof typeof layers;
export const period = (end: number, length = 10) =>
  String(end - length + 1) + "–" + end;
export const percent = (n: number) => number(n) + " %";
export function meanGap(series: number[], end: number) {
  return series.slice(end - 9, end + 1).reduce((a, b) => a + b, 0) / 10;
}

export function paint(
  data: Land,
  profile: Profile,
  layer: Layer,
  year: number,
  epoch: number,
  cap: number,
) {
  const result = data.results[profile];
  const { unit, breaks, colors } = layers[layer];
  const index = data.periods.indexOf(year);
  const season = data.profiles[profile].season;
  const last = data.years.indexOf(year);
  const cropIndex = data.epochs.indexOf(epoch);
  // Each of the four water scenarios follows the three shared filters.
  const column = 3 + data.caps.indexOf(cap);
  const values = new Map<number, { color: string; text: string }>();
  const fractions = layer === "share" || layer === "crop";
  const thresholds = breaks.map((v) => number(v));
  const legend = colors.map((color, i): [string, string] => [
    color,
    i === 0
      ? fractions
        ? "0 %"
        : "< " + thresholds[0]
      : i === breaks.length
        ? "≥ " + thresholds[i - 1] + " " + unit
        : fractions && i === 1
          ? "> 0 à < 10"
          : thresholds[i - 1] + " à < " + thresholds[i],
  ]);
  data.cells.forEach((cell, i) => {
    const share = result.shares[i][index][column];
    const value =
      layer === "change"
        ? share - result.shares[i][0][column]
        : layer === "share"
          ? share
          : layer === "gap"
            ? meanGap(season === "long" ? cell.gap_long : cell.gap_short, last)
            : layer === "crop"
              ? cell.crop[cropIndex]
              : cell[layer];
    const color =
      value == null
        ? excludedColor
        : colors[breaks.filter((b) => value >= b).length];
    const text =
      value == null
        ? "Indisponible"
        : (layer === "change" ? sign(value, 2) : number(value)) + " " + unit;
    values.set(cell.id, { color, text });
  });
  return { legend, values };
}
