import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/wineCalibrationData";

const format = (n: number | null, digits: number) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const rate = (p: number | null) =>
  p == null ? "—" : format(100 * p, 1) + " %";

async function open(page: Page, query = "year=2025&month=7") {
  const wait = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/wine-calibration/wine",
  );
  await page.goto("/map/?view=calibration&crop=wine&zone=33&" + query);
  const response = await wait;
  expect(response.ok()).toBe(true);
  const data = (await response.json()) as Report;
  const view = page.locator(".clWorkspace");
  await expect(view.locator(".clScores")).toBeVisible();
  return { data, view };
}

test("la calibration sépare les risques du réseau et du département et les erreurs par campagne", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const row = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((s) => s.year === 2025)!;
  await expect(view.locator(".wcDates small")).toHaveText(
    row.issues.map((i) => rate(i.raw)),
  );
  await expect(view.locator(".wcDates strong")).toHaveText(
    row.issues.map((i) => rate(i.calibrated)),
  );
  const july = row.issues[2];
  expect(july.weight).toBe(0);
  await expect(view.locator(".clLocal .fdValues strong")).toHaveText([
    rate(july.network),
    "0 pt",
    rate(july.blended),
  ]);
  await expect(view.locator(".clHistory")).toContainText(
    july.history_years.join(", "),
  );
  for (const scope of ["all", "year"]) {
    await view.getByLabel("Campagnes du bilan").selectOption(scope);
    const stats = (scope === "year" ? data.annual["2025"] : data.summary)[2];
    await expect(view.locator(".clObserved b")).toHaveText(
      stats.positives + " baisses sur " + stats.n + " récoltes",
    );
    await expect(view.locator(".clObserved strong")).toHaveText(
      rate(stats.observed),
    );
    await view.getByRole("button", { name: "Corrigée", exact: true }).click();
    await expect(view.locator(".clThreshold b")).toHaveText(
      scope === "year"
        ? ["aucune baisse sur 28", "5 fausses alertes"]
        : ["22 baisses sur 79", "10 fausses alertes"],
    );
    await expect(view.locator(".clScores tbody td:nth-child(4)")).toHaveText(
      data.models.map((m) => format(stats.methods[m].brier, 4)),
    );
    await expect(view.locator(".clScores tbody td:nth-child(5)")).toHaveText(
      data.models.map((m) => format(stats.methods[m].within_year_auc, 3)),
    );
    await expect(view.locator(".clBreakdown b")).toHaveText(
      data.models.flatMap((m) => [
        format(stats.methods[m].level_error, 4),
        format(stats.methods[m].local_error, 4),
      ]),
    );
    await view.getByRole("button", { name: "Mixte", exact: true }).click();
    await expect(view.locator(".clBins tbody td")).toHaveText(
      stats.methods.blended.bins.flatMap((b) => [
        String(b.n),
        rate(b.mean_probability),
        rate(b.observed),
      ]),
    );
  }
  await expect(page).toHaveURL(/month=7&model=blended&annual=1/);
  await page.reload();
  await expect(view.getByLabel("Campagnes du bilan")).toHaveValue("year");
  await expect(view.locator(".clBins h3")).toContainText("Mixte");
});

test("l’historique incomplet laisse la prévision brute visible et ne crée aucun bilan artificiel", async ({
  page,
}) => {
  const { view, data } = await open(page, "year=2024&month=5&annual=1");
  const may = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((r) => r.year === 2024)!.issues[0];
  expect(may.raw).not.toBeNull();
  await expect(view.locator(".wcDates small").first()).toHaveText(
    rate(may.raw),
  );
  await expect(view.locator(".wcDates strong").first()).toHaveText("—");
  await expect(view.locator(".clLocal")).toContainText(
    "Calibration indisponible",
  );
  await expect(view.locator(".clScores")).toContainText(
    "Aucune récolte vérifiable",
  );
  await expect(view.locator(".clBins")).toHaveCount(0);
  await view.locator(".wcDates button").nth(1).click();
  await expect(view.getByLabel("Échéance étudiée")).toHaveValue("6");
  await expect(view.locator(".clHistory")).toContainText("2021, 2022");
  await expect(view.locator(".clObserved")).toBeVisible();
  const absent = data.sites.find(
    (s) => s.seasons.find((r) => r.year === 2024)!.issues[1].raw == null,
  )!;
  await view.getByLabel("Département étudié").selectOption(absent.code);
  await expect(view.locator(".clLocal")).toContainText("Sans prévision");
  await expect(view.locator(".clLocal .fdValues")).toHaveCount(0);
  await view.getByLabel("Campagne étudiée").selectOption("2022");
  await expect(view.locator(".clObserved")).toHaveCount(0);
});

test("la vue Calibration tient sur mobile, exporte le bilan et rejoint les seuils bruts", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { view, data } = await open(page, "year=2025&month=13&model=other");
  await expect(page).toHaveURL(/month=7&model=calibrated/);
  for (const width of [320, 380, 530, 740, 931, 1111, 1281, 1360]) {
    await page.setViewportSize({ width, height: 900 });
    const over = await page
      .locator(
        ".trWorkspace,.clWorkspace,.clLocal,.clScores,.clBreakdown,.clBins,.clErrors,.fcNav,.fdViewer,.fdResults,.csControls,.clWorkspace .wcDates,.clWorkspace .fdValues",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.clientWidth + 1 < e.scrollWidth)
          .map((e) => e.className),
      );
    expect(over).toEqual([]);
  }
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-calibration-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByLabel("Échéance étudiée").selectOption("8");
  await view.getByRole("link", { name: /Tester les seuils/ }).click();
  await expect(page).toHaveURL(
    /view=seuils.*zone=33&year=2025&month=8&panel=weather&model=logit/,
  );
  await expect(page.locator(".wmTimeline")).toBeVisible();
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Calibration", exact: true })
    .click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
});
