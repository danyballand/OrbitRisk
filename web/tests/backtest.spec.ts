import { expect, test } from "@playwright/test";

const route = "/map/?view=backtests&crop=wheat&target=drop_10";
const url = route + "&zone=33&year=2024";
const cold = { timeout: 40_000 };

test("les cinq dates comparent les modèles de risque sur les mêmes campagnes", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".btWorkspace");
  await expect(view.locator(".btBody")).toContainText("629", cold);
  await expect(view.getByLabel("Dernière récolte admise")).toHaveValue("2");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.locator(".btLocal")).toContainText("44,6 %");
  await expect(view.locator(".btAnnual tbody tr")).toHaveCount(7);
  await expect(view.locator(".btCaution")).toContainText(
    "44 des 48 baisses détectées concernent la seule campagne 2024",
  );
  const chart = view.locator(".btHorizon");
  await expect(chart.getByRole("button")).toHaveCount(5);
  await expect(chart.locator('[aria-pressed="true"]')).toHaveAttribute(
    "aria-label",
    /^1er juillet .*0,173.*0,134.*Brier/,
  );
  const bins = view.locator(".btReliability button");
  await expect(bins).toHaveCount(5);
  await bins.first().click();
  await expect(view.locator(".btTotal")).toContainText("57 baisses sur 446");
  const april = chart.getByRole("button", { name: /^1er avril/ });
  await april.press("Enter");
  await expect(april).toHaveAttribute("aria-pressed", "true");
  await expect(chart.locator(".btSeries")).toContainText("0,192");
  await view.getByLabel("Modèle évalué").selectOption("linear");
  await expect(chart.locator(".btSeries")).toContainText("0,188");
});

test("l’exclusion de l’Île-de-France se retrouve dans les résultats et le ZIP", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".btWorkspace");
  await expect(view.locator(".btBody")).toContainText("629", cold);
  await view.getByLabel("Région exclue de l’apprentissage").selectOption("11");
  const report = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/backtest",
    cold,
  );
  await view.getByRole("button", { name: "Lancer le backtest" }).click();
  const result = await report;
  expect(result.ok()).toBe(true);
  expect((await result.json()).counts.paired).toBe(28);
  await expect(view.locator(".btReliability .btEmpty")).toHaveCount(3);
  await expect(view.locator(".btTotal")).toContainText("4 baisses sur 28");
  await expect(view.locator(".btCaution")).toContainText(
    "Moins de dix baisses",
  );
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/backtest.zip",
    cold,
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  const zip = await response;
  expect(zip.ok()).toBe(true);
  expect(Object.fromEntries(new URL(zip.url()).searchParams)).toMatchObject({
    crop: "wheat",
    target: "drop_10",
    holdout: "11",
    lag: "2",
    test_from: "2019",
  });
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const name of [
    "manifest.json",
    "predictions.csv",
    "folds.csv",
    "scores.csv",
    "calibration.csv",
    "excluded.csv",
  ]) {
    expect(bytes).toContain(name);
  }
});

test("sur mobile, le calendrier régional et les onglets restent accessibles", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(route + "&zone=77&year=2025");
  const nav = page.locator(".fcNav");
  const view = page.locator(".btWorkspace");
  await expect(view.locator(".btCalendar")).toContainText("2025", cold);
  await expect(
    view.locator(".btLocal").getByLabel("Département étudié"),
  ).toHaveValue("77");
  expect(await view.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await nav.getByRole("button", { name: "Données", exact: true }).click();
  await expect(page.locator(".trDetail")).toBeVisible();
  await nav.getByRole("button", { name: "Backtests", exact: true }).click();
  await expect(view.locator(".btHorizon")).toBeVisible(cold);
});

test("l’effet des variables peut être mesuré à observations constantes", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".btWorkspace");
  await expect(view.locator(".btBody")).toBeVisible(cold);
  await view.getByLabel("Variables", { exact: true }).selectOption("weather");
  await view.getByLabel(/Comparer sur les mêmes observations/).check();
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/backtest",
    cold,
  );
  await view.getByRole("button", { name: "Lancer le backtest" }).click();
  const data = await (await response).json();
  expect(data.options.match_features).toBe(true);
  expect(data.features).toHaveLength(6);
  await expect(view.locator(".btTop")).toContainText(
    "629 observations communes",
  );
  await view.getByLabel("Variables", { exact: true }).selectOption("all");
  await expect(
    view.getByLabel(/Comparer sur les mêmes observations/),
  ).toHaveCount(0);
});
