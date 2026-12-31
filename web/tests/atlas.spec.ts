import { expect, test, type Locator, type Page } from "@playwright/test";

async function submit(page: Page, button: Locator) {
  const sent = page.waitForRequest(
    (r) => r.method() === "POST" && r.url().endsWith("/v2/atlas/job"),
  );
  await button.click();
  return (await sent).postDataJSON();
}

test.beforeEach(async ({ page, baseURL }) => {
  const origin = new URL(baseURL!).origin;
  const job = {
    id: "region",
    state: "running",
    step: 2,
    total: 5,
    detail: "Lecture de TerraClimate",
  };
  let running = false,
    stopped = false;
  await page.route("**/*", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) return route.abort();
    if (!url.pathname.startsWith("/v2/atlas/")) return route.continue();
    switch (request.method() + " " + url.pathname) {
      case "GET /v2/atlas/reports":
        return route.fulfill({ json: [] });
      case "GET /v2/atlas/job":
        return route.fulfill({
          json: stopped
            ? { ...job, state: "cancelled", detail: "Analyse annulée" }
            : running
              ? job
              : {},
        });
      case "POST /v2/atlas/job":
        running = true;
        return route.fulfill({ json: job, status: 202 });
      case "DELETE /v2/atlas/job/region":
        stopped = true;
        return route.fulfill({ json: { ...job, stopping: true } });
      default:
        return route.abort();
    }
  });
});

test("atlas presets, native grid, study dates and satellite availability on mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/?view=atlas");
  const view = page.locator(".atWorkspace");
  const name = view.getByLabel("Nom de l’étude");
  const start = view.getByLabel("Première année");
  const end = view.getByLabel("Dernière année");
  const land = view.getByLabel("Occupation du sol");
  const site = view.getByLabel("Sol, relief et soleil");
  const launch = view.getByRole("button", { name: "Lancer l’analyse" });
  await expect(name).toHaveValue("Bretagne");
  await expect(view.getByLabel("Historique régional")).toBeDisabled();
  await expect(start).toHaveValue("1981");
  await expect(end).toHaveValue("2025");
  await expect(land).toBeChecked();
  await expect(site).toBeChecked();
  await expect(site).toHaveAccessibleDescription(
    /Cartes fixes.*Rayonnement solaire mensuel.*Téléchargements supplémentaires/,
  );
  await expect(view).toContainText("2017–2023");
  for (const [region, grid] of [
    ["Bretagne", "125 × 49"],
    ["Gironde", "48 × 43"],
    ["Marne", "51 × 28"],
  ]) {
    const choice = view.getByRole("button", { name: region, exact: true });
    if (region !== "Bretagne") await choice.click();
    await expect(choice).toHaveAttribute("aria-pressed", "true");
    await expect(name).toHaveValue(region);
    await expect(view.locator(".asSize")).toContainText(grid);
  }
  await name.fill("  ");
  await expect(launch).toBeDisabled();
  await name.fill("Marne");
  await end.selectOption("2016");
  await expect(land).toBeDisabled();
  await expect(land).not.toBeChecked();
  await expect(site).toBeChecked();
  await site.uncheck();
  await expect(launch).toBeEnabled();
  await start.selectOption("2024");
  await expect(end).toHaveValue("2025");
  await expect(land).toBeDisabled();
  await end.selectOption("2023");
  await expect(start).toHaveValue("2022");
  await expect(land).toBeChecked();
  await expect(view).toContainText("2022–2023");
  await land.uncheck();
  await expect(site).not.toBeChecked();
  await expect(launch).toBeEnabled();
  expect(
    await view
      .locator(".atScroll")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await land.check();
  expect(await submit(page, launch)).toMatchObject({
    name: "Marne",
    start: 2022,
    end: 2023,
    land: true,
    site: false,
  });
});

test("atlas drawing requires three vertices and supports undo and cancellation", async ({
  page,
}) => {
  await page.goto("/map/?view=atlas");
  const view = page.locator(".atSetup");
  const button = (name: string) =>
    view.getByRole("button", { name, exact: true });
  const canvas = view.locator(".atlasMap canvas");
  await expect(button("Cadrer la zone")).toBeVisible();
  await button("Tracer une zone").click();
  await expect(button("Lancer l’analyse")).toBeDisabled();
  await button("Annuler").click();
  await expect(view.getByLabel("Nom de l’étude")).toHaveValue("Bretagne");
  await button("Tracer une zone").click();
  await canvas.click({ position: { x: 220, y: 140 } });
  await canvas.click({ position: { x: 380, y: 140 } });
  const validate = button("Valider le tracé");
  await expect(validate).toBeDisabled();
  await canvas.click({ position: { x: 300, y: 250 } });
  await expect(validate).toBeEnabled();
  await button("Retirer un sommet").click();
  await expect(validate).toBeDisabled();
  await canvas.click({ position: { x: 305, y: 245 } });
  await validate.click();
  await expect(view.getByLabel("Nom de l’étude")).toHaveValue("Zone dessinée");
  await expect(button("Lancer l’analyse")).toBeEnabled();
});

