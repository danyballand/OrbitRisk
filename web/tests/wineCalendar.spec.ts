import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/wineCalendarData";

const url = "/v2/wine-calendar/wine";
const format = (v: number | null, digits: number) =>
  v === null
    ? "—"
    : v.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const risk = (p?: number) => (p == null ? "—" : format(p * 100, 1) + " %");

async function open(page: Page, query = "zone=33&year=2024&month=7") {
  const response = page.waitForResponse(
    (r) => new URL(r.url()).pathname === url,
  );
  await page.goto("/map/?view=echeances&" + query);
  const report = await response;
  expect(report.ok()).toBe(true);
  const data = (await report.json()) as Report;
  const view = page.locator(".wcWorkspace");
  await expect(view.locator(".wcTimeline")).toBeVisible();
  return { data, view };
}

test("les quatre prévisions et leurs contrôles utilisent le bon groupe de récoltes", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const campaign = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((y) => y.year === 2024)!;
  const scores = view.locator(".wcScores");
  for (const panel of ["satellite", "weather"] as const) {
    const method = panel === "weather" ? "weather" : "vines";
    await view.getByLabel("Modèle étudié").selectOption(panel);
    await expect(view.locator(".wcDates strong")).toHaveText(
      campaign.issues.map((i) => risk(i[panel].probabilities?.[method])),
    );
    for (const scope of ["common", "all"] as const) {
      await scores
        .getByRole("button", {
          name: scope === "common" ? "Mêmes récoltes" : "Toutes par date",
        })
        .click();
      const report = data.summary[panel];
      await expect(scores.locator("tbody td")).toHaveText(
        report.flatMap((item) => {
          const cohort = item[scope],
            model = cohort.methods[method]!;
          return [
            String(cohort.n),
            format(model.brier, 4),
            cohort.positives ? model.tp + " / " + cohort.positives : "—",
            cohort.n ? String(model.fp) : "—",
          ];
        }),
      );
      for (const [j, item] of report.entries()) {
        await scores.locator("tbody button").nth(j).click();
        await expect(view.locator(".wcDates button").nth(j)).toHaveAttribute(
          "aria-pressed",
          "true",
        );
        await expect(page).toHaveURL(new RegExp("month=" + item.horizon));
        const score = item[scope];
        if (score.n) {
          for (const [k, v] of Object.entries(score.methods))
            await expect(
              scores.locator('[data-model="' + k + '"] b'),
            ).toHaveText(format(v.brier, 4));
        } else
          await expect(scores.locator(".wcCompare")).toContainText(
            "Aucune récolte vérifiable",
          );
        if (scope === "common" && score.n)
          await expect(scores.locator(".dtVerdict")).toContainText(
            item.first_tp + " baisse",
          );
        if (panel === "weather" && scope === "common") {
          const fixed = data.fixed_training[j].common;
          await expect(scores.locator(".wcFixed b")).toHaveText([
            format(fixed.methods.weather.brier, 4),
            fixed.methods.weather.tp + " / " + fixed.positives,
          ]);
        } else await expect(scores.locator(".wcFixed")).toHaveCount(0);
      }
    }
  }
});

test("l’échéance borne les prises de vue et les moyennes du masque de deux ans", async ({
  page,
}) => {
  const requests = new Set<string>();
  page.on("request", (r) => requests.add(new URL(r.url()).pathname));
  const { data, view } = await open(page, "zone=33&year=2025&month=5");
  const row = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((s) => s.year === 2025)!;
  await expect(view.locator(".wcGrowth h3")).toContainText("2023");
  const gallery = view.locator(".wcGallery");
  const checkImages = async (month: number, index: "ndvi" | "ndmi") => {
    const images = row.issues.find((i) => i.horizon === month)!.imagery!;
    await expect(gallery.locator("figure")).toHaveCount(month - 4);
    await expect(gallery.locator("figcaption b")).toHaveText(
      images.months.map((m) => format(m[index], 3)),
    );
    const usable = images.months.filter((m) => m.shots);
    await expect
      .poll(() =>
        gallery
          .locator("img")
          .evaluateAll(
            (els: HTMLImageElement[]) =>
              els.filter((e) => e.naturalWidth === 128).length,
          ),
      )
      .toBe(usable.length);
    for (const m of usable)
      expect(
        requests.has(
          [url, "image", "33", 2025, month, m.month, index + ".png"].join("/"),
        ),
      ).toBe(true);
  };
  await checkImages(5, "ndvi");
  await view.locator(".wcDates button").last().click();
  await checkImages(8, "ndvi");
  await view.getByRole("button", { name: "NDMI" }).click();
  await checkImages(8, "ndmi");
  const overlap = data.overlap.find(
    (r) => r.department === "33" && r.year === 2025,
  )!;
  await view.locator(".wcOverlap summary").click();
  await expect(view.locator(".wcOverlap b")).toHaveText(
    [overlap.fixed, overlap.lagged].map((value) =>
      risk(value.precision ?? undefined),
    ),
  );
  await page.reload();
  await expect(view.getByRole("button", { name: "NDMI" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(view.locator(".wcDates button").last()).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await view.getByLabel("Campagne étudiée").selectOption("2022");
  await expect(view.locator(".wcGrowth h3")).toContainText("2020");
  await expect(gallery.locator("img")).toHaveCount(0);
  await expect(view.locator(".wcDates strong")).toHaveText([
    "—",
    "—",
    "—",
    "—",
  ]);
  await expect(view.locator(".dtCutoff")).toHaveText(
    "Aucune prévision disponible",
  );
  expect(
    [...requests].some((path) => path.startsWith(url + "/image/33/2022/")),
  ).toBe(false);
});

test("la navigation mobile préserve département, année, échéance et téléchargement", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { data, view } = await open(
    page,
    "zone=2B&year=2024&month=7&crop=wheat",
  );
  await expect(view.getByLabel("Département étudié")).toHaveValue("2B");
  await expect(
    view.getByLabel("Département étudié").locator("option"),
  ).toHaveCount(96);
  await expect(view.getByLabel("Modèle étudié")).toHaveValue("weather");
  await expect(view.locator(".wcGrowth")).toHaveCount(0);
  await view.getByLabel("Département étudié").selectOption("33");
  await expect(view.getByLabel("Modèle étudié")).toHaveValue("satellite");
  await view.locator(".dtYears button").last().click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2025");
  await view.locator(".wcDates button").last().click();
  await expect(view.locator(".wcGallery figure")).toHaveCount(4);
  for (const width of [320, 740, 981, 1191, 1261, 1360]) {
    await page.setViewportSize({ width, height: 900 });
    const over = await page
      .locator(
        ".trWorkspace,.wcWorkspace,.fcNav,.wcScores,.wcTimeline,.wcGallery,.fdResults,.fdViewer",
      )
      .evaluateAll((els) =>
        els
          .filter((el) => el.clientWidth + 1 < el.scrollWidth)
          .map((el) => el.className),
      );
    expect(over).toEqual([]);
  }
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-calendar-wine-" + data.version.slice(0, 10) + ".zip",
  );
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Vignes", exact: true })
    .click();
  await expect(
    page.locator(".vyWorkspace").getByLabel("Département étudié"),
  ).toHaveValue("33");
  await expect(
    page.locator(".vyWorkspace").getByLabel("Campagne étudiée"),
  ).toHaveValue("2025");
});
