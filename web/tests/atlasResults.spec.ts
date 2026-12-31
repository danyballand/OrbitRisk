import { expect, test, type Page } from "@playwright/test";
import type { Report, Cell } from "../src/atlasData";

function square(x: number): Cell {
  return {
    type: "Feature",
    properties: {
      id: x,
      code: "a" + x,
      km2: x ? 3 : 1,
      lat: 47.5,
      lon: x + 0.5,
    },
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [x, 47],
          [x + 1, 47],
          [x + 1, 48],
          [x, 48],
          [x, 47],
        ],
      ],
    },
  };
}

const years = Array.from({ length: 20 }, (_, i) => 2004 + i);
const source = { url: "https://example.org/", source: "fixture" };
const report: Report = {
  query: {
    name: "Deux, cellules",
    zone: {
      ...square(0),
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [0, 47],
            [2, 47],
            [2, 48],
            [0, 48],
            [0, 47],
          ],
        ],
      },
    },
    start: 2004,
    end: 2023,
    land: true,
  },
  years,
  cells: [square(0), square(1)],
  km2: 4,
  landYears: [2021, 2022, 2023],
  weather: source,
  land: source,
  warnings: [],
  layers: {
    temp_long: years.map((_, i) => (i < 10 ? [15, 15] : [17, 19])),
    temp_short: years.map(() => [10, 12]),
    rain: years.map(() => [800, 800]),
    deficit_long: years.map(() => [5, 0]),
    deficit_short: years.map(() => [2, 5]),
    crop: [
      [40, null],
      [20, null],
      [0, null],
    ],
    water: [
      [20, null],
      [40, null],
      [25, null],
    ],
    built: [
      [0, null],
      [20, null],
      [40, null],
    ],
  },
};
const enriched = {
  ...report,
  query: { ...report.query, site: true },
  layers: {
    ...report.layers,
    solar_long: years.map(() => [5, 5]),
    solar_short: years.map(() => [4, 4]),
  },
  site: {
    solar: source,
    soil: source,
    terrain: { ...source, attribution: "DEM fixture" },
    min_coverage: 70,
    min_samples: 10,
    values: {
      ph: [6.5, null],
      clay: [20, 20],
      sand: [40, 35],
      silt: [40, 45],
      soc: [16, 20],
      elevation: [83, 102],
      slope: [4, 4],
      exposure: [35, 40],
      soil_samples: [25, 27],
      soil_coverage: [95, 98],
      terrain_samples: [240, 260],
      terrain_coverage: [100, 96],
    },
  },
};
async function download(page: Page, key: string) {
  const event = page.waitForEvent("download");
  await page.locator(".atDownload").getByRole("button", { name: key }).click();
  const stream = await (await event).createReadStream();
  stream.setEncoding("utf8");
  let txt = "";
  for await (const s of stream) txt += s;
  return txt;
}
async function openAtlas(
  page: Page,
  baseURL: string | undefined,
  sample: Report = report,
) {
  await page.route("**/*", (route) => {
    const u = new URL(route.request().url());
    if (u.origin !== new URL(baseURL!).origin) return route.abort();
    if (u.pathname === "/v2/atlas/job") return route.fulfill({ json: {} });
    if (u.pathname === "/v2/atlas/reports")
      return route.fulfill({
        json: [
          {
            id: "sample",
            name: "Deux, cellules",
            count: 2,
            start: 2004,
            end: 2023,
            land: true,
            site: sample.query.site,
          },
        ],
      });
    if (u.pathname === "/v2/atlas/reports/sample")
      return route.fulfill({ json: sample });
    return route.continue();
  });
  await page.goto("/map/?view=atlas");
  await expect(page.locator(".atOverview")).toContainText("2004–2013");
}
test("regional results, settings, satellite gaps, date control and portable geometry", async ({
  page,
  baseURL,
}) => {
  await openAtlas(page, baseURL);
  const v = page.locator(".atResult");
  const metric = v.getByLabel("Indicateur régional");
  await expect(v.locator(".atOverview")).toContainText("-43,8 pts");
  await v.getByRole("button", { name: "Régler" }).click();
  const min = v.getByLabel(/Température minimale/);
  await min.fill("18");
  await v.getByRole("button", { name: "Appliquer" }).click();
  await expect(v.getByRole("alert")).toBeVisible();
  await min.fill("13");
  await v.getByLabel("Température maximale").fill("20");
  await v.getByRole("button", { name: "Appliquer" }).click();
  await expect(v.locator(".atOverview")).toContainText("100 pts");
  await metric.selectOption("temp");
  await expect(v.locator(".atOverview")).toContainText("+3,5 °C");
  await v.getByLabel("Durée de comparaison").selectOption("3");
  await v.getByLabel("Référence régionale").selectOption("2");
  await v.getByRole("button", { name: "Animer la carte" }).click();
  await expect
    .poll(async () =>
      Number(await v.getByLabel("Période observée").inputValue()),
    )
    .toBeGreaterThan(5);
  await v.getByRole("button", { name: "Pause", exact: true }).click();
  await metric.selectOption("crop");
  await expect(v.locator(".atOverview")).toContainText("2021");
  await expect(v.locator(".atOverview")).toContainText("-40 pts");
  const geo = JSON.parse(await download(page, "GeoJSON"));
  expect(geo.metadata.area_km2).toBe(1);
  expect(geo.metadata.years).toEqual(report.landYears);
  expect(geo.features[0].properties.annual).toEqual([40, 20, 0]);
  expect(geo.features[1].properties.change).toBeNull();
  const csv = await download(page, "CSV");
  expect(csv).toContain('"Deux, cellules"');
  expect(csv).toContain("2021,2022,2023");
  await v.getByLabel("Profil agricole").selectOption("Pomme de terre");
  await expect(v.locator(".atNote")).toContainText("avril à juillet");
  await expect(metric).toHaveValue("score");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await v.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
});

