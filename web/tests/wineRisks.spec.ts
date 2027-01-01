import { expect, test, type Page } from "@playwright/test";
import { number, percent } from "../src/harvestData";
import { rate } from "../src/wineCalendarData";
import {
  groups,
  hazards,
  models,
  points,
  reading,
  type Report,
  type Model,
} from "../src/wineRisksData";

async function open(page: Page) {
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/v2/wine-risks/wine"),
  );
  await page.goto("/map/?view=multirisque&crop=wine&zone=33&year=2021&month=8");
  const data: Report = await (await response).json();
  const view = page.locator(".wrWorkspace");
  await expect(view.locator(".wrScores")).toBeVisible();
  const site = data.sites.find((s) => s.code === "33")!;
  const season = site.seasons.find((r) => r.year === 2021)!;
  const issue = season.issues.find((i) => i.horizon === 8)!;
  return { data, site, season, issue, view };
}
test("les quatre risques et le calendrier suivent la campagne, l’échéance et la carte", async ({
  page,
}) => {
  const { data, view, site, season, issue } = await open(page);
  const obs = issue.observed!;
  await expect(view.locator(".wrCompare strong")).toHaveText([
    rate(issue.probabilities!.multi),
    percent(season.change_pct),
  ]);
  await expect(view.locator(".wrFactors strong")).toHaveText(
    groups.map(
      (k) =>
        number(obs.x[hazards[k].metric], 1) +
        (k === "rain" ? " mm / 5 j" : " j"),
    ),
  );
  const daily = data.series[obs.series_key];
  const slider = view.getByRole("slider", { name: "Jour des relevés météo" });
  await expect(slider).toHaveAttribute(
    "aria-valuetext",
    reading(daily.find((d) => d.date === "2021-04-07")!),
  );
  await slider.press("End");
  await expect(slider).toHaveAttribute(
    "aria-valuetext",
    /30 juin .*Pluie indisponible/,
  );
  await slider.press("ArrowLeft");
  await expect(view.locator(".wrReadout")).toHaveText(reading(daily.at(-2)!));
  await expect(view.locator(".wrMap [data-code]")).toHaveCount(
    data.sites.length,
  );
  const cell = view.locator('.wrMap [data-code="33"]');
  for (const k of groups) {
    await view.locator(".wrFactors button").nth(groups.indexOf(k)).click();
    await expect(view.getByLabel("Indicateur cartographié")).toHaveValue(k);
    await expect(cell).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2021 · " +
        number(obs.x[hazards[k].metric]) +
        (k === "rain" ? " mm" : " jours"),
    );
    await expect(view.locator(".hmTicks span")).toHaveText(
      hazards[k].limits.map(String),
    );
  }
  await expect(view.locator(".wrCells button")).toHaveText(
    data.horizons.flatMap((m, j) =>
      site.seasons.map((s) => rate(s.issues[j].probabilities?.multi)),
    ),
  );
  await view
    .locator(".wrCells")
    .getByRole("button", { name: /^1er mai 2022/ })
    .click();
  await expect(view.getByLabel("Échéance étudiée")).toHaveValue("5");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2022");
  await expect(slider).toHaveAttribute("aria-valuemax", "31");
  await cell.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(view.getByLabel("Département étudié")).toHaveValue("34");
  await expect(page).toHaveURL(/zone=34&year=2022&month=5&layer=rain/);
  await page.reload();
  await expect(view.getByLabel("Indicateur cartographié")).toHaveValue("rain");
});
test("les huit modèles conservent leurs prévisions quand le périmètre du backtest change", async ({
  page,
}) => {
  const { data, view, issue } = await open(page);
  const roster = view.getByLabel("Échantillon du bilan");
  const order = Object.keys(models) as Model[];
  const table = view.locator(".wrScores tbody");
  for (const scope of [
    "annual",
    "common",
    "large",
    "high_coverage",
    "summary",
  ] as const) {
    await roster.selectOption(scope);
    const score = (scope === "annual" ? data.annual[2021] : data[scope])[8];
    await expect(view.locator(".wrScores")).toContainText(
      score.positives + " baisses sur " + score.n + " récoltes vérifiables",
    );
    await expect(table.locator("td:nth-child(2)")).toHaveText(
      order.map((k) => rate(issue.probabilities![k])),
    );
    await expect(table.locator("td:nth-child(3)")).toHaveText([
      "—",
      "—",
      "—",
      "—",
      ...groups.map((k) => points(issue.effects![k])),
    ]);
    await expect(table.locator("td:nth-child(4)")).toHaveText(
      order.map((k) => number(score.brier[k], 4)),
    );
  }
  if (data.stability) {
    await roster.selectOption("common");
    await view.getByLabel("Échéance étudiée").selectOption("7");
    const line = view.locator(".wrStability");
    await expect(line).toContainText("3 années sur 5");
    await expect(line).toContainText("retire du bilan 2021");
    const weighted = data.stability.find(
      (s) => s.horizon === 7 && s.scope === "equal_station_year",
    )!;
    await expect(line).toContainText(number(weighted.brier_multi, 4));
    await view.getByLabel("Échéance étudiée").selectOption("8");
    await roster.selectOption("summary");
    await expect(line).toHaveCount(0);
  }
  await view.getByLabel("Département étudié").selectOption("22");
  await expect(view.locator(".wrReason")).toContainText("Aucune surface");
  await expect(view.locator(".wrCompare strong").first()).toHaveText("—");
  await expect(view.locator(".wrGraph")).toHaveCount(1);
  await view.getByLabel("Département étudié").selectOption("03");
  await expect(view.locator(".wrReason")).toContainText("95 %");
  await expect(view.locator(".wrGraph")).toHaveCount(0);
  await expect(table.locator("td:nth-child(2)")).toHaveText(
    order.map(() => "—"),
  );
});
test("la carte et les aléas sont consultables sur mobile, le ZIP et le retour à Gel fonctionnent", async ({
  page,
}) => {
  const { data, view } = await open(page);
  for (const width of [
    320, 380, 406, 530, 656, 740, 931, 1090, 1231, 1360, 1440,
  ]) {
    await page.setViewportSize({ width, height: 820 });
    const over = await page
      .locator(
        ".trWorkspace,.fcNav,.fcNav .atSwitch,.wrWorkspace,.wrFactors,.wrFactors button,.wrRight,.wrMatrix,.wrScores,.wrMap,.wrBody,.wrWorkspace .csControls,.wrDaily,.wrCells,.wrCells button,.wrScores td,.wrScores th",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => e.className),
      );
    expect(over).toEqual([]);
    await expect(view.locator(".wrGraph svg")).toHaveCSS("height", "72px");
  }
  await page.setViewportSize({ width: 360, height: 820 });
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-risks-" + data.version.slice(0, 10) + ".zip",
  );
  const nav = page.locator(".fcNav");
  await nav.getByRole("button", { name: "Gel", exact: true }).click();
  await expect(page.locator(".wfWorkspace")).toBeVisible();
  await nav.getByRole("button", { name: "Multirisque", exact: true }).click();
  await expect(view.locator(".wrFactors")).toBeVisible();
});
