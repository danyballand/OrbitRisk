import { expect, test, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import { climateProfiles, sign } from "../src/observatoryData";
import { coordinates, fit, world, type Earth } from "../src/earthShiftData";

const root = (page: Page) =>
  page.getByRole("region", { name: "Observatoire agricole" });
const metric = (page: Page) =>
  root(page).locator(".esGrid .obMetrics").first().locator("strong");
const selected = (page: Page) => root(page).getByLabel("Centre de la maille");
async function open(page: Page, params = "") {
  const request = page.waitForResponse(
    (r) => r.ok() && new URL(r.url()).pathname === "/v2/observatory/earth",
  );
  await page.goto("/map/?view=observatoire&tab=territoires" + params);
  const data = (await (await request).json()) as Earth;
  await expect(root(page).locator(".esChart canvas")).toBeVisible();
  return data;
}

test("les quatre profils affichent la bonne décennie et les trois pondérations", async ({
  page,
}) => {
  const data = await open(page, "&cell=3688&year=2013");
  const panel = root(page);
  await expect(selected(page)).toHaveValue("3688");
  const first = data.years[9];
  for (const profile of climateProfiles) {
    await panel.getByLabel("Profil climatique").selectOption(profile);
    const cell = data.results[profile].cells.find((c) => c.id === 3688)!;
    const scores = cell.windows;
    await expect(metric(page)).toHaveText([
      number(scores[0]),
      number(scores[2013 - first]),
      sign(scores[2013 - first] - scores[0], 2) + " pt",
    ]);
    await expect(panel.locator(".esWeights strong")).toHaveText(
      [cell.change50, scores.at(-1)! - scores[0], cell.change90].map(
        (x) => sign(x, 2) + " pt",
      ),
    );
  }
  await panel
    .getByRole("combobox", { name: "Indicateur", exact: true })
    .selectOption("score");
  const slider = panel.getByRole("slider");
  await slider.press("End");
  await panel.getByRole("button", { name: "Lire les décennies" }).click();
  await expect(slider).toHaveValue(String(first + 10));
  await expect
    .poll(async () => Number(await slider.inputValue()))
    .toBeGreaterThan(first + 10);
  await panel.getByRole("button", { name: "Suspendre" }).click();
  await slider.press("Home");
  await page.reload();
  await expect(
    root(page).getByRole("combobox", { name: "Indicateur", exact: true }),
  ).toHaveValue("score");
  await expect(slider).toHaveValue(String(first + 10));
  await expect(panel.getByLabel("Profil climatique")).toHaveValue("carrot");
});

test("la carte sépare mailles valides et exclues et suit le clavier et le panoramique", async ({
  page,
}) => {
  const data = await open(page, "&cell=3688");
  const panel = root(page);
  const map = panel.locator(".esChart canvas");
  const { width, height } = (await map.boundingBox())!;
  const { cols, rows } = data.grid;
  const position = (id: number) => ({
    x: (((id % cols) + 0.5) * width) / cols,
    y: ((Math.floor(id / cols) + 0.5) * height) / rows,
  });
  const missing = data.excluded.find(
    (id) =>
      Math.abs((id % cols) - cols / 2) < 20 &&
      Math.abs(Math.floor(id / cols) - rows / 2) < 10,
  )!;
  await map.hover({ position: position(missing) });
  await expect(panel.locator(".esTip")).toContainText("Données insuffisantes");
  await map.click({ position: position(missing) });
  await expect(selected(page)).toHaveValue("3688");
  const south = data.cells.find(
    (c) => c.lat < 0 && c.lat > -45 && c.lon < -45 && c.lon > -70,
  )!;
  await map.click({ position: position(south.id) });
  await expect(selected(page)).toHaveValue(String(south.id));
  await expect(panel.locator(".esGrid caption")).toContainText(
    "octobre à avril",
  );
  await expect(
    panel.getByRole("heading", {
      name: south.name + " · " + coordinates(south),
    }),
  ).toBeVisible();
  const east = data.cells.find(
    (c) => c.lat === south.lat && c.lon > south.lon,
  )!;
  await map.press("ArrowRight");
  await expect(selected(page)).toHaveValue(String(east.id));
  await panel.getByRole("button", { name: "Zoom avant" }).click();
  const box = (await map.boundingBox())!;
  const x = box.x + box.width / 2,
    y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + width / 6, y, { steps: 5 });
  await page.mouse.up();
  await expect(selected(page)).toHaveValue(String(east.id));
  await panel.getByRole("button", { name: "Vue mondiale" }).click();
  await expect(
    panel.getByRole("button", { name: "Zoom arrière" }),
  ).toBeDisabled();
  await map.click({ position: position(3688) });
  await expect(selected(page)).toHaveValue("3688");
});