test("inspect a MapLibre feature and prepare a satellite point without starting a download", async ({
  page,
  baseURL,
}) => {
  await openAtlas(page, baseURL);
  const canvas = page.locator(".atStage canvas");
  await expect(canvas).toBeVisible();
  await expect(async () => {
    await canvas.click();
    await expect(page.locator(".atDetail")).toBeVisible({ timeout: 400 });
  }).toPass({ timeout: 8000 });
  const link = page.getByRole("link", { name: /Étudier ce point/ });
  const href = await link.getAttribute("href");
  expect(href).toContain("year=2023");
  await page.getByRole("button", { name: "Retour au territoire" }).click();
  await expect(page.locator(".atSide h3")).toContainText("Deux, cellules");
  const calls: string[] = [];
  await page.route("**/v2/world/**", (route) => {
    calls.push(route.request().method());
    return route.fulfill({
      json: route.request().url().endsWith("/job")
        ? {}
        : [
            {
              id: "old",
              query: { ...report.query, sites: [{ name: "Autre" }] },
            },
          ],
    });
  });
  await page.goto("/map/" + href);
  await expect(page.locator(".woTags")).toContainText("Point de l’atlas");
  await expect(page.getByLabel("Dernière année")).toHaveValue("2023");
  expect(calls.every((m) => m === "GET")).toBe(true);
});

test("combined atlas score excludes cells missing active inputs and accepts a zero pH weight", async ({
  page,
  baseURL,
}) => {
  await openAtlas(page, baseURL, enriched);
  const view = page.locator(".atResult");
  await expect(view.getByLabel("Indicateur régional")).toHaveValue("combined");
  await expect(
    page.getByRole("button", { name: "Ajouter sol et relief" }),
  ).toHaveCount(0);
  // Only the first cell has pH. Its climate score changes from 100 to 82.5
  // and accounts for 60% of the combined score. Other inputs stay ideal.
  await expect(view.locator(".atOverview")).toContainText("-10,5 pts");
  await expect(view.locator(".atFactors")).toContainText("-10,5 pts");
  await view.getByRole("button", { name: "Valeurs", exact: true }).click();
  await expect(view.locator(".atFactors")).toContainText("49,5 / 60");
  const masked = JSON.parse(await download(page, "GeoJSON"));
  expect(masked.metadata.area_km2).toBe(1);
  expect(masked.features[0].properties).toMatchObject({
    reference_value: 100,
    comparison_value: 89.5,
    change: -10.5,
  });
  expect(masked.features[1].properties.annual).toEqual(years.map(() => null));
  expect(masked.features[1].properties.change).toBeNull();
  await view.getByRole("button", { name: "Régler" }).click();
  const weight = view.getByLabel("Poids pH", { exact: true });
  await expect(weight).toHaveValue("15");
  await view.getByLabel("Poids Climat").fill("0");
  await view.getByLabel("Poids Soleil").fill("0");
  await view.getByRole("button", { name: "Appliquer" }).click();
  await expect(view.getByRole("alert")).toBeVisible();
  await view.getByLabel("Poids Climat").fill("60");
  await view.getByLabel("Poids Soleil").fill("10");
  await weight.fill("0");
  await view.getByRole("button", { name: "Appliquer" }).click();
  await expect(view.getByLabel("Indicateur régional")).toHaveValue("combined");
  const both = JSON.parse(await download(page, "GeoJSON"));
  expect(both.metadata.area_km2).toBe(4);
  expect(both.features[1].properties.reference_value).toBe(100);
  expect(both.features[1].properties.change).toBeLessThan(0);
});

