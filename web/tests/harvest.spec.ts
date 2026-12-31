import { test, expect, type Page } from "@playwright/test";

// These tests read the bundled departmental snapshot through the local Atlas API.
// Neither statistical portal is contacted when a visitor opens this workspace.
async function csv(page: Page, name: string) {
  const event = page.waitForEvent("download");
  await page.getByRole("button", { name, exact: true }).click();
  const file = await event;
  const stream = await file.createReadStream();
  stream.setEncoding("utf8");
  let result = "";
  for await (const part of stream) result += part;
  return result.trim().split(/\r?\n/);
}
test("les récoltes départementales relient carte, chiffres, années et sources", async ({
  page,
}) => {
  await page.goto("/map/?view=recoltes&zone=33&crop=wine&year=2025");
  const stats = page.locator(".hvOverview");
  await expect(stats).toContainText("34,95 hl/ha");
  await expect(stats).toContainText("-10,5 %");
  await expect(page.locator(".hvStats")).toContainText("-26 %");
  await expect(page.locator(".harvestMap [data-code]")).toHaveCount(96);
  await expect(page.locator(".hvBars button")).toHaveCount(17);
  await page.getByRole("button", { name: "Écart à la moyenne" }).click();
  const marne = page.locator('.harvestMap [data-code="51"]');
  await marne.hover();
  await expect(page.getByRole("tooltip")).toContainText("Marne");
  await marne.click();
  await expect(page.getByLabel("Territoire agricole")).toHaveValue("51");
  await expect(stats).toContainText("-20,8 %");
  await page.getByRole("button", { name: "Récolte précédente" }).click();
  await expect(page.getByLabel("Année de récolte")).toHaveValue("2024");
  await page.locator(".hvBars button").first().click();
  await expect(stats).toContainText("2009");
  await expect(page.locator(".hvMapTitle")).toContainText(
    "Historique insuffisant",
  );
  await page.locator(".hvMethod summary").click();
  await expect(page.locator(".hvMethod a").nth(1)).toHaveAttribute(
    "href",
    /douane.gouv.fr.*2009/,
  );
  const local = await csv(page, "CSV du territoire");
  expect(local).toHaveLength(18);
  expect(local[1]).toContain('"wine","51","Marne",2009');
  expect(local[0]).toContain("source_sha256");
});
test("la région suit la surface cultivée et conserve son historique sur mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(
    "/map/?view=recoltes&crop=wheat&zone=r53&year=2024&mode=ecart",
  );
  const stats = page.locator(".hvOverview");
  await expect(stats).toContainText("6,54 t/ha");
  await expect(stats).toContainText("-11,4 %");
  await expect(page.locator(".hvCover")).toContainText("4 départements sur 4");
  await page.getByLabel("Indicateur de récolte").selectOption("area");
  await expect(stats).toContainText("273 122 ha");
  await page.getByLabel("Culture", { exact: true }).selectOption("maize");
  await expect(page.locator(".hvSource")).toContainText("Agreste");
  await expect(page.getByLabel("Territoire agricole")).toHaveValue("r53");
  await page.locator(".hvTable summary").click();
  await expect(page.locator(".hvTable tbody tr")).toHaveCount(16);
  expect(
    await page
      .locator(".hvWorkspace")
      .evaluate((el) => el.clientWidth >= el.scrollWidth),
  ).toBe(true);
  const all = await csv(page, "96 départements");
  expect(all).toHaveLength(96 * 16 + 1);
  expect(all[1]).toContain('"maize","01","Ain",2010');
  await page.getByLabel("Territoire agricole").selectOption("75");
  await expect(stats.locator("strong")).toHaveText("—");
});
test("les volumes nuls et les valeurs manquantes restent distincts", async ({
  page,
}) => {
  await page.goto("/map/?view=recoltes&zone=67&crop=wine&year=2020");
  const stats = page.locator(".hvOverview");
  await expect(stats.locator("strong")).toHaveText("—");
  await page.getByLabel("Territoire agricole").selectOption("95");
  await page.getByLabel("Année de récolte").selectOption("2021");
  await expect(stats.locator("strong")).toHaveText("0 hl/ha");
});
