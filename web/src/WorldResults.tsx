import { useState } from "react";
import {
  ArrowRight,
  CloudOff,
  Download,
  ExternalLink,
  ImageDown,
  FileJson,
  MapPin,
} from "lucide-react";
import { save } from "./analogueData";
import {
  dateLabel,
  fields,
  months,
  reading,
  url,
  type Dataset,
  type Field,
  type Observation,
  type Report,
} from "./worldData";

const names = Object.keys(fields) as Field[];
const hints: Record<Field, string> = {
  ndvi: "Verdure de la végétation au passage de Sentinel-2, de −1 à 1.",
  ndmi: "Indice sensible à l’eau de la végétation, de −1 à 1. Le sol nu et l’eau libre influencent aussi sa valeur.",
  temp: "Moyenne des températures journalières à 2 m du sol.",
  rain: "Cumul des précipitations journalières sur la période.",
  soil: "Saturation moyenne modélisée du sol dans la zone des racines, de 0 à 1.",
  hot: "Nombre de jours où la température maximale atteint ou dépasse 30 °C.",
};

function valueLabel(value: number | undefined, key: Field) {
  if (value == null) return "Indisponible";
  const places = fields[key][1] ? 2 : 3;
  return (
    value.toLocaleString("fr-FR", { maximumFractionDigits: places }) +
    " " +
    fields[key][1]
  ).trim();
}

function Decades({
  values,
  start,
  field,
}: {
  values: number[];
  start: number;
  field: Field;
}) {
  const average = (series: number[]) =>
    series.reduce((sum, v) => sum + v, 0) / series.length;
  const end = start + values.length - 1;
  const before = average(values.slice(0, 10));
  const after = average(values.slice(-10));
  const delta = Number((after - before).toFixed(fields[field][1] ? 2 : 3));
  return (
    <div className="woRow woDecades">
      <b>Moyennes sur dix ans</b>
      <span>
        {start}–{start + 9} <b>{valueLabel(before, field)}</b>
      </span>
      <span>
        {end - 9}–{end} <b>{valueLabel(after, field)}</b>
      </span>
      <strong>
        Écart {delta > 0 ? "+" : ""}
        {valueLabel(delta, field)}
      </strong>
    </div>
  );
}

function Trend({
  rows,
  year,
  choose,
  field,
  mixed,
}: {
  rows: Observation[];
  year: number;
  choose: (year: number) => void;
  field: Field;
  mixed: boolean;
}) {
  const values = rows.map((row) => reading(row, field, mixed));
  const available = values.filter((v): v is number => v != null);
  const low = Math.min(...available),
    high = Math.max(...available);
  const x = (i: number) =>
    rows.length === 1 ? 50 : (i * 100) / (rows.length - 1);
  const y = (value: number) =>
    high === low ? 50 : 9 + (82 * (high - value)) / (high - low);
  const path = values
    .map((v, i) =>
      v == null ? "" : (values[i - 1] == null ? "M" : "L") + x(i) + "," + y(v),
    )
    .join(" ");
  return (
    <section className="woTrend">
      <div className="woRow">
        <b>{fields[field][0]}</b>
        <small>
          {available.length}/{rows.length} années renseignées
        </small>
      </div>
      {available.length ? (
        <div className="woPlot">
          <div className="woScale">
            <span>{valueLabel(high, field)}</span>
            {low !== high && <span>{valueLabel(low, field)}</span>}
          </div>
          <div className="woGrid">
            <svg
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path
                d="M0,9 H100 M0,50 H100 M0,91 H100"
                vectorEffect="non-scaling-stroke"
                fill="none"
                stroke="#dbe4ef"
                strokeDasharray="3 4"
              />
              <path
                d={path}
                vectorEffect="non-scaling-stroke"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
              />
            </svg>
            {rows.map((row, i) => {
              const v = values[i];
              const text = row.year + " · " + valueLabel(v, field);
              return (
                <button
                  key={row.year}
                  title={text}
                  aria-label={text}
                  aria-pressed={year === row.year}
                  onClick={() => choose(row.year)}
                  style={{
                    left: x(i) + "%",
                    top: (v == null ? 50 : y(v)) + "%",
                  }}
                  className={v == null ? "woGap" : "woDot"}
                />
              );
            })}
            <div className="woAxis">
              {rows.map((r, i) => {
                const step = Math.ceil((rows.length - 1) / 5);
                return i === rows.length - 1 ||
                  (i % step === 0 && rows.length - 1 - i >= step * 0.6) ? (
                  <span key={r.year} style={{ left: x(i) + "%" }}>
                    {r.year}
                  </span>
                ) : null;
              })}
            </div>
          </div>
        </div>
      ) : (
        <p>Aucune mesure disponible sur la période.</p>
      )}
      {!mixed && available.length === rows.length && available.length >= 20 && (
        <Decades values={available} start={rows[0].year} field={field} />
      )}
      <small>{hints[field]}</small>
    </section>
  );
}

