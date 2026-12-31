import { expect, test } from "@playwright/test";
import {
  harvestCSV,
  histories,
  members,
  place,
  regions,
  timeline,
  type Dataset,
  type Entry,
} from "../src/harvestData";

const years = [2017, 2018, 2019, 2020, 2021, 2022, 2023];
const empty = { area: null, production: null, yield_ha: null };
function entry(
  year: number,
  department: string,
  area: number | null,
  production: number | null,
  source = "a",
): Entry {
  return {
    year,
    department,
    area,
    production,
    source,
    yield_ha: area && production != null ? production / area : null,
  };
}

function dataset(records: Entry[]): Dataset {
  return {
    crop: "wheat",
    label: "Blé tendre",
    publisher: 'Agreste, série "test"',
    url: "https://example.test/",
    version: "c".repeat(64),
    units: { area: "ha", production: "t", yield_ha: "t/ha" },
    records,
    sources: {
      a: {
        url: "https://example.test/a.csv",
        sha256: "a".repeat(64),
        published: "2022-01-03",
        status: "final",
      },
      b: {
        url: "https://example.test/b.csv",
        sha256: "b".repeat(64),
        published: null,
        status: "provisional",
      },
    },
  };
}

test("la référence glisse sur les cinq années calendaires précédentes sans inclure la récolte courante ni le futur", () => {
  const rows = [10, 20, 30, 40, 50, 60, 80].map((tonnes, i) =>
    entry(years[i], "01", 10, tonnes),
  );
  const series = timeline([...rows].reverse(), years, false);
  for (const first of series.slice(0, 5)) {
    expect(first.reference).toEqual(empty);
    expect(first.delta).toEqual(empty);
  }
  expect(series[5].reference).toEqual({
    area: 10,
    production: 30,
    yield_ha: 3,
  });
  expect(series[5].delta).toEqual({ area: 0, production: 100, yield_ha: 100 });
  expect(series[6].reference).toEqual({
    area: 10,
    production: 40,
    yield_ha: 4,
  });
  const changed = timeline(
    [...rows.slice(0, 6), entry(2023, "01", 1000, 90000)],
    years,
    false,
  );
  expect(changed.slice(0, 6)).toEqual(series.slice(0, 6));
  expect(changed.at(-1)?.reference).toEqual(series[6].reference);
});

test("une année absente rompt la fenêtre, une mesure manquante ne bloque que les indicateurs concernés", () => {
  const records = years.map((y) => entry(y, "01", 10, y === 2020 ? null : 60));
  const sparse = records.filter((r) => r.year !== 2020);
  const { years: calendar, series } = histories(dataset(sparse));
  expect(calendar).toEqual(years);
  expect(series["01"][3]).toMatchObject({
    ...empty,
    year: 2020,
    covered: [],
    sources: [],
  });
  expect(series["01"][6].reference).toEqual(empty);
  expect(
    timeline(
      sparse,
      sparse.map((r) => r.year),
      false,
    ).at(-1)?.reference,
  ).toEqual(empty);
  const partial = timeline(records, years, false);
  expect(partial[3]).toMatchObject({
    area: 10,
    production: null,
    yield_ha: null,
    sources: ["a"],
  });
  expect(partial[6].reference).toEqual({ ...empty, area: 10 });
  expect(partial[6].delta).toEqual({ ...empty, area: 0 });
});

test("une récolte nulle conserve son zéro et une référence nulle ne produit pas de pourcentage", () => {
  const records = years.map((y) => entry(y, "35", 10, y === 2022 ? 0 : 50));
  expect(timeline(records, years, false)[5]).toMatchObject({
    production: 0,
    yield_ha: 0,
    delta: { area: 0, production: -100, yield_ha: -100 },
  });
  const zeros = years.map((y) => entry(y, "35", 10, y === 2022 ? 40 : 0));
  expect(timeline(zeros, years, false)[5]).toMatchObject({
    reference: { area: 10, production: 0, yield_ha: 0 },
    delta: { ...empty, area: 0 },
  });
  expect(timeline([entry(2020, "35", 0, 0)], [2020], true)[0]).toMatchObject({
    area: 0,
    production: 0,
    yield_ha: null,
  });
});

