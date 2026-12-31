import { expect, test } from "@playwright/test";

const url = "/map/?view=modeles&crop=wheat&zone=33&year=2025";

test("les trois modèles de rendement et la simulation restent liés au département", async ({
  page,
}) => {
  await page.goto(url);
  const body = page.locator(".fcBody");
  const gironde = body.locator('.harvestMap [data-code="33"]');
  await expect(body.locator(".fcDetail")).toContainText("Gironde");
  await expect(body.locator(".fcScores tbody tr")).toContainText([
    "0,61",
    "0,67",
    "0,46",
  ]);
  await expect(gironde).toHaveAttribute("aria-label", /2025 · 5,64 t\/ha/);
  for (const [name, estimate] of [
    ["Référence", "5,2"],
    ["Régression linéaire", "5,59"],
    ["Forêt aléatoire", "5,64"],
  ]) {
    await body.getByRole("button", { name }).click();
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2025 · " + estimate + " t/ha",
    );
  }
  await body.locator(".fcScenario summary").click();
  await body.getByLabel("Pluie cumulée (mm)").fill("500");
  const request = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      new URL(r.url()).pathname === "/v2/atlas/forecast/scenario",
  );
  await body.getByRole("button", { name: "Simuler", exact: true }).click();
  const result = await request;
  expect(result.ok()).toBe(true);
  expect(result.request().postDataJSON()).toMatchObject({
    department: "33",
    x: { rain_mm: 500 },
  });
  await expect(body.locator(".fcSimulation")).toContainText("5,53");
  await body.locator('.harvestMap [data-code="51"]').click();
  await expect(body.getByLabel("Département étudié")).toHaveValue("51");
  await expect(body.locator(".fcDetail")).toContainText("Marne");
  await expect(body.locator(".fcSimulation")).toBeHidden();
});

test("le passage Données → Modèles conserve les réglages jusque dans le ZIP", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".trWorkspace");
  await view.getByRole("button", { name: "Données", exact: true }).click();
  await expect(view.locator(".trDetail")).toContainText("Gironde");
  await view.getByLabel("Variables", { exact: true }).selectOption("weather");
  await view.getByLabel("Date simulée", { exact: true }).selectOption("4");
  await view.getByLabel("Début du test", { exact: true }).selectOption("2024");
  await expect(view.locator(".trDetail [data-feature]")).toHaveCount(6);
  await view.getByRole("button", { name: "Modèles", exact: true }).click();
  await expect(view.locator(".fcDetail")).toContainText("Gironde");
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/forecast.zip",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  const zip = await response;
  expect(zip.ok()).toBe(true);
  expect(Object.fromEntries(new URL(zip.url()).searchParams)).toMatchObject({
    crop: "wheat",
    target: "yield_ha",
    as_of: "4",
    features: "weather",
    test_from: "2024",
  });
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const name of ["model.json", "predictions.csv", "scores.csv"]) {
    expect(bytes).toContain(name);
  }
});

test("sur mobile, la carte distingue probabilité de baisse, baisse observée et erreur en points", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url);
  const view = page.locator(".trWorkspace");
  const map = view.locator(".fcBody .harvestMap");
  const gironde = map.locator('[data-code="33"]');
  await view.getByLabel("Cible", { exact: true }).selectOption("drop_10");
  await expect(map).toHaveAttribute("data-mode", "risk");
  await expect(gironde).toHaveAttribute("aria-label", /2025 · 45,92 %/);
  await view.getByRole("button", { name: "Observation", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "event");
  await expect(gironde).toHaveAttribute("aria-label", /2025 · Non/);
  await view.getByLabel("Année évaluée").selectOption("2024");
  await expect(gironde).toHaveAttribute("aria-label", /2024 · Oui/);
  await view.getByRole("button", { name: "Erreur", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "error");
  await expect(gironde).toHaveAttribute("aria-label", /2024 · -47,98 pts/);
  await view.getByRole("button", { name: "Régression logistique" }).click();
  await view.getByRole("button", { name: "Estimation", exact: true }).click();
  await expect(gironde).toHaveAttribute("aria-label", /2024 · 38,21 %/);
  expect(await view.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
});
