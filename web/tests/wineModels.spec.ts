import { expect, test, type Page } from "@playwright/test";
import type { Report, Model } from "../src/wineModelsData";

const format = (v: number | null, digits: number) =>
  v == null
    ? "—"
    : v.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const risk = (p: number) => format(100 * p, 1) + " %";

async function open(page: Page, query: string) {
  const wait = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/wine-models/wine",
  );
  await page.goto("/map/?view=seuils&zone=33&year=2025&" + query);
  const response = await wait;
  expect(response.ok()).toBe(true);
  const data = (await response.json()) as Report;
  const view = page.locator(".wmWorkspace");
  await expect(view.locator(".wmTimeline")).toBeVisible();
  return { data, view };
}

test("un seuil modifie les alertes sur les mêmes récoltes sans modifier les probabilités", async ({
  page,
}) => {
  const { data, view } = await open(
    page,
    "month=7&model=logit&threshold=35&period=season",
  );
  const season = data.summary.weather.common.season;
  const dates = view.locator(".wcDates strong");
  const risks = await dates.allTextContents();
  const slider = view.getByRole("slider");
  const check = async (threshold: number) => {
    const point = season.methods.logit.curve.find(
      (p) => p.threshold === threshold,
    )!;
    await expect(slider).toHaveValue(String(threshold));
    await expect(view.locator(".wmMetrics b")).toHaveText([
      point.tp + " / " + season.positives,
      String(point.fp),
      risk(point.precision!),
    ]);
    await expect(view.locator(".wmPlot button[aria-pressed=true]")).toHaveText(
      String(threshold),
    );
    await expect(dates).toHaveText(risks);
  };
  await check(35);
  await expect(view.locator(".wmAuc")).toHaveCount(0);
  await view.locator(".wmPlot button").nth(4).click();
  await check(30);
  await view.getByRole("button", { name: "Revenir à 50 %" }).click();
  await check(50);
  await slider.fill("35");
  await expect(page).toHaveURL(/threshold=35.*period=season/);
  await page.reload();
  await check(35);
  await view.locator(".wmScope button").first().click();
  const scores = data.summary.weather.common.dates[2].methods.logit;
  await expect(view.locator(".wmAuc b")).toHaveText([
    format(scores.auc, 3),
    format(scores.within_year_auc, 3),
  ]);
});

test("les quatre modèles, les effets locaux et le bilan suivent les indices disponibles", async ({
  page,
}) => {
  const { data, view } = await open(
    page,
    "month=5&panel=satellite&model=forest&threshold=30",
  );
  const issues = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((y) => y.year === 2025)!.issues;
  for (const i of [0, 3]) {
    await view.locator(".wcDates button").nth(i).click();
    const local = issues[i].satellite;
    const stats = data.summary.satellite.common.dates[i];
    const models: Model[] = ["frequency", "logit", "forest", "boost"];
    await expect(view.locator(".wmCompare tbody td")).toHaveText(
      models.flatMap((k) => {
        const method = stats.methods[k],
          point = method.curve.find((p) => p.threshold === 30)!;
        return [
          risk(local.probabilities![k]),
          format(method.brier, 4),
          point.tp + " / " + stats.positives,
          String(point.fp),
        ];
      }),
    );
    for (const [j, k] of models.entries()) {
      await view.locator(".wmCompare tbody button").nth(j).click();
      await expect(view.getByLabel("Modèle étudié")).toHaveValue(k);
      await expect(view.locator(".wcDates strong")).toHaveText(
        issues.map((it) => risk(it.satellite.probabilities![k])),
      );
      const effects = Object.entries(local.effects[k] ?? {});
      await expect(view.locator(".wmLocal [data-group]")).toHaveCount(
        effects.length,
      );
      for (const [group, value] of effects) {
        await expect(
          view.locator('.wmLocal [data-group="' + group + '"] b'),
        ).toHaveText((value > 0 ? "+" : "") + format(100 * value, 2) + " pt");
        await expect(
          view.locator('.wmImportance [data-group="' + group + '"] td').first(),
        ).toHaveText(
          format(100 * stats.methods[k].importance[group].mean_abs, 2) + " pt",
        );
      }
      if (k === "frequency")
        await expect(view.locator(".wmImportance")).toHaveCount(0);
    }
    await view.locator(".wmEffects summary").click();
    await expect(view.locator(".wmEffects tbody tr")).toHaveCount(
      Object.keys(local.x).length,
    );
  }
  await view.getByLabel("Campagne étudiée").selectOption("2022");
  await view.getByLabel("Campagnes du bilan").selectOption("year");
  await view.getByRole("button", { name: "Toutes", exact: true }).click();
  await expect(view.locator(".wmScores")).toContainText(
    "Aucune récolte vérifiable",
  );
  await expect(view.locator(".wmEffects")).toHaveCount(0);
  await expect(page).toHaveURL(/year=2022.*month=8.*scope=all&annual=1/);
  await view.getByLabel("Département étudié").selectOption("2B");
  await view.getByRole("button", { name: "Voir la météo seule" }).click();
  await expect(view.getByLabel("Données du modèle")).toHaveValue("weather");
  await expect(view.locator(".wmCompare tbody tr")).toHaveCount(4);
});

test("la vue Seuils tient sur mobile, exporte le bilan et rejoint les échéances", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { data, view } = await open(
    page,
    "month=9&panel=other&threshold=51&model=unknown",
  );
  await expect(view.getByRole("slider")).toHaveValue("50");
  await expect(view.getByLabel("Modèle étudié")).toHaveValue("forest");
  await expect(view.getByLabel("Données du modèle")).toHaveValue("weather");
  await expect(page).toHaveURL(/month=5/);
  for (const width of [320, 380, 575, 740, 821, 981, 1261, 1360]) {
    await page.setViewportSize({ width, height: 900 });
    const over = await page
      .locator(
        ".trWorkspace,.wmWorkspace,.wmScope,.wmCompare,.wmTimeline,.wmEffects,.wmPlot,.wmScores,.fcNav,.fdViewer,.fdResults,.csControls,.wmThreshold,.wmMetrics,.wmImportance,.wmAuc",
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
    "orbitrisk-wine-models-wine-" + data.version.slice(0, 10) + ".zip",
  );
  await view.locator(".wcDates button").last().click();
  await view.locator(".wmLink").click();
  await expect(page).toHaveURL(/view=echeances.*zone=33.*year=2025.*month=8/);
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Seuils", exact: true })
    .click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2025");
});
