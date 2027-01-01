import { expect, test, type Page } from "@playwright/test";
import type { Report, Season, Stats } from "../src/datedData";

const fmt = (n: number | null, digits = 3) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });

function requestData(page: Page, crop: string) {
  return page
    .waitForResponse((r) => new URL(r.url()).pathname === "/v2/dated/" + crop)
    .then(async (r) => {
      expect(r.ok()).toBe(true);
      return (await r.json()) as Report;
    });
}

async function open(page: Page) {
  const request = requestData(page, "wheat");
  await page.goto("/map/?view=adate&crop=wheat&zone=28&year=2025");
  const data = await request;
  const view = page.locator(".dtWorkspace");
  await expect(page.getByRole("button", { name: "À date" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(view.locator(".dtScenes h3")).toContainText("Villars");
  return { data, view };
}

async function choose(
  page: Page,
  data: Report,
  predicate: (s: Season) => boolean,
) {
  const site = data.sites.find((s) => s.seasons.some(predicate))!;
  const season = site.seasons.find(predicate)!;
  await page.getByLabel("Département étudié").selectOption(site.code);
  await page.getByLabel("Campagne étudiée").selectOption(String(season.year));
  await expect(page.locator(".dtScenes h3")).toHaveText(
    site.name + " · Mai " + season.year,
  );
  return { site, season };
}

test("les trois zones présentent les mêmes dates et changent d’indice ensemble", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("response", (response) => {
    const path = new URL(response.url()).pathname;
    if (path.startsWith("/v2/dated/wheat/image/") && response.ok())
      paths.push(path);
  });
  const { data, view } = await open(page);
  const { site, season } = await choose(
    page,
    data,
    (y) => !!y.signal && y.shots.every((s) => s.paired),
  );
  const images = view.locator(".dtTriptych img");
  await expect(view.locator(".dtStation")).toContainText(
    season.weather.station_name,
  );
  await expect(view.locator(".dtHistory")).toContainText(
    season.history.join(", "),
  );
  const signal = season.signal!;
  for (const [key, flag] of [
    ["hot", signal.hot],
    ["single", signal.single.alert],
    ["multi", signal.multi.alert],
  ] as const) {
    await expect(
      view.locator('.dtSignals [data-method="' + key + '"] b'),
    ).toHaveText(flag ? "Alerte" : "Pas d’alerte");
  }
  for (const index of ["ndvi", "ndmi"] as const) {
    await view.getByRole("button", { name: index.toUpperCase() }).click();
    for (const shot of season.shots) {
      await view
        .locator(".fdDates button")
        .nth(shot.half - 1)
        .click();
      await expect(view.locator(".dtTriptych figcaption b")).toHaveText(
        shot.windows.map((w) => fmt(w[index])),
      );
      await expect
        .poll(() =>
          images.evaluateAll(
            (list: HTMLImageElement[]) =>
              list.filter(
                (img) => img.naturalWidth === 128 && img.naturalHeight === 128,
              ).length,
          ),
        )
        .toBe(3);
      for (const position of [0, 1, 2])
        expect(paths).toContain(
          [
            "",
            "v2",
            "dated",
            "wheat",
            "image",
            site.code,
            season.year,
            shot.half,
            position,
            index + ".png",
          ].join("/"),
        );
      await expect(
        view.getByRole("link", { name: "Scène Sentinel-2" }),
      ).toHaveAttribute("href", shot.url!);
    }
  }
});

test("une version tardive reste invisible et une absence de signal ne devient pas une alerte négative", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (r) => paths.push(new URL(r.url()).pathname));
  const { data, view } = await open(page);
  const { site, season } = await choose(
    page,
    data,
    (y) => !y.signal && y.shots.some((s) => !s.visible),
  );
  const blocked = season.shots.find((s) => !s.visible)!;
  await view
    .locator(".fdDates button")
    .nth(blocked.half - 1)
    .click();
  await expect(view.locator(".dtSignals")).toContainText(season.reason!);
  await expect(view.locator(".dtSignals table")).toHaveCount(0);
  await expect(view.locator(".dtScenes")).toContainText(blocked.reason!);
  await expect(view.locator(".dtScenes img")).toHaveCount(0);
  await expect(view.locator(".dtForecast")).toContainText(
    "Aucune prévision chiffrée",
  );
  await expect(view.locator(".dtVerdict")).toHaveCount(0);
  const prefix =
    "/v2/dated/wheat/image/" +
    site.code +
    "/" +
    season.year +
    "/" +
    blocked.half +
    "/";
  expect(paths.filter((path) => path.startsWith(prefix))).toEqual([]);
});

