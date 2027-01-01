import { useEffect, useState } from "react";
import { ArrowUpRight, Satellite } from "lucide-react";
import { crops, number, percent, place, type Crop } from "./harvestData";
import {
  PilotControls,
  PilotImage,
  PilotLegend,
  type PilotProps,
} from "./PilotControls";
import { months } from "./trainingData";
import { api, dateLabel } from "./worldData";
import { formatted, statuses, titleMonth } from "./seasonData";
import { brier, changeLabel } from "./signalData";
import { pct } from "./alertData";
import {
  bestShot,
  methods,
  type Index,
  type Method,
  type Month,
  type Report,
  type Season,
  type Shot,
  type Site,
  type Summary,
} from "./fieldsData";
import "./fields.css";

const scopes = {
  all: "Toutes les campagnes",
  year: "Campagne étudiée",
  region: "Région étudiée",
  without: "Autres campagnes",
};
const delta = (zone: number | null, crop: number | null) =>
  zone == null || crop == null ? null : crop - zone;

function Images({
  token,
  data,
  site,
  season,
  reading,
  index,
  shot,
  choose,
}: {
  token: string;
  data: Report;
  site: Site;
  season: Season;
  reading: Month;
  index: Index;
  shot: Shot;
  choose: (v: number) => void;
}) {
  const { year } = season;
  const paths = { zone: "Zone entière", crop: "Parcelles RPG" };
  return (
    <>
      <div className="fdDates" role="group" aria-label="Acquisition Sentinel-2">
        {reading.shots.map((s) => (
          <button
            key={s.half}
            aria-pressed={shot.half === s.half}
            data-paired={s.paired}
            onClick={() => choose(s.half)}
          >
            <i aria-hidden="true" />
            <b>
              {s.date
                ? dateLabel(s.date).replace(/ \d{4}$/, "")
                : (s.half === 1 ? "1ʳᵉ" : "2ᵉ") + " quinzaine"}
            </b>
            <span>
              {s.paired ? "Retenue" : s.date ? "Écartée" : "Sans image"}
            </span>
          </button>
        ))}
      </div>
      <div className="fdPair">
        {(["zone", "crop"] as const).map((scope) => {
          const measurement = shot[scope];
          const path = [
            "fields",
            data.crop,
            "image",
            site.code,
            year,
            reading.month,
            shot.half,
            index,
            scope + ".png",
          ].join("/");
          return (
            <figure key={scope}>
              <figcaption>
                {paths[scope]} <b>{formatted(measurement[index])}</b>
              </figcaption>
              <div className="fdImage">
                {shot.scene_id ? (
                  <PilotImage
                    key={path}
                    path={path}
                    token={token}
                    alt={
                      index.toUpperCase() +
                      " · " +
                      paths[scope] +
                      " · " +
                      site.name +
                      " · " +
                      dateLabel(shot.date!)
                    }
                  />
                ) : (
                  <span>Acquisition absente</span>
                )}
                {shot.scene_id && measurement.status === "no_crop" && (
                  <span className="fdEmpty">Aucune cellule de culture</span>
                )}
              </div>
              <div className="fdCount">
                <span>
                  {number(measurement.valid_pixels)} /{" "}
                  {number(measurement.pixels)} cellules
                </span>
                <b>
                  {measurement.status === "ok"
                    ? number(measurement.coverage_pct, 1) + " % valides"
                    : statuses[measurement.status]}
                </b>
              </div>
            </figure>
          );
        })}
      </div>
      <PilotLegend colors={data.legends[index]} index={index} />
      <div className="fdCaption">
        <span>
          {shot.paired
            ? "Écart parcelles − zone · " +
              formatted(delta(shot.zone[index], shot.crop[index]), true)
            : "Cette quinzaine est exclue des moyennes des deux zones."}
        </span>
        {shot.url && shot.date && (
          <a
            href={shot.url}
            target="_blank"
            rel="noreferrer"
            title={shot.scene_id ?? undefined}
          >
            Scène du {dateLabel(shot.date)} <ArrowUpRight />
          </a>
        )}
      </div>
      <p>
        {number(season.parcels)} parcelle{season.parcels > 1 ? "s" : ""} RPG ·{" "}
        {number(season.pixels * 0.04, 2)} ha de culture après retrait des bords
        et sélection des cellules complètes à 20 m.
      </p>
    </>
  );
}

