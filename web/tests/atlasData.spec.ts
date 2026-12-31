import { expect, test } from "@playwright/test";
import * as atlas from "../src/atlasData";
import type { Cell, Profile, Report } from "../src/atlasData";

const profile: Profile = {
  title: "Test",
  season: "long",
  low: 14,
  high: 16,
  dry: 700,
  wet: 850,
  weight: 70,
  eco: 2160,
};

function report(): Report {
  const cells: Cell[] = [1, 3, 7].map((km2, id) => ({
    type: "Feature",
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [id, 0],
          [id + 1, 0],
          [id, 1],
          [id, 0],
        ],
      ],
    },
    properties: { id, km2, code: String(id), lat: 0.2, lon: id + 0.2 },
  }));
  return {
    query: { name: "Test", start: 2016, end: 2019, zone: cells[0], land: true },
    cells,
    km2: 11,
    years: [2016, 2017, 2018, 2019],
    landYears: [2017, 2018, 2019],
    weather: { source: "weather", url: "https://example.invalid/weather" },
    land: { source: "land", url: "https://example.invalid/land" },
    warnings: [],
    layers: {
      rain: [
        [400, 800, 900],
        [600, 1000, null],
        [900, 500, 300],
        [1100, 700, 500],
      ],
      temp_long: [
        [14, 16, 20],
        [15, 17, 21],
        [16, 18, 22],
        [17, 19, 23],
      ],
      temp_short: [
        [9, 8, 7],
        [10, 9, 8],
        [11, 10, 9],
        [12, 11, 10],
      ],
      deficit_long: [
        [100, 40, 0],
        [95, 50, 5],
        [30, 50, 60],
        [0, 20, 40],
      ],
      deficit_short: [
        [40, 10, 0],
        [0, 30, 1],
        [10, 40, 5],
        [0, 10, 15],
      ],
      crop: [
        [0, 25, 30],
        [5, 23, null],
        [6, 20, 40],
      ],
    },
  };
}

test("les moyennes et les fenêtres utilisent les mêmes surfaces complètes", () => {
  const series = atlas.annual(report(), "rain", profile);
  expect(series.ids).toEqual([1, 3, 0]);
  expect(series.area).toBe(4);
  expect(series.mean).toEqual([700, 900, 600, 800]);
  const result = atlas.compare(series, "rain", 0, 2, 2);
  expect(result).toMatchObject({
    area: 4,
    before: 800,
    after: 700,
    change: -100,
    gain: 1,
    loss: 3,
    rows: [
      { before: 500, after: 1000, change: 500 },
      { before: 900, after: 600, change: -300 },
      { before: null, after: null, change: null },
    ],
  });
  const reverse = atlas.compare(series, "rain", 2, 0, 2);
  expect(reverse).toMatchObject({ change: 100, gain: 3, loss: 1 });
  expect(atlas.compare(series, "rain", 0, 3, 1).rows[2].change).toBeNull();
});

test("une grille sans maille complète conserve les lacunes au lieu de produire des zéros", () => {
  const data = report();
  data.layers.rain[0][0] = null;
  data.layers.rain[3][1] = null;
  const series = atlas.annual(data, "rain", profile);
  expect(series.area).toBe(0);
  expect(series.mean).toEqual([null, null, null, null]);
  expect(atlas.compare(series, "rain", 0, 2, 2)).toMatchObject({
    gain: 0,
    loss: 0,
    change: null,
  });
  expect(atlas.average([0, null, 2], 0, 2)).toBeNull();
  expect(atlas.windowValues([[0], [2]], 0, 0, 2)).toBe(1);
  expect(atlas.windowValues([[0], [2]], 0, 1, 2)).toBeNull();
  expect(atlas.diff(null, 0)).toBeNull();
  expect(atlas.diff(2, 0)).toBe(-2);
});

test("les pénalités climatiques sont plafonnées et dépendent des poids actifs", () => {
  const { suitability } = atlas;
  expect(suitability(14, 700, profile)).toBe(100);
  expect(suitability(16, 850, profile)).toBe(100);
  expect(suitability(12, 700, profile)).toBe(65);
  expect(suitability(16, 1050, profile)).toBe(85);
  expect(suitability(18, 500, profile)).toBe(50);
  expect(suitability(10, 300, profile)).toBe(0);
  expect(suitability(35, 3000, profile)).toBe(0);
  expect(suitability(null, 700, profile)).toBeNull();
  expect(suitability(14, null, profile)).toBeNull();
  expect(suitability(null, 700, { ...profile, weight: 0 })).toBe(100);
  expect(suitability(14, null, { ...profile, weight: 100 })).toBe(100);
});

