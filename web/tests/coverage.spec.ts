import { expect, test, type Page } from "@playwright/test";
import type { Report, Method, Scope } from "../src/coverageData";

const fmt = (n: number | null, digits = 2) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const rate = (p: number | null, digits = 1) =>
  p == null ? "—" : fmt(p * 100, digits) + " %";

async function open(page: Page, query = "view=reseau&zone=33&year=2025") {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/coverage/wine",
  );
  await page.goto("/map/?" + query);
  const result = await request;
  expect(result.ok()).toBe(true);
  const data = (await result.json()) as Report;
  const view = page.locator(".cvWorkspace");
  await expect(view.locator(".cvReading")).toBeVisible();
  return { data, view };
}

test("les cinq entraînements et la référence restent liés à la carte, au site et à sa chronologie", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const map = view.locator(".harvestMap");
  await expect(map.locator("[data-code]")).toHaveCount(96);
  const site = data.sites.find((s) => s.code === "33")!;
  const y = site.seasons.at(-1)!;
  const gironde = map.locator('[data-code="33"]');
  await expect(view.getByLabel("Modèle de la carte")).toHaveValue("full");
  await expect(view.locator(".cvReading")).toContainText(site.station_name);
  await expect(view.locator(".cvReading")).toContainText(
    fmt(site.distance_km, 1) + " km",
  );
  await expect(view.locator("dd")).toHaveText([
    fmt(y.temp_c, 1) + " °C",
    fmt(y.rain_mm, 1) + " mm",
    y.frost_days + " j",
    y.hot_days + " j",
    y.hot_spell + " j",
  ]);
  await expect(view.getByRole("link", { name: "Printemps" })).toHaveAttribute(
    "href",
    "?view=printemps&crop=wine&zone=33&year=2025",
  );
  await expect(view.locator(".cvFinding")).toContainText("uniquement en 2024");
  await expect(view.locator(".cvFinding")).toContainText(
    "4 baisses repérées correspondent à 2 couples station et année",
  );
  await expect(view.locator(".cvFinding")).toContainText(
    "1 alerte sans récolte vérifiable",
  );
  await view.locator(".cvResults summary").click();
  await expect(view.locator(".cvResults details")).toContainText(
    fmt(data.summary.national.methods.full.station_brier, 4),
  );
  await view.locator(".cvResults summary").click();
  for (const method of [
    "pilot",
    "history",
    "wide",
    "full",
    "isolated",
    "frequency",
  ] as const) {
    await view.getByLabel("Modèle de la carte").selectOption(method);
    const fit = y.forecasts[method === "frequency" ? "full" : method];
    const p = (method === "frequency" ? fit.frequency : fit.probability)!;
    await expect(view.locator(".cvStats strong").first()).toHaveText(rate(p));
    await expect(view.locator(".cvReading")).toContainText(
      fmt(fit.train_n) + " récoltes",
    );
    await expect(view.locator(".cvTimeline strong").last()).toHaveText(rate(p));
    await expect(view.locator("tr[data-selected=true]")).toHaveAttribute(
      "data-method",
      method,
    );
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2025 · " + rate(p, 2),
    );
    await view
      .getByRole("button", { name: "Observation", exact: true })
      .click();
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2025 · Oui",
    );
    await view.getByRole("button", { name: "Erreur", exact: true }).click();
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2025 · " + fmt((p - 1) * 100) + " pts",
    );
    await view.getByRole("button", { name: "Prévision", exact: true }).click();
  }
  await view.locator(".cvReading summary").click();
  await expect(view.locator(".cvReading details")).toContainText(
    fmt(y.area_ha) + " ha en " + y.area_year,
  );
  await expect(view.locator(".cvReading details")).toContainText(
    rate(y.trajectory),
  );
  await expect(view.locator(".cvReading details")).toContainText(rate(y.blend));
});

