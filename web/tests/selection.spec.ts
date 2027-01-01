import { expect, test, type Page } from "@playwright/test";
import type { Report, Row } from "../src/selectionData";

async function open(page: Page): Promise<Report> {
  const request = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/v2/selection/wheat",
  );
  await page.goto("/map/?view=selection&crop=wheat&zone=28&year=2025&month=6");
  const response = await request;
  expect(response.ok()).toBeTruthy();
  await expect(page.locator(".slLocal")).toBeVisible();
  return response.json();
}

function percent(v: number, digits = 1) {
  return (
    (v * 100).toLocaleString("fr-FR", { maximumFractionDigits: digits }) + " %"
  );
}

function score(v: number) {
  return v.toLocaleString("fr-FR", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  });
}

test("la carte et les échéances distinguent abstention, risque émis et absence de données", async ({
  page,
}) => {
  const data = await open(page);
  const view = page.locator(".slWorkspace");
  const map = view.locator(".harvestMap");
  const area = map.locator('[data-code="28"]');
  const panel = data.panels.find((p) => p.key === "country")!;
  const june = panel.periods.find((p) => p.year === 2025 && p.month === 6)!;
  const decision = june.decisions["24"];
  const values = view.locator(".alValues b");
  await expect(view.locator(".slReason")).toHaveText(decision.reason);
  await expect(view.locator(".slCandidate")).toContainText("Candidat écarté");
  await expect(values.first()).toHaveText("—");
  await expect(area).toHaveAccessibleName(/Abstention/);
  await expect(view.getByRole("link", { name: "Signaux" })).toHaveAttribute(
    "href",
    "?view=signaux&crop=wheat&zone=28&year=2025&month=6&algorithm=logit&variant=anomaly",
  );
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  await expect(area).toHaveAccessibleName(/Abstention/);
  const paris = map.locator('[data-code="75"]');
  await expect(paris).toHaveAccessibleName(/Sans données/);
  await view
    .locator(".slTimeline")
    .getByRole("button", { name: /1er juillet/ })
    .click();
  await expect(view.locator(".slReason")).toHaveAttribute(
    "data-reason",
    "unconfirmed",
  );
  await expect(values.first()).toHaveText("—");
  await view
    .locator(".slTimeline")
    .getByRole("button", { name: /1er août/ })
    .click();
  await expect(view.getByLabel("Date simulée")).toHaveValue("8");
  const august = panel.periods.find((p) => p.year === 2025 && p.month === 8)!;
  const r = august.rows.find((r) => r.department === "28")!;
  await expect(view.locator(".slCandidate")).toHaveAttribute(
    "data-model",
    "forest.water",
  );
  await expect(view.locator(".slCandidate")).toContainText("Eau du sol");
  await expect(view.locator(".slReason")).toHaveAttribute(
    "data-reason",
    "issued",
  );
  await expect(values.first()).toHaveText(percent(r.probability!));
  await expect(values.nth(1)).toHaveText(percent(r.frequency));
  await expect(area).toHaveAccessibleName(
    new RegExp(percent(r.probability!, 2)),
  );
  await view.locator(".slRanking summary").click();
  const check = august.decisions[r.region];
  await expect(view.locator(".slRanking tbody tr")).toHaveCount(
    check.ranking.length,
  );
  await expect(view.locator(".slRanking")).toContainText(
    "Contrôle indépendant en " + check.check_year,
  );
  await expect(view.locator(".slRanking")).toContainText(
    score(check.check_brier!),
  );
  await view.getByRole("button", { name: "Observation", exact: true }).click();
  await expect(map).toHaveAttribute("data-mode", "event");
  await paris.press("Enter");
  await expect(view.getByLabel("Département étudié")).toHaveValue("75");
  await expect(view.locator(".slLocal")).toContainText("Aucune donnée");
  await expect(view.locator(".slCandidate")).toHaveCount(0);
});

function brier(rows: Row[], frequency: boolean) {
  if (!rows.length) return "—";
  return score(
    rows.reduce((total, row) => {
      const p = frequency ? row.frequency : (row.probability ?? row.frequency);
      return total + (row.actual - p) ** 2;
    }, 0) / rows.length,
  );
}

test("les bilans comparent la sélection et la fréquence sur les mêmes cas, y compris sans décision", async ({
  page,
}) => {
  const data = await open(page);
  const view = page.locator(".slWorkspace");
  const panel = data.panels.find((p) => p.key === "country")!;
  const scope = view.getByLabel("Périmètre du bilan");
  const scores = view.locator(".slScores tbody tr");
  for (const key of ["all", "year", "region", "without"]) {
    await scope.selectOption(key);
    const cases = panel.periods
      .filter(
        (p) =>
          p.month === 6 &&
          (key === "year"
            ? p.year === 2025
            : key === "without"
              ? p.year !== 2025
              : true),
      )
      .flatMap((p) => p.rows)
      .filter((r) => key !== "region" || r.region === "24");
    const issued = cases.filter((r) => r.probability !== null);
    if (key === "year") expect(issued).toHaveLength(0);
    await expect(view.locator(".slCoverage")).toContainText(
      percent(issued.length / cases.length),
    );
    await expect(view.locator(".slCoverage")).toContainText(
      issued.length + " / " + cases.length,
    );
    for (const [i, rows] of [issued, cases].entries()) {
      const cells = scores.nth(i).locator("td");
      await expect(cells.nth(1)).toHaveText(brier(rows, false));
      await expect(cells.nth(2)).toHaveText(brier(rows, true));
    }
    const positives = cases.filter((r) => r.actual);
    const tp = positives.filter((r) => r.alert).length;
    await expect(view.locator(".slMetrics b").first()).toHaveText(
      tp + " / " + positives.length,
    );
    await expect(view.locator(".slComparison")).toContainText(
      "dont " +
        positives.filter((r) => r.alert === null).length +
        " lors d’une abstention",
    );
  }
});

test("l’échantillon pilote reste séparé sur mobile avec téléchargement par culture", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 820 });
  const data = await open(page);
  const view = page.locator(".slWorkspace");
  const pilot = view.getByRole("button", {
    name: "Parcelles pilotes",
    exact: true,
  });
  await pilot.click();
  await expect(view.locator(".slLocal")).toContainText("Villars");
  await expect(view.locator(".slReason")).toHaveAttribute(
    "data-reason",
    "insufficient",
  );
  await expect(view.getByRole("link", { name: "Signaux" })).toHaveAttribute(
    "href",
    /panel=pilot/,
  );
  await view.locator(".slRanking summary").click();
  await expect(view.locator(".slRanking tbody tr")).toHaveCount(4);
  await view.getByRole("button", { name: "Risque", exact: true }).click();
  expect(
    await page
      .locator(".trWorkspace")
      .evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  const request = page.waitForEvent("download");
  await view.getByRole("button", { name: "Télécharger ZIP" }).click();
  expect((await request).suggestedFilename()).toBe(
    "orbitrisk-selection-wheat-" + data.version.slice(0, 10) + ".zip",
  );
  await view.getByLabel("Culture").selectOption("wine");
  await expect(view.getByLabel("Culture")).toHaveValue("wine");
  await pilot.click();
  await expect(pilot).toHaveAttribute("aria-pressed", "true");
  await view.getByLabel("Culture").selectOption("maize");
  await expect(view.getByLabel("Culture")).toHaveValue("maize");
  await expect(pilot).toHaveCount(0);
  await expect(
    view.getByRole("button", { name: "Départements", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");
});
