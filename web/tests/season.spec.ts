import { expect, test } from "@playwright/test";
import type { Report } from "../src/seasonData";

const url = "/map/?view=saison&crop=wheat&zone=28&year=2025";

test("la saison relie les six mois, les quinzaines Sentinel et les écarts historiques", async ({
  page,
}) => {
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/season/wheat" && r.ok(),
  );
  await page.goto(url);
  const report: Report = await (await response).json();
  const may = report.sites
    .find((s) => s.code === "28")!
    .seasons.find((s) => s.year === 2025)!
    .months.find((m) => m.month === 5)!;
  const view = page.locator(".ssWorkspace");
  await expect(view.locator(".ssReading h3")).toContainText(
    "Mai 2025 · Villars",
  );
  await expect(view.locator(".ssPlot button")).toHaveCount(6);
  await expect(view.locator(".ssCells button")).toHaveCount(48);
  await expect(view.locator(".ssShot")).toHaveCount(2);
  await expect(view.locator('.ssShots [data-status="ok"]')).toHaveCount(
    may.count,
  );
  const previews = view.locator(".ssPicture img");
  await expect(previews).toHaveCount(
    may.shots.filter((s) => s.scene_id).length,
  );
  await expect
    .poll(() =>
      previews
        .first()
        .evaluate((el: HTMLImageElement) => [
          el.naturalWidth,
          el.naturalHeight,
        ]),
    )
    .toEqual([128, 128]);
  await expect(
    view.getByRole("link", { name: "Image de mai" }),
  ).toHaveAttribute("href", "?view=parcelles&crop=wheat&zone=28&year=2025");
  await view.getByRole("button", { name: "NDMI", exact: true }).click();
  await expect(previews.first()).toHaveAttribute("alt", /^NDMI/);
  const historic = view.locator(".ssCells");
  const early = historic.getByRole("button", { name: /^Mai 2018/ });
  await expect(early).toHaveText("—");
  await early.press("Enter");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2018");
  await expect(view.locator(".ssValues small")).toHaveText([
    "Écart —",
    "Écart —",
    "Écart —",
  ]);
  await view.getByRole("button", { name: "Déficit", exact: true }).click();
  await historic.getByRole("button", { name: /^Mai 2025/ }).click();
  await expect(view.locator(".ssValues small").last()).toContainText("mm");
  await view.getByRole("button", { name: "Valeurs", exact: true }).click();
  await expect(historic.locator('[aria-pressed="true"]')).toHaveText(
    String(Math.round(may.deficit_mm!)),
  );
  await view
    .locator(".ssPlot")
    .getByRole("button", { name: /^Juillet 2025/ })
    .click();
  await expect(view.locator(".ssReading h3")).toContainText("Juillet 2025");
});

test("l’échéance du test détermine les données admises et le ZIP contient les séries et les scores", async ({
  page,
}) => {
  await page.goto(url);
  const view = page.locator(".ssWorkspace");
  await expect(view.locator(".ssScores tbody tr")).toHaveCount(3);
  await expect(view.locator(".ssScores thead th")).toHaveText([
    "Simulation",
    "Fréquence",
    "Météo",
    "Dernier NDVI",
    "Série NDVI",
    "Série NDVI + NDMI",
  ]);
  await expect(
    view.locator(".ssScores tbody tr").first().locator("td"),
  ).toHaveCount(6);
  const august = view.getByRole("button", { name: "1er août", exact: true });
  await august.click();
  await expect(august).toHaveAttribute("aria-pressed", "true");
  await expect(view.locator(".ssRisk")).toContainText("jusqu’à fin juin");
  await expect(view.locator(".ssContrast")).toContainText("Avec le NDMI");
  await expect(view.locator(".ssWarning")).toContainText("départementaux");
  const downloaded = page.waitForEvent("download");
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/season/wheat/export",
  );
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await response).ok()).toBe(true);
  const stream = await (await downloaded).createReadStream();
  stream.setEncoding("latin1");
  let bytes = "";
  for await (const chunk of stream) bytes += chunk;
  expect(bytes.slice(0, 4)).toBe("PK\x03\x04");
  for (const name of [
    "manifest.json",
    "observations.csv",
    "months.csv",
    "predictions.csv",
    "scores.csv",
    "rasters/28-2025.tif",
  ])
    expect(bytes).toContain(name);
});

test("sur mobile, la campagne viticole passe de Parcelles à Saison", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/?view=parcelles&crop=wine&zone=33&year=2024");
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Saison", exact: true })
    .click();
  const view = page.locator(".ssWorkspace");
  await expect(view.getByLabel("Culture", { exact: true })).toHaveValue("wine");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2024");
  await expect(view.locator(".ssReading h3")).toContainText(
    "Saint-Magne-de-Castillon",
  );
  expect(
    await page
      .locator(".trWorkspace")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await view.getByLabel("Culture", { exact: true }).selectOption("wheat");
  await expect(view.locator(".ssReading h3")).toContainText("Villars");
  await view.getByLabel("Département étudié").selectOption("45");
  await expect(view.locator(".ssReading h3")).toContainText("Oison");
});
