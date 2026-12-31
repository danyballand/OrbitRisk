import { expect, test, type Page } from "@playwright/test";
import type { Dataset, Report, Series, Study } from "../src/worldData";

const query: Study = {
  sites: [
    { name: "Porto", lat: 41.15, lon: -8.61 },
    { name: "Perth", lat: -31.95, lon: 115.86 },
  ],
  start: 2022,
  end: 2023,
  month: 7,
};
const missing = "Aucune scène exploitable pour ce mois.";
const image =
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";
const source = {
  url: "https://example.test/observations",
  sha256: "a".repeat(64),
};
const sites: Series[] = query.sites.map((place, i) => ({
  ...place,
  id: "S" + (i + 1),
  weather: { ...source, source: "NASA POWER" },
  years: [2022, 2023].map((year) => ({
    year,
    annual: { temp: 16 + i, rain: 900, hot: 30, soil: 0.6 },
    monthly: { temp: 22 - i, rain: 40, hot: 3, soil: 0.4 },
    ...(i === 1 && year === 2023
      ? { scene_error: missing }
      : {
          scene: {
            ...source,
            image,
            date: year + "-07-14",
            item: "test-" + year,
            coverage: 0.9,
            ndvi: 0.45,
            ndmi: 0.12,
          },
        }),
  })),
}));

function dataset(mixed: boolean): Dataset {
  const keys = [
    "temp",
    "rain",
    "hot",
    "soil",
    ...(mixed ? ["ndvi", "ndmi"] : []),
  ].map((k) => (mixed ? k + "_m07" : k));
  const lines = sites.flatMap((s) =>
    s.years.map((y) => {
      const w = (mixed ? y.monthly : y.annual)!;
      return [
        s.id,
        s.name,
        s.lat,
        s.lon,
        y.year,
        w.temp,
        w.rain,
        w.hot,
        w.soil,
        ...(mixed ? [y.scene?.ndvi, y.scene?.ndmi] : []),
      ].join(",");
    }),
  );
  // Perth lacks a usable scene in July 2023. Only 2022 is comparable for all six metrics.
  const period = { start: 2022, end: mixed ? 2022 : 2023 };
  return {
    csv_data: ["id,name,lat,lon,year," + keys.join(","), ...lines, ""].join(
      "\n",
    ),
    count: mixed ? 3 : 4,
    included: ["S1", "S2"],
    model: {
      reference: "S1",
      baseline: period,
      period,
      criteria: keys.map((key) => ({
        key,
        weight: 25,
        tolerance: 5,
        low: null,
        high: null,
      })),
    },
  };
}
const report: Report = {
  id: "b".repeat(64),
  created: "2025-01-01T00:00:00Z",
  query,
  sites,
  annual: dataset(false),
  mixed: dataset(true),
};

test.beforeEach(async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  await page.route("**/*", (route) =>
    new URL(route.request().url()).origin === origin
      ? route.continue()
      : route.abort(),
  );
});

async function download(page: Page, button: string, name: string) {
  const wait = page.waitForEvent("download");
  await page
    .locator(".woWorkspace")
    .getByRole("button", { name: button, exact: true })
    .click();
  const file = await wait;
  expect(file.suggestedFilename()).toBe(name);
  let text = "";
  const stream = await file.createReadStream();
  stream.setEncoding("utf8");
  for await (const chunk of stream) text += chunk;
  return text;
}

for (const mixed of [true, false]) {
  test(
    "world history, gaps, exports and real analogue ranking · " +
      (mixed ? "monthly" : "annual"),
    async ({ page }) => {
      const { id, created } = report;
      await page.route("**/v2/world/**", (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path === "/v2/world/job") return route.fulfill({ json: {} });
        if (path === "/v2/world/reports")
          return route.fulfill({ json: [{ id, query, created, scenes: 3 }] });
        if (path === "/v2/world/reports/" + id)
          return route.fulfill({ json: report });
        return route.abort();
      });
      await page.goto("/map/?view=monde");
      const view = page.locator(".woWorkspace");
      await expect(view.getByLabel("Historique mondial")).toHaveValue(id);
      await view.getByRole("button", { name: /Perth/ }).click();
      if (mixed) {
        await view.getByLabel("Année 2023", { exact: true }).click();
        await expect(view).toContainText(missing);
        await expect(view.locator(".woPhoto img")).toHaveCount(0);
        const vegetation = view
          .locator(".woMetric")
          .filter({ hasText: "NDVI" });
        await expect(vegetation).toContainText("Indisponible");
        await expect(view.locator(".woTrend")).toContainText("1/2");
        const rain = view
          .locator(".woMetric")
          .filter({ hasText: "Précipitations" });
        await expect(rain).toContainText("40 mm");
        await rain.click();
        await expect(view.locator(".woTrend")).toContainText("2/2");
        await view.getByLabel("Année 2022", { exact: true }).click();
        const photo = view.locator(".woPhoto img");
        await expect(photo).toHaveAttribute(
          "src",
          "data:image/png;base64," + image,
        );
        await expect(photo).toHaveJSProperty("naturalWidth", 1);
        await expect(vegetation).toContainText("0,45");
      } else {
        await view.getByRole("button", { name: "Météo annuelle" }).click();
        await expect(view.locator(".woMetric")).toHaveCount(4);
        await expect(
          view.locator(".woMetric").filter({ hasText: "Précipitations" }),
        ).toContainText("900");
        const json = await download(
          page,
          "Rapport JSON",
          "orbitrisk-rapport.json",
        );
        expect(JSON.parse(json)).toEqual(report);
      }
      const values = mixed ? report.mixed! : report.annual;
      expect(await download(page, "CSV", "orbitrisk-observations.csv")).toBe(
        values.csv_data,
      );
      const comparison = page.waitForResponse(
        (r) =>
          r.url().endsWith("/v2/analogues") &&
          r.request().method() === "POST" &&
          r.request().postDataJSON().csv_data === values.csv_data,
      );
      await view
        .getByRole("button", { name: "Comparer dans Analogues" })
        .click();
      const response = await comparison;
      expect(response.ok()).toBe(true);
      expect(response.request().postDataJSON().model).toEqual(values.model);
      await expect(page.locator(".anFocus")).toContainText("Perth");
      await expect(page.locator(".anFocus")).toContainText(
        mixed ? "1 année complète" : "2 années complètes",
      );
      await expect(page.locator(".anTable button")).toHaveCount(mixed ? 6 : 4);
      await expect(page.locator(".woPair img")).toHaveCount(mixed ? 2 : 0);
      if (mixed) {
        await expect(page.locator(".woPair")).toContainText("Perth");
        await expect(page.locator(".woPair")).toContainText("14 juil. 2022");
      }
    },
  );
}

