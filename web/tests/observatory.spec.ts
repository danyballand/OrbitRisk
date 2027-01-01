import { expect, test, type Page, type Locator } from "@playwright/test";
import { number } from "../src/harvestData";
import {
  climateProfiles,
  methods,
  sign,
  statuses,
  statusLabels,
  tabs,
  type Climate,
  type Method,
  type Parcels,
  type Reliability,
} from "../src/observatoryData";

const view = (page: Page) =>
  page.getByRole("region", { name: "Observatoire agricole" });
function data<T>(page: Page, path: string) {
  return page
    .waitForResponse(
      (r) => r.ok() && new URL(r.url()).pathname === "/v2/observatory/" + path,
    )
    .then((r) => r.json() as Promise<T>);
}
async function params(page: Page, values: Record<string, string>) {
  await expect
    .poll(() => Object.fromEntries(new URL(page.url()).searchParams))
    .toMatchObject({ view: "observatoire", ...values });
}
async function download(page: Page, path: string, version: string) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    view(page).getByRole("button", { name: "Télécharger ZIP" }).click(),
  ]);
  expect(file.suggestedFilename()).toBe(
    "orbitrisk-" + path.replace("/", "-") + "-" + version.slice(0, 10) + ".zip",
  );
  expect(await file.failure()).toBeNull();
}
async function checkScenes(root: Locator, years: number[]) {
  const images = root.locator(".obScene img");
  await expect(images).toHaveCount(years.length);
  for (const [i, year] of years.entries()) {
    const img = images.nth(i);
    await expect(img).toHaveAttribute(
      "alt",
      new RegExp("NDVI Sentinel-2 · .+ · mai " + year + "$"),
    );
    await expect
      .poll(() =>
        img.evaluate((el: HTMLImageElement) => [
          el.naturalWidth,
          el.naturalHeight,
        ]),
      )
      .toEqual([256, 256]);
  }
}

test("les quatre profils et les poids reproduisent les écarts des deux décennies", async ({
  page,
}) => {
  const pending = data<Climate>(page, "climate");
  await page.goto(
    "/map/?view=observatoire&tab=climat&site=dinard&compare=bordeaux&year=2025",
  );
  const source = await pending;
  const root = view(page);
  const dinard = source.sites.find((s) => s.id === "dinard")!;
  const dots = root.locator(".amDot");
  await expect(dots).toHaveCount(source.sites.length);
  for (const profile of climateProfiles) {
    await root.getByLabel("Profil climatique").selectOption(profile);
    const sample = dinard.profiles[profile];
    for (const weight of ["score50", "score", "score90"] as const) {
      await root.getByLabel("Poids de la température").selectOption(weight);
      await expect(
        root.locator(".obMetrics").first().locator("strong"),
      ).toHaveText([
        number(sample.baseline[weight], 2),
        number(sample.recent[weight], 2),
        sign(sample.change[weight], 2) + " pt",
      ]);
    }
  }
  await root
    .locator(".obWorld")
    .getByRole("button", { name: /^Serra Gaúcha/ })
    .click();
  await expect(root.getByLabel("Site étudié")).toHaveValue("serra");
  await expect(root.locator("caption")).toContainText("octobre à janvier");
  await root.getByLabel("Comparer à").selectOption("epernay");
  await root.getByRole("button", { name: "Inverser" }).click();
  await params(page, {
    profile: "carrot",
    site: "epernay",
    compare: "serra",
    weight: "score90",
    year: "2025",
  });
  await page.reload();
  await expect(root.getByLabel("Site étudié")).toHaveValue("epernay");
  await expect(root.getByLabel("Comparer à")).toHaveValue("serra");
  await expect(root.getByLabel("Poids de la température")).toHaveValue(
    "score90",
  );
  await download(page, "climate", source.version);
});