export function WorldResults({
  report,
  compare,
}: {
  report: Report;
  compare: (r: Report, d: Dataset) => void;
}) {
  const [siteId, select] = useState(report.sites[0].id);
  const [mixed, toggle] = useState(!!report.mixed);
  const [field, inspect] = useState<Field>(mixed ? "ndvi" : "temp");
  const [year, choose] = useState(report.query.end);
  const site = report.sites.find((s) => s.id === siteId)!;
  const rows = site.years.filter((row) => !mixed || row.year >= 2018);
  const row = rows.find((row) => row.year === year) ?? rows[rows.length - 1];
  const photo = row.scene;
  const data = mixed ? report.mixed! : report.annual;
  const period = data.model?.period;
  const month = months[report.query.month ?? 0];
  const count = report.sites.reduce(
    (n, s) => n + s.years.filter((r) => r.scene).length,
    0,
  );
  const total = rows.length * report.sites.length;
  const measures = mixed
    ? names
    : names.filter((k) => k !== "ndmi" && k !== "ndvi");
  return (
    <div className="woReport">
      <div className="woRow woNav">
        <div className="woRow woSites" role="group" aria-label="Sites">
          {report.sites.map((s) => (
            <button
              key={s.id}
              aria-pressed={s === site}
              onClick={() => select(s.id)}
            >
              {s.name}
            </button>
          ))}
        </div>
        {report.mixed && (
          <div className="woRow woSwitch">
            <button
              aria-pressed={mixed}
              onClick={() => {
                toggle(true);
                if (year < 2018) choose(report.query.end);
              }}
            >
              {month} · Satellite + météo
            </button>
            <button
              aria-pressed={!mixed}
              onClick={() => {
                toggle(false);
                if (field === "ndvi" || field === "ndmi") inspect("temp");
              }}
            >
              Météo annuelle
            </button>
          </div>
        )}
      </div>
      <div className="woRow woTitle">
        <h3>
          {site.name}{" "}
          <span>
            · {mixed ? month + " " : ""}
            {row.year}
          </span>
        </h3>
        <small>
          <MapPin />
          {site.lat}°, {site.lon}°
        </small>
        <select
          aria-label="Année observée"
          value={row.year}
          onChange={(e) => choose(Number(e.target.value))}
        >
          {rows.map((r) => (
            <option key={r.year}>{r.year}</option>
          ))}
        </select>
      </div>
      <div className={mixed ? "woStudy" : "woStudy woAnnual"}>
        {mixed && (
          <section className="woVisual">
            <div className="woPhoto">
              {photo ? (
                <>
                  <img
                    alt={
                      "Sentinel-2 · " +
                      site.name +
                      " · " +
                      dateLabel(photo.date)
                    }
                    src={url(photo)}
                  />
                  <span>{dateLabel(photo.date)}</span>
                  <a
                    title="Télécharger l’image PNG"
                    aria-label="Télécharger l’image PNG"
                    href={url(photo)}
                    download={photo.item + ".png"}
                  >
                    <ImageDown />
                  </a>
                </>
              ) : (
                <div>
                  <CloudOff />
                  <b>{row.scene_error ?? "Aucune image disponible."}</b>
                  <small>Les indices restent vides.</small>
                </div>
              )}
            </div>
            <div className="woRow woCaption">
              {photo ? (
                <>
                  <a target="_blank" rel="noreferrer" href={photo.url}>
                    Sentinel-2 <ExternalLink />
                  </a>
                  <small>
                    {(100 * photo.coverage).toLocaleString("fr-FR", {
                      maximumFractionDigits: 2,
                    })}{" "}
                    % de pixels valides
                  </small>
                </>
              ) : (
                <small>Seuil requis de 70 % de pixels valides</small>
              )}
            </div>
            <div
              className="woThumbs"
              role="group"
              aria-label="Images par année"
            >
              {rows.map((r) => (
                <button
                  key={r.year}
                  onClick={() => choose(r.year)}
                  aria-pressed={r === row}
                  aria-label={"Année " + r.year}
                  title={r.scene ? dateLabel(r.scene.date) : r.scene_error}
                >
                  {r.scene ? <img alt="" src={url(r.scene)} /> : <CloudOff />}
                  {r.year}
                </button>
              ))}
            </div>
          </section>
        )}
        <section className="woMeasures">
          <div className="woMetrics">
            {measures.map((k) => (
              <button
                className="woMetric"
                key={k}
                aria-pressed={k === field}
                onClick={() => inspect(k)}
              >
                <span>{fields[k][0]}</span>
                <strong>{valueLabel(reading(row, k, mixed), k)}</strong>
              </button>
            ))}
          </div>
          {site.weather_error && <p role="status">{site.weather_error}</p>}
          <Trend
            rows={rows}
            year={row.year}
            choose={choose}
            field={field}
            mixed={mixed}
          />
          <small className="woSource">
            {mixed && (
              <>
                Copernicus Sentinel-2 · 1,28 km de côté · couleurs à 10 m ·
                indices à 20 m.{" "}
              </>
            )}
            {site.weather ? (
              <a href={site.weather.url} target="_blank" rel="noreferrer">
                NASA POWER <ExternalLink />
              </a>
            ) : (
              "NASA POWER"
            )}{" "}
            · météo {mixed ? "du mois entier" : "de l’année entière"} sur une
            maille de 0,5° × 0,625°.
          </small>
        </section>
      </div>
      <div className="woRow woActions">
        <div>
          <b>
            {mixed
              ? count +
                "/" +
                total +
                (count === 1 ? " image retenue" : " images retenues")
              : data.count +
                "/" +
                total +
                (data.count === 1
                  ? " relevé annuel complet"
                  : " relevés annuels complets")}
          </b>
          <small>
            {period
              ? "Comparaison · " +
                data.included.length +
                " sites en commun · " +
                period.start +
                (period.end === period.start ? "" : "–" + period.end)
              : "Il faut deux sites avec au moins une année complète en commun."}
          </small>
        </div>
        <button
          onClick={() => save(data.csv_data, "orbitrisk-observations.csv")}
        >
          <Download />
          CSV
        </button>
        <button
          onClick={() => save(JSON.stringify(report), "orbitrisk-rapport.json")}
        >
          <FileJson />
          Rapport JSON
        </button>
        <button
          className="woPrimary"
          disabled={!period}
          onClick={() => compare(report, data)}
        >
          Comparer dans Analogues <ArrowRight />
        </button>
      </div>
      <details className="woMethod">
        <summary>Sources, couverture et limites</summary>
        <p>
          Les séries quotidiennes NASA POWER (MERRA-2) décrivent une zone de
          plusieurs dizaines de kilomètres. Deux sites proches peuvent partager
          la même maille. Les cumuls et moyennes suivent le calendrier UTC.
        </p>
        {report.mixed && (
          <p>
            Contient des données Copernicus Sentinel modifiées (
            {Math.max(2018, report.query.start)}–{report.query.end}). Une scène
            Sentinel-2 L2A par mois choisi et par an via Earth Search. Jusqu’à
            cinq dates sont examinées. Le masque conserve végétation, sols nus
            et eau, avec au moins 70 % de pixels exploitables. Les zones
            masquées sont transparentes. La date de passage et la surface
            exploitable varient. Un même mois peut correspondre à des saisons
            opposées entre hémisphères.
          </p>
        )}
        <p>
          Pour la comparaison, priorité au plus grand nombre de sites complets,
          puis à la plus longue période continue, puis à la plus récente. Les
          valeurs absentes restent vides. Les réglages de pondération sont
          modifiables dans Analogues.
        </p>
        <p>
          Le CSV contient les mesures de la vue active. Le rapport JSON réunit
          toutes les observations, les images disponibles et les références aux
          sources.
        </p>
      </details>
    </div>
  );
}
