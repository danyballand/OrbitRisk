import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/phenologyData";

async function open(
  page: Page,
  params = "crop=wheat&zone=28&year=2024&month=6",
) {
  const request = page.waitForResponse(
    (r) =>
      new URL(r.url()).pathname ===
      "/v2/phenology/" + new URLSearchParams(params).get("crop"),
  );
  await page.goto("/map/?view=calendrier&" + params);
  const response = await request;
  expect(response.ok()).toBeTruthy();
  await expect(page.locator(".pnLocal")).toBeVisible();
  return (await response.json()) as Report;
}

const decimal = (n: number | null, digits = 3) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const percent = (n: number) => decimal(n * 100, 1) + " %";

test("les courbes suivent les seuls mois disponibles et la fenêtre propre à la culture", async ({
  page,
}) => {
  const data = await open(page);
  const view = page.locator(".pnWorkspace");
  const period = data.periods.find((p) => p.month === 6 && p.year === 2024)!;
  const row = period.rows.find((r) => r.department === "28")!;
  await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue(
    "trajectory",
  );
  await expect(view.locator(".alValues b").first()).toHaveText(
    percent(row.predictions.trajectory),
  );
  await expect(view.locator(".pnBudget")).toContainText(
    period.budget + " départements",
  );
  await expect(view.locator(".pnWindow")).toContainText(data.calendar.label);
  await expect(view.locator(".pnLocal .pnMetrics")).toContainText(
    decimal(row.x.heat, 1) + " °C·j",
  );
  const graph = view.getByRole("img", { name: /NDVI mensuel/ });
  await expect(graph.locator("rect")).toHaveCount(
    row.series.filter((p) => p.active).length,
  );
  await expect(graph.locator("circle")).toHaveCount(
    row.series.flatMap((p) => [p.ndvi, p.normal]).filter((n) => n != null)
      .length,
  );
  expect((await graph.boundingBox())!.height).toBeGreaterThan(70);
  await view.locator(".pnVegetation summary").click();
  const observations = view.locator(".pnVegetation tbody tr");
  await expect(observations).toHaveCount(4);
  for (const [index, point] of row.series.entries()) {
    const cells = observations.nth(index).locator("td");
    await expect(cells.nth(1)).toHaveText(decimal(point.ndvi));
    await expect(cells.nth(2)).toHaveText(decimal(point.normal));
    await expect(cells.nth(3)).toHaveText(String(point.years));
  }
  await view
    .locator(".pnDates")
    .getByRole("button", { name: /1er août/ })
    .click();
  await expect(view.getByLabel("Date simulée")).toHaveValue("8");
  await expect(observations).toHaveCount(6);
  await view.getByLabel("Campagne étudiée").selectOption("2019");
  await expect(graph).toHaveAccessibleName(/2019.*2018/);
  await expect(view.getByRole("link", { name: "Récoltes" })).toHaveAttribute(
    "href",
    /zone=28&year=2019/,
  );
});

test("la carte et les quatre bilans respectent le classement à budget fixe", async ({
  page,
}) => {
  const data = await open(page);
  const view = page.locator(".pnWorkspace");
  const period = data.periods.find((p) => p.year === 2024 && p.month === 6)!;
  const summary = data.summary.find((s) => s.month === 6)!;
  const row = period.rows.find((r) => r.department === "28")!;
  const selected = period.rows.filter((r) => r.selected.trajectory);
  expect(selected).toHaveLength(Math.ceil(period.rows.length / 10));
  const map = view.locator(".harvestMap");
  for (const r of selected)
    await expect(
      map.locator('[data-code="' + r.department + '"]'),
    ).toHaveAccessibleName(r.actual ? /Baisse détectée/ : /Fausse alerte/);
  const panel = view.locator(".pnComparison");
  await panel.getByRole("button", { name: "Modèle mixte" }).click();
  await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue("blend");
  await expect(view.locator(".alValues b").first()).toHaveText(
    percent(row.predictions.blend),
  );
  for (const [mode, stats] of Object.entries({
    all: summary.scores,
    recent: summary.recent,
    year: summary.annual[2024],
    region: summary.regional[row.region],
  })) {
    await panel.getByLabel("Périmètre du bilan").selectOption(mode);
    const s = stats.methods.blend;
    const values = panel.locator('[data-method="blend"] td');
    await expect(values.nth(1)).toHaveText(
      s.brier!.toFixed(4).replace(".", ","),
    );
    await expect(values.nth(2)).toHaveText(String(s.selected));
    await expect(values.nth(3)).toHaveText(String(s.tp));
    await expect(values.nth(4)).toHaveText(String(s.fp));
    await expect(panel.locator(".alEarly")).toContainText(
      decimal(s.expected, 1),
    );
  }
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  await expect(map.locator('[data-code="28"]')).toHaveAccessibleName(
    new RegExp(decimal(row.predictions.blend * 100, 2) + " %"),
  );
  await map.locator('[data-code="75"]').press("Enter");
  await expect(view.locator(".pnLocal")).toContainText(
    "Aucune donnée comparable",
  );
  await expect(view.locator(".pnVegetation")).toHaveCount(0);
});

test("sur mobile, avant la reprise de la vigne, l’historique reste visible sans inventer des mesures", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const data = await open(
    page,
    "crop=wine&zone=33&year=2025&month=5&method=calendar",
  );
  const view = page.locator(".pnWorkspace");
  await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue(
    "calendar",
  );
  await expect(view.locator(".pnWindow")).toContainText("commence en avril");
  await expect(view.locator(".pnLocal .pnMetrics")).toHaveCount(0);
  await expect(view.locator(".pnVegetation rect")).toHaveCount(0);
  await view.getByLabel("Date simulée").selectOption("6");
  await expect(view.locator(".pnVegetation rect")).toHaveCount(1);
  await expect(view.locator(".pnLocal .pnMetrics")).toBeVisible();
  expect(
    await page
      .locator(".trWorkspace")
      .evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const request = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await request).suggestedFilename()).toBe(
    "orbitrisk-calendrier-wine-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByLabel("Culture").selectOption("carrot");
  await expect(view.locator(".pnWindow")).toContainText("Carotte");
});
