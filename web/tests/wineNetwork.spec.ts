import { expect, test, type Page } from "@playwright/test";
import { number } from "../src/harvestData";
import { rate } from "../src/wineCalendarData";
import { points } from "../src/wineRisksData";
import {
  panels,
  type Report,
  type Panel,
  type Site,
} from "../src/wineNetworkData";
import { dateLabel } from "../src/worldData";

async function open(page: Page, extra = "") {
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/v2/wine-network/wine"),
  );
  await page.goto("/map/?view=reseau-vigne&crop=wine&zone=33" + extra);
  const data: Report = await (await response).json();
  const view = page.locator(".wnWorkspace");
  await expect(view.locator(".wnScores")).toBeVisible();
  return { data, view, site: data.sites.find((s) => s.code === "33")! };
}

const season = (site: Site, y: number) =>
  site.seasons.find((s) => s.year === y)!;

test("la couverture distingue les nouveaux sites et les indices de mai suivent la sélection", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const annual = data.annual.dated[2024];
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue("2024");
  const map = view.locator(".wrMap");
  await expect(map.locator("[data-code]")).toHaveCount(data.sites.length);
  const stats = view.locator(".wnKey button b");
  await expect(stats).toHaveText(
    [
      annual.initial.observed,
      annual.new.observed,
      annual.initial.total - annual.initial.observed,
      annual.new.total - annual.new.observed,
      data.sites.length - annual.all.total,
    ].map(String),
  );
  const added = data.sites.find(
    (s) => s.group === "new" && season(s, 2024).panels.dated.probabilities,
  )!;
  await expect(map.locator(`[data-code="${added.code}"]`)).toHaveAttribute(
    "aria-label",
    /Nouveau · observé/,
  );
  await view.getByLabel("Département étudié").selectOption(added.code);
  await expect(view.locator(".wnTag")).toHaveText("Nouveau site");
  const r = season(added, 2024).panels.dated;
  const p = r.probabilities!;
  await expect(view.locator(".fuLocal strong")).toHaveText([
    rate(p.multi),
    rate(p.satellite),
    points(p.satellite - p.multi),
  ]);
  await expect(view.locator(".wnTimeline button")).toHaveText(
    added.seasons.map(
      (y) => y.year + number(y.panels.dated.sentinel?.x.s2_ndvi ?? null, 3),
    ),
  );
  const layer = view.getByLabel("Indicateur cartographié");
  await layer.selectOption("ndvi");
  await expect(map.locator(`[data-code="${added.code}"]`)).toHaveAttribute(
    "aria-label",
    added.name +
      " (" +
      added.code +
      ") · 2024 · " +
      number(r.sentinel!.x.s2_ndvi, 3) +
      " NDVI",
  );
  const png = page.waitForResponse((res) =>
    res.url().endsWith("/image/" + added.code + "/2024/dated/ndmi.png"),
  );
  await view.getByRole("button", { name: "NDMI", exact: true }).click();
  expect((await png).headers()["content-type"]).toBe("image/png");
  const image = view.locator(".fuImagery img");
  await expect(image).toHaveAttribute(
    "alt",
    "NDMI des vignes · " +
      added.name +
      " · " +
      dateLabel(r.sentinel!.preview.date),
  );
  await expect
    .poll(() => image.evaluate((el) => (el as HTMLImageElement).naturalWidth))
    .toBe(128);
  await expect(layer).toHaveValue("ndmi");
  await page.reload();
  await expect(layer).toHaveValue("ndmi");
  await expect(view.getByLabel("Département étudié")).toHaveValue(added.code);
  await layer.selectOption("coverage");
  await view.locator(".wnKey button").last().click();
  await expect(view.locator(".wnTag")).toHaveText("Hors réseau");
  await expect(view.locator(".fuImagery")).toHaveCount(0);
  await expect(view.locator(".fuLocal strong")).toHaveText(["—", "—", "—"]);
  await view.locator(".wrReason button").click();
  await expect(view.locator(".fuImagery img")).toBeVisible();
});