test("une autre récolte conserve le signal territorial et le bilan suit le périmètre choisi", async ({
  page,
}) => {
  const { view, data } = await open(page);
  const { site, season } = await choose(
    page,
    data,
    (y) => y.signal !== null && y.actual != null,
  );
  const signal = await view.locator(".dtSignals").innerText();
  await expect(view.locator(".dtProb")).toHaveCount(0);
  const request = requestData(page, "wine");
  await view.getByLabel("Culture", { exact: true }).selectOption("wine");
  const wine = await request;
  await expect(view.locator(".dtOutcome")).toContainText("Vigne");
  await expect(view.getByLabel("Département étudié")).toHaveValue(site.code);
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue(
    String(season.year),
  );
  await expect(view.locator(".dtSignals")).toHaveText(signal, {
    useInnerText: true,
  });
  const select = view.getByLabel("Périmètre du bilan");
  async function check(stats: Stats) {
    await expect(view.locator(".dtComparison")).toContainText(
      stats.eligible + " cas avec un signal sur " + stats.total,
    );
    if (!stats.n) {
      await expect(view.locator(".dtComparison table")).toHaveCount(0);
      return;
    }
    const { tp, fp, fn } = stats.methods.multi;
    await expect(
      view.locator('.dtComparison [data-method="multi"] td'),
    ).toHaveText([
      stats.positives ? tp + " / " + stats.positives : "—",
      String(fn),
      String(fp),
    ]);
    if (stats.model_n)
      await expect(view.locator(".dtBrier b")).toHaveText([
        fmt(stats.brier.single, 4),
        fmt(stats.brier.multi, 4),
        fmt(stats.brier.frequency, 4),
      ]);
  }
  await check(wine.summary);
  await select.selectOption("year");
  await check(wine.annual[season.year]);
  const firstYear = wine.years[0];
  await view.locator(".dtYears button").first().click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue(
    String(firstYear),
  );
  await check(wine.annual[firstYear]);
  if (wine.sites.some((s) => s.seasons.some((y) => y.model))) {
    const { season: y } = await choose(page, wine, (y) => !!y.model);
    await check(wine.annual[y.year]);
    await expect(view.locator(".dtForecast")).toContainText(
      fmt(y.model!.p_frequency * 100, 1) + " %",
    );
    await expect(view.locator(".dtProb b")).toHaveText(
      [y.model!.p_single, y.model!.p_multi].map((p) => fmt(p * 100, 1) + " %"),
    );
  }
});

test("sur mobile on peut vérifier la récolte et exporter la campagne datée", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const { view, data } = await open(page);
  const { site, season } = await choose(
    page,
    data,
    (y) => y.signal !== null && y.actual != null,
  );
  await expect(
    view.getByRole("link", { name: "Récoltes", exact: true }),
  ).toHaveAttribute(
    "href",
    "?view=recoltes&crop=wheat&year=" + season.year + "&zone=" + site.code,
  );
  await view.getByText("Données retenues et versions écartées").click();
  await expect(view.locator(".fdNotes")).toContainText("registre parcellaire");
  expect(
    await page
      .locator(".trWorkspace")
      .evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-dated-wheat-" + data.version.slice(0, 10) + ".zip",
  );
});
