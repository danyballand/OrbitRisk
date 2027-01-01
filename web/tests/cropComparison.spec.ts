import { expect, test, type Page, type Locator } from "@playwright/test";
import { number, percent, crops, type Crop } from "../src/harvestData";
import { rate } from "../src/wineCalendarData";
import { points } from "../src/wineRisksData";
import {
  models,
  anomalies,
  layers,
  type Anomaly,
  type Model,
  type Report,
  type Score,
} from "../src/cropComparisonData";

function report(page: Page, crop: Crop) {
  return page
    .waitForResponse((r) => r.url().endsWith("/v2/crop-comparison/" + crop))
    .then((r) => r.json() as Promise<Report>);
}

async function start(page: Page, extra = "") {
  const request = report(page, "wine");
  await page.goto("/map/?view=comparateur&crop=wine&zone=33&year=2024" + extra);
  const data = await request;
  const view = page.locator(".cpWorkspace");
  await expect(view.locator(".cpScores")).toBeVisible();
  const site = data.sites.find((s) => s.code === "33")!;
  return { view, data, site, row: site.seasons.find((r) => r.year === 2024)! };
}

const keys = Object.keys(models) as Model[];
async function checkScores(table: Locator, score: Score) {
  await expect(table.locator("tbody td:nth-child(2)")).toHaveText(
    keys.map((k) => number(score.brier[k], 5)),
  );
  await expect(table.locator("tbody td:nth-child(3)")).toHaveText(
    keys.map((k) => rate(score.mean[k])),
  );
  await expect(table.locator("tbody td:nth-child(4)")).toHaveText(
    keys.map((k) => points(score.mean[k]! - score.positives / score.n)),
  );
}

test("les six modèles changent la carte et conservent les mêmes récoltes de vérification", async ({
  page,
}) => {
  const { view, row, site, data } = await start(page);
  const map = view.locator(".wrMap");
  const table = view.getByRole("table", {
    name: "Scores sur les mêmes récoltes",
  });
  const dept = map.locator('[data-code="33"]');
  await expect(map.locator("[data-code]")).toHaveCount(data.sites.length);
  for (const key of keys) {
    await table.getByRole("button", { name: models[key], exact: true }).click();
    await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue(key);
    await expect(dept).toHaveAttribute(
      "aria-label",
      site.name +
        " (33) · 2024 · " +
        number(row.probabilities![key] * 100) +
        " %",
    );
    await expect(view.locator(".cpLocal strong").nth(1)).toHaveText(
      rate(row.probabilities![key]),
    );
    await expect(view.locator(".cpLocal strong").last()).toHaveText(
      percent(row.change_pct),
    );
    await expect(view.locator(".cpHistory [role=group] button")).toHaveText(
      site.seasons.map((s) => s.year + rate(s.probabilities?.[key])),
    );
  }
  await checkScores(table, data.summary);
  const period = view.getByLabel("Période du bilan");
  await period.selectOption("adjusted");
  await checkScores(table, data.adjusted);
  await view.locator(".cpAnnual button").filter({ hasText: "2023" }).click();
  await expect(period).toHaveValue("annual");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2023");
  await checkScores(table, data.annual[2023]);
  await view.getByText(/^Contrôle séparé/).click();
  await checkScores(
    view.getByRole("table", { name: "Scores du contrôle daté" }),
    data.dated!,
  );
  await view.getByRole("link", { name: "Ouvrir le réseau viticole" }).click();
  await expect(
    page.locator(".wnWorkspace").getByLabel("Campagne étudiée"),
  ).toHaveValue("2023");
  await page.getByRole("link", { name: "Comparer les modèles" }).click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2023");
});

test("l’effet du recalibrage exclut les replis, les estimations manquantes restent absentes", async ({
  page,
}) => {
  const { view, row, data } = await start(page, "&layer=gap&model=trees");
  const map = view.locator(".wrMap");
  await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue(
    "calibrated",
  );
  await expect(view.locator(".cpDiscard")).toContainText(
    "écarte le signal local",
  );
  await expect(map.locator(".hmCaption")).toContainText(
    "Après − avant recalibrage",
  );
  const gap =
    100 * (row.probabilities!.calibrated - row.probabilities!.logistic);
  await expect(map.locator('[data-code="33"]')).toHaveAttribute(
    "aria-label",
    "Gironde (33) · 2024 · +" + number(gap) + " pt",
  );
  await view.getByRole("button", { name: /^2019 · Sans donnée/ }).click();
  await expect(view.locator(".cpLocal .wrReason")).toContainText(
    "Repli sur la fréquence",
  );
  await expect(map.locator('[data-code="33"]')).toHaveAttribute(
    "aria-label",
    /Sans données/,
  );
  await view.getByLabel("Campagne étudiée").selectOption("2024");
  const absent = data.sites.find(
    (s) => s.seasons.find((r) => r.year === 2024)!.probabilities === null,
  )!;
  await view.getByLabel("Département étudié").selectOption(absent.code);
  await expect(view.locator(".cpLocal .wrReason")).toHaveText(
    absent.seasons.find((r) => r.year === 2024)!.reason!,
  );
  await expect(view.locator(".cpLocal strong").nth(1)).toHaveText("—");
  await view.getByLabel("Indicateur cartographié").selectOption("event");
  await expect(map.locator('[data-code="33"]')).toHaveAttribute(
    "aria-label",
    /2024 · Oui$/,
  );
  await map.locator('[data-code="33"]').press("Enter");
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await view.getByLabel("Indicateur cartographié").selectOption("change");
  await expect(map.locator('[data-code="33"]')).toHaveAttribute(
    "aria-label",
    "Gironde (33) · 2024 · " + number(row.change_pct) + " %",
  );
});

