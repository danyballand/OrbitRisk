import { expect, test } from "@playwright/test";

const route = "/map/?view=parcelles&crop=wheat&zone=28&year=2024";

test("le masque RPG relie chaque parcelle au NDVI et distingue une scène trop nuageuse", async ({
  page,
}) => {
  await page.goto(route);
  const view = page.locator(".csWorkspace");
  const image = view.locator(".csImage img");
  await expect(image).toHaveAttribute("alt", /Villars · 17 mai 2024/);
  await expect
    .poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBe(256);
  await expect(view.locator(".csValues b")).toHaveText([
    "0,879",
    "0,640",
    "+0,239",
  ]);
  await expect(view.locator(".csExcluded")).toContainText("70 %");
  await expect(view.locator(".csField")).toHaveCount(22);
  const mask = view.locator(".csOverlay mask");
  await expect(mask).toHaveCount(1);
  await view.getByRole("button", { name: "Zone entière" }).click();
  await expect(mask).toHaveCount(0);
  await view.getByLabel("Parcelle RPG").selectOption("10370617");
  await expect(mask).toHaveCount(1);
  await expect(view.locator(".csInspect")).toContainText("0,905");
  await view
    .locator(".csTrace")
    .getByRole("button", { name: /mai 2025/ })
    .click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2025");
  await expect(image).toHaveAttribute("alt", /16 mai 2025/);
  await expect(view.locator(".csExcluded")).toHaveCount(0);
  await expect(view.locator(".csValues b").first()).toHaveText("0,853");
  await expect(view.getByLabel("Parcelle RPG")).toHaveValue("3029362");
});

test("les cinq méthodes et le ZIP concernent la même culture", async ({
  page,
}) => {
  await page.goto(route);
  const view = page.locator(".csWorkspace");
  await view.getByLabel("Département étudié").selectOption("45");
  await expect(view.locator(".csValues b")).toHaveText([
    "0,893",
    "0,671",
    "+0,222",
  ]);
  await expect(view.locator(".csTest tbody tr")).toHaveCount(5);
  await expect(view.locator(".csTest tbody tr").last()).toContainText("%");
  await expect(view.locator(".csCaution")).toContainText("après coup");
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/atlas/parcel-scenes.zip",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  const zip = await response;
  expect(zip.ok()).toBe(true);
  expect(new URL(zip.url()).searchParams.get("crop")).toBe("wheat");
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const name of [
    "manifest.json",
    "sources.json",
    "scenes.csv",
    "parcels.csv",
    "predictions.csv",
    "scores.csv",
    "rasters/",
    ".tif",
  ]) {
    expect(bytes).toContain(name);
  }
});

test("sur mobile, les sites viticoles et les onglets restent accessibles", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(route);
  const view = page.locator(".csWorkspace");
  await view.getByLabel("Culture", { exact: true }).selectOption("wine");
  await view.getByLabel("Département étudié").selectOption("33");
  await expect(view.locator(".csImage img")).toHaveAttribute(
    "alt",
    /Saint-Magne-de-Castillon/,
  );
  await expect(view.locator(".csValues b")).toHaveText([
    "0,646",
    "0,652",
    "-0,007",
  ]);
  await expect(view.getByLabel("Parcelle RPG")).toHaveValue("8899565");
  expect(await view.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  const nav = page.locator(".fcNav");
  await nav.getByRole("button", { name: "Données", exact: true }).click();
  await expect(page.locator(".trDetail")).toContainText("Gironde");
  await nav.getByRole("button", { name: "Parcelles", exact: true }).click();
  await expect(view.getByLabel("Culture", { exact: true })).toHaveValue("wine");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
});