test("les zones sont classées par surface et cadrées de part et d’autre de l’antiméridien", async ({
  page,
}) => {
  const data = await open(page, "&profile=pinot&year=2004");
  const { grid } = data;
  const left = grid.cols * Math.floor(grid.rows / 2);
  const dateLine = fit(grid, [left, left + grid.cols - 1]);
  expect(dateLine.x).toBe(0);
  expect(dateLine.zoom).toBeGreaterThan(world(grid).zoom);
  const panel = root(page);
  for (const direction of [1, -1]) {
    const label = direction === 1 ? "Progrès" : "Recul";
    const zones = data.results.pinot.zones.filter(
      (z) => z.direction === direction,
    );
    await panel.getByRole("button", { name: label, exact: true }).click();
    const list = panel.locator(".esZones button");
    await expect(list).toHaveCount(zones.length);
    const max = zones.reduce((a, b) => (a.area >= b.area ? a : b));
    await expect(list.first()).toContainText(number(max.area, 0) + " km²");
    await list.first().click();
    await expect(selected(page)).toHaveValue(String(max.center));
    await expect(
      panel.getByRole("combobox", { name: "Indicateur", exact: true }),
    ).toHaveValue("persistent");
    await expect(panel.getByRole("slider")).toHaveCount(0);
    await expect(
      panel.locator(".esGrid").getByText(/La zone encadrée/),
    ).toContainText(sign(max.change, 2) + " pt");
    await expect
      .poll(() => new URL(page.url()).searchParams.get("year"))
      .toBe(String(data.years.at(-1)));
  }
});

test("le téléchargement et les liens entre sources renvoient à la même maille", async ({
  page,
}) => {
  const data = await open(page, "&profile=potato&year=2003&layer=score");
  const panel = root(page);
  for (const type of ["regions", "points"] as const) {
    const rows = data.checks[type];
    const target = rows.find((r) => r.cell !== null && r.scores)!;
    await panel.getByLabel("Source de comparaison").selectOption(type);
    const table = panel.locator(".ecRows");
    await expect(table.locator("tbody tr")).toHaveCount(rows.length);
    const button = table.getByRole("button", {
      name: target.name,
      exact: true,
    });
    await button.click();
    await expect(selected(page)).toHaveValue(String(target.cell));
    await expect(panel.getByRole("slider")).toHaveValue(
      String(data.years.at(-1)),
    );
    await expect(
      panel.getByRole("combobox", { name: "Indicateur", exact: true }),
    ).toHaveValue("change");
  }
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    panel.getByRole("button", { name: "Télécharger ZIP" }).click(),
  ]);
  expect(file.suggestedFilename()).toBe(
    "orbitrisk-earth-" + data.version.slice(0, 10) + ".zip",
  );
  expect(await file.failure()).toBeNull();
});

test("les sélections restent lisibles sur mobile et après un changement de pays", async ({
  page,
}) => {
  const data = await open(page, "&cell=-1&layer=absent&year=1777");
  const panel = root(page);
  const name = data.cells.find((c) => c.name === "Australie")!.name;
  await panel.getByLabel("Pays de repère").selectOption(name);
  const options = data.cells.filter((c) => c.name === name);
  await expect(selected(page).locator("option")).toHaveCount(options.length);
  await selected(page).selectOption(String(options[0].id));
  await panel.getByText("Source et couverture de la maille").click();
  await expect(panel.locator(".esGrid details")).toContainText(data.source);
  for (const width of [320, 375, 560, 780, 930, 1220, 1360]) {
    await page.setViewportSize({ width, height: 820 });
    await expect
      .poll(() =>
        panel
          .locator(
            ".obNav,.obTools,.obScroll,.esGrid,.esGrid article,.esGrid table,.esGrid .obMetrics,.earthCheck",
          )
          .evaluateAll((els) =>
            els
              .filter((e) => e.scrollWidth - e.clientWidth > 1)
              .map((e) => [e.className, e.scrollWidth - e.clientWidth]),
          ),
      )
      .toEqual([]);
  }
});