test("les cinq cultures gardent le territoire, la couche et le modèle en passant d’un bilan à l’autre", async ({
  page,
}) => {
  const { view } = await start(
    page,
    "&model=trees&layer=soil_anomaly&scope=annual",
  );
  await view.getByLabel("Département étudié").selectOption("35");
  for (const crop of Object.keys(crops) as Crop[]) {
    if (crop === "wine") continue;
    const request = report(page, crop);
    await view.getByLabel("Culture", { exact: true }).selectOption(crop);
    const data = await request;
    await expect(view.getByLabel("Culture", { exact: true })).toHaveValue(crop);
    await expect(view.getByLabel("Département étudié")).toHaveValue("35");
    await expect(view.getByLabel("Indicateur cartographié")).toHaveValue(
      "soil_anomaly",
    );
    await expect(view.getByLabel("Modèle", { exact: true })).toHaveValue(
      "trees",
    );
    await expect(view.getByText(/^Contrôle séparé/)).toHaveCount(0);
    await checkScores(view.locator(".cpScores table"), data.annual[2024]);
    await view.getByLabel("Période du bilan").selectOption("all");
    await expect(view.locator(".cpScores")).toContainText(
      data.summary.signal_n + " avec un signal local",
    );
    if (crop === "maize") expect(data.summary.signal_n).toBe(0);
    await view.getByLabel("Période du bilan").selectOption("annual");
  }
  const parameters = () => Object.fromEntries(new URL(page.url()).searchParams);
  await expect.poll(parameters).toMatchObject({
    view: "comparateur",
    year: "2024",
    zone: "35",
    crop: "carrot",
    layer: "soil_anomaly",
    model: "trees",
    scope: "annual",
  });
  await page.reload();
  await expect(view.getByLabel("Département étudié")).toHaveValue("35");
  await expect(view.getByLabel("Période du bilan")).toHaveValue("annual");
});

test("les anomalies locales rejoignent la carte et la lecture des campagnes s’arrête à la sélection", async ({
  page,
}) => {
  const { view, row, data } = await start(page);
  const year = view.getByLabel("Campagne étudiée");
  const features = view.locator(".cpEnvironment");
  await features.locator("summary").click();
  await expect(features.locator("dt")).toHaveText(Object.values(data.labels));
  await expect(features.locator("dd")).toHaveText(
    Object.keys(data.labels).map((k) => number(row.features[k], 3)),
  );
  for (const key of Object.keys(anomalies) as Anomaly[]) {
    const unit = anomalies[key].unit;
    await features
      .getByRole("button", { name: new RegExp(layers[key]) })
      .click();
    await expect(view.getByLabel("Indicateur cartographié")).toHaveValue(key);
    const value = row.features[key]!;
    await expect(view.locator('.wrMap [data-code="33"]')).toHaveAttribute(
      "aria-label",
      "Gironde (33) · 2024 · " +
        (value > 0 ? "+" : "") +
        number(value, unit === "NDVI" ? 3 : 2) +
        " " +
        unit,
    );
  }
  const play = view.getByRole("button", { name: "Lire les années" });
  await play.click();
  await expect(year).toHaveValue("2025");
  await play.click();
  await expect(year).toHaveValue("2019");
  await expect(
    view.getByRole("button", { name: "Pause", exact: true }),
  ).toBeVisible();
  await year.selectOption("2023");
  await expect(play).toBeVisible();
  await expect(year).toHaveValue("2023");
});

test("le comparatif reste utilisable sur mobile et propose le ZIP de la culture active", async ({
  page,
}) => {
  const { view, data } = await start(page, "&layer=gap");
  await view.getByText(/^Contrôle séparé/).click();
  await view.locator(".cpEnvironment summary").click();
  for (const width of [
    320, 360, 411, 548, 615, 773, 931, 1090, 1231, 1360, 1440,
  ]) {
    await page.setViewportSize({ width, height: 820 });
    const over = await page
      .locator(
        ".trWorkspace,.cpWorkspace,.fcNav .atSwitch,.cpWorkspace .csControls,.cpWorkspace .wrBody,.cpWorkspace .wrRight,.cpWorkspace .wrLeft,.cpScores,.cpScores th,.cpScores td,.cpWorkspace .fuMetrics > div,.cpWorkspace .fuMetrics strong,.cpHistory button,.cpAnnual button,.cpWorkspace .wrMap,.cpEnvironment button,.cpWorkspace .wrFactors",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => [e.className, e.textContent?.slice(0, 40)]),
      );
    expect(over, width + "px").toEqual([]);
  }
  await page.setViewportSize({ width: 360, height: 820 });
  await expect(page.getByLabel("Outil agricole")).toHaveValue("comparateur");
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-crop-comparison-wine-" + data.version.slice(0, 10) + ".zip",
  );
});