test("la lecture repart à la première décennie disjointe et s’arrête sur la période choisie", async ({
  page,
}) => {
  await page.goto("/map/?view=observatoire&tab=climat&year=2025");
  const root = view(page);
  const slider = root.getByRole("slider");
  const play = root.getByRole("button", { name: "Lire les décennies" });
  await expect(slider).toHaveAttribute("min", "2001");
  await play.click();
  await expect
    .poll(async () => Number(await slider.inputValue()))
    .toBeLessThan(2025);
  await expect
    .poll(async () => Number(await slider.inputValue()))
    .toBeGreaterThan(2001);
  await root.getByRole("button", { name: "Suspendre" }).click();
  await slider.press("Home");
  await expect(play).toBeVisible();
  await params(page, { year: "2001" });
  await expect(root.locator(".obPeriod")).toContainText("1992–2001");
  await expect(root.locator(".obLines polyline")).toHaveCount(2);
  await root.getByRole("button", { name: tabs.parcelles }).click();
  await expect(root.getByLabel("Site pilote")).toBeVisible();
  await root.getByRole("button", { name: tabs.climat }).click();
  await expect(slider).toHaveValue("2001");
});

test("les images NDVI suivent le même contour et les seuls pixels comparables", async ({
  page,
}) => {
  const pending = data<Parcels>(page, "parcels/wine");
  await page.goto(
    "/map/?view=observatoire&tab=parcelles&crop=wine&zone=34&parcel=3846518&year=2025",
  );
  const source = await pending;
  const root = view(page);
  const site = source.sites.find((s) => s.department === "34")!;
  const field = site.parcels.find((f) => f.id === "3846518")!;
  const r = field.seasons.at(-1)!;
  await checkScenes(root, [2024, 2025]);
  await expect(
    root.getByRole("heading", { name: statuses.drop }),
  ).toBeVisible();
  await expect(root.locator(".obMetrics").first().locator("strong")).toHaveText(
    [number(r.before, 3), number(r.after, 3), sign(r.delta, 3)],
  );
  const outlines = root.locator(".obOutline");
  for (const i of [0, 1])
    await expect(outlines.nth(i)).toHaveAttribute("d", field.path);
  const width = () =>
    root
      .locator(".obScene")
      .first()
      .evaluate(
        (s) =>
          s.firstElementChild!.getBoundingClientRect().width /
          s.getBoundingClientRect().width,
      );
  await expect.poll(width).toBeGreaterThan(1.05);
  await root.getByRole("button", { name: "Zone entière" }).click();
  await expect.poll(width).toBeCloseTo(1, 2);
  const next = site.parcels.find((f) => f.id !== field.id)!;
  await root
    .locator('[data-parcel="' + next.id + '"]')
    .first()
    .dispatchEvent("click");
  await expect(root.getByLabel("Parcelle de 2025")).toHaveValue(next.id);
  await root.getByRole("button", { name: "Centrer la parcelle" }).click();
  await root.getByLabel("Parcelle de 2025").selectOption(field.id);
  await root
    .getByRole("group", { name: "Historique de la parcelle" })
    .getByRole("button", { name: /2018/ })
    .click();
  await checkScenes(root, [2018]);
  await expect(
    root.getByRole("heading", { name: statuses.initial }),
  ).toBeVisible();
  await root
    .getByRole("combobox", { name: "Campagne", exact: true })
    .selectOption("2023");
  await checkScenes(root, [2022, 2023]);
  await expect(
    root.getByRole("heading", { name: statuses.unavailable }),
  ).toBeVisible();
  await expect(
    root.locator(".obMetrics").first().locator("strong").last(),
  ).toHaveText("—");
});

