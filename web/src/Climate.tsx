import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { number as n } from "./data";
import "./climate.css";

type Month = {
  month: number;
  rain: number;
  temp: number;
  soil: number;
  threshold: number;
  anomaly: number;
  deficit: number;
  et: number;
};
type Year = {
  year: number;
  months: Month[];
  rain: number;
  temp: number;
  dry: number;
  peak: number;
  summer: number;
  balance: number;
  water?: number;
  built?: number;
  vegetation?: number;
};
type Report = {
  code: string;
  name: string;
  source: { lat: number; lon: number; sha256: string };
  annual: Year[];
  slopes: Partial<Record<"temp" | "rain" | "dry", number>>;
  correlations: {
    years: number[];
    water: number | null;
    vegetation: number | null;
    built: number | null;
  };
};
const months =
  "Janvier Février Mars Avril Mai Juin Juillet Août Septembre Octobre Novembre Décembre".split(
    " ",
  );
const covers = { vegetation: "Végétation", built: "Bâti", water: "Eau" };
function save(data: Report, monthly: boolean) {
  const lines = monthly
    ? [
        "code,year,month,rain_mm,temp_C,et0_mm,soil_mm,anomaly_mm,p20_mm,deficit_mm,lat,lon,source_sha256",
        ...data.annual.flatMap((y) =>
          y.months.map((m) =>
            [
              data.code,
              y.year,
              m.month,
              m.rain,
              m.temp,
              m.et,
              m.soil,
              m.anomaly,
              m.threshold,
              m.deficit,
              data.source.lat,
              data.source.lon,
              data.source.sha256,
            ].join(","),
          ),
        ),
      ]
    : [
        "code,year,rain_mm,temp_C,balance_mm,dry_months,peak_deficit_mm,summer_min_mm,vegetation_ha,built_ha,water_ha,lat,lon,source_sha256",
        ...data.annual.map((y) =>
          [
            data.code,
            y.year,
            y.rain,
            y.temp,
            y.balance,
            y.dry,
            y.peak,
            y.summer,
            y.vegetation,
            y.built,
            y.water,
            data.source.lat,
            data.source.lon,
            data.source.sha256,
          ].join(","),
        ),
      ];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8" }),
  );
  a.download =
    [
      "climat",
      data.code,
      data.annual[0].year,
      data.annual.at(-1)!.year,
      monthly ? "mois" : "ans",
    ].join("-") + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function Climate({
  code,
  start,
  end,
  token,
}: {
  code: string;
  start: number;
  end: number;
  token: string;
}) {
  const [data, set] = useState<Report>();
  const [focus, select] = useState<[number, number]>();
  const [error, fail] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    fetch(`/v2/phenomena/climate?code=${code}&start=${start}&end=${end}`, {
      headers: { "X-API-Key": token },
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((r) => {
        if (!c.signal.aborted) set(r);
      })
      .catch(() => {
        if (!c.signal.aborted) fail(true);
      });
    return () => c.abort();
  }, [code, start, end, token]);
  if (!data)
    return (
      <p role="status">
        {error
          ? "Série climatique indisponible."
          : "Lecture des séries climatiques…"}
      </p>
    );
  const rows = data.annual;
  const peak = rows.reduce((a, b) => (a.peak >= b.peak ? a : b));
  const year = focus ? rows[focus[0]] : peak;
  const m =
    year.months[
      focus?.[1] ?? year.months.findIndex((v) => v.deficit === year.peak)
    ];
  const corr = data.correlations;
  return (
    <div className="phGrid climate">
      <div className="clBody">
        <h3>Sécheresse du sol · {data.name}</h3>
        <p>
          Maille ERA5 de 0,25° centrée sur {n(data.source.lat, 2)}°,{" "}
          {n(data.source.lon, 2)}°. Plusieurs communes partagent la même série.
        </p>
        <div className="clMobile" aria-live="polite">
          <b>
            {months[m.month - 1]} {year.year}
          </b>{" "}
          · déficit {n(m.deficit, 1)} mm
          <br />
          Stock {n(m.soil, 1)} mm · Pluie {n(m.rain, 1)} mm · {n(m.temp, 1)} °C
        </div>
        <div className="clRow">
          <span />
          {months.map((k) => (
            <span key={k}>{k[0]}</span>
          ))}
          <span>Secs</span>
        </div>
        {rows.map((r, i) => (
          <div className="clRow" key={r.year}>
            <b>{r.year}</b>
            {r.months.map((v, j) => (
              <button
                key={j}
                aria-label={
                  months[j] +
                  " " +
                  r.year +
                  " · déficit " +
                  n(v.deficit, 1) +
                  " mm"
                }
                aria-pressed={year === r && m === v}
                onClick={() => select([i, j])}
                style={{
                  background:
                    v.deficit >= 20
                      ? "#a3361e"
                      : v.deficit >= 10
                        ? "#e67235"
                        : v.deficit > 0
                          ? "#f8c677"
                          : "#dfeaf1",
                }}
              />
            ))}
            <b>{r.dry}</b>
          </div>
        ))}
        <p className="clKey">
          {["Hors seuil", "0 à 10", "10 à 20", "≥ 20 mm"].map((k, i) => (
            <span key={k}>
              <i
                style={{
                  background: ["#dfeaf1", "#f8c677", "#e67235", "#a3361e"][i],
                }}
              />
              {k}
            </span>
          ))}
        </p>
        <p>
          Un mois est sec si le stock moyen d’eau dans le premier mètre de sol
          passe sous le 20ᵉ percentile du même mois en 1991–2020. La couleur
          mesure l’écart sous ce seuil. Sélectionnez une case pour explorer le
          mois.
        </p>
        <h3>Bilan annuel</h3>
        <div className="clTable">
          <table>
            <thead>
              <tr>
                {[
                  "Année",
                  "Pluie (mm)",
                  "T° (°C)",
                  "P − ET₀ (mm)",
                  "Sol¹ (mm)",
                  "Végét. (ha)",
                  "Bâti (ha)",
                  "Eau (ha)",
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.year} className={r === year ? "active" : ""}>
                  <th>{r.year}</th>
                  {[
                    r.rain,
                    r.temp,
                    r.balance,
                    r.summer,
                    r.vegetation,
                    r.built,
                    r.water,
                  ].map((x, i) => (
                    <td key={i}>{x == null ? "—" : n(x, i > 2 ? 2 : 1)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          ¹ Minimum des moyennes mensuelles de juin à août. P − ET₀ représente
          la pluie moins l’évapotranspiration de référence. Un tiret indique une
          surface indisponible.
        </p>
      </div>
      <div className="phPanel" aria-live="polite">
        <small>
          {start} – {end} · {rows.length * 12} mois
        </small>
        <div className="phNet">
          {rows.reduce((a, r) => a + r.dry, 0)} <span>mois secs</span>
        </div>
        <h3>
          {months[m.month - 1]} {year.year}
        </h3>
        <div className="phSplit">
          <div>
            Stock du sol<b>{n(m.soil, 1)} mm</b>
          </div>
          <div>
            Seuil sec<b>{n(m.threshold, 1)} mm</b>
          </div>
        </div>
        <p>
          Déficit sous le seuil · <b>{n(m.deficit, 1)} mm</b>
          <br />
          Pluie · {n(m.rain, 1)} mm
          <br />
          Température · {n(m.temp, 1)} °C
        </p>
        <small>
          Un sol sec peut signaler un stress hydrique de la végétation. Le
          modèle ne mesure ni l’état des plantes ni les nappes.
        </small>
        {data.slopes.temp != null && (
          <>
            <h3>Tendances linéaires</h3>
            <p>
              Pluie · {n(data.slopes.rain!, 2)} mm/an
              <br />
              Température · {n(data.slopes.temp, 3)} °C/an
              <br />
              Mois secs · {n(data.slopes.dry!, 2)} par an
            </p>
          </>
        )}
        <h3>Surfaces et mois secs</h3>
        <small>
          Corrélation de Pearson · {corr.years.length} années communes. Minimum
          de cinq années avec variation des deux séries. Aucune causalité
          établie.
        </small>
        <p>
          {(Object.keys(covers) as (keyof typeof covers)[]).map((k) => (
            <span key={k}>
              {covers[k]} · {corr[k] == null ? "—" : n(corr[k], 2)}
              <br />
            </span>
          ))}
        </p>
        <div className="phExports">
          <button onClick={() => save(data, true)}>
            <Download />
            CSV mensuel
          </button>
          <button onClick={() => save(data, false)}>
            <Download />
            CSV annuel
          </button>
        </div>
        <small>
          ERA5 · Copernicus via <a href="https://open-meteo.com/">Open-Meteo</a>{" "}
          · Impact Observatory · Sentinel-2 · CC BY 4.0
        </small>
      </div>
    </div>
  );
}
