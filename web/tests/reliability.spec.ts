import { expect, test } from "@playwright/test";

const url = "/map/?view=fiabilite&crop=wheat&zone=28&year=2024&month=6";

test("la région entière est exclue et les contributions décrivent le score brut", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".rlWorkspace");
  const map = view.locator(".harvestMap");
  await expect(view.getByLabel("Règle d’alerte")).toHaveValue("strict");
  await expect(view.locator(".rlRegion")).toContainText("Centre-Val de Loire");
  await expect(view.locator(".alValues b")).toHaveText([
    "50 %",
    "67,8 %",
    "31,1 %",
    "28 %",
  ]);
  await expect(view.locator(".alAudit")).toContainText(
    "431 cas passés, dont 431",
  );
  await expect(view.locator(".alStatus b")).toHaveText("Baisse détectée");
  await expect(
    view.getByRole("link", { name: "Avec la région" }),
  ).toHaveAttribute(
    "href",
    "?view=alertes&crop=wheat&zone=28&year=2024&month=6",
  );
  const factors = view.locator(".rlDrivers li");
  await expect(factors).toHaveCount(8);
  await expect(factors.first()).toHaveAttribute("data-feature", "deficit_mm");
  await expect(factors.first()).toContainText("0,25 mm");
  await expect(factors.first().locator("b")).toHaveText("+11,22");
  await expect(view.locator('[data-feature="temp_last_c"] b')).toHaveText(
    "-6,76",
  );
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  await expect(map.locator('[data-code="28"]')).toHaveAttribute(
    "aria-label",
    /31,11 %/,
  );
  await view.getByRole("button", { name: "Alertes", exact: true }).click();
  await map.locator('[data-code="04"]').click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("04");
  await expect(view.locator(".alStatus b")).toHaveText("Sans baisse ni alerte");
  await view.getByLabel("Règle d’alerte").selectOption("alert");
  await expect(map.locator('[data-code="04"]')).toHaveAttribute(
    "aria-label",
    /Fausse alerte/,
  );
  await expect(view.locator(".alValues b").last()).toHaveText("22 %");
});

test("les bilans du même mois conservent les baisses sans décision", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".rlWorkspace");
  const rows = view.locator(".rlScores tbody tr");
  await expect(view.locator(".alWarning")).toContainText("19,3 %");
  await expect(rows.first().locator("td").nth(2)).toHaveText("98");
  await expect(rows.last().locator("td")).toHaveText([
    "Hors région · 10 %",
    "35",
    "52",
    "45",
    "19,3 %",
  ]);
  const scope = view.getByLabel("Périmètre du bilan");
  await scope.selectOption("without");
  await expect(rows.last().locator("td").nth(1)).toHaveText("1");
  await scope.selectOption("region");
  await expect(view.locator(".alComparison")).toContainText(
    "24 cas comparables dont 5 baisses",
  );
  await scope.selectOption("year");
  await expect(rows.last().locator("td").nth(1)).toHaveText("34");
  await rows.nth(1).getByRole("button").click();
  await expect(view.getByLabel("Règle d’alerte")).toHaveValue("alert");
  await view.getByLabel("Campagne étudiée").selectOption("2021");
  await expect(view.locator(".alStatus b")).toHaveText(
    "Historique insuffisant",
  );
  await expect(view.locator(".alComparison")).toContainText("Aucun cas commun");
  await expect(view.locator(".rlDrivers li")).toHaveCount(8);
  await view.getByLabel("Département étudié").selectOption("75");
  await expect(view.locator(".alLocal")).toContainText(
    "Aucune observation comparable",
  );
  await expect(view.locator(".rlDrivers")).toHaveCount(0);
});

test("l’abstention sur la vigne, l’export et le retour aux alertes fonctionnent sur mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 820 });
  await page.goto("/map/?view=fiabilite&crop=wine&zone=33&year=2025&month=7");
  const view = page.locator(".rlWorkspace");
  await expect(view.locator(".alStatus b")).toHaveText("Abstention");
  await expect(view.locator(".alReason")).toContainText("fréquence historique");
  await expect(view.locator(".alValues b").last()).toHaveText("—");
  expect(
    await view.evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const download = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/reliability/wine/export",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await response).ok()).toBeTruthy();
  expect((await download).suggestedFilename()).toMatch(
    /^orbitrisk-fiabilite-wine-.*\.zip$/,
  );
  await page.locator(".fcNav").getByRole("button", { name: "Alertes" }).click();
  await expect(page.locator(".alTransfer")).toHaveAttribute(
    "href",
    "?view=fiabilite&crop=wine&zone=33&year=2025&month=7",
  );
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Fiabilité" })
    .click();
  await expect(view.getByLabel("Culture")).toHaveValue("wine");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
});