test("un changement de culture ne devient pas une variation de NDVI", async ({
  page,
}) => {
  const pending = data<Parcels>(page, "parcels/wheat");
  await page.goto(
    "/map/?view=observatoire&tab=parcelles&crop=wheat&zone=28&parcel=2973043&year=2025",
  );
  const source = await pending;
  const root = view(page);
  await checkScenes(root, [2024, 2025]);
  await expect(root.locator("figcaption b")).toHaveText([
    "Pomme de terre",
    "Blé tendre",
  ]);
  await expect(
    root.getByRole("heading", { name: statuses.rotation }),
  ).toBeVisible();
  await expect(root.locator(".obMetrics").first().locator("strong")).toHaveText(
    ["—", "—", "—"],
  );
  const filter = root.getByLabel(/Filtrer les/);
  await filter.selectOption("rotation");
  await expect(root.locator(".obHits button")).toHaveCount(
    source.annual[2025].rotation,
  );
  await root.locator(".obHits button").first().click();
  const zone = await root.getByLabel("Site pilote").inputValue();
  const parcel = await root.getByLabel("Parcelle de 2025").inputValue();
  await params(page, {
    tab: "parcelles",
    zone,
    parcel,
    filter: "rotation",
    year: "2025",
  });
  await page.reload();
  await checkScenes(root, [2024, 2025]);
  await expect(filter).toHaveValue("rotation");
  await expect(root.getByLabel("Parcelle de 2025")).toHaveValue(parcel);
  await download(page, "parcels/wheat", source.version);
  await root.getByLabel("Culture", { exact: true }).selectOption("carrot");
  await expect(root.getByLabel("Culture", { exact: true })).toHaveValue(
    "carrot",
  );
  await filter.selectOption("drop");
  await expect(root.locator(".obHits")).toContainText("Aucun résultat");
});

test("chaque méthode recalcule le gain et affiche les campagnes de sélection réellement disponibles", async ({
  page,
}) => {
  const pending = data<Reliability>(page, "reliability/wheat");
  await page.goto(
    "/map/?view=observatoire&tab=fiabilite&crop=wheat&model=boosting",
  );
  const source = await pending;
  const root = view(page);
  const study = source.panels.retrospective;
  const table = root.locator(".obMethods");
  const years = root.getByRole("group", { name: "Gain par campagne" });
  for (const key of Object.keys(methods) as Method[]) {
    const m = study.models[key];
    await table
      .getByRole("button", { name: methods[key], exact: true })
      .click();
    await expect(root.getByLabel("Méthode étudiée")).toHaveValue(key);
    await expect(table.locator("tr[data-active=true] td").first()).toHaveText(
      number(m.brier, 5),
    );
    await expect(root.locator(".obBadge")).toHaveText(statusLabels[m.status]);
    await expect(years.getByRole("button")).toHaveText(
      study.annual.map((r) => r.year + sign(r.gain[key], 3)),
    );
  }
  for (const row of study.annual) {
    await years
      .getByRole("button", { name: new RegExp(String(row.year)) })
      .click();
    const card = years.locator("..");
    await expect(card).toContainText("retient " + methods[row.chosen]);
    await expect(card).toContainText(
      row.history.length > 1 ? row.history.join(", ") : "par manque de recul",
    );
    expect(row.history.every((y) => y <= row.year - 2)).toBe(true);
  }
  await root.getByLabel("Méthode étudiée").selectOption("boosting");
  const omitted = root.getByRole("table").last();
  for (const dimension of ["year", "region"]) {
    await root.getByLabel("Recalcul du bilan").selectOption(dimension);
    const gains = study.exclusions
      .filter((row) => row.dimension === dimension)
      .map((r) => r.gain.boosting)
      .sort((a, b) => a - b);
    await expect(omitted.locator("tbody td")).toHaveText(
      gains.map((g) => sign(g, 5)),
    );
  }
  await params(page, {
    tab: "fiabilite",
    crop: "wheat",
    year: "2025",
    model: "boosting",
    remove: "region",
  });
  await page.reload();
  await expect(root.getByLabel("Recalcul du bilan")).toHaveValue("region");
  await expect(years.locator("[aria-pressed=true]")).toContainText("2025");
});