test("les bilans partagent leurs récoltes et distinguent les périodes sans série satellite", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const results = view.locator(".cvResults");
  for (const scope of ["national", "pilot", "satellite"] as Scope[]) {
    await view.getByLabel("Périmètre du bilan").selectOption(scope);
    for (const period of ["all", "year"]) {
      await view.getByLabel("Période du bilan").selectOption(period);
      const stats = (period === "all" ? data.summary : data.annual["2025"])[
        scope
      ];
      await expect(results).toContainText(
        stats.predicted +
          " prévisions sur " +
          stats.total +
          " cas · " +
          stats.n +
          " récoltes vérifiables en commun",
      );
      await expect(results.locator("tbody tr")).toHaveCount(
        Object.keys(stats.methods).length,
      );
      for (const key of Object.keys(stats.methods) as Method[]) {
        const s = stats.methods[key]!;
        await expect(
          results.locator('tr[data-method="' + key + '"] td'),
        ).toHaveText([
          fmt(s.brier, 4),
          s.tp + " / " + stats.positives,
          String(s.fp),
        ]);
      }
      await expect(results.locator(".cvFinding")).toContainText(
        period === "year"
          ? "Aucune des " + stats.positives + " baisses"
          : "En retirant une campagne",
      );
    }
  }
  await view.locator(".cvTimeline button").filter({ hasText: "2021" }).click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2021");
  await expect(results).toContainText(
    "Les comparaisons du pilote commencent en 2022",
  );
  await expect(results.locator("table")).toHaveCount(0);
  await expect(view.locator(".cvLinks")).not.toContainText("Printemps");
  await view.getByLabel("Campagne étudiée").selectOption("2022");
  await expect(results).toContainText("Aucune récolte vérifiable");
  await view.getByLabel("Périmètre du bilan").selectOption("national");
  await expect(results.locator("table")).toBeVisible();
});

test("la Corse, les abstentions, le partage et le téléchargement fonctionnent sur mobile", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const { data, view } = await open(
    page,
    "view=reseau&zone=2B&year=2021&crop=wheat",
  );
  await expect(view.getByLabel("Département étudié")).toHaveValue("2B");
  await expect(view.locator(".cvStats")).toContainText("Sans prévision");
  await expect(view.locator(".cvMissing")).toContainText(
    data.sites.find((s) => s.code === "2B")!.seasons[0].reason!,
  );
  await expect(view.locator('.harvestMap [data-code="2B"]')).toHaveAttribute(
    "aria-label",
    /Sans données/,
  );
  await view.locator('.harvestMap [data-code="2A"]').click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("2A");
  await expect(view.locator(".cvReading")).toContainText("Corse-du-Sud");
  await expect(view.locator(".cvLinks")).not.toContainText("Printemps");
  await view.getByLabel("Modèle de la carte").selectOption("isolated");
  await view.getByRole("button", { name: "Erreur", exact: true }).click();
  await expect(page).toHaveURL(
    /view=reseau&crop=wine&zone=2A&year=2021&method=isolated&layer=error/,
  );
  await page.reload();
  await expect(view.locator(".harvestMap")).toHaveAttribute(
    "data-mode",
    "error",
  );
  await expect(view.getByLabel("Modèle de la carte")).toHaveValue("isolated");
  await view.getByLabel("Département étudié").selectOption("75");
  await expect(view.locator(".cvMissing")).toContainText("surface viticole");
  for (const width of [930, 911, 910, 390, 320]) {
    await page.setViewportSize({ width, height: 800 });
    expect(
      await page
        .locator(".trWorkspace")
        .evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
  }
  const dl = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await dl).suggestedFilename()).toBe(
    "orbitrisk-coverage-wine-" + data.version.slice(0, 10) + ".zip",
  );
});

test("la sélection d’une autre culture passe à la vigne et conserve la campagne et le département", async ({
  page,
}) => {
  await page.goto("/map/?view=printemps&zone=51&year=2024&crop=wheat");
  await expect(page.locator(".sprWorkspace .sprWeather")).toBeVisible();
  await page.getByRole("button", { name: "Réseau", exact: true }).click();
  await expect(page).toHaveURL(/view=reseau&crop=wine&zone=51&year=2024/);
  await expect(page.locator(".cvReading")).toContainText("Marne · 2024");
  await page.getByRole("button", { name: "Printemps", exact: true }).click();
  await expect(page.getByLabel("Culture", { exact: true })).toHaveValue("wine");
  await expect(page.getByLabel("Département étudié")).toHaveValue("51");
  await expect(page.getByLabel("Campagne étudiée")).toHaveValue("2024");
});
