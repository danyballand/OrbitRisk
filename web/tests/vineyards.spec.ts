import { expect, test, type Page } from "@playwright/test";
import type { Report, Panel } from "../src/vineyardData";

const fmt = (n: number | null, digits = 1) =>
  n == null
    ? "—"
    : n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const signed = (n: number | null, digits = 1) =>
  (n != null && n > 0 ? "+" : "") + fmt(n, digits);
const probability = (n: number | null) =>
  n == null ? "—" : fmt(100 * n) + " %";
const url = "/v2/vineyards/wine";

async function open(page: Page, query = "zone=33&year=2025") {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === url,
  );
  await page.goto("/map/?view=vignes&" + query);
  const result = await request;
  expect(result.ok()).toBe(true);
  const data = (await result.json()) as Report;
  const view = page.locator(".vyWorkspace");
  await expect(view.locator(".vyClimate")).toBeVisible();
  return { data, view };
}

test("les vignes et la zone entière utilisent la même acquisition, les moyennes restent appariées", async ({
  page,
}) => {
  const requests = new Set<string>();
  page.on("request", (r) => requests.add(new URL(r.url()).pathname));
  const { data, view } = await open(page);
  const row = data.sites.find((s) => s.code === "33")!.seasons.at(-1)!;
  const imagery = row.imagery!;
  const pair = view.locator(".fdPair");
  const expected = async (
    month: number,
    half: number,
    index: "ndvi" | "ndmi",
  ) => {
    const shot = imagery.months
      .find((m) => m.month === month)!
      .shots.find((s) => s.half === half)!;
    for (const scope of ["zone", "vineyard"] as const) {
      const path = [
        url,
        "image",
        "33",
        row.year,
        month,
        half,
        index,
        scope + ".png",
      ].join("/");
      await expect.poll(() => requests.has(path)).toBe(true);
    }
    await expect
      .poll(() =>
        pair
          .locator("img")
          .evaluateAll(
            (els: HTMLImageElement[]) =>
              els.filter(
                (e) => e.naturalWidth === 128 && e.naturalHeight === 128,
              ).length,
          ),
      )
      .toBe(2);
    await expect(pair.locator("figcaption b")).toHaveText([
      fmt(shot.zone[index], 3),
      fmt(shot.vineyard[index], 3),
    ]);
    await expect(view.locator(".fdCaption a")).toHaveAttribute(
      "href",
      shot.url!,
    );
    const slopes = index === "ndvi" ? "ndvi_slope" : "ndmi_slope";
    await expect(view.locator(".vyTrend tbody td")).toHaveText(
      (["zone", "vineyard"] as const).flatMap((k) => [
        ...imagery.months.map((m) => fmt(m[k][index], 3)),
        signed(imagery[k][slopes], 3),
      ]),
    );
  };
  await expected(5, 1, "ndvi");
  await view.getByRole("button", { name: "NDMI" }).click();
  await expected(5, 1, "ndmi");
  await view.locator(".fdMonths button").first().click();
  await view.locator(".fdDates button").last().click();
  await expected(3, 2, "ndmi");
  await expect(view.locator(".vyOverlap")).toContainText(
    probability(imagery.intersection_pixels / imagery.pixels),
  );
  await page.reload();
  await expect(view.locator(".fdMonths button").first()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(view.locator(".fdDates button").last()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(view.getByRole("button", { name: "NDMI" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

test("l’écart de météo et les deux groupes de prévisions ont leurs propres références", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const row = data.sites.find((s) => s.code === "33")!.seasons.at(-1)!;
  const result = view.locator(".vyResults");
  const weather = row.climate;
  await expect(view.locator(".vyClimate")).toContainText(
    weather.years.join(", "),
  );
  await expect(view.locator('[data-variable="rain_mm"] td')).toHaveText([
    fmt(weather.x.rain_mm!) + " mm",
    fmt(weather.reference.rain_mm!) + " mm",
    signed(weather.delta.rain_mm!) + " mm",
  ]);
  for (const [panel, label] of [
    ["vineyard", "Météo et vignes"],
    ["weather", "Météo"],
  ] as [Panel, string][]) {
    await result.getByRole("button", { name: label, exact: true }).click();
    const local = row.forecasts[panel].probabilities!;
    for (const period of ["year", "all"]) {
      await result.getByLabel("Périmètre du bilan").selectOption(period);
      const stats = (period === "year" ? data.annual[row.year] : data.summary)[
        panel
      ];
      await expect(result.locator("tbody tr")).toHaveCount(
        Object.keys(stats.methods).length,
      );
      await expect(result).toContainText(stats.n + " récoltes vérifiables");
      for (const [name, m] of Object.entries(stats.methods)) {
        await expect(
          result.locator('tr[data-model="' + name + '"] td'),
        ).toHaveText([
          probability(local[name as keyof typeof local]),
          fmt(m.brier, 4),
          m.tp + " / " + stats.positives,
          String(m.fp),
        ]);
      }
      const main = panel === "weather" ? "both" : "vineyard";
      const base = panel === "weather" ? "raw" : "zone";
      await expect(result.locator(".fdGain")).toContainText(
        signed(stats.methods[base].brier! - stats.methods[main].brier!, 4),
      );
    }
    await expect(result.locator(".vyNotice")).toHaveCount(
      panel === "vineyard" ? 1 : 0,
    );
  }
  await expect(result.locator("[data-observed] b")).toHaveText(
    signed(row.change_pct) + " %",
  );
});

test("le pilote s’abstient pour les éditions tardives et garde la météo séparée", async ({
  page,
}) => {
  const paths: string[] = [];
  page.on("request", (r) => paths.push(new URL(r.url()).pathname));
  const { view, data } = await open(page, "year=2022&zone=33&panel=vineyard");
  const row = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((y) => y.year === 2022)!;
  await view.getByLabel("Périmètre du bilan").selectOption("year");
  await expect(view.locator(".vyResults")).toContainText(
    row.forecasts.vineyard.reason!,
  );
  await expect(view.locator(".vyResults")).toContainText(
    "Aucune récolte vérifiable",
  );
  await expect(
    view.locator(".vyScenes img,.vyScenes a,.vyResults .dtProb"),
  ).toHaveCount(0);
  await view.locator(".fdDates button").last().click();
  await expect(view.locator(".vyScenes .dtMissing")).toContainText(
    row.imagery!.months.at(-1)!.shots[1].reason!,
  );
  expect(paths.some((path) => path.startsWith(url + "/image/"))).toBe(false);
  await view.getByRole("button", { name: "Météo", exact: true }).click();
  await expect(view.locator(".vyResults tbody tr")).toHaveCount(4);
});

test("les 96 départements restent accessibles sur mobile avec téléchargement sans substitution", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { view, data } = await open(page, "year=2025&zone=2B&crop=wheat");
  await expect(view.getByLabel("Département étudié")).toHaveValue("2B");
  await expect(
    view.getByLabel("Département étudié").locator("option"),
  ).toHaveCount(96);
  await expect(view.locator(".vyHistory tbody tr")).toHaveCount(5);
  await expect(view.locator(".vyScenes")).toHaveCount(0);
  await expect(view.locator(".vyClimate a")).toHaveAttribute(
    "href",
    "?view=reseau&crop=wine&zone=2B&year=2025",
  );
  await view
    .getByRole("button", { name: "Voir les vignes de Gironde" })
    .click();
  await expect(view.getByLabel("Département étudié")).toHaveValue("33");
  await expect(view.locator(".vyScenes img")).toHaveCount(2);
  await expect(view.locator(".dtYears button")).toHaveCount(5);
  await view.locator(".dtYears button").first().click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2021");
  for (const width of [320, 740, 981]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page
        .locator(".trWorkspace")
        .evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
  }
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-vineyards-wine-" + data.version.slice(0, 10) + ".zip",
  );
});

test("la carte des déclarations reste facultative et indépendante des scènes disponibles", async ({
  page,
}) => {
  const requests: string[] = [];
  page.on("request", (r) => requests.push(new URL(r.url()).pathname));
  const { view, data } = await open(page, "year=2025&zone=33");
  const diagnostic = view.locator(".vyOverlap");
  expect(requests.some((p) => p.startsWith(url + "/overlap/"))).toBe(false);
  await diagnostic.locator("summary").click();
  for (const year of [2025, 2022]) {
    if (year === 2022) {
      await page.setViewportSize({ width: 320, height: 900 });
      await view.getByLabel("Campagne étudiée").selectOption("2022");
      await expect(view.locator(".fdPair img")).toHaveCount(0);
    }
    const im = data.sites
      .find((s) => s.code === "33")!
      .seasons.find((y) => y.year === year)!.imagery!;
    await expect
      .poll(() => requests.includes(url + "/overlap/33/" + year + ".png"))
      .toBe(true);
    await expect
      .poll(() =>
        diagnostic
          .locator("img")
          .evaluate((el: HTMLImageElement) => el.naturalWidth),
      )
      .toBe(128);
    const counts = [
      im.intersection_pixels,
      im.pixels - im.intersection_pixels,
      im.current_pixels - im.intersection_pixels,
    ];
    await expect(diagnostic.locator("li small")).toHaveText(
      counts.map((n) => fmt(n) + " cellules · " + fmt(n * 0.04, 2) + " ha"),
    );
    await expect(diagnostic).toContainText("ni une plantation ni un arrachage");
    expect(
      await diagnostic.evaluate((el) => el.scrollWidth - el.clientWidth),
    ).toBeLessThanOrEqual(1);
  }
  await diagnostic.locator("summary").click();
  await expect(diagnostic.locator("img")).toHaveCount(0);
});
