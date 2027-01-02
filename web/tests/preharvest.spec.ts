import { expect, test, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import { type PreharvestData } from "../src/preharvestData";

const root = (page: Page) =>
  page.getByRole("region", { name: "Observatoire agricole" });
const bulletin = (page: Page) =>
  root(page).getByRole("article", { name: "Bulletin avant récolte" });
async function open(page: Page, opts = "") {
  const response = page.waitForResponse(
    (r) => r.ok() && new URL(r.url()).pathname === "/v2/observatory/preharvest",
  );
  await page.goto("/map/?view=observatoire&tab=avant" + opts);
  const d = (await (await response).json()) as PreharvestData;
  await expect(bulletin(page)).toBeVisible();
  return d;
}

test("les quantités de Gironde sont émises avant de dévoiler la récolte", async ({
  page,
}) => {
  const d = await open(page, "&zone=33&year=2025&month=7&panel=image");
  const b = bulletin(page);
  const r = d.rows.find(
    (x) => x.code === "33" && x.year === 2025 && x.month === 7,
  )!;
  const p = r.image.predictions!.satellite;
  await expect(b.locator(".obMetrics strong").first()).toHaveText(
    number(p.value) + " hl/ha",
  );
  await expect(b.getByRole("status")).toHaveCount(0);
  await expect(b.getByRole("table").locator("tbody tr")).toHaveCount(3);
  await b.getByRole("button", { name: "Voir la récolte observée" }).click();
  await expect(b.getByRole("status")).toContainText(
    number(r.actual) + " hl/ha",
  );
  await b.getByRole("button", { name: "Masquer la récolte" }).click();
  await expect(b.getByRole("status")).toHaveCount(0);
  const photos = root(page).locator(".pvPictures img");
  await expect(photos).toHaveCount(2);
  await photos.evaluateAll(async (nodes) =>
    Promise.all(nodes.map((el) => (el as HTMLImageElement).decode())),
  );
  expect(
    await photos
      .first()
      .evaluate((el) => (el as HTMLImageElement).naturalWidth),
  ).toBe(128);
  await expect(
    root(page).getByRole("table", {
      name: "Rendements déjà publiés",
      includeHidden: true,
    }),
  ).toHaveCount(1);
});

test("une édition trop tardive entraîne une abstention explicite", async ({
  page,
}) => {
  await open(page, "&zone=33&year=2024&month=5");
  const b = bulletin(page);
  await expect(b.locator(".obNote")).toContainText("Cinq rendements");
  await expect(b.locator(".obMetrics")).toHaveCount(0);
  await b.getByRole("button", { name: "1er juin" }).click();
  await expect(b.locator(".obMetrics")).toBeVisible();
  await expect(root(page).getByLabel("Date d’émission")).toHaveValue("6");
  await root(page)
    .getByLabel("Département", { exact: true })
    .selectOption("01");
  await expect(b.locator(".obNote")).toContainText("hors des 30 carrés");
  await root(page).getByLabel("Sources comparées").selectOption("station");
  await expect(
    root(page).getByLabel("Modèle", { exact: true }).locator("option"),
  ).toHaveCount(3);
  await expect(root(page).locator(".pvPictures")).toHaveCount(0);
});

test("les trois échéances sont comparées sur les mêmes récoltes et mêmes méthodes", async ({
  page,
}) => {
  const d = await open(page);
  const box = root(page);
  await box.getByLabel("Échantillon comparé").selectOption("paired");
  const stats = box.getByRole("table", { name: "Comparaison des méthodes" });
  const times = box.getByRole("table", { name: "Précision par échéance" });
  await expect(times.locator("tbody tr td:first-of-type")).toHaveText([
    "21",
    "21",
    "21",
  ]);
  await stats.getByRole("button", { name: "Températures + pluie" }).click();
  await expect(box.getByLabel("Modèle", { exact: true })).toHaveValue("water");
  await times.getByRole("button", { name: "1er mai" }).click();
  await expect(stats.locator('tr[data-active="true"] td').first()).toHaveText(
    number(d.summaries.image[5].paired.scores.water!.mae),
  );
  await box.getByLabel("Carte", { exact: true }).selectOption("risk");
  await expect(box.locator(".harvestMap")).toHaveAttribute("data-mode", "risk");
  await box.getByLabel("Sources comparées").selectOption("station");
  await expect(times.locator("tbody tr td:first-of-type")).toHaveText([
    "198",
    "198",
    "198",
  ]);
  await page.reload();
  await expect(box.getByLabel("Échantillon comparé")).toHaveValue("paired");
  await expect(box.getByLabel("Date d’émission")).toHaveValue("5");
});

test("le téléchargement reprend la version émise et les filtres invalides sont récupérés", async ({
  page,
}) => {
  const d = await open(
    page,
    "&zone=123&panel=x&month=13&year=2051&method=x&scope=x",
  );
  await expect(
    root(page).getByLabel("Département", { exact: true }),
  ).toHaveValue("33");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    root(page).getByRole("button", { name: "Télécharger ZIP" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe(
    "orbitrisk-preharvest-" + d.version.slice(0, 10) + ".zip",
  );
  expect(await download.failure()).toBeNull();
});

test("les onglets, images et tableaux restent lisibles sur petit écran", async ({
  page,
}) => {
  await open(page);
  const box = root(page);
  for (const width of [1000, 920, 855, 670, 530, 390, 320]) {
    await page.setViewportSize({ width, height: 800 });
    const overflow = await box
      .locator(".obScroll,.obNav,.pvGrid article,.pvChoice,.obTools,table")
      .evaluateAll((nodes) =>
        nodes
          .filter((n) => n.scrollWidth > n.clientWidth + 1)
          .map((n) => n.className || n.tagName),
      );
    expect(overflow, "largeur " + width).toEqual([]);
  }
});