test("le contrôle daté reste séparé des autres cultures et conserve son lien de téléchargement", async ({
  page,
}) => {
  const pending = data<Reliability>(page, "reliability/wine");
  await page.goto("/map/?view=observatoire&tab=fiabilite&crop=wine");
  const source = await pending;
  const root = view(page);
  const n = root.locator(".obMetrics strong").first();
  const panel = root.getByLabel("Échantillon");
  await expect(n).toHaveText(String(source.panels.retrospective.n));
  await panel.selectOption("dated");
  await expect(n).toHaveText(String(source.panels.dated!.n));
  await expect(root.getByLabel("Méthode étudiée")).toHaveValue("calibrated");
  await expect(root.locator(".obGains button")).toHaveCount(3);
  await params(page, { panel: "dated", crop: "wine", model: "calibrated" });
  await download(page, "reliability/wine", source.version);
  await page.reload();
  await expect(panel).toHaveValue("dated");
  await expect(n).toHaveText("58");
  for (const crop of ["maize", "carrot", "potato", "wheat"]) {
    const changed = data<Reliability>(page, "reliability/" + crop);
    await root.getByLabel("Culture", { exact: true }).selectOption(crop);
    await expect(n).toHaveText(String((await changed).panels.retrospective.n));
    await expect(panel).toHaveCount(0);
    await params(page, { panel: "retrospective", crop });
  }
});

test("l’observatoire reste navigable sur mobile et les sélections ne se mélangent pas", async ({
  page,
}) => {
  await page.goto("/map/?view=observatoire&tab=climat&site=serra");
  const root = view(page);
  for (const tab of ["climat", "parcelles", "fiabilite"] as const) {
    await root.getByRole("button", { name: tabs[tab] }).click();
    await expect(root.locator(".obTools")).toBeVisible();
    if (tab === "parcelles") await checkScenes(root, [2024, 2025]);
    if (tab === "fiabilite") {
      await root.getByLabel("Culture", { exact: true }).selectOption("wine");
      await root.getByLabel("Échantillon").selectOption("dated");
    }
    await root.locator("summary").first().click();
    for (const width of [
      320, 360, 411, 548, 615, 773, 931, 1090, 1231, 1360, 1440,
    ]) {
      await page.setViewportSize({ width, height: 820 });
      await expect
        .poll(
          () =>
            root
              .locator(
                ".obScroll,.obNav,.obTools,.obGrid,article,table,.obMetrics,.obTimeline,.obPictures",
              )
              .evaluateAll((els) =>
                els
                  .filter((e) => e.scrollWidth - e.clientWidth > 1)
                  .map((e) => [e.className, e.scrollWidth - e.clientWidth]),
              ),
          { message: tab + " · " + width + "px", timeout: 3500 },
        )
        .toEqual([]);
    }
    await page.setViewportSize({ width: 360, height: 820 });
  }
  await root.getByRole("button", { name: tabs.climat }).click();
  await expect(root.getByLabel("Site étudié")).toHaveValue("serra");
  await root.getByRole("button", { name: tabs.fiabilite }).click();
  await expect(root.getByLabel("Échantillon")).toHaveValue("dated");
});

test("le chargement et l’export peuvent être relancés après indisponibilité", async ({
  page,
}) => {
  const route = "**/v2/observatory/climate";
  await page.route(
    route,
    (r) => r.fulfill({ status: 503, body: "Hors ligne" }),
    { times: 1 },
  );
  await page.goto("/map/?view=observatoire&tab=climat");
  const root = view(page);
  const pending = data<Climate>(page, "climate");
  await root
    .getByRole("alert")
    .getByRole("button", { name: "Réessayer" })
    .click();
  const source = await pending;
  await page.route(
    route + "/export",
    (r) => r.fulfill({ status: 503, body: "Hors ligne" }),
    { times: 1 },
  );
  await root.getByRole("button", { name: "Télécharger ZIP" }).click();
  await expect(
    root.getByRole("button", { name: "Réessayer le ZIP" }),
  ).toBeVisible();
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    root.getByRole("button", { name: "Réessayer le ZIP" }).click(),
  ]);
  expect(file.suggestedFilename()).toContain(source.version.slice(0, 10));
  expect(await file.failure()).toBeNull();
});
