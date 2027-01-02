import { expect, test } from "@playwright/test";

const url = "/map/?view=observatoire&tab=monde";
test("la carte, les rendements et les témoins suivent la sélection internationale", async ({
  page,
}) => {
  await page.goto(url);
  const app = page.locator(".obRoot");
  const map = app.locator(".inMap svg");
  const table = app.getByRole("table", { name: "Rendement comparé" });
  await expect(table).toContainText("Brésil");
  const stability = app.getByRole("region", {
    name: "Stabilité du gain météo",
  });
  await expect(stability).toContainText(
    "11 campagnes sur 21 et 53 pays sur 110",
  );
  await stability.getByRole("button", { name: /^2022/ }).click();
  await expect(app.getByLabel("Campagne", { exact: true })).toHaveValue("2022");
  await stability.getByRole("button", { name: /^2025/ }).click();
  expect((await map.boundingBox())!.height).toBeGreaterThan(180);
  expect(
    (await app.locator(".inTrack svg").boundingBox())!.height,
  ).toBeGreaterThan(110);
  await expect(table.locator("tbody tr").first().locator("td")).toHaveText([
    "5,45",
    "5,81",
    "6,38",
    "-0,56",
  ]);
  await expect(
    app.getByRole("table", { name: "Saisons par pays" }),
  ).toContainText("28/02/2025");
  await app.getByLabel("Carte", { exact: true }).selectOption("error");
  await app
    .getByRole("button", { name: "Tendance étrangère", exact: true })
    .click();
  await expect(
    table.locator("tbody tr").first().locator("td").nth(1),
  ).toHaveText("5,88");
  await expect(app.getByLabel("Modèle", { exact: true })).toHaveValue("drift");
  await map.locator('[data-iso="AUS"]').click();
  await expect(app.getByLabel("Pays étudié", { exact: true })).toHaveValue(
    "AUS",
  );
  await app.getByLabel("Comparer avec", { exact: true }).selectOption("USA");
  await app.getByLabel("Campagne", { exact: true }).selectOption("2015");
  await app.getByLabel("Périmètre du bilan").selectOption("annual");
  await expect(
    app.getByRole("heading", { name: "Récolte 2015" }),
  ).toBeVisible();
  await page.reload();
  await expect(app.getByLabel("Comparer avec", { exact: true })).toHaveValue(
    "USA",
  );
  await expect(app.getByLabel("Périmètre du bilan")).toHaveValue("annual");
  await expect(app.getByLabel("Carte", { exact: true })).toHaveValue("error");
  const download = page.waitForEvent("download");
  await app.locator(".obDownload").click();
  expect((await download).suggestedFilename()).toMatch(
    /^orbitrisk-international-maize-.*\.zip$/,
  );
});

test("l’absence de calendrier conserve les observations et suspend le calcul", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 780 });
  await page.goto(url + "&crop=unknown&year=2030&iso=FRA&peer=FRA");
  const app = page.locator(".obRoot");
  const crop = app.getByLabel("Culture", { exact: true });
  await expect(crop).toHaveValue("maize");
  await expect(app.getByLabel("Comparer avec", { exact: true })).toHaveValue(
    "BRA",
  );
  await crop.selectOption("potato");
  await expect(app.getByText(/Pas de calendrier exploitable/)).toBeVisible();
  await expect(
    app
      .getByRole("table", { name: "Rendement comparé" })
      .locator("tbody tr")
      .first()
      .locator("td"),
  ).toHaveText(["40,97", "—", "42,13", "—"]);
  await app.getByLabel("Périmètre du bilan").selectOption("local");
  await expect(app.getByText(/Aucune simulation vérifiable/)).toBeVisible();
  for (const c of ["wheat", "rice", "soy"]) {
    await crop.selectOption(c);
    await expect(app.locator(".inGrid")).toBeVisible();
    await expect(
      app
        .getByRole("table", { name: "Erreurs des cinq modèles" })
        .locator("tbody tr"),
    ).toHaveCount(5);
    expect(
      await app
        .locator(".obNav, .obScroll, .inGrid article")
        .evaluateAll((els) =>
          els.every((e) => e.scrollWidth <= e.clientWidth + 1),
        ),
    ).toBe(true);
  }
});