function Timeline({
  season,
  index,
  month,
  pick,
}: {
  season: Season;
  index: Index;
  month: number;
  pick: (month: number) => void;
}) {
  const reading = season.months.find((m) => m.month === month)!;
  return (
    <section className="fdTimeline">
      <div className="atLine">
        <h3>{index.toUpperCase()} mensuel</h3>
        <span>Parcelles − zone</span>
      </div>
      <div className="fdMonths" role="group" aria-label="Moyennes mensuelles">
        {season.months.map((m) => {
          const diff = delta(m.zone[index], m.crop[index]);
          return (
            <button
              key={m.month}
              aria-pressed={m.month === month}
              onClick={() => pick(m.month)}
            >
              <span>{titleMonth(m.month)}</span>
              <strong>{formatted(diff, true)}</strong>
              <small>{m.count} / 2 dates</small>
            </button>
          );
        })}
      </div>
      <p>
        {reading.count > 0 && (
          <strong>
            En {months[month - 1]}, {formatted(reading.zone[index])} sur la zone
            et {formatted(reading.crop[index])} sur les parcelles.{" "}
          </strong>
        )}
        Les moyennes utilisent les mêmes dates, à poids égal. Un tiret indique
        qu’aucune paire de mesures n’est disponible.
      </p>
    </section>
  );
}

function Risk({
  site,
  year,
  m,
  crop,
}: {
  site: Site;
  year: number;
  m: Month;
  crop: Crop;
}) {
  const row = m.forecast;
  const href =
    "?" +
    new URLSearchParams({
      view: "recoltes",
      crop,
      zone: site.code,
      year: String(year),
      mode: "ecart",
    });
  return (
    <section className="fdRisk">
      <div className="atLine">
        <h3>
          Risque au 1er {months[m.month + 1]} {year}
        </h3>
        <a href={href} target="_blank" rel="noreferrer">
          Récoltes <ArrowUpRight />
        </a>
      </div>
      <p>
        {place(site.code)} · baisse du rendement départemental d’au moins 10 %
        par rapport à la moyenne des cinq récoltes précédentes.
      </p>
      {row ? (
        <>
          <div className="fdValues">
            <div>
              <span>Zone entière</span>
              <strong>{pct(row.predictions.zone)}</strong>
            </div>
            <div>
              <span>Parcelles RPG</span>
              <strong>{pct(row.predictions.crop)}</strong>
            </div>
            <div>
              <span>Rendement réel</span>
              <strong>{percent(row.change_pct)}</strong>
            </div>
          </div>
          <p>
            Estimations avec les mesures jusqu’à fin {months[m.month - 1]}.
            Apprentissage sur {number(row.train_n)} cas hors région jusqu’en{" "}
            {row.last_year}. Fréquence historique de baisse de{" "}
            {pct(row.frequency)}.
          </p>
        </>
      ) : (
        <p className="fdMuted" role="status">
          {m.reason || "Aucune prévision disponible pour cette campagne."}
        </p>
      )}
    </section>
  );
}

