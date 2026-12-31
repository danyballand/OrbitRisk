import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/signalData";

const url = "/map/?view=signaux&crop=wheat&zone=28&year=2024&month=6";

async function open(page: Page, query = url): Promise<Report> {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/signals/wheat",
  );
  await page.goto(query);
  const response = await request;
  expect(response.ok()).toBeTruthy();
  await expect(page.locator(".sgWorkspace .sgLocal")).toBeVisible();
  return response.json();
}

function score(value: number) {
  return value.toLocaleString("fr-FR", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  });
}

test("les signaux ajoutés et l’algorithme actualisent l’erreur locale et la carte", async ({
  page,
}) => {
  const data = await open(page);
  const view = page.locator(".sgWorkspace");
  const map = view.locator(".harvestMap");
  const panel = data.panels.find((p) => p.key === "country")!;
  const period = panel.periods.find((p) => p.month === 6 && p.year === 2024)!;
  const row = period.rows.find((r) => r.department === "28")!;
  const family = view.getByLabel("Signaux ajoutés");
  const algorithm = view.getByLabel("Algorithme");
  await expect(algorithm).toHaveValue("forest");
  await expect(family).toHaveValue("full");
  await expect(view.locator(".sgFeatures dd")).toHaveCount(10);
  await expect(view.locator(".sgFeatures")).toContainText("30 avr. 2024");
  await expect(view.getByRole("link", { name: "Fiabilité" })).toHaveAttribute(
    "href",
    "?view=fiabilite&crop=wheat&zone=28&year=2024&month=6",
  );
  await family.selectOption("water");
  await expect(view.locator(".sgFeatures dd")).toHaveCount(4);
  await expect(view.locator('[data-feature="root_pct"] dd')).toContainText("%");
  await expect(view.locator('[data-feature="soil_mm"] dd')).toContainText("mm");
  await algorithm.selectOption("logit");
  const { base, water } = row.predictions.logit;
  const gain = (base - row.actual) ** 2 - (water - row.actual) ** 2;
  const expected =
    gain > 0
      ? "Erreur réduite"
      : gain < 0
        ? "Erreur accrue"
        : "Erreur identique";
  await expect(view.locator(".alStatus b")).toHaveText(expected);
  await expect(map.locator('[data-code="28"]')).toHaveAttribute(
    "aria-label",
    new RegExp(expected),
  );
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "risk");
  await expect(map.locator('[data-code="28"]')).toHaveAccessibleName(
    new RegExp(
      (100 * water).toLocaleString("fr-FR", { maximumFractionDigits: 2 }) +
        " %",
    ),
  );
  await view.getByRole("button", { name: "Observation", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "event");
  await map.locator('[data-code="75"]').press("Enter");
  await expect(view.getByLabel("Département étudié")).toHaveValue("75");
  await expect(view.locator(".sgLocal")).toContainText("Aucune comparaison");
  await expect(view.locator(".sgFeatures")).toHaveCount(0);
});

test("les deux scores de Brier portent sur les mêmes départements et années", async ({
  page,
}) => {
  const data = await open(page, url + "&variant=water");
  await expect(
    page.locator(".sgWorkspace").getByLabel("Signaux ajoutés"),
  ).toHaveValue("water");
  await expect(page.locator(".sgMetrics b")).toHaveText(["13 → 8", "32 → 24"]);
  const view = page.locator(".sgWorkspace");
  const panel = data.panels.find((p) => p.key === "country")!;
  const table = view.locator(".sgScores");
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(5);
  await table.getByRole("button", { name: /Extrêmes météo/ }).click();
  await expect(view.getByLabel("Signaux ajoutés")).toHaveValue("events");
  await expect(
    view.locator('.sgFeatures [data-feature="frost"] dd'),
  ).toContainText("j");
  const scope = view.getByLabel("Périmètre du bilan");
  const cell = table.locator('tr[data-selected="true"]');
  for (const key of ["all", "year", "region", "without"]) {
    await scope.selectOption(key);
    const cases = panel.periods
      .filter(
        (p) =>
          p.month === 6 &&
          (key === "year"
            ? p.year === 2024
            : key === "without"
              ? p.year !== 2024
              : true),
      )
      .flatMap((p) => p.rows)
      .filter((r) => key !== "region" || r.region === "24");
    await expect(view.locator(".sgComparison")).toContainText(
      cases.length + " cas communs",
    );
    for (const [index, algo] of (["forest", "logit"] as const).entries()) {
      const brier =
        cases.reduce(
          (sum, r) => sum + (r.actual - r.predictions[algo].events) ** 2,
          0,
        ) / cases.length;
      await expect(cell.locator("td").nth(index + 1)).toHaveText(score(brier));
    }
  }
  await view.locator(".sgAnnual").getByRole("button", { name: /2023/ }).click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2023");
  await view.getByLabel("Date simulée").selectOption("7");
  await expect(view.locator(".sgComparison h3")).toHaveText(
    "Score de Brier au 1er juillet",
  );
});

test("le pilote Sentinel-2 reste séparé sur mobile, y compris au changement de culture", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 820 });
  const data = await open(page);
  const view = page.locator(".sgWorkspace");
  const pilot = data.panels.find((p) => p.key === "pilot")!;
  const sample = pilot.periods.find((p) => p.month === 6 && p.year === 2024)!
    .rows[0];
  await view
    .getByRole("button", { name: "Parcelles pilotes", exact: true })
    .click();
  await expect(view.getByLabel("Signaux ajoutés")).toHaveValue("parcel");
  await expect(view.locator(".sgScores tbody tr")).toHaveCount(2);
  await view.getByLabel("Département étudié").selectOption(sample.department);
  await expect(view.locator(".sgFeatures")).toContainText(sample.site!);
  await expect(view.locator(".sgFeatures dd")).toHaveCount(2);
  await expect(
    view.getByRole("link", { name: "Voir la saison" }),
  ).toHaveAttribute(
    "href",
    "?view=saison&crop=wheat&zone=" + sample.department + "&year=2024&month=6",
  );
  expect(
    await view.evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const request = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await request).suggestedFilename()).toBe(
    "orbitrisk-signaux-wheat-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByLabel("Culture").selectOption("maize");
  await expect(view.getByLabel("Culture")).toHaveValue("maize");
  await expect(view.getByLabel("Signaux ajoutés")).toHaveValue("full");
  await expect(
    view.getByRole("button", { name: "Parcelles pilotes", exact: true }),
  ).toHaveCount(0);
  await expect(view.locator(".sgScores tbody tr")).toHaveCount(5);
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Fiabilité" })
    .click();
  await expect(page.locator(".rlWorkspace").getByLabel("Culture")).toHaveValue(
    "maize",
  );
});
