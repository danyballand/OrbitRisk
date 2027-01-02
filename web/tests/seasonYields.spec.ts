import { expect, test, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import type { YieldData } from "../src/seasonYieldData";

const root = (page: Page) =>
  page.getByRole("region", { name: "Observatoire agricole" });
async function open(page: Page, opts = "") {
  const response = page.waitForResponse(
    (r) => r.ok() && r.url().includes("/v2/observatory/yields/"),
  );
  await page.goto("/map/?view=observatoire&tab=rendements" + opts);
  const data = (await (await response).json()) as YieldData;
  await expect(root(page).locator(".syGrid")).toBeVisible();
  return data;
}

test("les rendements, le modèle et la carte partagent la sélection", async ({
  page,
}) => {
  const d = await open(
    page,
    "&zone=28&crop=wheat&year=2024&month=7&panel=microwave",
  );
  const v = root(page);
  const crop = v.getByRole("article", { name: "Rendement du département" });
  const row = d.rows.find(
    (r) => r.year === 2024 && r.month === 7 && r.code === "28",
  )!;
  await expect(crop.locator(".obMetrics strong")).toHaveText(
    [
      row.microwave.predictions!.baseline!,
      row.microwave.predictions!.nonlinear!,
      row.actual,
    ].map((n) => number(n) + " t/ha"),
  );
  await expect(v.locator(".syStatus")).toContainText("rétrospective");
  await expect(
    v.getByRole("table", { name: "Erreur par modèle" }).locator("tbody tr"),
  ).toHaveCount(6);
  await expect(v.getByText(/Le gain dépend/)).toBeVisible();
  await v.getByRole("button", { name: "+ Humidité ESA", exact: true }).click();
  await expect(v.getByLabel("Modèle", { exact: true })).toHaveValue(
    "satellite",
  );
  await v.getByLabel("Carte", { exact: true }).selectOption("moisture");
  await expect(
    v.getByRole("group", { name: "France · Humidité de surface" }),
  ).toBeVisible();
  await v
    .locator('.harvestMap path[aria-label^="Gironde (33)"]')
    .press("Enter");
  await expect(v.getByLabel("Département", { exact: true })).toHaveValue("33");
  await expect(
    v.getByRole("article", { name: "Mesures du printemps" }),
  ).toContainText("26,1 %");
  await page.reload();
  await expect(
    root(page).getByLabel("Département", { exact: true }),
  ).toHaveValue("33");
  await expect(root(page).getByLabel("Carte", { exact: true })).toHaveValue(
    "moisture",
  );
});

test("l'année 2025 reste sans humidité ESA et propose un autre test", async ({
  page,
}) => {
  await open(page, "&year=2025&zone=28&panel=microwave");
  const v = root(page);
  await expect(v.getByText(/Humidité satellite indisponible/)).toBeVisible();
  await v.getByLabel("Récoltes comparées").selectOption("annual");
  await expect(v.getByText(/Aucune récolte vérifiable/)).toBeVisible();
  await v.getByRole("button", { name: "Étudier 2025 sans satellite" }).click();
  await expect(v.getByLabel("Données utilisées")).toHaveValue("reserve");
  await expect(
    v.getByRole("table", { name: "Erreur par modèle" }).locator("tbody tr"),
  ).toHaveCount(5);
  await v.getByLabel("Récoltes comparées").selectOption("paired");
  await expect(v.locator(".sySample b")).toContainText("317 récoltes");
  await v.locator(".syChart button").first().click();
  await expect(v.getByLabel("Campagne", { exact: true })).toHaveValue("2021");
});

test("le rejeu daté exclut le sol et les éditions tardives", async ({
  page,
}) => {
  const d = await open(page, "&crop=wine&panel=dated&year=2024&month=5");
  const v = root(page);
  await expect(v.locator(".syStatus")).toContainText("Simulation datée");
  await expect(v.getByText(/Référence insuffisante/)).toBeVisible();
  await expect(
    v.getByLabel("Carte", { exact: true }).locator('option[value="moisture"]'),
  ).toHaveCount(0);
  await v.getByLabel("Échéance", { exact: true }).selectOption("7");
  await expect(v.locator(".sySample b")).toContainText("294 récoltes");
  const download = page.waitForEvent("download");
  await v.locator(".obDownload").click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-yields-wine-" + d.version.slice(0, 10) + ".zip",
  );
  await v.getByLabel("Culture", { exact: true }).selectOption("maize");
  await expect(v.getByLabel("Données utilisées")).toHaveValue("microwave");
  await expect(
    v.getByLabel("Données utilisées").locator('option[value="dated"]'),
  ).toHaveCount(0);
  await expect(
    v.getByRole("article", { name: "Rendement du département" }),
  ).toContainText("t/ha");
});

test("les cinq cultures et les valeurs de repli restent lisibles sur mobile", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await open(page, "&panel=oops&method=x&zone=x&layer=z&year=0&month=3");
  const v = root(page);
  await expect(v.getByLabel("Modèle", { exact: true })).toHaveValue(
    "nonlinear",
  );
  for (const [crop, width] of [
    ["potato", 320],
    ["carrot", 375],
    ["wine", 641],
    ["maize", 944],
    ["wheat", 1300],
  ] as const) {
    await page.setViewportSize({ width, height: 820 });
    await v.getByLabel("Culture", { exact: true }).selectOption(crop);
    await expect(v.getByLabel("Culture", { exact: true })).toHaveValue(crop);
    await v.locator("summary").last().click();
    await expect
      .poll(() =>
        v
          .locator(
            ".obScroll,.obNav,.obTools,.syGrid article,.sySample,.syChart,table",
          )
          .evaluateAll((els) =>
            els
              .filter((e) => e.scrollWidth - e.clientWidth > 1)
              .map((e) => e.className),
          ),
      )
      .toEqual([]);
  }
  expect(errors).toEqual([]);
});