test("world site form, map selection, duplicate checks and job cancellation", async ({
  page,
}) => {
  let submitted: Study | undefined;
  let stopped = false;
  const job = {
    id: "operation",
    state: "running",
    step: 1,
    total: 1,
    detail: "Chargement météo",
  };
  await page.route("**/v2/world/**", (route) => {
    const req = route.request(),
      path = new URL(req.url()).pathname;
    if (path === "/v2/world/reports") return route.fulfill({ json: [] });
    if (path === "/v2/world/job/operation" && req.method() === "DELETE") {
      stopped = true;
      return route.fulfill({ json: { ...job, stopping: true } });
    }
    if (path !== "/v2/world/job") return route.abort();
    if (req.method() === "POST") {
      submitted = req.postDataJSON();
      return route.fulfill({ json: job, status: 202 });
    }
    return route.fulfill({
      json: stopped
        ? { ...job, state: "cancelled", detail: "Analyse annulée" }
        : submitted
          ? job
          : {},
    });
  });
  await page.goto("/map/?view=analogues");
  await page.getByRole("button", { name: "Satellite + météo" }).click();
  const view = page.locator(".woWorkspace");
  const launch = view.getByRole("button", { name: "Lancer l’analyse" });
  const add = view.getByRole("button", { name: "Ajouter", exact: true });
  await view.getByRole("button", { name: "Vider la liste" }).click();
  await expect(launch).toBeDisabled();
  await view.getByRole("button", { name: "Monde entier" }).click();
  await view.locator(".wpPicker canvas").click();
  await expect(view.getByLabel("Latitude")).not.toHaveValue("");
  await expect(view.getByLabel("Longitude")).not.toHaveValue("");
  await add.click();
  await view.getByRole("button", { name: "Retirer Site 1" }).click();
  await view.getByLabel("Nom du site").fill("Perth");
  await view.getByLabel("Latitude").fill("-31.95003");
  await view.getByLabel("Longitude").fill("115.85999");
  await add.click();
  await expect(view.locator(".woTags")).toContainText("-31.95, 115.86");
  await view.getByLabel("Latitude").fill("-31.95");
  await view.getByLabel("Longitude").fill("115.86");
  await add.click();
  await expect(view.getByRole("alert")).toContainText("existe déjà");
  await expect(launch).toBeDisabled();
  await view.getByRole("button", { name: "Effacer la saisie" }).click();
  await view.getByLabel("Sources").selectOption("annual");
  await expect(view.getByLabel(/Mois observé/)).toHaveCount(0);
  await view.getByLabel("Première année").selectOption("1991");
  await view.getByLabel("Dernière année").selectOption("2020");
  await launch.click();
  await expect(view.getByRole("status")).toContainText("Chargement météo");
  expect(submitted).toEqual({
    sites: [query.sites[1]],
    start: 1991,
    end: 2020,
    month: null,
  });
  await view.getByRole("button", { name: "Arrêter" }).click();
  await expect(view.getByRole("status")).toContainText("Analyse annulée");
  expect(stopped).toBe(true);
  await expect(launch).toBeEnabled();
});

test("long annual series compare two disjoint decades and remain usable on mobile", async ({
  page,
}) => {
  const series = {
    ...report,
    query: {
      sites: query.sites.slice(0, 1),
      start: 1981,
      end: 2025,
      month: null,
    },
    sites: [
      {
        ...sites[0],
        years: Array.from({ length: 45 }, (_, i) => ({
          year: 1981 + i,
          annual: { temp: i * 0.1, rain: 400, soil: 0.4, hot: i },
        })),
      },
    ],
    annual: { count: 45, included: [], csv_data: "" },
    mixed: undefined,
  };
  await page.route("**/v2/world/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/job")) return route.fulfill({ json: {} });
    if (path.endsWith("/reports"))
      return route.fulfill({
        json: [
          {
            id: series.id,
            query: series.query,
            created: series.created,
            scenes: 0,
          },
        ],
      });
    return route.fulfill({ json: series });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/?view=monde");
  const decades = page.locator(".woDecades");
  await expect(decades).toContainText("1981–1990 0,45 °C");
  await expect(decades).toContainText("2016–2025 3,95 °C");
  await expect(decades).toContainText("Écart +3,5 °C");
  await page.getByLabel("Année observée").selectOption("2008");
  await page.locator(".woMetric").filter({ hasText: "Jours" }).click();
  await expect(decades).toContainText("Écart +35 j");
  await expect(
    page.getByRole("button", { name: "Comparer dans Analogues" }),
  ).toBeDisabled();
  expect(
    await page
      .locator(".woScroll")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
});