test("atlas rejects invalid contours, submits only imported geometry and preserves it on stop", async ({
  page,
}) => {
  await page.goto("/map/?view=atlas");
  const view = page.locator(".atWorkspace");
  const name = view.getByLabel("Nom de l’étude");
  const launch = view.getByRole("button", { name: "Lancer l’analyse" });
  const upload = (geometry: unknown) =>
    view.getByLabel("Contour GeoJSON").setInputFiles({
      name: "zone.geojson",
      mimeType: "application/geo+json",
      buffer: Buffer.from(JSON.stringify(geometry)),
    });
  const invalid = async (coordinates: number[][], reason: string) => {
    await upload({ type: "Polygon", coordinates: [coordinates] });
    await expect(view.getByRole("alert")).toContainText(reason);
    await expect(launch).toBeDisabled();
    await expect(name).toHaveValue("Bretagne");
    await view.getByRole("button", { name: "Garder la zone" }).click();
    await expect(launch).toBeEnabled();
  };
  await invalid(
    [
      [0, 0],
      [1, 1],
      [0, 1],
      [0, 0, 1],
    ],
    "sans altitude",
  );
  await invalid(
    [
      [0, 0],
      [6, 0],
      [6, 6],
      [0, 0],
    ],
    "23 000 mailles",
  );
  await invalid(
    [
      [0, 82],
      [1, 82],
      [1, 83],
      [0, 82],
    ],
    "latitude",
  );
  await invalid(Array(10001).fill([0, 0]), "10 000 coordonnées");
  // The northern edge lies exactly on a grid line, despite floating-point noise.
  const geometry = {
    type: "MultiPolygon",
    coordinates: [
      [
        [
          [-5, 33],
          [-4.9, 33],
          [-5, 1000 / 30],
          [-5, 33],
        ],
      ],
    ],
  };
  await upload({
    type: "Feature",
    properties: { name: "Terrain", private: "omit" },
    geometry,
  });
  await expect(name).toHaveValue("Terrain");
  await expect(view.locator(".asSize")).toContainText("3 × 10");
  await name.fill("  Essai  ");
  await view.getByLabel("Première année").selectOption("2001");
  await view.getByLabel("Dernière année").selectOption("2011");
  expect(await submit(page, launch)).toEqual({
    zone: { type: "Feature", properties: {}, geometry },
    name: "Essai",
    start: 2001,
    end: 2011,
    land: false,
    site: true,
  });
  await expect(view.getByRole("status")).toContainText(
    "Lecture de TerraClimate",
  );
  await view.getByRole("button", { name: "Arrêter" }).click();
  await expect(view.getByRole("alert")).toContainText("Analyse annulée");
  await expect(name).toHaveValue("Essai");
  await expect(view.locator(".asSize")).toContainText("3 × 10");
  await expect(launch).toBeEnabled();
});

test("atlas can repeat a legacy study with site data while keeping its original archive", async ({
  page,
}) => {
  const zone = {
    type: "Feature",
    properties: {},
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [0, 47],
          [0.02, 47],
          [0, 47.02],
          [0, 47],
        ],
      ],
    },
  };
  const query = { name: "Coteau", start: 2012, end: 2013, land: false, zone };
  const summary = {
    name: query.name,
    start: query.start,
    end: query.end,
    land: query.land,
    count: 1,
  };
  const report = {
    query,
    years: [2012, 2013],
    km2: 1,
    landYears: [],
    land: null,
    cells: [
      {
        ...zone,
        properties: { id: 0, code: "a", lat: 47.01, lon: 0.01, km2: 1 },
      },
    ],
    weather: { source: "fixture", url: "https://example.test/" },
    warnings: [],
    layers: { temp_long: [[14], [15]], rain: [[750], [780]] },
  };
  await page.route("**/v2/atlas/reports", (r) =>
    r.fulfill({
      json: [
        { ...summary, id: "previous" },
        { ...summary, id: "other", site: true },
      ],
    }),
  );
  await page.route("**/v2/atlas/reports/previous", (r) =>
    r.fulfill({ json: report }),
  );
  await page.goto("/map/?view=atlas");
  const view = page.locator(".atWorkspace");
  const history = view.getByLabel("Historique régional");
  const upgrade = view.getByRole("button", { name: "Ajouter sol et relief" });
  await expect(history).toHaveValue("previous");
  await expect(history.locator('[value="previous"]')).toContainText("Standard");
  await expect(history.locator('[value="other"]')).toContainText("Enrichie");
  await view.getByRole("button", { name: "Nouvelle étude" }).click();
  await expect(view.getByLabel("Sol, relief et soleil")).toBeChecked();
  await view.getByRole("button", { name: "Résultats" }).click();
  expect(await submit(page, upgrade)).toEqual({ ...query, site: true });
  await view.getByRole("button", { name: "Arrêter" }).click();
  await expect(view.getByRole("alert")).toContainText("Analyse annulée");
  await expect(history).toHaveValue("previous");
  await expect(upgrade).toBeEnabled();
});