test("la saison détermine la température et le déficit, puis le score est moyenné par année", () => {
  const data = report();
  const short = { ...profile, season: "short" as const };
  expect(atlas.annual(data, "temp", profile).series).toEqual(
    data.layers.temp_long,
  );
  expect(atlas.annual(data, "temp", short).series).toEqual(
    data.layers.temp_short,
  );
  expect(atlas.annual(data, "deficit", profile).series).toEqual(
    data.layers.deficit_long,
  );
  expect(atlas.annual(data, "deficit", short).series).toEqual(
    data.layers.deficit_short,
  );
  expect(atlas.annual(data, "rain", short)).toEqual(
    atlas.annual(data, "rain", profile),
  );
  expect(atlas.annual(data, "score", short).area).toBe(4);
  data.layers.temp_long[0][0] = 11;
  data.layers.temp_long[1][0] = 19;
  const scores = atlas.annual(data, "score", { ...profile, weight: 100 });
  expect(scores.area).toBe(11);
  expect(atlas.compare(scores, "score", 0, 2, 2).rows[0].before).toBe(25);
});

test("les parts satellite suivent leurs propres années et varient en points", () => {
  const series = atlas.annual(report(), "crop", profile);
  expect(series.years).toEqual([2017, 2018, 2019]);
  expect(series.ids).toEqual([1, 3, 0]);
  expect(series.mean).toEqual([18.75, 18.5, 16.5]);
  // Une perte de deux points tombe exactement sur le seuil neutre.
  expect(atlas.compare(series, "crop", 0, 1, 1)).toMatchObject({
    gain: 1,
    loss: 0,
  });
  expect(atlas.compare(series, "crop", 0, 2, 1)).toMatchObject({
    gain: 1,
    loss: 3,
  });
  expect(atlas.unit("crop")).toBe("%");
  expect(atlas.unit("crop", true)).toBe("pts");
  expect(atlas.unit("rain", true)).toBe("mm");
  expect(atlas.period(series.years[0], 2)).toBe("2017–2018");
  expect(atlas.period(series.years[1], 1)).toBe("2018");
});

test("la légende distingue absence, valeurs absolues et écarts symétriques", () => {
  const delta = atlas.scale("temp", true);
  expect(delta.cuts).toEqual([-1.5, -0.75, -0.25, 0.25, 0.75, 1.5]);
  expect([-2, -1.5, -0.75, 0, 0.75, 1.5, 2].map(delta.color)).toEqual(
    delta.palette,
  );
  expect(delta.color(-0.25)).toBe(delta.color(0.25));
  expect(delta.color(null)).toBe(delta.noValue);
  expect(delta.palette).not.toContain(delta.noValue);
  const absolute = atlas.scale("crop", false);
  expect(absolute.color(0)).toBe(absolute.palette[0]);
  expect(absolute.color(5)).toBe(absolute.palette[1]);
  expect(absolute.color(100)).toBe(absolute.palette.at(-1));
  expect(atlas.format(null, "temp")).toBe("—");
  expect(atlas.format(-0.001, "temp", true)).toBe("0 °C");
  expect(atlas.format(1.25, "temp", true)).toBe("+1,25 °C");
});

test("l’échelle locale ignore les lacunes et reste fixe pendant la lecture", () => {
  const data = {
    ids: [1, 1, 1, 1, 1, 1, 1, 0],
    mean: [4, 13, 4],
    years: [2001, 2002, 2003],
    area: 7,
    series: [
      [1, 2, 3, 4, 5, 6, 7, 90],
      [10, 11, 12, 13, 14, 15, 16, null],
      [1, 2, 3, 4, 5, 6, 7, 90],
    ],
  };
  const cuts = atlas.localCuts(data, 1);
  expect(cuts).toEqual([2, 3, 4, 5, 6, 7]);
  expect(atlas.scale("solar", false, cuts).cuts).toEqual(cuts);
  expect(atlas.scale("solar", true, cuts).cuts).toEqual(
    atlas.scale("solar", true).cuts,
  );
  expect(
    atlas.localCuts({ ...data, series: [data.series[0].map(() => 5)] }, 1),
  ).toBeUndefined();
});

test("l’altitude et l’orientation prennent effet seulement avec un poids positif", async () => {
  const { combine, rules } = await import("../src/siteData");
  const study = report();
  study.site = {
    values: {
      ph: [6, 6, 6],
      clay: [15, 15, 15],
      slope: [0, 0, 0],
      elevation: [800, 1300, null],
      exposure: [30, 0, 30],
    },
  };
  study.layers.solar_long = [[5, 5, 5]];
  const climate = [[100, 100, 100]];
  expect(combine(study, profile, climate)).toEqual([[100, 100, 100]]);
  const settings = rules(profile);
  settings.exposure.weight = 10;
  settings.elevation.weight = 10;
  expect(combine(study, { ...profile, rules: settings }, climate)).toEqual([
    [100, 87.5, null],
  ]);
  expect(rules(profile).exposure.weight).toBe(0);
});