test("une image rééditée après l’échéance ne devient pas une estimation datée", async ({
  page,
}) => {
  const { view, site } = await open(page, "&year=2024&layer=gap");
  const late = site.seasons.find(
    (s) => s.panels.retrospective.sentinel && !s.panels.dated.sentinel,
  )!;
  await view
    .locator(".wnTimeline button")
    .filter({ hasText: String(late.year) })
    .click();
  await expect(view.getByLabel("Campagne étudiée")).toHaveValue(
    String(late.year),
  );
  await expect(view.locator(".wrReason")).toContainText(
    late.panels.dated.reason!,
  );
  await expect(view.locator(".fuImagery")).toHaveCount(0);
  await expect(view.locator(".fuLocal strong")).toHaveText(["—", "—", "—"]);
  await view.getByLabel("Période du bilan").selectOption("annual");
  await expect(view.locator(".wnScores .fuReference")).toContainText(
    "Sans récolte vérifiable",
  );
  await view.getByRole("button", { name: panels.retrospective }).click();
  const record = late.panels.retrospective.sentinel!;
  expect(record.available >= late.as_of).toBeTruthy();
  await expect(view.locator(".fuImagery img")).toBeVisible();
  await view.getByText("Images et dates de publication").click();
  await expect(view.locator(".fuImagery details")).toContainText(
    dateLabel(record.available),
  );
  await view.getByLabel("Indicateur cartographié").selectOption("ndmi");
  await view.getByRole("button", { name: panels.modis }).click();
  await expect(view.getByLabel("Indicateur cartographié")).toHaveValue(
    "coverage",
  );
  await expect(view.locator(".fuImagery")).toHaveCount(0);
  await expect(view.locator(".wnModis strong")).toHaveText(
    (["ndvi", "ndvi_anomaly", "growth_anomaly"] as const).map((k) =>
      number(late.modis!.x[k]!, 3),
    ),
  );
  await view.getByLabel("Indicateur cartographié").selectOption("ndvi_anomaly");
  await expect(view.locator(".hmCaption")).toContainText("Écart à la moyenne");
  await view.getByRole("button", { name: panels.dated }).click();
  await expect(view.locator(".wnModis")).toHaveCount(0);
  await expect(view.getByLabel("Indicateur cartographié")).toHaveValue(
    "coverage",
  );
});

test("le bilan filtre les vérifications et conserve les trois estimations sur le même échantillon", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const table = view.getByRole("table", { name: "Erreur de probabilité" });
  const scores = view.locator(".wnScores");
  await view.getByRole("button", { name: "Voir le bilan" }).click();
  await expect(scores).toBeInViewport();
  await expect(view.locator(".wnGrowth")).toContainText(data.original.n + "");
  await view.locator(".wnPaired summary").click();
  const order = ["frequency", "multi", "satellite"] as const;
  const paired = view.locator(".wnPaired tbody");
  await expect(paired.locator("td:nth-child(2)")).toHaveText(
    order.map((k) => number(data.paired.previous.brier[k], 5)),
  );
  await expect(paired.locator("td:nth-child(3)")).toHaveText(
    order.map((k) => number(data.paired.expanded.brier[k], 5)),
  );
  for (const panel of Object.keys(panels) as Panel[]) {
    await view.getByRole("button", { name: panels[panel] }).click();
    const previous = await view.locator(".fuLocal strong").allTextContents();
    for (const key of ["all", "new", "initial"] as const) {
      await view.getByLabel("Sites du bilan").selectOption(key);
      for (const period of ["annual", "all"]) {
        await view.getByLabel("Période du bilan").selectOption(period);
        const stats = (
          period === "annual" ? data.annual[panel][2024] : data.summary[panel]
        )[key];
        await expect(table.locator("tbody td:nth-child(2)")).toHaveText(
          order.map((k) => number(stats.brier[k], 5)),
        );
        await expect(scores).toContainText(stats.n + " récoltes vérifiables");
        await expect(view.locator(".fuLocal strong")).toHaveText(previous);
        await expect(view.locator(".wnBalanced")).toHaveCount(
          key === "all" && period === "all" ? 1 : 0,
        );
      }
    }
  }
});

test("le réseau reste utilisable sur mobile, s’exporte et rejoint la fusion", async ({
  page,
}) => {
  const { view, data } = await open(
    page,
    "&panel=retrospective&year=2024&index=ndmi",
  );
  await expect(view.locator(".fuImagery img")).toHaveAttribute("alt", /^NDMI/);
  for (const width of [
    320, 350, 410, 514, 659, 857, 931, 1090, 1229, 1360, 1440,
  ]) {
    await page.setViewportSize({ width, height: 820 });
    const over = await page
      .locator(
        ".trWorkspace,.wnWorkspace,.wnWorkspace .fuNav,.wnWorkspace .fuNav .atSwitch,.wnWorkspace .csControls,.wnWorkspace .wrBody,.wnWorkspace .wrRight,.wnScores,.wnScores th,.wnScores td,.fuMetrics > div,.fuMetrics strong,.wnTimeline button,.fuImagery,.fuShot,.wnWorkspace .wrMap,.wnKey",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => [e.className, e.textContent?.slice(0, 40)]),
      );
    expect(over, width + "px").toEqual([]);
  }
  await page.setViewportSize({ width: 360, height: 820 });
  await expect(page.getByLabel("Outil agricole")).toBeVisible();
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-network-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByRole("link", { name: "Fusion", exact: true }).click();
  // Both screens persist additional defaults after loading the report.
  const parameters = () => Object.fromEntries(new URL(page.url()).searchParams);
  const selected = { crop: "wine", zone: "33", year: "2024", index: "ndmi" };
  await expect.poll(parameters).toMatchObject({
    ...selected,
    view: "fusion",
    month: "7",
    panel: "combined",
  });
  await expect(page.locator(".fuWorkspace .fuImagery img")).toHaveAttribute(
    "alt",
    /^NDMI/,
  );
  await page.getByRole("link", { name: "Réseau viticole élargi" }).click();
  await expect.poll(parameters).toMatchObject({
    ...selected,
    view: "reseau-vigne",
    panel: "retrospective",
  });
  await expect(view.locator(".fuImagery img")).toHaveAttribute("alt", /^NDMI/);
});
