import { expect, test, type Page } from "@playwright/test";
import { choices, type Report } from "../src/wineStationsData";
import { number } from "../src/harvestData";
import { delta } from "../src/wineFrostData";

async function open(page: Page, extra = "") {
  const response = page.waitForResponse((r) =>
    r.url().endsWith("/v2/wine-stations/wine"),
  );
  await page.goto(
    "/map/?view=stations&crop=wine&zone=33&year=2021&position=0" + extra,
  );
  const data: Report = await (await response).json();
  const view = page.locator(".wsWorkspace");
  await expect(view.locator(".wsCoverage")).toBeVisible();
  const site = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((s) => s.year === 2021)!
    .windows.find((w) => w.position === 0)!;
  return { data, site, view };
}

test("les minima locaux et le gel SYNOP sont distingués et les images suivent le même épisode", async ({
  page,
}) => {
  const { view, site, data } = await open(page);
  const selected = view.getByLabel("Paire d’images");
  const calendar = view.getByRole("slider");
  const timely = view.getByRole("button", { name: "Éditions à temps" });
  const scores = view.locator(".wsForecast tbody td:last-child");
  const station = view.getByRole("group", { name: "Station météo" });
  expect(site.local!.minima!["2021-04-07"]).toBe(0.5);
  await expect(
    station.getByRole("button", { name: /Proximité/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(station).toContainText(
    number(site.local!.distance_km, 1) + " km",
  );
  await expect(station).toContainText(
    number(site.synop.distance_km, 1) + " km",
  );
  await expect(timely).toBeDisabled();
  await expect(scores).toHaveText([
    number(data.summary.combined.retrospective.brier_weather, 4),
    number(data.summary.combined.retrospective.brier_imagery, 4),
  ]);
  await expect(calendar).toHaveAttribute(
    "aria-valuetext",
    /7 avril .*\+0,5 °C.*Gel SYNOP/,
  );
  await calendar.press("ArrowRight");
  await expect(calendar).toHaveAttribute("aria-valuetext", /^8 avril/);
  await calendar.press("ArrowLeft");
  const pair = site.pairs.dense.find((p) =>
    p.frost_dates.includes("2021-04-07"),
  )!;
  const original = site.pairs.base.find((p) =>
    p.frost_dates.includes("2021-04-07"),
  )!;
  await view.getByRole("button", { name: /Voir la paire SYNOP/ }).click();
  await expect(timely).toBeEnabled();
  await expect(timely).toHaveAttribute("aria-pressed", "true");
  await expect(scores).toHaveText([
    number(data.summary.dense.dated!.brier_weather, 4),
    number(data.summary.dense.dated!.brier_imagery, 4),
  ]);
  await expect(selected).toHaveValue(pair.id);
  await expect(view.locator(".wfImages b").last()).toHaveText(
    delta(pair.ndvi.delta),
  );
  const common = site.contrasts?.synop.find(
    (c) => c.enriched === pair.id && c.common,
  );
  if (common?.ndvi) {
    await expect(view.locator(".wsContrast")).toContainText(
      delta(common.ndvi.enriched),
    );
    await expect(view.locator(".wsContrast")).toContainText(
      number(common.common, 0),
    );
  }
  await view
    .getByRole("group", { name: "Série satellite" })
    .getByRole("button", { name: /Initiales/ })
    .click();
  await expect(selected).toHaveValue(original.id);
  await expect(view.locator(".wfImages b").last()).toHaveText(
    delta(original.ndvi.delta),
  );
  await view.getByRole("button", { name: "NDMI", exact: true }).click();
  await expect(view.locator(".wfImages b").last()).toHaveText(
    delta(original.ndmi.delta),
  );
  await view.getByLabel("Parcelle de vigne").selectOption({ index: 1 });
  const id = await view.getByLabel("Parcelle de vigne").inputValue();
  await expect(page).toHaveURL(
    new RegExp("variant=base&index=ndmi&pair=" + original.id + "&parcel=" + id),
  );
  await page.reload();
  await expect(view.getByLabel("Parcelle de vigne")).toHaveValue(id);
  await view.getByLabel("Fenêtre satellite").selectOption("1");
  await expect(view.getByLabel("Parcelle de vigne")).toHaveValue("");
});

test("une campagne sans gel ne maintient aucune ancienne valeur et le détail réessaie sans mélanger les paires", async ({
  page,
}) => {
  await page.route(
    "**/v2/wine-stations/wine/pairs/*",
    (route) =>
      route.fulfill({ status: 503, json: { detail: "Paire indisponible" } }),
    { times: 1 },
  );
  const { data, view, site } = await open(
    page,
    "&variant=unknown&pair=missing",
  );
  await expect(view.getByRole("alert")).toContainText("Paire indisponible");
  await view.getByRole("button", { name: "Réessayer" }).click();
  await expect(view.locator(".wfImages canvas")).toHaveCount(3);
  const table = view.locator(".wsCoverage tbody");
  await expect(table.locator("tr td:nth-child(2)")).toHaveText(
    choices.map((v) => String(site.pairs[v].length)),
  );
  await expect(table.locator("tr td:nth-child(3)")).toHaveText(
    choices.map((v) => number(data.summary[v].pairs, 0)),
  );
  await table.getByRole("button", { name: "SYNOP · initiales" }).click();
  await view.getByLabel("Campagne étudiée").selectOption("2024");
  await expect(view.getByLabel("Paire d’images")).toBeDisabled();
  await expect(view.locator(".wfMissing")).toContainText("Aucun gel relevé");
  await expect(view.locator(".wfImages canvas")).toHaveCount(0);
  await expect(page).not.toHaveURL(/pair=/);
  await view.getByLabel("Département étudié").selectOption("32");
  await expect(page).toHaveURL(/zone=32&year=2024/);
});

test("les quatre variantes tiennent sur mobile, s’exportent et communiquent avec les épisodes de gel", async ({
  page,
}) => {
  const { view, data } = await open(page, "&variant=dense&episode=2021-04-07");
  await expect(view.locator(".wfImages")).toBeVisible();
  for (const width of [320, 380, 530, 740, 931, 1090, 1360, 1440]) {
    await page.setViewportSize({ width, height: 880 });
    const over = await page
      .locator(
        ".trWorkspace,.wsWorkspace,.wsGraph,.wsTimeline,.wsChoices,.wsWorkspace .csControls,.wsReadout,.wsCoverage,.wsForecast,.wsWorkspace .fdViewer,.wsWorkspace .fdResults,.wsShots",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => e.className),
      );
    expect(over).toEqual([]);
  }
  await page.setViewportSize({ width: 360, height: 820 });
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-stations-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByRole("link", { name: /Retour aux épisodes/ }).click();
  await expect(page).toHaveURL(/view=gel.*zone=33&year=2021/);
  await page.getByRole("link", { name: /Comparer les stations/ }).click();
  await expect(view.locator(".wfImages")).toBeVisible();
  await expect(page).toHaveURL(/variant=dense/);
});
