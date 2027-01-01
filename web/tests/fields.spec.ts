import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/fieldsData";

const fmt = (n: number, digits = 3) =>
  n.toLocaleString("fr-FR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const risk = (p: number) =>
  (p * 100).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " %";
async function open(page: Page) {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/fields/wheat",
  );
  await page.goto("/map/?view=cultures&crop=wheat&zone=28&year=2025&month=5");
  const response = await request;
  expect(response.ok()).toBe(true);
  const data: Report = await response.json();
  const season = data.sites
    .find((s) => s.code === "28")!
    .seasons.find((y) => y.year === 2025)!;
  const may = season.months.find((m) => m.month === 5)!;
  const view = page.locator(".fdWorkspace");
  await expect(view.locator(".fdHead h3")).toContainText("Villars");
  return { data, view, may, season };
}

test("les deux images Sentinel-2 utilisent la même acquisition, le même indice et deux emprises", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("response", (response) => {
    const path = new URL(response.url()).pathname;
    if (path.startsWith("/v2/fields/wheat/image/") && response.ok())
      paths.push(path);
  });
  const { view, may } = await open(page);
  const snapshots = view.locator(".fdPair img");
  const values = view.locator(".fdPair figcaption b");
  for (const [index, slot] of [
    ["ndvi", 0],
    ["ndvi", 1],
    ["ndmi", 1],
  ] as const) {
    const shot = may.shots[slot];
    expect(shot.paired).toBe(true);
    if (index === "ndmi")
      await view.getByRole("button", { name: "NDMI" }).click();
    else if (slot === 1)
      await view.locator(".fdDates button").nth(slot).click();
    await expect(values).toHaveText([
      fmt(shot.zone[index]!),
      fmt(shot.crop[index]!),
    ]);
    await expect
      .poll(() =>
        snapshots.evaluateAll((items: HTMLImageElement[]) =>
          items.map((i) => [i.naturalWidth, i.naturalHeight]),
        ),
      )
      .toEqual([
        [128, 128],
        [128, 128],
      ]);
    for (const scope of ["zone", "crop"])
      expect(paths).toContain(
        "/v2/fields/wheat/image/28/2025/5/" +
          shot.half +
          "/" +
          index +
          "/" +
          scope +
          ".png",
      );
    await expect(view.getByRole("link", { name: /Scène du/ })).toHaveAttribute(
      "href",
      shot.url!,
    );
    await expect(view.locator(".fdTimeline")).toContainText(
      fmt(may.crop[index]!),
    );
  }
  await expect(
    view.getByRole("link", { name: "Contours RPG" }),
  ).toHaveAttribute("href", "?view=parcelles&crop=wheat&zone=28&year=2025");
});

test("l’échéance suit le mois observé et le bilan compare les mêmes récoltes", async ({
  page,
}) => {
  const { view, may, data, season } = await open(page);
  const values = view.locator(".fdValues strong");
  await expect(view.locator(".fdRisk h3")).toHaveText(
    "Risque au 1er juillet 2025",
  );
  await expect(values.first()).toHaveText(risk(may.forecast!.predictions.zone));
  await expect(values.nth(1)).toHaveText(risk(may.forecast!.predictions.crop));
  const warning = view.locator(".fdComparison strong");
  await expect(warning).toContainText("uniquement en 2023, sur 3 campagnes");
  await view.getByLabel("Mois observé").selectOption("4");
  await expect(view.locator(".fdRisk h3")).toHaveText(
    "Risque au 1er juin 2025",
  );
  const june = data.summary.find((s) => s.month === 6)!;
  const score = view.locator('.fdComparison [data-model="crop"] td').first();
  await expect(score).toHaveText(fmt(june.scores.methods.crop.brier!, 4));
  await view.getByLabel("Périmètre du bilan").selectOption("year");
  await expect(warning).toHaveCount(0);
  await expect(score).toHaveText(
    fmt(june.annual["2025"].methods.crop.brier!, 4),
  );
  await view
    .locator(".fdMonths")
    .getByRole("button", { name: /Juin/ })
    .press("Enter");
  await expect(view.getByLabel("Mois observé")).toHaveValue("6");
  await expect(view.locator(".fdRisk h3")).toHaveText(
    "Risque au 1er août " + season.year,
  );
  await view.getByLabel("Campagne étudiée").selectOption("2018");
  await expect(view.locator(".fdRisk")).toContainText("apprentissage");
  await expect(view.locator(".fdComparison")).toContainText(
    "Aucune récolte comparable",
  );
  await expect(values).toHaveCount(0);
});

test("sur mobile, une culture absente conserve la zone visible et le ZIP correspond au choix", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const { view } = await open(page);
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/fields/potato",
  );
  await view.getByLabel("Culture", { exact: true }).selectOption("potato");
  const data: Report = await (await request).json();
  const missing = data.sites.find((s) =>
    s.seasons.some(
      (y) =>
        y.year === 2025 &&
        !y.pixels &&
        y.months.some((m) => m.month === 5 && m.shots.some((s) => s.scene_id)),
    ),
  )!;
  await view.getByLabel("Département étudié").selectOption(missing.code);
  await expect(view.locator(".fdPair img").first()).toBeVisible();
  await expect(view.locator(".fdEmpty")).toHaveText(
    "Aucune cellule de culture",
  );
  await expect(view.locator(".fdPair figcaption b").last()).toHaveText("—");
  await expect(view.locator(".fdValues")).toHaveCount(0);
  expect(
    await page
      .locator(".trWorkspace")
      .evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-fields-potato-" + data.version.slice(0, 10) + ".zip",
  );
});