test("le rendement régional divise les deux totaux sur les mêmes départements complets", () => {
  const records = [
    entry(2020, "35", 90, 720),
    entry(2020, "22", 10, 20),
    entry(2020, "56", 400, null, "b"),
    entry(2020, "29", null, 1000, "b"),
    entry(2020, "33", 1000, 15000, "b"),
  ];
  const { series } = histories(dataset(records));
  expect(series.r53[0]).toMatchObject({
    area: 100,
    production: 740,
    yield_ha: 7.4,
    covered: ["22", "35"],
    sources: ["a"],
  });
  expect(series["56"][0].area).toBe(400);
  expect(series["29"][0].production).toBe(1000);
  expect(series.r94[0]).toMatchObject({ ...empty, covered: [], sources: [] });
});

test("remplacer un département par un autre de même surface rompt la comparaison jusqu’à cinq années stables", () => {
  const calendar = [...years, 2024];
  const records = calendar.flatMap((y) => [
    entry(y, "22", 10, 30),
    entry(y, y === 2018 ? "56" : "35", 10, 70),
  ]);
  const season = timeline(records, calendar, true);
  for (const year of season.slice(5, 7)) {
    expect(year.reference).toEqual(empty);
    expect(year.delta).toEqual(empty);
  }
  expect(season[7].reference).toEqual({
    area: 20,
    production: 100,
    yield_ha: 5,
  });
  expect(season[7].delta).toEqual({ area: 0, production: 0, yield_ha: 0 });
});

test("les 13 régions forment une partition des 96 codes métropolitains, avec Corse et zéros initiaux", () => {
  const codes = regions.flatMap(([region]) =>
    members(region).map((d) => d.code),
  );
  const expected = Array.from({ length: 95 }, (_, i) =>
    String(i + 1).padStart(2, "0"),
  ).filter((c) => c !== "20");
  expect(regions).toHaveLength(13);
  expect(codes.sort()).toEqual([...expected, "2A", "2B"].sort());
  expect(place("01")).toBe("Ain");
  expect(place("53")).toBe("Mayenne");
  expect(place("r53")).toBe("Bretagne");
  expect(members("r53").map((d) => d.code)).toEqual(["22", "29", "35", "56"]);
  expect(members("r94").map((d) => d.code)).toEqual(["2A", "2B"]);
  expect(members("20")).toEqual([]);
});

test("le CSV départemental garde les champs absents vides, les zéros numériques et la provenance", () => {
  const data = dataset([
    entry(2020, "01", 10, null),
    entry(2021, "01", 20, 0, "b"),
  ]);
  const { series } = histories(data);
  const rows = harvestCSV(data, series, "01").split("\r\n");
  expect(rows).toHaveLength(3);
  const [header, partial, zero] = rows;
  expect(header).toContain('"yield_ha_mean_previous_5","yield_ha_change_pct"');
  expect(header).toContain(
    '"source_file","source_sha256","notice_published","source_status","snapshot_sha256"',
  );
  expect(partial).toContain('"wheat","01","Ain",2020,"01",1,10,,"t",,"t/ha"');
  expect(partial).toContain('"Agreste, série ""test"""');
  expect(partial).toContain(
    `"${data.sources.a.url}","${data.sources.a.sha256}","2022-01-03","final","${data.version}"`,
  );
  expect(zero).toContain('"wheat","01","Ain",2021,"01",1,20,0,"t",0,"t/ha"');
  expect(zero).toContain(
    `"${data.sources.b.url}","${data.sources.b.sha256}","","provisional","${data.version}"`,
  );
  const all = harvestCSV(data, series).split("\r\n");
  expect(all).toHaveLength(1 + 96 * 2);
  expect(all.join("\n")).not.toMatch(/NaN|Infinity|undefined|null/);
});

test("le CSV régional conserve les sources alignées et le nombre de départements attendus", () => {
  const data = dataset(
    years.flatMap((y) => [
      entry(y, "35", 90, 720, "b"),
      entry(y, "22", 10, 20, "a"),
    ]),
  );
  const csv = harvestCSV(data, histories(data).series, "r53").split("\r\n");
  const last = csv.at(-1)!;
  expect(last).toContain(
    '"wheat","r53","Bretagne",2023,"22|35",4,100,740,"t",7.4,"t/ha",7.4,0,740,0,100,0,',
  );
  const { a, b } = data.sources;
  expect(last).toContain(
    `"${a.url}|${b.url}","${a.sha256}|${b.sha256}","2022-01-03|","final|provisional","${data.version}"`,
  );
});
