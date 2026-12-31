import { expect, test } from "@playwright/test";

const query = "?view=entrainement&crop=wine&zone=33&year=2025";

test("les récoltes ouvrent la même observation et les trois cibles suivent la campagne", async ({
  page,
}) => {
  await page.goto("/map/?view=recoltes&crop=wine&zone=33&year=2025");
  const link = page.getByRole("link", { name: "Préparer les données" });
  await expect(link).toHaveAttribute("href", query);
  await link.click();
  const view = page.locator(".trWorkspace");
  const detail = view.locator(".trDetail");
  const target = view.locator(".trTarget strong");
  const select = view.getByLabel("Cible", { exact: true });
  await expect(detail).toContainText("Gironde");
  await expect(detail).toContainText("2025");
  await expect(detail).toContainText("34,95 hl/ha");
  await expect(view.getByLabel("Culture", { exact: true })).toHaveValue("wine");
  await expect(select).toHaveValue("yield_ha");
  await expect(view.locator(".trYears button")).toHaveCount(17);
  await select.selectOption("change_pct");
  await expect(target).toContainText("-10,5");
  await select.selectOption("drop_10");
  await expect(target).toContainText(/\b1\b/);
  await view.locator('.trYears button[aria-label^="2023"]').click();
  await expect(detail).toContainText("2023");
  await expect(target).toContainText(/\b0\b/);
});

test("les variables affichées et le ZIP suivent la date simulée et le début du test", async ({
  page,
}) => {
  await page.goto("/map/" + query);
  const view = page.locator(".trWorkspace");
  const inputs = view.locator(".trDetail [data-feature]");
  const packs = view.getByLabel("Variables", { exact: true });
  const date = view.getByLabel("Date simulée", { exact: true });
  await expect(date).toHaveValue("7");
  await expect(packs).toHaveValue("all");
  await expect(inputs).toHaveCount(16);
  await packs.selectOption("site");
  await expect(inputs).toHaveCount(14);
  await packs.selectOption("satellite");
  await expect(inputs).toHaveCount(8);
  await packs.selectOption("weather");
  await expect(inputs).toHaveCount(6);
  await date.selectOption("4");
  await view.getByLabel("Début du test", { exact: true }).selectOption("2025");
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/training.zip",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  const zip = await response;
  expect(zip.ok()).toBe(true);
  expect(Object.fromEntries(new URL(zip.url()).searchParams)).toMatchObject({
    as_of: "4",
    features: "weather",
    test_from: "2025",
  });
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const name of [
    "manifest.json",
    "sources.json",
    "audit.csv",
    "train/X.csv",
    "validation/y.csv",
    "test/index.csv",
  ]) {
    expect(bytes).toContain(name);
  }
});

test("la recherche et le changement de culture restent utilisables sur mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/" + query);
  const view = page.locator(".trWorkspace");
  const rows = view.locator(".trTable tbody tr");
  const search = view.getByLabel("Rechercher un département");
  await expect(rows).toHaveCount(96);
  await search.fill("Gironde");
  await expect(rows).toHaveCount(1);
  await search.fill("51");
  await rows.getByRole("button", { name: /Marne/ }).click();
  await expect(view.locator(".trDetail")).toContainText("59,09 hl/ha");
  await search.clear();
  await view.getByLabel("Culture", { exact: true }).selectOption("wheat");
  await expect(view.locator(".trYears button")).toHaveCount(16);
  await expect(view.locator(".trDetail")).toContainText("8,7 t/ha");
  expect(await view.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
});
