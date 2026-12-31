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
async function download(page: Page, key: string) {
  const event = page.waitForEvent("download");
  await page.locator(".atDownload").getByRole("button", { name: key }).click();
  const stream = await (await event).createReadStream();
  stream.setEncoding("utf8");
  let txt = "";
  for await (const s of stream) txt += s;
  return txt;
}
test.beforeEach(async ({ page, baseURL }) => {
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
          },
        ],
      });
    if (u.pathname === "/v2/atlas/reports/sample")
      return route.fulfill({ json: report });
    return route.continue();
  });
  await page.goto("/map/?view=atlas");
  await expect(page.locator(".atOverview")).toContainText("2004–2013");
});
test("regional results, settings, satellite gaps, date control and portable geometry", async ({
  page,
}) => {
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
}) => {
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
