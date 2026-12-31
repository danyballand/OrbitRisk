import { expect, test } from "@playwright/test";

test("direct link to the analogue workspace", async ({ page }) => {
  await page.goto("/map/?view=analogues");
  await expect(page.locator(".anFocus")).toContainText("Dinard");
  await page.getByRole("button", { name: "Retour", exact: true }).click();
  await expect(page.locator(".anWorkspace")).toHaveCount(0);
});

test("annual analogues, sensitivity, custom targets, coverage and portable models", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  await page.getByRole("button", { name: "Analogues", exact: true }).click();
  const v = page.locator(".anWorkspace");
  const ranking = v.locator(".anList button");
  const active = v.locator(".anFocus");
  const imported = v.locator('input[type="file"]');
  await expect(ranking).toHaveCount(15);
  await expect(active).toContainText("Dinard");
  await expect(active).toContainText("80,75");
  await expect(v.locator(".anSeries")).toContainText("17 sur 30");
  await expect(v.locator(".anTable button").first()).toContainText("#2");
  await v.locator(".anList summary").filter({ hasText: "La Rochepot" }).click();
  await expect(v.locator(".anList details")).toContainText("2014, 2015");
  await v.locator(".anTable button").last().click();
  await expect(v.locator(".anSeries")).toContainText("Pluie cumulée");
  await v.getByLabel("Année inspectée").press("Home");
  await expect(v.locator(".anSub b")).toContainText("1991");
  await v
    .locator(".amDot")
    .and(v.getByRole("button", { name: /^Bordeaux-Mérignac/ }))
    .click();
  await expect(active).toContainText("Bordeaux-Mérignac");
  await v.getByLabel("Poids · Indice de Winkler").press("Home");
  await expect(v.locator(".anTable button")).toHaveCount(3);
  await expect(ranking.nth(1)).toContainText("Dinard");
  await v.getByLabel("Période de référence fin").selectOption("2005");
  await expect(v.getByRole("alert")).toContainText("Référence incomplète");
  await v.getByLabel("Période de référence fin").selectOption("1990");
  await expect(ranking).toHaveCount(15);
  const csv = page.waitForEvent("download");
  await v.getByRole("button", { name: "CSV", exact: true }).click();
  expect((await csv).suggestedFilename()).toBe("orbitrisk-analogues.csv");
  await v.getByLabel("Jeu de données").selectOption("world");
  await expect(ranking).toHaveCount(7);
  await expect(active).toContainText("Logroño");
  await expect(active).toContainText("10 années");
  await expect(v.locator(".amDot")).toHaveCount(8);
  const body =
    "id,name,lat,lon,year,temp [°C],rain [mm]\nA,Paris,49,2,2000,12,100\nB,Tokyo,35,139,2010,14,100\nC,Recife,-8,-35,2010,20,110";
  await imported.setInputFiles({
    name: "demo.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(body),
  });
  await expect(ranking).toHaveCount(2);
  await expect(active).toContainText("Tokyo");
  await v.getByLabel("Profil de référence", { exact: true }).selectOption("");
  await v.getByLabel("Maximum · temp").fill("21");
  await v.getByLabel("Minimum · temp").fill("20");
  await v.getByLabel("Maximum · rain").fill("110");
  await expect(ranking.first()).toContainText("Recife");
  await expect(ranking.first().locator("strong")).toHaveText("100");
  const download = page.waitForEvent("download");
  await v.getByText("Modèle JSON", { exact: true }).click();
  const saved = await download;
  await v.getByLabel("Réinitialiser les analogues").click();
  await expect(active).toContainText("Dinard");
  await imported.setInputFiles(await saved.path());
  await expect(ranking.first()).toContainText("Recife");
  await expect(v.getByLabel("Minimum · temp")).toHaveValue("20");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(v.locator(".analogMap")).toBeVisible();
  expect(await v.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await imported.setInputFiles({
    name: "bad.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("x"),
  });
  await expect(v.getByRole("alert")).toContainText("En-tête");
  await expect(ranking.first()).toContainText("Recife");
  expect(errors).toEqual([]);
});
