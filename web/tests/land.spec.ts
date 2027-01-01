import { test, expect, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import { climateProfiles, sign } from "../src/observatoryData";
import { layers, percent, type Land } from "../src/landData";

const root = (p: Page) =>
  p.getByRole("region", { name: "Observatoire agricole" });
async function open(page: Page, params = "") {
  const response = page.waitForResponse(
    (r) => r.ok() && new URL(r.url()).pathname === "/v2/observatory/land",
  );
  await page.goto("/map/?view=observatoire&tab=potentiel" + params);
  const data = (await (await response).json()) as Land;
  await expect(root(page).locator(".esChart canvas")).toBeVisible();
  return data;
}

test("les quatre critères sont cumulatifs, par profil, période et plafond", async ({
  page,
}) => {
  const d = await open(page, "&cell=3688&cap=200");
  const box = root(page);
  const cell = d.cells.findIndex((c) => c.id === 3688);
  const metrics = box.locator(".obMetrics strong");
  await expect(metrics.nth(1)).toHaveText("29,94 %");
  for (const [i, k] of climateProfiles.entries()) {
    const cap = d.caps[i],
      y = d.periods[i],
      series = d.results[k].shares[cell];
    await box.getByLabel("Profil agricole").selectOption(k);
    await box.getByLabel("Décennie du potentiel").selectOption(String(y));
    await box.getByLabel("Déficit moyen maximal").selectOption(String(cap));
    const start = series[0][3 + i],
      current = series[i][3 + i];
    await expect(metrics).toHaveText([
      percent(start),
      percent(current),
      sign(current - start, 2) + " pt",
    ]);
    await expect(box.locator(".lpBar b")).toHaveText(
      [...series[i].slice(0, 3), current].map(percent),
    );
  }
  await page.reload();
  await expect(root(page).getByLabel("Profil agricole")).toHaveValue("carrot");
  await expect(root(page).getByLabel("Déficit moyen maximal")).toHaveValue(
    "400",
  );
});

test("la carte et les cinq périodes Landsat suivent la maille choisie", async ({
  page,
}) => {
  const d = await open(page, "&cell=3688");
  const box = root(page),
    canvas = box.locator(".esChart canvas");
  for (const [k, l] of Object.entries(layers)) {
    await box.getByLabel("Indicateur cartographié").selectOption(k);
    await expect(canvas).toHaveAttribute(
      "aria-label",
      "Carte mondiale · " + l.title,
    );
  }
  await canvas.press("ArrowRight");
  const id = Number(await box.getByLabel("Centre de la maille").inputValue());
  expect(id).not.toBe(3688);
  const c = d.cells.find((r) => r.id === id)!;
  await expect(box.locator(".lpEpochs b")).toHaveText(c.crop.map(percent));
  await box.locator(".lpEpochs button").first().click();
  await expect(box.getByLabel("Indicateur cartographié")).toHaveValue("crop");
  await expect(page).toHaveURL(/epoch=2003/);
  await box.getByLabel("Période Landsat").selectOption("2015");
  await expect(box.locator(".lpGrid .obBadge")).toHaveText(percent(c.crop[3]));
  await expect(box.locator(".lpSoil dd").first()).toHaveText(number(c.ph));
  await expect(box.locator(".lpWater rect")).toHaveCount(d.years.length);
});

test("le modèle annuel suit le département et reste indépendant du seuil cartographique", async ({
  page,
}) => {
  const d = await open(
    page,
    "&profile=pinot&method=terrain&campaign=2023&department=33",
  );
  const box = root(page),
    stats = box.getByRole("table", { name: "Erreurs de rendement" });
  const table = box.getByRole("table", { name: "Rendements du département" });
  const replay = d.results.pinot.backtest;
  const season = replay.annual.find((r) => r.year === 2023)!;
  const row = replay.rows.find((r) => r.code === "33" && r.year === 2023)!;
  await expect(
    stats.locator("tbody tr").last().locator("td").first(),
  ).toHaveText(number(season.terrain, 3));
  await expect(box.locator(".obNote")).toContainText("tous les vins");
  const active = table.locator('tr[data-active="true"] td');
  await expect(active.nth(0)).toHaveText(number(row.actual));
  await expect(active.nth(2)).toHaveText(number(row.terrain));
  await stats
    .getByRole("button", { name: "Climat + eau", exact: true })
    .click();
  await expect(active.nth(2)).toHaveText(number(row.water));
  const content = await stats.innerText();
  await box.getByLabel("Déficit moyen maximal").selectOption("100");
  expect(await stats.innerText()).toBe(content);
  await box.getByLabel("Campagne testée").selectOption("all");
  await expect(
    stats.locator("tbody tr").first().locator("td").first(),
  ).toHaveText(number(replay.summary.baseline, 3));
});

test("les paramètres invalides sont récupérés et le ZIP correspond à la version chargée", async ({
  page,
}) => {
  const d = await open(
    page,
    "&layer=x&cap=0&cell=-5&period=1800&profile=x&epoch=2017",
  );
  const box = root(page);
  await expect(box.getByLabel("Profil agricole")).toHaveValue("potato");
  await expect(box.getByLabel("Centre de la maille")).toHaveValue("3688");
  await expect(box.getByLabel("Décennie du potentiel")).toHaveValue("2025");
  await expect(box.getByLabel("Déficit moyen maximal")).toHaveValue("300");
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    box.getByRole("button", { name: "Télécharger ZIP" }).click(),
  ]);
  expect(file.suggestedFilename()).toBe(
    "orbitrisk-land-" + d.version.slice(0, 10) + ".zip",
  );
  expect(await file.failure()).toBeNull();
});
test("la carte reste utilisable à 320 pixels et retrouve les sélections", async ({
  page,
}) => {
  await open(page);
  const box = root(page);
  await box.getByLabel("Pays de repère").selectOption({ label: "Australie" });
  await box.getByRole("button", { name: "Territoires", exact: true }).click();
  await expect(box.locator(".esGrid")).toBeVisible();
  await box.getByRole("button", { name: "Potentiel", exact: true }).click();
  await expect(box.getByLabel("Pays de repère")).toHaveValue("Australie");
  for (const width of [920, 760, 560, 375, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const overflow = await box
      .locator(".obScroll,.obNav,.lpGrid article,.lpChoice,.obTools")
      .evaluateAll((nodes) =>
        nodes
          .filter((n) => n.scrollWidth > n.clientWidth + 1)
          .map((n) => n.className || n.tagName),
      );
    expect(overflow, "largeur " + width).toEqual([]);
  }
});
