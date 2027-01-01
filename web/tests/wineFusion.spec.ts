import { expect, test, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import { rate } from "../src/wineCalendarData";
import {
  methods,
  panels,
  type Panel,
  type Report,
} from "../src/wineFusionData";
import { points } from "../src/wineRisksData";
import { dateLabel } from "../src/worldData";

async function open(
  page: Page,
  panel: Panel = "regional",
  year = 2021,
  month = 8,
) {
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/v2/wine-fusion/wine"),
  );
  await page.goto(
    `/map/?view=fusion&crop=wine&zone=33&year=${year}&month=${month}&panel=${panel}`,
  );
  const data: Report = await (await response).json();
  const view = page.locator(".fuWorkspace");
  await expect(view.locator(".wrScores")).toBeVisible();
  const site = data.sites.find((s) => s.code === "33")!;
  const season = site.seasons.find((s) => s.year === year)!;
  const issue = season.issues.find((i) => i.horizon === month)!;
  return { view, data, issue, season, site };
}

test("les écarts de risque, la carte et les séries du sol suivent le modèle et la campagne", async ({
  page,
}) => {
  const { view, data, issue, site } = await open(page);
  const x = issue.environment.x;
  await expect(view.locator(".fuSoil strong")).toHaveText([
    number(x.soil_mm!, 1) + " mm",
    number(x.root_pct!, 1) + " %",
    number(x.ndvi!, 3),
  ]);
  const map = view.locator(".wrMap");
  const gironde = map.locator('[data-code="33"]');
  await expect(map.locator("[data-code]")).toHaveCount(data.sites.length);
  await expect(map.locator(".hmTicks span")).toHaveText([
    "-10",
    "-5",
    "-1",
    "+1",
    "+5",
    "+10",
  ]);
  const p = issue.panels.regional.probabilities!;
  for (const method of ["environment", "soil", "vegetation"] as const) {
    await view
      .getByRole("button", { name: methods[method], exact: true })
      .click();
    await expect(view.locator(".fuLocal strong")).toHaveText([
      rate(p.multi),
      rate(p[method]),
      points(p[method] - p.multi),
    ]);
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2021 · " +
        (p[method] > p.multi ? "+" : "") +
        number((p[method] - p.multi) * 100) +
        " pt",
    );
    await expect(view.locator(".fuHistory button")).toHaveText(
      site.seasons.map((s) => {
        const prob = s.issues.find((i) => i.horizon === 8)!.panels.regional
          .probabilities;
        return s.year + points(prob ? prob[method] - prob.multi : null);
      }),
    );
  }
  await view.getByLabel("Indicateur cartographié").selectOption("soil_mm");
  await expect(gironde).toHaveAttribute(
    "aria-label",
    "Gironde (33) · 2021 · " + number(x.soil_mm!) + " mm",
  );
  for (const layer of ["multi", "risk"] as const) {
    await view.getByLabel("Indicateur cartographié").selectOption(layer);
    await expect(gironde).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2021 · " +
        number(p[layer === "risk" ? "vegetation" : "multi"] * 100) +
        " %",
    );
  }
  await view.locator(".fuHistory button").nth(2).click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2023");
  await gironde.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(view.getByLabel("Département étudié")).toHaveValue("34");
  await view.getByLabel("Échéance étudiée").selectOption("7");
  await expect(page).toHaveURL(
    /zone=34&year=2023&month=7&panel=regional&model=vegetation&layer=risk/,
  );
  await page.reload();
  await expect(
    view.getByRole("button", { name: "+ MODIS", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(view.getByLabel("Indicateur cartographié")).toHaveValue("risk");
});

test("une édition postérieure à la simulation reste uniquement dans le volet rétrospectif", async ({
  page,
}) => {
  const { view, data, issue } = await open(page, "dated");
  const scores = view.locator(".wrScores");
  await expect(view.locator(".fuSoil,.fuImagery")).toHaveCount(0);
  await expect(view.locator(".wrReason")).toContainText(
    issue.panels.dated.reason!,
  );
  await expect(view.locator(".fuLocal strong")).toHaveText(["—", "—", "—"]);
  await view.getByLabel("Échantillon du bilan").selectOption("annual");
  await expect(scores).toContainText("Aucune récolte vérifiable");
  await expect(scores.locator("tbody td")).toHaveText(Array(6).fill("—"));
  await view.getByRole("button", { name: panels.combined }).click();
  await expect(view.locator(".fuSoil")).toBeVisible();
  const image = view.locator(".fdImage img");
  const preview = issue.panels.combined.sentinel!.preview;
  const layer = view.getByLabel("Indicateur cartographié");
  await layer.selectOption("s2_ndvi");
  await expect(view.locator('.wrMap [data-code="33"]')).toHaveAttribute(
    "aria-label",
    "Gironde (33) · 2021 · " +
      number(issue.panels.combined.sentinel!.x.s2_ndvi, 3) +
      " NDVI",
  );
  expect(preview.available > issue.as_of).toBeTruthy();
  await expect(image).toHaveAttribute(
    "alt",
    "NDVI des vignes · Gironde · " + dateLabel(preview.date),
  );
  await view.getByText("Images et dates de publication").click();
  await expect(view.locator(".fuImagery details")).toContainText(
    dateLabel(preview.available),
  );
  await view.getByRole("button", { name: panels.dated }).click();
  await expect(layer.locator('option[value="soil_mm"]')).toHaveCount(0);
  await expect(view.locator('.wrMap [data-code="33"]')).toHaveAttribute(
    "aria-label",
    /Pilote sans image/,
  );
  await expect(image).toHaveCount(0);
  await view.locator(".wrReason button").click();
  await expect(image).toBeVisible();
  const year = Number(await view.getByLabel("Campagne étudiée").inputValue());
  const dated = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((s) => s.year === year)!
    .issues.find((i) => i.horizon === 8)!;
  expect(dated.panels.dated.sentinel!.available < dated.as_of).toBeTruthy();
  const png = page.waitForResponse((r) => r.url().endsWith("/dated/ndmi.png"));
  await view.getByRole("button", { name: "NDMI" }).click();
  expect((await png).headers()["content-type"]).toBe("image/png");
  await expect(image).toHaveAttribute("alt", /^NDMI /);
  await expect
    .poll(() => image.evaluate((img) => (img as HTMLImageElement).naturalWidth))
    .toBe(128);
  await view.getByLabel("Département étudié").selectOption("75");
  await expect(view.locator(".wrReason")).toContainText(
    "hors des dix vignobles",
  );
  await expect(view.locator(".fuSoil,.fuImagery")).toHaveCount(0);
});

test("les scores portent sur les mêmes récoltes et la navigation conserve le contexte", async ({
  page,
}) => {
  const { view, data, issue } = await open(page, "combined", 2024, 7);
  const scope = view.getByLabel("Échantillon du bilan");
  const order = ["multi", "sentinel", "environment", "fusion"] as const;
  const p = issue.panels.combined.probabilities!;
  const rows = view.locator(".wrScores tbody");
  for (const key of ["summary", "annual", "common"] as const) {
    await scope.selectOption(key);
    const score = (
      key === "annual" ? data.annual.combined[2024] : data[key].combined
    )[7];
    await expect(rows.locator("td:nth-child(2)")).toHaveText(
      order.map((m) => rate(p[m])),
    );
    await expect(rows.locator("td:nth-child(3)")).toHaveText(
      order.map((m) => number(score.brier[m], 4)),
    );
    await expect(view.locator(".wrScores")).toContainText(
      score.n + " récoltes vérifiables",
    );
    if (score.n > 0)
      await expect(view.locator(".fuReference b")).toHaveText(
        number(score.brier.frequency, 4),
      );
    await expect(view.locator(".fuStability")).toHaveCount(
      key === "summary" ? 1 : 0,
    );
  }
  for (const width of [
    320, 375, 410, 514, 659, 857, 931, 1090, 1229, 1360, 1440,
  ]) {
    await page.setViewportSize({ width, height: 820 });
    const over = await page
      .locator(
        ".trWorkspace,.fuWorkspace,.fuNav,.fuNav .atSwitch,.fuWorkspace .csControls,.fuWorkspace .wrBody,.fuWorkspace .wrRight,.fuWorkspace .wrScores,.fuWorkspace .wrScores th,.fuWorkspace .wrScores td,.fuMetrics > div,.fuMetrics strong,.fuHistory button,.fuImagery,.fuShot,.fuWorkspace .wrMap",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => [e.className, e.textContent?.slice(0, 40)]),
      );
    expect(over, width + "px").toEqual([]);
  }
  await page.setViewportSize({ width: 360, height: 820 });
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-fusion-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByRole("link", { name: "Multirisque", exact: true }).click();
  await expect(page).toHaveURL(
    /view=multirisque&crop=wine&zone=33&year=2024&month=7/,
  );
  await page.getByRole("link", { name: /Comparer avec le sol/ }).click();
  await expect(page).toHaveURL(
    /view=fusion&crop=wine&zone=33&year=2024&month=7&panel=regional/,
  );
  await expect(view.locator(".fuSoil")).toBeVisible();
});

