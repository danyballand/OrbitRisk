import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/wineLocalData";

const rate = (n: number | null | undefined) =>
  n == null
    ? "—"
    : (n * 100).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " %";
async function open(
  page: Page,
  query = "year=2025&month=7&panel=dated&model=local",
) {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/wine-local/wine",
  );
  await page.goto("/map/?view=voisins&crop=wine&zone=33&" + query);
  const response = await request;
  expect(response.ok()).toBe(true);
  const data = (await response.json()) as Report;
  const view = page.locator(".wlWorkspace");
  await expect(view.locator(".wlMetric")).toBeVisible();
  return { data, view };
}

test("les voisins comparent les mêmes récoltes et distinguent perte, inversion et abstention", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const neighbor = view.getByLabel("Département voisin");
  await expect(neighbor).toHaveValue("40");
  await expect(view.locator(".wlVerdict b")).toHaveText("Classement correct");
  const pair = ["33", "40"].map(
    (c) => data.sites.find((s) => s.code === c)!.seasons.at(-1)!.issues[2],
  );
  await expect(view.locator(".wlEstimate strong")).toHaveText(
    pair.map((i) => rate(i.dated.probabilities?.local)),
  );
  await expect(view.locator(".wlMeasures")).toContainText("14 mars");
  const stats = data.summary.dated[2];
  await expect(view.locator(".wlMetric strong")).toHaveText(
    rate(stats.methods.local.near_auc),
  );
  await view.getByRole("button", { name: "Météo brute", exact: true }).click();
  await expect(view.locator(".wlVerdict b")).toHaveText("Classement inversé");
  await view.getByLabel("Modèle étudié").selectOption("frost");
  await expect(view.locator(".wlMetric strong")).toHaveText(
    rate(stats.methods.frost.near_auc),
  );
  await expect(view.locator(".wlKey")).toContainText(
    "Corrects " + stats.methods.frost.wins,
  );
  await neighbor.selectOption("16");
  await expect(view.locator(".wlVerdict b")).toHaveText(
    "Deux baisses d’au moins 10 %",
  );
  await neighbor.selectOption("24");
  await expect(view.locator(".wlVerdict b")).toHaveText("Prévision manquante");
  await expect(view.locator(".wlEstimate strong").nth(1)).toHaveText("—");
  await view.getByLabel("Campagnes du bilan").selectOption("year");
  await expect(view.locator(".wlMetric strong")).toHaveText(
    rate(data.annual[2025].dated[2].methods.frost.near_auc),
  );
  await expect(page).toHaveURL(/model=frost&neighbor=24&annual=1/);
  await page.reload();
  await expect(neighbor).toHaveValue("24");
  await expect(view.getByLabel("Campagnes du bilan")).toHaveValue("year");
  const shared = data.sites.find((s) =>
    s.neighbors.some((n) => n.same_station),
  )!;
  await view.getByLabel("Département étudié").selectOption(shared.code);
  await neighbor.selectOption(
    shared.neighbors.find((n) => n.same_station)!.code,
  );
  await expect(view.locator(".wlVerdict b")).toHaveText("Même station météo");
});

test("l’essai rétrospectif inclut sol et NDVI sur les mêmes paires et conserve le voisin", async ({
  page,
}) => {
  const { data, view } = await open(
    page,
    "month=13&panel=other&model=combined&neighbor=40",
  );
  await expect(view.getByLabel("Échéance étudiée")).toHaveValue("7");
  await expect(view.getByLabel("Modèle étudié")).toHaveValue("local");
  await expect(view.locator(".wlMeasures")).not.toContainText("NDVI");
  await view.getByLabel("Données étudiées").selectOption("extended");
  await expect(view.locator(".wlMethod")).toContainText("Essai rétrospectif");
  await expect(view.locator(".wlMeasures")).toContainText(
    "Réserve d’eau du sol",
  );
  await expect(view.locator(".wlMeasures")).toContainText("NDVI");
  await expect(view.locator(".wlScore tbody td:nth-child(2)")).toHaveText(
    data.models.extended.map((m) =>
      rate(data.summary.extended[2].methods[m].near_auc),
    ),
  );
  await view.getByLabel("Modèle étudié").selectOption("soil");
  await view.locator(".wlTrend button").first().click();
  await view.getByLabel("Échéance étudiée").selectOption("5");
  await expect(page).toHaveURL(
    /year=2021&month=5&panel=extended&model=soil&neighbor=40/,
  );
  await expect(view.locator(".wlMeasures")).not.toContainText(
    "Gel depuis avril",
  );
  await expect(view.locator(".wlTrend button b:last-child")).toHaveText(
    data.years.map((y) =>
      rate(data.annual[y].extended[0].methods.soil.near_auc),
    ),
  );
  await view.getByRole("link", { name: /Voir la calibration/ }).click();
  await expect(page).toHaveURL(/view=calibration.*zone=33&year=2021&month=5/);
  await expect(page.locator(".clScores")).toBeVisible();
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Voisins", exact: true })
    .click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2021");
});

test("les comparaisons locales restent lisibles sur mobile et fournissent le ZIP", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { view, data } = await open(
    page,
    "month=6&year=2025&panel=extended&model=vegetation",
  );
  await view.getByLabel("Département étudié").selectOption("04");
  for (const width of [320, 380, 530, 740, 931, 1021, 1161, 1281, 1361, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    const over = await page
      .locator(
        ".trWorkspace,.wlWorkspace,.wlVerdict,.wlMeasures,.wlScore,.wlTrend,.wlTrend button,.wlMetric,.fdViewer,.fdResults,.wlEstimate,.wlPair,.fcNav,.csControls,.wlMethod",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.clientWidth + 1 < e.scrollWidth)
          .map((e) => e.className),
      );
    expect(over).toEqual([]);
  }
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-local-" + data.version.slice(0, 10) + ".zip",
  );
});
