import { test, expect } from "@playwright/test";
test("pilot, feature selection, changes, drawing, dates and exports", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  const open = page.waitForResponse(
    (r) => r.url().includes("/features?") && r.status() === 200,
  );
  await page.goto("/map/");
  await open;
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const total = page.locator(".total");
  const map = page.locator("canvas.maplibregl-canvas");
  await expect(total).toContainText("105 056");
  await expect(map).toBeVisible();
  await expect(async () => {
    await map.click({ position: { x: 540, y: 255 }, force: true });
    await expect(page.locator(".changeNav")).toContainText("Gain", {
      timeout: 1400,
    });
  }).toPass({ timeout: 13000 });
  await button("Fermer").click();
  await button("Recentrer").click();
  const vintage = page.waitForResponse(
    (r) => r.url().includes("edition=2020-01-01") && r.status() === 200,
  );
  await button("2020").click();
  await vintage;
  await expect(async () => {
    await map.click({ position: { x: 236, y: 165 }, force: true });
    await expect(page.locator(".selected")).toContainText("Bâtiment", {
      timeout: 1500,
    });
  }).toPass({ timeout: 12000 });
  await expect(total).toBeVisible();
  await page.getByTitle("Revenir à la commune").click();
  await button("Dessiner une zone").click();
  for (const [x, y] of [
    [430, 156],
    [747, 156],
    [745, 430],
    [430, 430],
  ])
    await map.click({ position: { x, y } });
  await button("Terminer").click();
  await expect(page.locator(".selected")).toContainText("Zone dessinée");
  await expect(total).toBeVisible();
  await button("Exporter").click();
  const save = page.waitForEvent("download");
  await button("Géométries GeoJSON").click();
  expect((await save).suggestedFilename()).toContain("geojson");
  await page.getByTitle("Revenir à la commune").click();
  await page.locator(".picker>button").click();
  await button("Saint-Julien-Beychevelle").click();
  await expect(total).toContainText("1 040");
  await button("Sources et méthode").click();
  await expect(page.locator(".dialog a")).toHaveCount(4);
  await page.keyboard.press("Escape");
  await page.getByRole("slider", { name: "Date de fin" }).press("ArrowRight");
  await page.getByRole("slider", { name: "Date de début" }).press("ArrowRight");
  await expect(page.locator(".explore")).toContainText("Aucune différence");
  await button("Parcelles").click();
  await expect(page.locator(".bars")).toContainText("Surface parcellaire");
  await button("Exporter").click();
  const csv = page.waitForEvent("download");
  await button("Mesures CSV").click();
  expect((await csv).suggestedFilename()).toContain("csv");
  expect(errors).toEqual([]);
});

test("mobile, plan cadastral et chronologie", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/");
  await expect(page.locator(".total")).toContainText("105 056");
  await page.getByTitle("Fond de carte").click();
  await page.getByRole("button", { name: "Cadastre seul" }).click();
  await page.getByRole("button", { name: "Choisir Janv. 2022" }).click();
  await expect(page.locator(".timeline .row span")).toContainText("Janv. 2022");
  await page.getByRole("button", { name: "Voir l’analyse" }).click();
  await expect(page.locator(".changeNav")).toBeVisible();
  await expect(page.locator(".count")).toContainText("276");
  await page.getByRole("button", { name: "Localiser sur la carte" }).click();
  await expect(page.locator(".proof")).toContainText("m²");
});
