import { useEffect, useState } from "react";
import { ArrowUpRight, CloudSun, Satellite } from "lucide-react";
import { api, dateLabel } from "./worldData";
import { crops, number, place } from "./harvestData";
import {
  PilotControls,
  PilotImage,
  PilotLegend,
  PilotOutcome,
  type PilotProps,
} from "./PilotControls";
import { type Index } from "./fieldsData";
import { months } from "./trainingData";
import {
  cohorts,
  lists,
  models,
  type Cohort,
  type Month,
  type Report,
  type Season,
} from "./springData";
import "./spring.css";

const signed = (value: number, precision: number) =>
  value.toLocaleString("fr-FR", {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
    signDisplay: "exceptZero",
  });
const monthName = (m: number) =>
  months[m - 1][0].toUpperCase() + months[m - 1].slice(1);
const rate = (v: number | null | undefined) =>
  v == null ? "—" : number(v * 100, 1) + " %";
const measure = (v: number | null, unit: string, digits = 1) =>
  v == null ? "—" : number(v, digits) + " " + unit;

function Weather({ season, hot }: { season: Season; hot: number }) {
  return (
    <section className="sprWeather">
      <div className="atLine fdHead">
        <h3>
          <CloudSun aria-hidden="true" /> Météo du printemps {season.year}
        </h3>
        <span className="dtCutoff">Du 1er mars au 31 mai</span>
      </div>
      <p>
        Station {season.station_name} · {number(season.distance_km, 1)} km du
        site
      </p>
      <table aria-label="Météo de mars à mai">
        <thead>
          <tr>
            <th>Mois</th>
            <th>Temp. moyenne</th>
            <th>Pluie mesurée</th>
            <th>Jours de gel</th>
            <th>Jours chauds</th>
          </tr>
        </thead>
        <tbody>
          {season.months.map((m) => (
            <tr key={m.month}>
              <th scope="row">{monthName(m.month)}</th>
              <td>{measure(m.temp_c, "°C")}</td>
              <td>{measure(m.rain_mm, "mm")}</td>
              <td>{number(m.frost_days)}</td>
              <td>{number(m.hot_days)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2} scope="row">
              Cumul du printemps
            </th>
            <td>{measure(season.rain_mm, "mm")}</td>
            <td>{number(season.frost_days)}</td>
            <td>{number(season.hot_days)}</td>
          </tr>
        </tfoot>
      </table>
      <p>
        <b>Plus longue série de jours chauds</b> ·{" "}
        {season.hot_spell == null
          ? "indisponible"
          : number(season.hot_spell) +
            (season.hot_spell > 1 ? " jours" : " jour")}
        . Gel sous 0 °C et chaleur dès {number(hot)} °C sur les relevés toutes
        les trois heures.
      </p>
      <p className="sprSource">
        {season.rain_coverage_pct == null
          ? "Couverture de la pluie inconnue"
          : "Pluie · " +
            number(season.rain_coverage_pct, 2) +
            " % des intervalles"}
        {!season.rain_complete && " · Série incomplète, sans extrapolation"}
        {season.available && " · Version du " + dateLabel(season.available)}
      </p>
    </section>
  );
}

function Trend({ season, index }: { season: Season; index: Index }) {
  const values = season.months.map((m) => m[index]);
  if (values.every((v) => v == null))
    return (
      <p className="dtMissing">
        Aucune moyenne mensuelle exploitable au 1er juillet {season.year}.
      </p>
    );
  const observed = values.filter((v): v is number => v != null);
  const ceiling = Math.ceil(Math.max(0.1, ...observed) * 10) / 10;
  const floor = Math.floor(Math.min(0, ...observed) * 10) / 10;
  const height = (value: number) =>
    25 + ((ceiling - value) / (ceiling - floor)) * 55;
  const slope = season[`${index}_slope`];
  return (
    <>
      <div
        className="sprTrend"
        role="img"
        aria-label={
          "Moyenne mensuelle " +
          index.toUpperCase() +
          " · " +
          season.months
            .map(
              (m) =>
                monthName(m.month) +
                " " +
                (m[index] == null ? "indisponible" : number(m[index], 3)),
            )
            .join(", ")
        }
      >
        <svg viewBox="0 0 300 90" preserveAspectRatio="none" aria-hidden="true">
          {[ceiling, floor].map((level) => (
            <line
              key={level}
              className="sprGrid"
              x1={0}
              x2={300}
              y1={height(level)}
              y2={height(level)}
            />
          ))}
          {values.map((v, i) => {
            const prev = values[i - 1];
            return (
              prev != null &&
              v != null && (
                <line
                  key={i}
                  x1={100 * i - 50}
                  x2={100 * i + 50}
                  y1={height(prev)}
                  y2={height(v)}
                />
              )
            );
          })}
        </svg>
        {values.map((v, i) => (
          <div
            key={i}
            className="sprDot"
            data-empty={v == null}
            style={{
              left: ((i + 0.5) * 100) / values.length + "%",
              top: v == null ? "55%" : height(v) + "px",
            }}
          >
            {number(v, 3)}
          </div>
        ))}
        <small style={{ top: height(ceiling) }}>{number(ceiling, 1)}</small>
        <small style={{ top: height(floor) }}>{number(floor, 1)}</small>
      </div>
      <div className="sprMeans">
        {season.months.map((m) => (
          <span key={m.month}>{monthName(m.month)}</span>
        ))}
      </div>
      <p className="sprSlope">
        {index === "ndvi" ? "Végétation" : "Humidité du couvert"} ·{" "}
        {slope == null
          ? "Pente non calculable"
          : signed(slope, 3) + " point d’indice par 30 jours"}
        .
      </p>
    </>
  );
}

function Scene({
  month,
  token,
  base,
  index,
}: {
  month: Month;
  token: string;
  base: string;
  index: Index;
}) {
  const [half, pick] = useState(0);
  const shot =
    month.shots.find((s) => s.half === half) ??
    month.shots.find((s) => s.usable) ??
    month.shots.find((s) => s.visible) ??
    month.shots[0];
  const label = monthName(month.month);
  if (!shot)
    return (
      <figure>
        <figcaption>{label}</figcaption>
        <div className="fdImage">Aucune image</div>
      </figure>
    );
  const path = [base, month.month, shot.half, index + ".png"].join("/");
  return (
    <figure>
      <select
        aria-label={"Image de " + label.toLowerCase()}
        value={shot.half}
        onChange={(e) => pick(Number(e.target.value))}
      >
        {month.shots.map((s) => (
          <option key={s.half} value={s.half}>
            {s.date
              ? dateLabel(s.date).replace(/ [0-9]{4}$/, "")
              : label + (s.half === 1 ? " · 1" : " · 2")}
          </option>
        ))}
      </select>
      <div className="fdImage">
        {shot.visible ? (
          <PilotImage
            key={path}
            path={path}
            token={token}
            alt={
              index.toUpperCase() +
              " · " +
              (shot.date ? dateLabel(shot.date) : label)
            }
          />
        ) : (
          <span>Indisponible au 1er juillet</span>
        )}
      </div>
      <figcaption data-usable={shot.usable}>
        <span>
          {shot.usable ? "Retenue" : shot.visible ? "Écartée" : "Indisponible"}
        </span>
        {shot.visible && <b>{number(shot[index], 3)}</b>}
      </figcaption>
      <small>{shot.reason ?? measure(shot.coverage_pct, "% valides")}</small>
      <small>
        {shot.available
          ? "Version du " + dateLabel(shot.available)
          : "Version inconnue"}
      </small>
      {shot.visible && shot.url && (
        <a
          target="_blank"
          rel="noreferrer"
          href={shot.url}
          aria-label={"Scène de " + label.toLowerCase()}
        >
          Scène <ArrowUpRight />
        </a>
      )}
    </figure>
  );
}

function SatelliteHistory({
  data,
  site,
  season,
  token,
}: {
  data: Report;
  site: Report["sites"][number];
  season: Season;
  token: string;
}) {
  const [index, show] = useState<Index>(() =>
    new URLSearchParams(location.search).get("index") === "ndmi"
      ? "ndmi"
      : "ndvi",
  );
  const base = ["spring", data.crop, "image", site.code, season.year].join("/");
  return (
    <section className="sprScenes">
      <div className="atLine fdHead">
        <h3>
          <Satellite aria-hidden="true" />
          Sentinel-2 · {site.name}
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((k) => (
            <button key={k} aria-pressed={index === k} onClick={() => show(k)}>
              {k.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <p>Moyennes mensuelles sur le même carré de 2,56 km de côté.</p>
      <Trend season={season} index={index} />
      <div className="dtTriptych">
        {season.months.map((month) => (
          <Scene
            key={base + "/" + month.month}
            base={base}
            token={token}
            index={index}
            month={month}
          />
        ))}
      </div>
      <PilotLegend colors={data.legends[index]} index={index} />
      <p className="sprSource">
        Changer l’image affiche une acquisition précise. Chaque moyenne conserve
        toutes les dates retenues du mois. Copernicus Sentinel modifié ·{" "}
        {season.year}.
      </p>
    </section>
  );
}

function Results({
  data,
  season,
  code,
}: {
  data: Report;
  season: Season;
  code: string;
}) {
  const [cohort, switchTo] = useState<Cohort>(() =>
    new URLSearchParams(location.search).get("cohort") === "weather"
      ? "weather"
      : "satellite",
  );
  const [annual, restrict] = useState(false);
  const forecast = season.forecasts[cohort];
  const stats = (annual ? data.annual[season.year] : data.summary)[cohort];
  const main = cohort === "weather" ? "weather" : "trajectory";
  const methods = stats.methods;
  const metric = methods[main];
  const gain = metric?.gain_vs_frequency;
  const range = metric?.gain_range;
  const p = forecast.probabilities;
  const declines = data.years.filter(
    (y) => data.annual[y][cohort].positives > 0,
  );
  const detected = declines.filter(
    (y) => data.annual[y][cohort].methods[main].tp > 0,
  );
  const period = annual
    ? String(season.year)
    : data.years[0] + "–" + data.years.at(-1);
  return (
    <section className="sprResults fdComparison">
      <h3>
        Prévision au 1er juillet {season.year} · {place(code)}
      </h3>
      <p>
        Risque d’une baisse de rendement d’au moins 10 % par rapport à la
        moyenne des cinq récoltes précédentes.
      </p>
      {data.crop !== "wine" ? (
        <p className="dtMissing">
          <b>Prévision disponible uniquement pour la vigne.</b>{" "}
          {forecast.reason ||
            "Les éditions historiques des autres cultures ne sont pas datées à temps pour l’apprentissage."}
        </p>
      ) : (
        <>
          <div
            className="atSwitch"
            role="group"
            aria-label="Famille de modèles"
          >
            {(Object.keys(cohorts) as Cohort[]).map((k) => (
              <button
                key={k}
                onClick={() => switchTo(k)}
                aria-pressed={cohort === k}
              >
                {cohorts[k]}
              </button>
            ))}
          </div>
          {p ? (
            <>
              <div className="dtProb">
                <span>
                  {models[main]}
                  <b>{rate(p[main])}</b>
                </span>
                <span>
                  {models.frequency}
                  <b>{rate(p.frequency)}</b>
                </span>
              </div>
              <p>
                Apprentissage sur {forecast.train_n} récoltes hors région,
                jusqu’en {forecast.last_year}.
              </p>
            </>
          ) : (
            <p className="dtMissing" role="status">
              <b>Sans prévision.</b> {forecast.reason}
            </p>
          )}
          <div className="atLine sprEvaluation">
            <h3>Bilan des modèles</h3>
            <select
              aria-label="Périmètre du bilan"
              value={annual ? "year" : "all"}
              onChange={(e) => restrict(e.target.value === "year")}
            >
              <option value="all">
                {data.years[0]}–{data.years.at(-1)}
              </option>
              <option value="year">{season.year}</option>
            </select>
          </div>
          <p>
            {stats.predicted} prévision{stats.predicted > 1 ? "s" : ""} sur{" "}
            {stats.total} cas · {stats.n} vérifiable{stats.n > 1 ? "s" : ""} ·{" "}
            {stats.positives} baisse{stats.positives > 1 ? "s" : ""}.
          </p>
          {stats.n || p ? (
            <table aria-label={"Prévisions locales et bilan sur " + period}>
              <thead>
                <tr>
                  <th>Modèle</th>
                  <th>Risque {season.year}</th>
                  <th>Brier</th>
                  <th>Repérées</th>
                  <th>Fausses alertes</th>
                </tr>
              </thead>
              <tbody>
                {lists[cohort].map((k) => {
                  const m = methods[k];
                  return (
                    <tr key={k} data-model={k} data-main={k === main}>
                      <th scope="row">{models[k]}</th>
                      <td>{rate(p?.[k])}</td>
                      <td>{number(m?.brier, 4)}</td>
                      <td>
                        {stats.positives && m
                          ? m.tp + " / " + stats.positives
                          : "—"}
                      </td>
                      <td>{stats.n && m ? m.fp : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          ) : (
            <p className="dtMissing">Aucun cas vérifiable sur cette période.</p>
          )}
          {gain != null && (
            <div className="fdGain" data-direction={Math.sign(gain)}>
              <b>
                {models[main]} · Gain de Brier {signed(gain, 4)}
              </b>
              <span>
                {gain > 0
                  ? "L’erreur est plus faible"
                  : gain < 0
                    ? "L’erreur est plus forte"
                    : "L’erreur est identique"}{" "}
                par rapport à la fréquence historique.
              </span>
              {!annual && range && (
                <span>
                  En retirant une campagne à la fois, le gain va de{" "}
                  {signed(range[0], 4)} à {signed(range[1], 4)}.
                </span>
              )}
              {!annual && declines.length > 1 && detected.length === 1 && (
                <strong>
                  Le modèle a repéré des baisses uniquement en {detected[0]},
                  sur {declines.length} campagnes avec des baisses.
                </strong>
              )}
              {stats.positives === 0 && (
                <strong>
                  Aucune baisse observée. La capacité de détection reste
                  inconnue.
                </strong>
              )}
              {stats.positives > 0 && metric.tp === 0 && (
                <strong>
                  Le modèle n’a repéré aucune des {stats.positives} baisses au
                  seuil de 50 %.
                </strong>
              )}
            </div>
          )}
          <p>
            Le risque concerne le département en {season.year}. Le bilan porte
            sur les mêmes récoltes de {period} pour chaque modèle de ce tableau.
            Plus le score de Brier est bas, mieux c’est. Seuil d’alerte de 50 %.
          </p>
          <p>
            {cohort === "weather"
              ? "Chaque modèle météo inclut la température de mai. La météo complète ajoute la pluie, le gel et la chaleur."
              : "La trajectoire ajoute les pentes des deux indices à la météo complète et aux indices de mai."}{" "}
            Les deux familles peuvent couvrir des récoltes différentes.
          </p>
        </>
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
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const season =
    site?.seasons.find((y) => y.year === picked) ?? site?.seasons.at(-1);
  if (!site || !season)
    return <p className="csNotice">Aucune campagne à cette date.</p>;
  const { year } = season;
  const locationFor = (s: typeof site) => ({
    department: s.code,
    name: s.name,
  });
  return (
    <>
      <PilotControls
        token={token}
        view="printemps"
        data={data}
        changeCrop={(crop) => {
          select(site.code);
          changeCrop(crop);
        }}
        code={code}
        choose={choose}
        select={select}
        choices={Object.keys(crops) as PilotProps["crop"][]}
        sites={data.sites.map(locationFor)}
        site={locationFor(site)}
        years={data.years}
        year={year}
      />
      {picked !== year && (
        <p className="csNotice">
          La campagne {picked} est hors de la période testée. Affichage de{" "}
          {year}.
        </p>
      )}
      <div className="fdWorkspace fdBody dtBody">
        <div className="fdViewer">
          <Weather season={season} hot={data.policy.hot_c} />
          <SatelliteHistory
            season={season}
            data={data}
            site={site}
            token={token}
          />
        </div>
        <div className="fdResults">
          <Results season={season} data={data} code={site.code} />
          <PilotOutcome
            season={season}
            site={site}
            choose={choose}
            crop={data.crop}
          />
          <section className="fdNotes">
            <details>
              <summary>Méthode et limites</summary>
              <p>
                Les séries utilisent les versions datées avant le 1er juillet.
                Un mois satellite sans image admissible reste vide. La pente
                prend en compte les dates moyennes des acquisitions de mai et
                d’au moins un autre mois au printemps.
              </p>
              <p>
                La pluie mesurée exige au moins 98 % des intervalles de chaque
                mois, du 1er mars à 0 h au 31 mai à 21 h UTC. Un jour chaud ou
                une série de jours chauds ne suffit pas à caractériser une
                canicule.
              </p>
              <p>
                Les observations concernent le territoire et la station météo.
                Elles ne décrivent pas uniquement les parcelles de la culture
                sélectionnée. L’évaluation rétrospective reste exploratoire.
              </p>
            </details>
          </section>
        </div>
      </div>
    </>
  );
}

export function Spring(props: PilotProps) {
  const { token, crop } = props;
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(token, crop, ctrl.signal, {}, "spring")
      .then((d) => {
        if (!ctrl.signal.aborted) store(d);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt]);
  return (
    <div className="csWorkspace dtWorkspace sprWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report?.crop === crop ? (
        <Study key={report.version} {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Vérification des données du printemps…
        </div>
      )}
    </div>
  );
}
