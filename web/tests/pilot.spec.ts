import { test, expect } from "@playwright/test";
test("pilot, feature selection, changes, drawing, dates and exports", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  const open = page.waitForResponse(
    (r) => r.url().includes("/features?") && r.status() === 200,
  );
  await page.goto("/map/");
  await open;
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const total = page.locator(".total");
  const map = page.locator("canvas.maplibregl-canvas");
  await expect(total).toContainText("105 056");
  await expect(map).toBeVisible();
  await expect(async () => {
    await map.click({ position: { x: 540, y: 255 }, force: true });
    await expect(page.locator(".changeNav")).toContainText("Gain", {
      timeout: 1400,
    });
  }).toPass({ timeout: 13000 });
  await button("Fermer").click();
  await button("Recentrer").click();
  const vintage = page.waitForResponse(
    (r) => r.url().includes("edition=2020-01-01") && r.status() === 200,
  );
  await button("2020").click();
  await vintage;
  await expect(async () => {
    await map.click({ position: { x: 236, y: 165 }, force: true });
    await expect(page.locator(".selected")).toContainText("Bâtiment", {
      timeout: 1500,
    });
  }).toPass({ timeout: 12000 });
  await expect(total).toBeVisible();
  await button("Suivre cet objet").click();
  await expect(page.locator(".historyPanel")).toContainText("Bâtiment");
  await button("Retour à la carte").click();
  await page.getByTitle("Revenir à la commune").click();
  await button("Dessiner une zone").click();
  for (const [x, y] of [
    [430, 156],
    [747, 156],
    [745, 430],
    [430, 430],
  ])
    await map.click({ position: { x, y } });
  await button("Terminer").click();
  await expect(page.locator(".selected")).toContainText("Zone dessinée");
  await expect(total).toBeVisible();
  await button("Exporter").click();
  const save = page.waitForEvent("download");
  await button("Géométries GeoJSON").click();
  expect((await save).suggestedFilename()).toContain("geojson");
  await page.getByTitle("Revenir à la commune").click();
  await page.locator(".picker>button").click();
  await button("Saint-Julien-Beychevelle").click();
  await expect(total).toContainText("1 040");
  await button("Sources et méthode").click();
  await expect(page.locator(".dialog a")).toHaveCount(4);
  await page.keyboard.press("Escape");
  await page.getByRole("slider", { name: "Date de fin" }).press("ArrowRight");
  await page.getByRole("slider", { name: "Date de début" }).press("ArrowRight");
  await expect(page.locator(".explore")).toContainText("Aucune différence");
  await button("Parcelles").click();
  await expect(page.locator(".bars")).toContainText("Surface parcellaire");
  await button("Exporter").click();
  const csv = page.waitForEvent("download");
  await button("Mesures CSV").click();
  expect((await csv).suggestedFilename()).toContain("csv");
  expect(errors).toEqual([]);
});

