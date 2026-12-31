import { expect, test } from "@playwright/test";

const url = "/map/?view=alertes&crop=wheat&zone=28&year=2025";

test("les alertes relient campagne, carte, risque local et bilan à dates constantes", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".alWorkspace");
  const map = view.locator(".harvestMap");
  const values = view.locator(".alValues b");
  await expect(view.getByLabel("Date simulée")).toHaveValue("7");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2025");
  await expect(map.locator('[data-code="28"]')).toHaveAttribute(
    "aria-label",
    /Sans baisse ni alerte/,
  );
  await expect(view.locator(".alHistory button")).toHaveCount(4);
  await expect(values.nth(2)).toHaveText("17,2 %");
  await expect(values.last()).toHaveText("23 %");
  await expect(
    view.getByRole("link", { name: "Voir la saison" }),
  ).toHaveAttribute("href", "?view=saison&crop=wheat&zone=28&year=2025");
  await expect(view.locator(".alWarning")).toContainText("28,3 %");
  await view
    .locator(".alHistory")
    .getByRole("button", { name: /^1er juin/ })
    .press("Enter");
  await expect(view.getByLabel("Date simulée")).toHaveValue("6");
  await expect(view.locator(".alWarning")).toContainText("36,4 %");
  await expect(view.locator(".alConcentration")).toContainText(
    "59 des 64 détections viennent de 2024",
  );
  await expect(view.locator(".alConcentration")).toContainText(
    "5 baisses détectées sur 40",
  );
  await expect(view.locator(".alScores tbody tr")).toHaveCount(4);
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "risk");
  await expect(map.locator('[data-code="28"]')).toHaveAttribute(
    "aria-label",
    /15,61 %/,
  );
  await map.locator('[data-code="51"]').click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("51");
  await view.locator(".alPilot summary").click();
  await expect(view.locator(".alPilot tbody tr")).toHaveCount(3);
});

test("l’abstention et une calibration impossible restent distinctes dans la carte, le bilan et l’export", async ({
  page,
}) => {
  await page.goto(url + "&month=6");
  const view = page.locator(".alWorkspace");
  const scores = view.locator(".alScores tbody tr").last();
  await expect(view.getByLabel("Date simulée")).toHaveValue("6");
  await view.getByLabel("Date simulée").selectOption("5");
  await expect(view.locator(".alStatus b")).toHaveText("Abstention");
  await expect(view.locator(".alValues b").last()).toHaveText("—");
  await expect(view.locator(".alEarly")).toContainText(
    "369 cas sur 369 sans aucune décision",
  );
  await expect(scores.locator("td").nth(3)).toHaveText("100");
  await view
    .locator(".alComparison")
    .getByRole("button", { name: "2025" })
    .click();
  await expect(scores.locator("td").nth(3)).toHaveText("—");
  await view.getByLabel("Campagne étudiée").selectOption("2021");
  await expect(view.locator(".alMissing")).toContainText(
    "Historique insuffisant",
  );
  await expect(view.locator(".alValues b").nth(2)).toHaveText("—");
  await view.getByRole("button", { name: "Forêt standard" }).click();
  await expect(view.getByLabel("Règle d’alerte")).toHaveValue("raw");
  await expect(view.locator(".alValues b").last()).toHaveText("50 %");
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/alerts/wheat/export",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await response).ok()).toBeTruthy();
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const file of [
    "manifest.json",
    "predictions.csv",
    "scores.csv",
    "thresholds.csv",
    "cumulative.csv",
    "first_alerts.csv",
    "pilot.csv",
  ])
    expect(bytes).toContain(file);
});

test("les alertes sur mobile montrent les cas sans décision sur la vigne et permettent de revenir à Saison", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/?view=alertes&crop=wine&zone=33&year=2025&month=8");
  const view = page.locator(".alWorkspace");
  await expect(view.getByLabel("Date simulée")).toHaveValue("8");
  await expect(view.locator(".alEarly")).toContainText(
    "285 cas sur 354 sans aucune décision",
  );
  await view
    .locator(".alScores")
    .getByRole("button", { name: "Pondérée · 50 %" })
    .click();
  await expect(view.locator(".alStatus b")).toHaveText("Baisse détectée");
  await expect(view.getByLabel("Règle d’alerte")).toHaveValue("balanced");
  expect(
    await view.evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const tabs = page.locator(".fcNav");
  await tabs.getByRole("button", { name: "Saison" }).click();
  await expect(page.locator(".ssWorkspace")).toBeVisible();
  await tabs.getByRole("button", { name: "Alertes" }).click();
  await expect(view.getByLabel("Culture")).toHaveValue("wine");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
});