test("fixed soil maps export site properties without dates and switching back to solar restores the time series", async ({
  page,
  baseURL,
}) => {
  const solar = years.map((year) => [
    year < 2014 ? 5 : 6,
    year === 2008 ? null : 4,
  ]);
  await openAtlas(page, baseURL, {
    ...enriched,
    layers: { ...enriched.layers, solar_long: solar },
  });
  const view = page.locator(".atResult");
  const metric = view.getByLabel("Indicateur régional");
  await metric.selectOption("ph");
  await expect(view).toContainText("Référence fixe");
  await expect(view.locator(".atOverview")).toContainText("6,5");
  await expect(view.locator(".atPlayer, .atSpark")).toHaveCount(0);
  await expect(view.getByLabel("Durée de comparaison")).toHaveCount(0);
  await expect(view.getByLabel("Référence régionale")).toHaveCount(0);
  const fixed = JSON.parse(await download(page, "GeoJSON"));
  expect(fixed.metadata.metric).toBe("ph");
  expect(fixed.features[0].properties).toMatchObject({
    ph: 6.5,
    clay: 20,
    elevation: 83,
    slope: 4,
  });
  expect(fixed.features[1].properties.ph).toBeNull();
  for (const { properties } of fixed.features) {
    expect(properties).not.toHaveProperty("annual");
    expect(properties).not.toHaveProperty("change");
  }
  const fields = (await download(page, "CSV")).split(/\r?\n/)[0].split(",");
  expect(fields).toEqual(
    expect.arrayContaining([
      "ph",
      "clay",
      "sand",
      "silt",
      "soc",
      "elevation",
      "slope",
      "exposure",
    ]),
  );
  expect(fields).not.toContain("2004");
  expect(fields).not.toContain("change");
  await metric.selectOption("solar");
  await expect(view.getByLabel("Période observée")).toBeVisible();
  await expect(view.locator(".atSpark button")).toHaveCount(years.length);
  await expect(view).not.toContainText("Référence fixe");
  const sunlight = JSON.parse(await download(page, "GeoJSON"));
  expect(sunlight.metadata.metric).toBe("solar");
  expect(sunlight.metadata.years).toEqual(years);
  expect(sunlight.features[0].properties.annual).toEqual(
    solar.map(([value]) => value),
  );
  // The missing 2008 observation excludes the second cell for both decades.
  expect(sunlight.metadata.area_km2).toBe(1);
  expect(sunlight.features[1].properties.change).toBeNull();
});

test("a missing soil provider leaves climate, relief and solar available without a partial score", async ({
  page,
  baseURL,
}) => {
  const site = { ...enriched.site, soil: undefined };
  await openAtlas(page, baseURL, {
    ...enriched,
    site,
    warnings: ["Sol indisponible."],
  });
  const metric = page.getByLabel("Indicateur régional");
  await expect(metric).toHaveValue("score");
  await expect(
    metric.locator('option[value="combined"],option[value="ph"]'),
  ).toHaveCount(0);
  await expect(page.getByText("Sol indisponible.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Réessayer l’enrichissement" }),
  ).toBeVisible();
  await metric.selectOption("slope");
  await expect(page.locator(".atOverview")).toContainText("4 °");
  await metric.selectOption("solar");
  await expect(page.locator(".atOverview")).toContainText("5 kWh/m²/j");
});
