import { expect, test, type Page } from "@playwright/test";
import type { Report } from "../src/wineFrostData";

const fmt = (n: number, digits = 3) =>
  n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
const metrics = (m: { before: number; after: number; delta: number }) => [
  fmt(m.before),
  fmt(m.after),
  (m.delta > 0 ? "+" : "") + fmt(m.delta),
];
async function open(
  page: Page,
  query = "zone=33&year=2021&month=8&index=ndvi",
) {
  // Large raster responses can exceed the browser inspector's body cache.
  let data!: Report;
  await page.route(
    "**/v2/wine-frost/wine",
    async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      data = await response.json();
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  await page.goto("/map/?view=gel&crop=wine&" + query);
  const view = page.locator(".wfWorkspace");
  await expect(view.locator(".wfMatrix")).toBeVisible();
  return { data, view };
}

test("les trois cartes de gel suivent l’épisode, l’indice et la même parcelle RPG", async ({
  page,
}) => {
  const { data, view } = await open(page);
  const c = data.sites
    .find((s) => s.code === "33")!
    .seasons.find((s) => s.year === 2021)!;
  const p = c.episodes
    .find((e) => e.start === "2021-04-07")!
    .pairs.find((p) => p.position === 0)!;
  await expect(view.getByLabel("Épisode de gel", { exact: true })).toHaveValue(
    "2021-04-07",
  );
  const canvases = view.locator(".wfImages canvas");
  await expect(canvases).toHaveCount(3);
  await expect(view.locator(".wfImages b")).toHaveText(metrics(p.ndvi));
  await expect(view.locator(".wfEdition")).toContainText("trop tardive");
  const canvas = canvases.first();
  const counts = await canvases.evaluateAll((elements) =>
    elements.map((node) => {
      const el = node as HTMLCanvasElement;
      const pixels = el
        .getContext("2d")!
        .getImageData(0, 0, el.width, el.height).data;
      let n = 0;
      for (let i = 3; i < pixels.length; i += 4) if (pixels[i] === 255) n++;
      return n;
    }),
  );
  expect(counts).toEqual([p.pixels, p.pixels, p.pixels]);
  const labels = Buffer.from(p.grid.labels, "base64"),
    parcel = p.parcels[0];
  // Choose an interior cell to tolerate integer rounding of mouse coordinates.
  const i = Array.from({ length: data.side ** 2 }, (_, i) => i).find((i) =>
    [i, i - 1, i + 1, i + data.side, i - data.side].every(
      (j) =>
        j >= 0 &&
        j < data.side ** 2 &&
        labels.readUInt16LE(j * 2) === parcel.label,
    ),
  )!;
  expect(i).toBeDefined();
  const box = await canvas.boundingBox();
  await canvas.click({
    position: {
      x: (((i % data.side) + 0.5) * box!.width) / data.side,
      y: ((Math.floor(i / data.side) + 0.5) * box!.height) / data.side,
    },
  });
  const field = view.getByLabel("Parcelle de vigne");
  await expect(field).toHaveValue(parcel.id);
  await expect(view.locator(".wfImages b")).toHaveText(metrics(parcel.ndvi));
  expect(Number(await canvas.getAttribute("width"))).toBeLessThan(data.side);
  await view.getByRole("button", { name: "NDMI", exact: true }).click();
  await expect(view.locator(".wfImages b")).toHaveText(metrics(parcel.ndmi));
  await expect(page).toHaveURL(
    new RegExp("index=ndmi&episode=2021-04-07&position=0&parcel=" + parcel.id),
  );
  await page.reload();
  await expect(field).toHaveValue(parcel.id);
  await view.getByRole("button", { name: "Vue entière" }).click();
  await expect(canvas).toHaveAttribute("width", String(data.side));
  await expect(view.locator(".wfImages b")).toHaveText(metrics(p.ndmi));
  await view.locator(".wfControls summary").click();
  await expect(view.locator(".wfControls tbody tr")).toHaveCount(
    p.controls!.length,
  );
  await view.getByLabel("Fenêtre satellite").selectOption("1");
  await expect(field).toHaveValue("");
});

test("l’absence de gel ou de paire ne crée pas de variation et les tests restent distincts", async ({
  page,
}) => {
  const { data, view } = await open(page, "zone=33&year=2024");
  await expect(view.locator(".wfMissing")).toContainText("Aucun épisode");
  await expect(view.locator(".wfImages")).toHaveCount(0);
  await view.getByLabel("Campagne étudiée").selectOption("2023");
  await expect(view.locator(".wfMissing")).toContainText("Pas de paire");
  await expect(view.getByLabel("Fenêtre satellite")).toBeDisabled();
  await view.locator('.wfRow button[aria-label^="Gironde 2021"]').click();
  await expect(view.locator(".wfImages")).toBeVisible();
  for (const p of ["dated", "retrospective"] as const) {
    const stats = data.summary[p];
    if (p === "retrospective")
      await view
        .getByRole("button", { name: "Avec éditions tardives" })
        .click();
    await expect(view.locator(".wfScores tbody td:last-child")).toHaveText([
      fmt(stats.brier_weather!, 4),
      fmt(stats.brier_imagery!, 4),
    ]);
  }
});

test("la vue Gel fonctionne sur mobile, télécharge ses données et rejoint les voisins", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 900 });
  const { data, view } = await open(
    page,
    "zone=33&year=2021&index=none&episode=2021-12-05&parcel=error",
  );
  await expect(page).toHaveURL(
    /month=8&index=ndvi&episode=2021-04-07&position=0$/,
  );
  await view.locator(".wfControls summary").click();
  for (const width of [320, 380, 530, 740, 931, 1191, 1360, 1391]) {
    await page.setViewportSize({ width, height: 900 });
    const over = await page
      .locator(
        ".trWorkspace,.fcNav,.fcNav .atSwitch,.wfWorkspace,.wfImages,.wfScales,.wfControls,.wfScores,.wfSelection,.wfMatrix,.wfCells,.wfWorkspace .fdViewer,.wfWorkspace .fdResults,.wfWorkspace .csControls",
      )
      .evaluateAll((els) =>
        els
          .filter((e) => e.scrollWidth - e.clientWidth > 1)
          .map((e) => e.className),
      );
    expect(over).toEqual([]);
  }
  const download = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await download).suggestedFilename()).toBe(
    "orbitrisk-wine-frost-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByRole("link", { name: /Comparer les départements/ }).click();
  await expect(page).toHaveURL(
    /view=voisins.*zone=33&year=2021&month=8&panel=dated&model=frost/,
  );
  await page
    .locator(".fcNav")
    .getByRole("button", { name: "Gel", exact: true })
    .click();
  await expect(view.locator(".wfImages")).toBeVisible();
});