function Comparison({
  site,
  year,
  summary,
  region,
}: {
  site: Site;
  year: number;
  summary: Summary;
  region: string;
}) {
  const [scope, setScope] = useState<keyof typeof scopes>("all");
  const stats = {
    all: summary.scores,
    year: summary.annual[year],
    region: summary.regional[site.region],
    without: summary.without_year[year],
  }[scope];
  const gain = stats?.gain;
  const declines = Object.entries(summary.annual).filter(
    ([, s]) => s.positives,
  );
  const detected = declines.filter(([, s]) => s.methods.crop.tp);
  return (
    <section className="fdComparison">
      <div className="atLine">
        <h3>Bilan au 1er {months[summary.month - 1]}</h3>
        <select
          aria-label="Périmètre du bilan"
          value={scope}
          onChange={(e) => setScope(e.target.value as keyof typeof scopes)}
        >
          {Object.entries(scopes).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      {stats?.n ? (
        <>
          <p>
            {scope === "year"
              ? year
              : scope === "without"
                ? "Sans " + year
                : scope === "region"
                  ? region + " · 2022–2025"
                  : "2022–2025"}{" "}
            · {number(stats.n)} cas comparable{stats.n > 1 ? "s" : ""} ·{" "}
            {stats.positives} baisse
            {stats.positives > 1 ? "s" : ""} observée
            {stats.positives > 1 ? "s" : ""}.
          </p>
          <table aria-label="Prévisions sur les mêmes récoltes">
            <thead>
              <tr>
                <th>Modèle</th>
                <th>Brier</th>
                <th>Baisses repérées</th>
                <th>Fausses alertes</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(methods) as Method[]).map((key) => {
                const model = stats.methods[key];
                return (
                  <tr key={key} data-model={key}>
                    <th scope="row">{methods[key]}</th>
                    <td>{brier(model.brier)}</td>
                    <td>
                      {stats.positives
                        ? model.tp + " / " + stats.positives
                        : "—"}
                    </td>
                    <td>{model.fp}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {gain != null && (
            <div className="fdGain" data-direction={Math.sign(gain)}>
              <b>Gain de Brier · {changeLabel(gain)}</b>
              <span>
                {gain === 0
                  ? "Les deux scores sont identiques."
                  : gain > 0
                    ? "Les parcelles donnent ici une erreur plus faible que la zone entière."
                    : "La zone entière donne ici une erreur plus faible que les parcelles."}
              </span>
            </div>
          )}
          <p>
            {scope === "all" &&
              declines.length > 1 &&
              detected.length === 1 && (
                <strong>
                  Le modèle sur parcelles a repéré des baisses uniquement en{" "}
                  {detected[0][0]}, sur {declines.length} campagnes avec des
                  baisses.{" "}
                </strong>
              )}
            {stats.positives === 0 &&
              "Aucune baisse réelle dans cet échantillon. La capacité de détection reste inconnue. "}
            Le score de Brier mesure l’erreur des probabilités. Plus il est bas,
            mieux c’est. La fréquence historique obtient{" "}
            {brier(stats.frequency_brier)}. Le seuil d’alerte est de 50 %.
          </p>
        </>
      ) : (
        <p className="fdMuted" role="status">
          Aucune récolte comparable sur ce périmètre à cette date.
        </p>
      )}
    </section>
  );
}

function Study({
  data,
  token,
  code,
  picked,
  choose,
  select,
  changeCrop,
}: PilotProps & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const [index, setIndex] = useState<Index>(() =>
    params.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const [month, changeMonth] = useState(() => Number(params.get("month")) || 5);
  const [half, chooseHalf] = useState(() => Number(params.get("half")));
  const [fallback] = useState(
    () =>
      data.sites.find((s) =>
        s.seasons.some(
          (y) =>
            y.year === picked &&
            y.months.some((m) => m.month === month && m.count),
        ),
      ) ?? data.sites[0],
  );
  const site = data.sites.find((s) => s.code === code) ?? fallback;
  const season =
    site?.seasons.find((s) => s.year === picked) ?? site?.seasons.at(-1);
  const reading =
    season?.months.find((m) => m.month === month) ?? season?.months[0];
  if (!site || !season || !reading)
    return <p className="csNotice">Aucune campagne pour cette culture.</p>;
  const shot =
    reading.shots.find((s) => s.half === half) ?? bestShot(reading.shots);
  const summary = data.summary.find((s) => s.month === reading.month + 2);
  function pick(m: number) {
    changeMonth(m);
    chooseHalf(0);
  }
  const href =
    "?" +
    new URLSearchParams({
      view: "parcelles",
      crop: data.crop,
      zone: site.code,
      year: String(season.year),
    });
  return (
    <>
      <PilotControls
        token={token}
        view="cultures"
        data={data}
        changeCrop={changeCrop}
        code={code}
        choose={(y) => {
          choose(y);
          chooseHalf(0);
        }}
        select={(c) => {
          select(c);
          chooseHalf(0);
        }}
        choices={Object.keys(crops) as Crop[]}
        years={data.years}
        year={season.year}
        site={{ department: site.code, name: site.name }}
        sites={data.sites.map((s) => ({ department: s.code, name: s.name }))}
      >
        <label>
          Mois observé
          <select
            aria-label="Mois observé"
            value={reading.month}
            onChange={(e) => pick(Number(e.target.value))}
          >
            {data.months.map((m) => (
              <option key={m} value={m}>
                {titleMonth(m)}
              </option>
            ))}
          </select>
        </label>
      </PilotControls>
      <div className="fdBody">
        <div className="fdViewer">
          <div className="atLine fdHead">
            <h3>
              <Satellite /> {site.name} · {titleMonth(reading.month)}{" "}
              {season.year}
            </h3>
            <div
              className="atSwitch"
              role="group"
              aria-label="Indice satellite"
            >
              {(["ndvi", "ndmi"] as const).map((i) => (
                <button
                  key={i}
                  aria-pressed={i === index}
                  onClick={() => setIndex(i)}
                >
                  {i.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
          <Images
            {...{ token, data, site, season, reading, shot, index }}
            choose={chooseHalf}
          />
          <Timeline
            season={season}
            month={reading.month}
            index={index}
            pick={pick}
          />
          <div className="fdCaption">
            <span>Sentinel-2 · 2,56 km de côté</span>
            <a href={href} target="_blank" rel="noreferrer">
              Contours RPG <ArrowUpRight />
            </a>
          </div>
        </div>
        <div className="fdResults">
          <Risk site={site} year={season.year} crop={data.crop} m={reading} />
          {summary && (
            <Comparison
              site={site}
              year={season.year}
              summary={summary}
              region={data.regions[site.region]}
            />
          )}
          <section className="fdNotes">
            <h3>Méthode et limites</h3>
            <p>
              {data.note} Les zones pilotes ne représentent pas tout leur
              département. Les cultures du registre parcellaire graphique sont
              connues rétrospectivement.
            </p>
            <details>
              <summary>Images, indices et prévisions</summary>
              <p>
                La même scène Sentinel-2 est lue sur la zone entière puis sur
                les parcelles de la culture. Une mesure requiert au moins 25
                cellules exploitables de 20 m et 60 % de couverture sur chaque
                emprise. Le gris signale les cellules invalides, le fond clair
                l’extérieur des parcelles.
              </p>
              <p>
                Le NDVI mesure la végétation et le NDMI renseigne sur l’humidité
                du couvert. Les sélecteurs d’indice et de quinzaine changent la
                lecture des images. Le mois observé fixe l’échéance de la
                simulation deux mois plus tard.
              </p>
              <p>
                Les modèles utilisent la météo seule ou complétée par MODIS à
                l’échelle départementale ou Sentinel-2 à l’échelle du site. La
                région testée est exclue de l’apprentissage. Les données
                révisées et les dates de publication inconnues limitent cette
                simulation. En août, une alerte peut suivre la récolte.
              </p>
            </details>
            <small>
              Copernicus Sentinel modifié · 2018–2025 · RPG IGN / ASP
            </small>
          </section>
        </div>
      </div>
    </>
  );
}

export function Fields(props: PilotProps) {
  const { token, crop } = props;
  const [loaded, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(token, crop, ctrl.signal, {}, "fields")
      .then((d) => {
        if (!ctrl.signal.aborted) store(d);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt]);
  return (
    <div className="csWorkspace fdWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : loaded?.crop === crop ? (
        <Study key={loaded.version} {...props} data={loaded} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des images par culture…
        </div>
      )}
    </div>
  );
}