test("les anomalies locales conservent une légende fixe et restent hors du volet daté", async ({
  page,
}) => {
  const { view, issue } = await open(page, "regional", 2024, 7);
  const indicator = view.getByLabel("Indicateur cartographié");
  for (const layer of [
    "soil_anomaly",
    "root_anomaly",
    "ndvi_anomaly",
    "growth_anomaly",
  ] as const) {
    await indicator.selectOption(layer);
    const value = issue.environment.x[layer]!;
    const index = layer === "ndvi_anomaly" || layer === "growth_anomaly";
    const unit = index ? "NDVI" : layer === "root_anomaly" ? "pt" : "mm";
    await expect(view.locator('.wrMap [data-code="33"]')).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2024 · " +
        (value > 0 ? "+" : "") +
        number(value, index ? 3 : 2) +
        " " +
        unit,
    );
    await expect(view.locator(".hmCaption")).toContainText(
      "Écart à la moyenne",
    );
  }
  await view.getByLabel("Campagne étudiée").selectOption("2023");
  await expect(view.locator(".hmTicks span")).toHaveText([
    "-0,05",
    "-0,01",
    "+0,01",
    "+0,05",
  ]);
  await view.getByRole("button", { name: panels.dated, exact: true }).click();
  await expect(indicator).toHaveValue("gap");
  await expect(indicator.locator('option[value$="_anomaly"]')).toHaveCount(0);
});
