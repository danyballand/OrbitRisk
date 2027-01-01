import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/springData";

const fmt = (n: number | null, digits = 3) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const probability = (value: number) => fmt(100 * value, 1) + " %";

function requestData(page: Page, crop: string) {
  return page
    .waitForResponse((r) => new URL(r.url()).pathname === "/v2/spring/" + crop)
    .then(async (r) => {
      expect(r.ok()).toBe(true);
      return (await r.json()) as Report;
    });
}

async function open(page: Page) {
  const request = requestData(page, "wine");
  await page.goto("/map/?view=printemps&zone=33&year=2025");
  const data = await request;
  const site = data.sites.find((s) => s.code === "33")!;
  const season = site.seasons.find((s) => s.year === 2025)!;
  const view = page.locator(".sprWorkspace");
  await expect(page.getByRole("button", { name: "Printemps" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(view.getByLabel("Culture", { exact: true })).toHaveValue("wine");
  await expect(view.locator(".sprScenes h3")).toContainText(site.name);
  return { data, view, season };
}

test("les moyennes du printemps restent stables quand on change de quinzaine", async ({
  page,
}) => {
  const paths = new Set<string>();
  page.on("response", (r) => {
    const path = new URL(r.url()).pathname;
    if (path.startsWith("/v2/spring/wine/image/") && r.ok()) paths.add(path);
  });
  const { season, view, data } = await open(page);
  const weather = view.locator(".sprWeather");
  await expect(weather).toContainText(season.station_name);
  await expect(weather).toContainText(
    fmt(season.rain_coverage_pct, 2) + " % des intervalles",
  );
  await expect(weather).toContainText(
    "chaleur dès " + data.policy.hot_c + " °C",
  );
  await expect(weather).toContainText(season.hot_spell + " jours");
  await expect(weather.locator("tfoot td")).toHaveText([
    fmt(season.rain_mm, 1) + " mm",
    fmt(season.frost_days),
    fmt(season.hot_days),
  ]);
  for (const [i, m] of season.months.entries()) {
    await expect(weather.locator("tbody tr").nth(i).locator("td")).toHaveText([
      fmt(m.temp_c, 1) + " °C",
      fmt(m.rain_mm, 1) + " mm",
      fmt(m.frost_days),
      fmt(m.hot_days),
    ]);
  }
  const images = view.locator(".dtTriptych img");
  for (const index of ["ndvi", "ndmi"] as const) {
    await view.getByRole("button", { name: index.toUpperCase() }).click();
    const means = season.months.map((m) => fmt(m[index]));
    await expect(view.locator(".sprDot")).toHaveText(means);
    const slope = index === "ndvi" ? season.ndvi_slope : season.ndmi_slope;
    await expect(view.locator(".sprSlope")).toContainText(
      fmt(slope) + " point d’indice par 30 jours",
    );
    for (const [i, m] of season.months.entries()) {
      const card = view.locator(".dtTriptych figure").nth(i);
      for (const shot of m.shots) {
        await card.getByRole("combobox").selectOption(String(shot.half));
        await expect(card.locator("figcaption b")).toHaveText(fmt(shot[index]));
        await expect
          .poll(() =>
            paths.has(
              [
                "/v2/spring/wine/image/33/2025",
                m.month,
                shot.half,
                index + ".png",
              ].join("/"),
            ),
          )
          .toBe(true);
      }
    }
    await expect
      .poll(() =>
        images.evaluateAll(
          (list: HTMLImageElement[]) =>
            list.filter(
              (i) => i.naturalWidth === 128 && i.naturalHeight === 128,
            ).length,
        ),
      )
      .toBe(3);
    await expect(view.locator(".sprDot")).toHaveText(means);
  }
});

test("risque départemental et bilan annuel ou global restent propres à chaque famille", async ({
  page,
}) => {
  const { season, view, data } = await open(page);
  const results = view.locator(".sprResults");
  for (const [cohort, button, method] of [
    ["satellite", "Météo et satellite", "trajectory"],
    ["weather", "Météo", "weather"],
  ] as const) {
    await results.getByRole("button", { name: button, exact: true }).click();
    const p = season.forecasts[cohort].probabilities!;
    await expect(results.locator(".dtProb b")).toHaveText([
      probability(p[method]),
      probability(p.frequency),
    ]);
    for (const scope of ["all", "year"]) {
      await view.getByLabel("Périmètre du bilan").selectOption(scope);
      const stats = (
        scope === "year" ? data.annual[season.year] : data.summary
      )[cohort];
      await expect(results).toContainText(
        stats.predicted +
          " prévisions sur " +
          stats.total +
          " cas · " +
          stats.n +
          " vérifiables",
      );
      await expect(results.locator("tbody tr")).toHaveCount(
        Object.keys(stats.methods).length,
      );
      for (const [model, m] of Object.entries(stats.methods)) {
        await expect(
          results.locator('tr[data-model="' + model + '"] td'),
        ).toHaveText([
          probability(p[model]),
          fmt(m.brier, 4),
          m.tp + " / " + stats.positives,
          String(m.fp),
        ]);
      }
      await expect(results.locator(".fdGain")).toHaveAttribute(
        "data-direction",
        String(Math.sign(stats.methods[method].gain_vs_frequency!)),
      );
      await expect(
        results.getByText("En retirant une campagne", { exact: false }),
      ).toHaveCount(scope === "year" ? 0 : 1);
      if (cohort === "satellite") {
        await expect(results.locator(".fdGain strong")).toContainText(
          scope === "year"
            ? "aucune des " + stats.positives + " baisses"
            : "uniquement en 2024",
        );
      }
    }
  }
  await expect(view.locator(".dtObserved")).toHaveAttribute(
    "data-drop",
    String(season.actual === 1),
  );
  await expect(view.locator(".dtObserved strong")).toHaveText(
    fmt(season.change_pct, 1) + " %",
  );
});

test("une édition tardive ne produit ni image ni fausse prévision satellite", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (r) => paths.push(new URL(r.url()).pathname));
  const { data, view } = await open(page);
  const site = data.sites.find((s) =>
    s.seasons.some(
      (y) =>
        y.year === 2022 &&
        y.forecasts.weather.probabilities &&
        y.months.every((m) => m.shots.every((shot) => !shot.visible)),
    ),
  )!;
  const season = site.seasons.find((y) => y.year === 2022)!;
  await view.getByLabel("Département étudié").selectOption(site.code);
  await view.getByLabel("Campagne étudiée").selectOption(String(season.year));
  await expect(view.locator(".sprResults .dtMissing")).toContainText(
    season.forecasts.satellite.reason!,
  );
  await expect(view.locator(".sprResults .dtProb")).toHaveCount(0);
  await expect(view.locator(".sprScenes .dtMissing")).toContainText(
    "Aucune moyenne",
  );
  await expect(view.locator(".dtTriptych img, .dtTriptych a")).toHaveCount(0);
  await view.getByLabel("Périmètre du bilan").selectOption("year");
  await expect(view.locator(".sprResults")).toContainText(
    "Aucun cas vérifiable",
  );
  await view.getByRole("button", { name: "Météo", exact: true }).click();
  await expect(view.locator(".dtProb b").first()).toHaveText(
    probability(season.forecasts.weather.probabilities!.weather),
  );
  expect(
    paths.some((path) =>
      path.startsWith("/v2/spring/wine/image/" + site.code + "/2022/"),
    ),
  ).toBe(false);
});

test("sur mobile les autres cultures conservent les observations et l’archive, sans risque chiffré", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const { view } = await open(page);
  for (const width of [761, 360]) {
    await page.setViewportSize({ width, height: 800 });
    expect(
      await page
        .locator(".trWorkspace")
        .evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
  }
  const request = requestData(page, "wheat");
  await view.getByLabel("Culture", { exact: true }).selectOption("wheat");
  const data = await request;
  await expect(view.locator(".sprResults")).toContainText(
    "uniquement pour la vigne",
  );
  await expect(view.locator(".sprResults table, .dtProb")).toHaveCount(0);
  await expect(view.locator(".sprWeather tbody tr")).toHaveCount(3);
  await expect(view.locator(".dtYears button")).toHaveCount(data.years.length);
  await expect(
    view.getByRole("link", { name: "Récoltes", exact: true }),
  ).toHaveAttribute("href", "?view=recoltes&crop=wheat&year=2025&zone=33");
  await view.getByText("Méthode et limites").click();
  await expect(view.locator(".fdNotes")).toContainText("98 %");
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-spring-wheat-" + data.version.slice(0, 10) + ".zip",
  );
});