test("mobile, plan cadastral et chronologie", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/map/");
  await expect(page.locator(".total")).toContainText("105 056");
  await page.getByTitle("Fond de carte").click();
  await page.getByRole("button", { name: "Cadastre seul" }).click();
  await page.getByRole("button", { name: "Choisir Janv. 2022" }).click();
  await expect(page.locator(".timeline .row span")).toContainText("Janv. 2022");
  await page.getByRole("button", { name: "Voir l’analyse" }).click();
  await expect(page.locator(".changeNav")).toBeVisible();
  await expect(page.locator(".count")).toContainText("276");
  await page.getByRole("button", { name: "Localiser sur la carte" }).click();
  await expect(page.locator(".proof")).toContainText("m²");
});
test("lineage, branches and unresolved matches", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Historiques d’exemple" }).click();
  const panel = page.locator(".historyPanel");
  await expect(panel).toContainText("Division");
  await expect(panel.getByText("Suivre cette branche")).toHaveCount(2);
  await panel.getByText("Suivre cette branche").last().click();
  await expect(panel).toContainText("25,78");
  await expect(panel).not.toContainText("N° 610");
  await page.getByText("Toutes les branches").click();
  const select = page.getByLabel("Exemples de Mérignac");
  await select.selectOption({ label: "Division parcellaire" });
  await expect(panel).toContainText("Parcelle n° 21888");
  await expect(panel).toContainText("Division");
  for (const label of [
    "Fusion",
    "Extension candidate",
    "Contour stable",
    "À vérifier",
  ]) {
    await select.selectOption({ label });
    await expect(panel).toContainText(label);
  }
  await expect(panel).toContainText("Non confirmé");
  await page.locator(".historyDates button").last().click();
  await expect(panel).toContainText("Aucun objet relié");
  const file = page.waitForEvent("download");
  await panel.getByText(/GeoJSON/).click();
  expect((await file).suggestedFilename()).toContain("2028.geojson");
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("catalogue RPG et cadastre", async ({ page }) => {
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Catalogue des données" });
  await dialog.getByLabel("Thème").selectOption("vignes");
  await expect(dialog).toContainText("10 objets");
  await dialog.getByLabel("Année").fill("2022");
  await expect(dialog).toContainText("0 résultat");
  await dialog.getByLabel("Année").fill("2023");
  const file = page.waitForEvent("download");
  await dialog.getByRole("button", { name: "GeoJSON" }).first().click();
  expect((await file).suggestedFilename()).toContain("dataset-");
  await dialog.getByLabel("Thème").selectOption("batiments");
  await dialog.getByLabel("Territoire").selectOption("33281");
  await dialog.getByLabel("Année").fill("2020");
  await expect(dialog).toContainText("Extrait GeoJSON");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});

test("monthly weather and vector overlays", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  async function add(topic: string) {
    await page.getByRole("button", { name: "Catalogue", exact: true }).click();
    await page.getByLabel("Thème").selectOption(topic);
    await page.getByRole("button", { name: "Superposer" }).first().click();
  }
  await add("precipitation");
  const rain = page.getByLabel("Date · Précipitations mensuelles");
  await expect(rain.locator("option")).toHaveCount(120);
  await expect(page.locator(".overlayRow")).toContainText(" mm");
  await rain.selectOption("2016-02-01");
  await expect(page.locator(".overlayRow")).toContainText(" mm");
  await add("temperature");
  await expect(page.locator(".overlayRow").last()).toContainText(" °C");
  await expect(rain).toHaveValue("2016-02-01");
  await rain.selectOption("2025-12-01");
  await expect(async () => {
    await page.mouse.click(541, 426);
    const popup = page.locator(".maplibregl-popup-content");
    await expect(popup).toContainText("°C", { timeout: 900 });
    await expect(popup).toContainText("mm", { timeout: 900 });
  }).toPass({ timeout: 11000 });
  await page.getByLabel("Retirer Température moyenne mensuelle").click();
  await page.getByLabel("Retirer Précipitations mensuelles").click();
  await add("vignes");
  await expect(page.locator(".overlayRow")).toContainText("10 dans la couche");
  await page.getByRole("button", { name: /Retirer Vignes/ }).click();
  await expect(page.locator(".overlayPanel")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("time series, gaps, raster and exports", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  const filter = page.getByLabel("Thème");
  await filter.selectOption("precipitation");
  const analyze = page
    .getByRole("button", { name: "Analyser", exact: true })
    .first();
  await analyze.click();
  const site = page.getByLabel("Site étudié");
  await site.selectOption("33281001");
  await expect(page.locator(".seriesCompare")).toContainText("927,24");
  await page.getByRole("button", { name: "Mois", exact: true }).click();
  await expect(page.locator(".seriesDialog")).toContainText("120/120 valeurs");
  await page.getByText("Voir les écarts").click();
  const csv = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  expect((await csv).suggestedFilename()).toContain("month.csv");
  await site.selectOption("33445001");
  await expect(page.locator(".seriesDialog")).toContainText("8/120 valeurs");
  await page.getByRole("button", { name: "Années", exact: true }).click();
  await expect(page.locator(".seriesCompare")).toContainText("Non calculé");
  await page.keyboard.press("Escape");
  await expect(filter).toBeVisible();
  await filter.selectOption("rain_grid");
  await analyze.click();
  await expect(page.locator(".seriesDialog")).toContainText("13 cellules");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Superposer" }).first().click();
  const row = page.locator(".overlayRow");
  await expect(row).toContainText("13 cellules");
  await row.locator("select").selectOption("2022-01-01");
  const frame = page.waitForEvent("download");
  await row.getByText("GeoTIFF").click();
  expect((await frame).suggestedFilename()).toBe("2022-01-01.tif");
  expect(errors).toEqual([]);
});

test("territories, matched pairs and missing coverage", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByText("Comparer les territoires").click();
  const dialog = page.getByRole("dialog", { name: "Comparaison territoriale" });
  const rank = dialog.locator(".rankList button");
  await expect(dialog.locator(".statSummary")).toContainText("13 / 38");
  await expect(rank).toHaveCount(13);
  await expect(rank.first()).toContainText("CAP-FERRET");
  await dialog.getByTitle("Inverser le classement").click();
  await expect(rank.first()).toContainText("SAUTERNES");
  await rank.first().click();
  await expect(dialog.locator(".statDetail")).toContainText("130,9");
  await dialog.getByText("Corrélation · 10 paires").click();
  await expect(dialog.locator(".scatter")).toContainText("0,169");
  await dialog.getByLabel("Découpage").selectOption("town");
  await expect(rank.first()).toContainText("Lège-Cap-Ferret");
  const state = dialog.getByLabel("État des territoires");
  await state.selectOption("unusual");
  await expect(rank).toHaveCount(1);
  await state.selectOption("empty");
  await expect(rank).toHaveCount(498);
  const save = page.waitForEvent("download");
  await dialog.getByText("GeoJSON", { exact: true }).click();
  expect((await save).suggestedFilename()).toContain(
    "comparaison-precipitation",
  );
  await dialog.getByLabel("Année charnière").selectOption("2019");
  await expect(dialog.locator(".statSummary")).toContainText("2016 – 2019");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("pool review on dated photos", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByText("Détections IA").click();
  const v = page.getByRole("dialog", { name: "Détection de piscines" });
  const total = v.locator(".reviewTotal");
  await expect(total).toContainText("35 sur les 4 secteurs");
  await expect(v.locator(".photo image")).toHaveAttribute("href", /^blob:/);
  await expect(v.locator(".photo rect")).toHaveCount(16);
  await v.getByLabel("Masquer les détections").click();
  await expect(v.locator(".photo rect")).toHaveCount(0);
  await v.getByLabel("Afficher les détections").click();
  const first = v.locator(".candidateList button").first();
  await first.click();
  const probable = v.getByRole("button", { name: "Probable", exact: true });
  await probable.click();
  const year = v.getByLabel("Millésime de la photo");
  await year.selectOption({ label: "Mérignac · 2021" });
  await expect(total).toContainText("27 sur les 4 secteurs");
  await year.selectOption({ label: "Mérignac · 2024" });
  await expect(total).toContainText("35 sur les 4 secteurs");
  await first.click();
  await expect(probable).toHaveAttribute("aria-pressed", "true");
  const download = page.waitForEvent("download");
  await v.locator(".visionSave").click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("candidats-2024.geojson");
  const stream = await file.createReadStream();
  let content = "";
  stream.setEncoding("utf8");
  for await (const chunk of stream) content += chunk;
  const exported = JSON.parse(content);
  expect(exported.features).toHaveLength(35);
  expect(exported.features).toContainEqual(
    expect.objectContaining({
      properties: expect.objectContaining({ review: "accepted" }),
    }),
  );
  await v.getByLabel("Score minimal").press("End");
  await expect(total).toContainText("0 sur les 4 secteurs");
  await page.keyboard.press("Escape");
  await expect(v).toBeHidden();
  expect(errors).toEqual([]);
});

test("pool changes, linked photos, evidence and export", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByText("Détections IA").click();
  const v = page.getByRole("dialog", { name: "Détection de piscines" });
  await v.getByText("Comparer les années").click();
  await expect(v.locator(".trackImages image")).toHaveCount(2);
  await expect(v.locator(".trackCounts b")).toHaveText(["13", "7", "18", "5"]);
  await v
    .locator(".trackCounts button")
    .filter({ hasText: "Disparition" })
    .click();
  await expect(v.locator(".candidateList button")).toHaveCount(7);
  await expect(
    v.locator(".trackImages section").last().locator("rect[stroke-dasharray]"),
  ).toHaveCount(1);
  await v.getByText("×4", { exact: true }).first().click();
  const photos = v.locator(".photo");
  await expect(photos).toHaveCount(2);
  await expect(photos.first()).toHaveAttribute("viewBox", /384 384$/);
  expect(await photos.last().getAttribute("viewBox")).toEqual(
    await photos.first().getAttribute("viewBox"),
  );
  await v.getByText("À revoir", { exact: true }).click();
  const download = page.waitForEvent("download");
  await v.locator(".visionSave").click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("suivi-2021-2024.geojson");
  const stream = await file.createReadStream();
  stream.setEncoding("utf8");
  let raw = "";
  for await (const chunk of stream) raw += chunk;
  const result = JSON.parse(raw);
  expect(result.features).toHaveLength(43);
  expect(
    result.features.filter(
      (f: { properties: { review: string } }) =>
        f.properties.review === "À revoir",
    ),
  ).toHaveLength(1);
  await v.getByRole("button", { name: "Une seule photo", exact: true }).click();
  await v.getByText("Comparer les années").click();
  await v
    .locator(".trackCounts button")
    .filter({ hasText: "Disparition" })
    .click();
  await expect(
    v.getByRole("button", { name: "À revoir", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
  await v.getByLabel("Secteur du suivi").selectOption("test");
  await expect(v.locator(".trackCounts b")).toHaveText(["1", "0", "2", "0"]);
  await expect(v.locator(".candidateList button")).toHaveCount(3);
  await page.setViewportSize({ width: 390, height: 840 });
  await expect(v.locator(".trackImages image")).toHaveCount(2);
  expect(await v.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  expect(errors).toEqual([]);
});

test("municipal survey geography, filtering and exports", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByRole("button", { name: "Piscines par commune" }).click();
  const v = page.getByRole("dialog", { name: "Piscines par commune" });
  const town = v.getByLabel("Commune du suivi");
  await town.selectOption("33402");
  await expect(v.locator(".surveyYears strong")).toHaveText(["15", "8"]);
  await expect(v.locator(".surveyMap circle")).toHaveCount(17);
  await v.locator(".surveyLegend button").first().click();
  await expect(v.locator(".surveyMap circle")).toHaveCount(2);
  await v.locator(".surveyMap circle").first().press("Enter");
  await expect
    .poll(() =>
      v
        .locator(".surveyEvidence img")
        .evaluate((el: HTMLImageElement) => el.naturalWidth),
    )
    .toBe(384);
  await v.getByText("← Carte").click();
  const download = page.waitForEvent("download");
  await v.locator(".visionSave").click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("33402-2021-2024.geojson");
  const stream = await file.createReadStream();
  stream.setEncoding("utf8");
  let raw = "";
  for await (const chunk of stream) raw += chunk;
  expect(JSON.parse(raw).features).toHaveLength(17);
  const csv = page.waitForEvent("download");
  await v.getByText("Tableau CSV").click();
  expect((await csv).suggestedFilename()).toBe("piscines-communes.csv");
  await town.selectOption("33103");
  await expect(v.locator(".surveyYears strong")).toHaveText(["0", "0"]);
  await expect(v.locator(".surveyStats")).toContainText("Couverture complète");
  await page.setViewportSize({ width: 390, height: 840 });
  await expect
    .poll(() => v.locator(".surveyMap svg").evaluate((el) => el.clientHeight))
    .toBeGreaterThan(150);
  await town.selectOption("33524");
  await expect(v.locator(".surveyYears strong")).toHaveText(["38", "28"]);
  expect(errors).toEqual([]);
});

test("pool labels are dated, persistent and exportable", async ({ page }) => {
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByRole("button", { name: "Piscines par commune" }).click();
  const v = page.getByRole("dialog", { name: "Piscines par commune" });
  await v.getByLabel("Commune du suivi").selectOption("33402");
  await expect(v.locator(".surveyMap circle")).toHaveCount(17);
  await v.locator(".surveyMap circle").first().press("Enter");
  const a = v.getByLabel("Annotation 2021");
  const b = v.getByLabel("Annotation 2024");
  await a.selectOption("visible");
  await b.selectOption("covered");
  await v.getByLabel("Cas suivant").click();
  await expect(a).toHaveValue("");
  await v.getByLabel("Cas précédent").click();
  await expect(a).toHaveValue("visible");
  await expect(b).toHaveValue("covered");
  const download = page.waitForEvent("download");
  await v.getByText("Annotations (2) · JSON").click();
  const stream = await (await download).createReadStream();
  stream.setEncoding("utf8");
  let raw = "";
  for await (const chunk of stream) raw += chunk;
  const result = JSON.parse(raw);
  expect(result.sha256).toMatch(/^[a-f0-9]{64}$/);
  expect(result.labels).toEqual({ "2021-2024-1": ["visible", "covered"] });
  await page.setViewportSize({ width: 390, height: 840 });
  await expect(v.locator(".poolLabels")).toBeVisible();
  expect(
    await v
      .locator(".surveyScroll")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
});

test("review disagreements are separate from the original counts", async ({
  page,
}) => {
  await page.goto("/map/");
  await page.getByRole("button", { name: "Catalogue", exact: true }).click();
  await page.getByRole("button", { name: "Piscines par commune" }).click();
  const v = page.getByRole("dialog", { name: "Piscines par commune" });
  await v.getByLabel("Commune du suivi").selectOption("33263");
  await expect(v.locator(".surveyYears strong")).toHaveText(["22", "24"]);
  await v.getByText("Désaccords entre modèles · 6").click();
  await expect(v.locator(".surveyMap circle")).toHaveCount(6);
  await v.locator(".surveyMap circle").first().press("Enter");
  await v.getByText("Afficher le second avis IA").click();
  await expect(v.locator(".poolLabels small")).toHaveCount(2);
  await expect(v.getByLabel("Annotation 2021")).toHaveValue("");
  await expect(v.locator(".surveyYears strong")).toHaveText(["22", "24"]);
});

test("phenomena, common areas, solar evidence and time series", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  const v = page.getByRole("dialog", { name: "Évolutions du territoire" });
  const [topic, town, from, to] = [0, 1, 2, 3].map((i) =>
    v.locator(".phControls select").nth(i),
  );
  await expect(v.locator(".phChart b")).toHaveCount(7);
  await expect(v.locator(".phNet")).toContainText("-162,01");
  await from.selectOption("2020");
  await to.selectOption("2022");
  await expect(v.locator(".phChart b")).toHaveCount(3);
  await topic.selectOption("water");
  await expect(v.locator(".phPanel h3")).toHaveText("Surfaces en eau");
  const csv = page.waitForEvent("download");
  await v.getByText("Série CSV").click();
  expect((await csv).suggestedFilename()).toBe("water-33281-2020-2022.csv");
  await topic.selectOption("buildings");
  await expect(v.locator(".phPanel h3")).toHaveText("Bâtiments");
  await topic.selectOption("solar_panel");
  await town.selectOption("33402");
  await expect(v.locator(".phPanel")).toContainText("Sainte-Foy-la-Grande");
  await expect(v.locator(".phPanel")).toContainText("examen visuel");
  await v.locator(".phLegend").getByText(/Gain/).click();
  await v.locator(".phInspect").click();
  await expect(v.locator(".phPhotos img")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 840 });
  await v.getByText("← Carte").click();
  await expect(v.locator(".phMap canvas")).toBeVisible();
  await topic.selectOption("pool");
  await expect(v.locator(".phPanel h3")).toHaveText("Piscines");
  expect(errors).toEqual([]);
});

test("climate compares calendar months and exports the selected years", async ({
  page,
}) => {
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  const v = page.getByRole("dialog", { name: "Évolutions du territoire" });
  await v.getByLabel("Phénomène").selectOption("climate");
  await expect(v.locator(".clRow button")).toHaveCount(120);
  await expect(v.locator(".phNet")).toContainText("19 mois secs");
  await v.getByRole("button", { name: /Avril 2022/ }).click();
  await expect(v.locator(".phPanel h3").first()).toHaveText("Avril 2022");
  await v.getByLabel("Début").selectOption("1991");
  await expect(v.locator(".clRow button")).toHaveCount(420);
  await v.getByLabel("Début").selectOption("2022");
  await expect(v.locator(".clRow button")).toHaveCount(48);
  const csv = page.waitForEvent("download");
  await v.getByText("CSV mensuel").click();
  expect((await csv).suggestedFilename()).toBe(
    "climat-33281-2022-2025-mois.csv",
  );
  await page.setViewportSize({ width: 390, height: 840 });
  expect(
    await v
      .locator(".climate")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await v.getByLabel("Phénomène").selectOption("water");
  await expect(v.locator(".phChart b")).toHaveCount(7);
});

test("compare municipalities, grouped climate, pool counts and drill down", async ({
  page,
}) => {
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  const v = page.getByRole("dialog", { name: "Évolutions du territoire" });
  await v.getByRole("button", { name: "Comparer", exact: true }).click();
  const rows = v.locator(".trList button");
  await expect(rows).toHaveCount(534);
  await expect(v.locator(".trPlot circle")).toHaveCount(534);
  expect((await v.locator(".trPlot").boundingBox())!.height).toBeGreaterThan(
    100,
  );
  await v.getByText(/Atypiques ·/).click();
  await expect(rows).toHaveCount(21);
  await v.getByLabel("Classer par").selectOption("vegetation");
  await v.getByLabel("Mesure").selectOption("ha");
  await expect(rows.first()).toContainText("Mérignac");
  await expect(rows.first()).toContainText("-162,01");
  await v.getByLabel("Rechercher une commune").fill("33281");
  await expect(rows).toHaveCount(1);
  const download = page.waitForEvent("download");
  await v.getByText("CSV", { exact: true }).click();
  expect((await download).suggestedFilename()).toBe(
    "vegetation-built-2017-2023.csv",
  );
  await v.getByLabel("Croiser avec").selectOption("temp");
  await expect(v.locator(".trPlot circle")).toHaveCount(6);
  await v.getByLabel("Classer par").selectOption("pool");
  await expect(rows).toHaveCount(5);
  await expect(rows.first()).toContainText("Madirac");
  await expect(v.locator(".trFocus")).toContainText("22 → 24");
  await page.setViewportSize({ width: 390, height: 840 });
  expect(
    await v
      .locator(".trGrid")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await v.getByText("Explorer la commune →").click();
  await expect(v.locator(".phPanel h3")).toHaveText("Piscines");
  await expect(v.locator(".phPanel")).toContainText("Madirac");
});

test("animate yearly maps, inspect changes, drag the divider and export GIF frames", async ({
  page,
}) => {
  const errors: string[] = [];
  const requests: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (r.url().includes("/phenomena/timeline")) requests.push(r.url());
  });
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  const v = page.getByRole("dialog", { name: "Évolutions du territoire" });
  const button = (name: string) => v.getByRole("button", { name, exact: true });
  await button("Animer").click();
  const [metric, overlay, from, to] = [0, 1, 2, 3].map((i) =>
    v.locator(".tmControls select").nth(i),
  );
  const output = v.locator("output");
  await expect(output).toHaveText("2023");
  await expect(v.locator(".tmBars button")).toHaveCount(7);
  await expect(v.locator(".tmDelta")).toContainText("+3,39 pt");
  await button("Concentration").click();
  await expect(v.locator(".tmHelp")).toContainText("carrés avec changement");
  const map = v.locator(".tmStage canvas");
  const bounds = (await map.boundingBox())!;
  await map.hover({ position: { x: bounds.width / 2, y: bounds.height / 2 } });
  await expect(v.locator(".tmTip")).toContainText("ha modifiés");
  await button("Afficher 2017").click();
  await expect(v.locator(".tmHelp")).toContainText("0 carrés avec changement");
  await v.getByLabel("Vitesse").selectOption("250");
  await button("Lire la série").click();
  await expect(output).toHaveText("2023");
  await expect(button("Lire la série")).toBeVisible();
  await button("Avant / après").click();
  await page.mouse.move(
    bounds.x + bounds.width / 2,
    bounds.y + bounds.height / 2,
  );
  await page.mouse.down();
  await page.mouse.move(
    bounds.x + bounds.width * 0.3,
    bounds.y + bounds.height / 2,
    { steps: 5 },
  );
  await page.mouse.up();
  await expect(v.getByLabel("Séparateur avant et après")).toHaveValue("30");
  await button("Valeur").click();
  await from.selectOption("2019");
  await to.selectOption("2021");
  await overlay.selectOption("dry");
  await expect(v.locator(".tmBars button")).toHaveCount(3);
  await expect(v.locator(".tmExtra")).toContainText("Mois secs");
  await v.getByLabel("Année affichée").press("ArrowLeft");
  await expect(output).toHaveText("2020");
  const saved = page.waitForEvent("download");
  await button("Exporter le GIF").click();
  const file = await saved;
  expect(file.suggestedFilename()).toBe(
    "gironde-built-dry-value-2019-2021.gif",
  );
  const chunks = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk);
  const gif = Buffer.concat(chunks);
  expect(gif.subarray(0, 6).toString()).toBe("GIF89a");
  expect(gif.at(-1)).toBe(0x3b);
  expect(gif.toString("latin1").split("\x21\xf9\x04")).toHaveLength(4);
  await metric.selectOption("dry");
  await expect(v.locator(".tmBars button")).toHaveCount(10);
  await from.selectOption("1991");
  await expect(v.locator(".tmBars button")).toHaveCount(35);
  await overlay.selectOption("pool");
  await expect(v.locator(".tmBars button")).toHaveCount(2);
  await metric.selectOption("pool");
  await expect(v.locator(".tmTop")).toContainText("5 communes");
  await expect(overlay.locator('[value="built"]')).toBeDisabled();
  await button("Année précédente").click();
  await expect(output).toHaveText("2021");
  await page.setViewportSize({ width: 390, height: 840 });
  await expect(map).toBeVisible();
  expect(await v.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  expect(requests).toHaveLength(1);
  expect(errors).toEqual([]);
});

test("national search, multi-town history, ERA5 and freehand polygon", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/map/");
  await page.getByRole("button", { name: "Évolutions", exact: true }).click();
  const v = page.getByRole("dialog", { name: "Évolutions du territoire" });
  await v.getByRole("button", { name: "France", exact: true }).click();
  const input = v.getByLabel("Rechercher en France");
  await input.fill("2A004");
  await expect(v.locator(".frMatches button").first()).toContainText("Ajaccio");
  for (const [code, city] of [
    ["75056", "Paris"],
    ["69123", "Lyon"],
  ]) {
    await input.fill(code);
    await v.locator(".frMatches").getByText(city, { exact: true }).click();
    await expect(v.locator(".frTags")).toContainText(city);
  }
  await v.getByText("Analyser les 2 communes").click();
  await expect(v.locator(".frBatch button")).toHaveCount(2, { timeout: 60000 });
  await expect(v.locator(".frChart button[aria-pressed]")).toHaveCount(7);
  const csv = page.waitForEvent("download");
  await v.getByText("CSV du lot").click();
  expect((await csv).suggestedFilename()).toBe("france-built.csv");
  await v.locator(".frBatch button").last().click();
  await expect(v.locator(".frSummary")).toContainText("Lyon");
  await v.getByRole("button", { name: "Année 2019", exact: true }).click();
  await expect(v.locator(".frSummary")).toContainText("2019");
  await v.locator(".frTags button").filter({ hasText: "Lyon" }).click();
  await v.getByLabel("Indicateur", { exact: true }).selectOption("dry");
  await v.getByText("Analyser", { exact: true }).click();
  await expect(v.locator(".frLegend")).toContainText("ERA5", {
    timeout: 60000,
  });
  await expect(v.locator(".frChart button[aria-pressed]")).toHaveCount(10);
  await v.getByText("Tracer une zone").click();
  const map = v.locator(".frMap canvas");
  for (const [x, y] of [
    [350, 210],
    [490, 220],
    [450, 350],
  ])
    await map.click({ position: { x, y } });
  await v.getByText("Valider le tracé").click();
  await v.getByLabel("Nom du tracé").fill("Test · Paris");
  await page.setViewportSize({ width: 390, height: 840 });
  await expect(map).toBeVisible();
  expect(await v.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  expect(errors).toEqual([]);
});
