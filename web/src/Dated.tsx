import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  CalendarDays,
  Satellite,
  Thermometer,
} from "lucide-react";
import { api, dateLabel } from "./worldData";
import { crops, number, percent, place, type Crop } from "./harvestData";
import {
  PilotControls,
  PilotImage,
  PilotLegend,
  type PilotProps,
} from "./PilotControls";
import { type Index } from "./fieldsData";
import {
  methods,
  type Method,
  type Report,
  type Season,
  type Site,
  type Zone,
} from "./datedData";
import "./dated.css";

const signed = (v: number, precision = 3) =>
  v.toLocaleString("fr-FR", {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
    signDisplay: "exceptZero",
  });
const vigilance = (alert: boolean) => (alert ? "Alerte" : "Pas d’alerte");
const available = (date: string | null) =>
  date ? "Version du " + dateLabel(date) : "Disponibilité non vérifiée";

function offset({ dx, dy }: Zone) {
  if (!dx && !dy) return "Centre";
  const direction = dx
    ? dx > 0
      ? "à l’est"
      : "à l’ouest"
    : dy > 0
      ? "au nord"
      : "au sud";
  return number(Math.hypot(dx, dy) / 1000, 1) + " km " + direction;
}

function Signals({
  season,
  policy,
}: {
  season: Season;
  policy: Report["policy"];
}) {
  const { signal, weather, history, year } = season;
  const excluded = Array.from(
    { length: year - 2018 },
    (_, i) => 2018 + i,
  ).filter((y) => !history.includes(y));
  return (
    <section className="dtSignals">
      {signal ? (
        <>
          <table aria-label="Vigilance du territoire">
            <thead>
              <tr>
                <th>Observation</th>
                <th>Température</th>
                <th>NDVI</th>
                <th>NDMI</th>
                <th>Vigilance</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(methods) as Method[]).map((key) => {
                const indices = key === "hot" ? null : signal[key];
                const alert = indices?.alert ?? signal.hot;
                return (
                  <tr key={key} data-method={key}>
                    <th scope="row">{methods[key]}</th>
                    <td data-hit={signal.hot}>
                      {signed(signal.temp_delta, 2)} °C
                    </td>
                    {(["ndvi", "ndmi"] as const).map((index) => {
                      const delta = indices?.[`${index}_delta`];
                      return (
                        <td
                          key={index}
                          title={
                            indices
                              ? "Moyenne de mai · " + number(indices[index], 4)
                              : undefined
                          }
                          data-hit={delta != null && delta <= -policy.decline}
                        >
                          {delta != null ? signed(delta) : "—"}
                        </td>
                      );
                    })}
                    <td data-alert={alert}>
                      <b>{vigilance(alert)}</b>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      ) : (
        <p className="dtMissing" role="status">
          <b>Vigilance non calculée.</b> {season.reason}
        </p>
      )}
      <div className="dtCriteria">
        <span>Seuils d’alerte</span>
        <b>Température ≥ +{number(policy.hot_c)} °C</b>
        <b>NDVI ≤ −{number(policy.decline)}</b>
        <b>NDMI ≤ −{number(policy.decline)}</b>
      </div>
      <p>
        Écarts à la médiane des mois de mai retenus. Avec Sentinel-2, il faut
        atteindre au moins deux seuils. La météo seule utilise la température.
      </p>
      <div className="dtStation">
        <Thermometer aria-hidden="true" />
        <div>
          <span>
            Station{" "}
            <a
              href={weather.url}
              target="_blank"
              rel="noreferrer"
              title={"Météo-France · relevés SYNOP · " + weather.station}
            >
              {weather.station_name || weather.station} <ArrowUpRight />
            </a>
            {" · "}
            {number(weather.distance_km, 1)} km
            {" · "}
            {weather.temp_c == null
              ? "Température indisponible"
              : number(weather.temp_c, 2) + " °C en mai"}
          </span>
          <small>{available(weather.available)}</small>
        </div>
      </div>
      <p className="dtHistory">
        <b>Référence</b> {history.length ? history.join(", ") : "indisponible"}
        {" · "}
        <b>Années écartées</b>{" "}
        {excluded.length ? excluded.join(", ") : "aucune"}
      </p>
    </section>
  );
}

function Scenes({
  data,
  site,
  season,
  token,
  index,
  setIndex,
}: {
  data: Report;
  site: Site;
  season: Season;
  token: string;
  index: Index;
  setIndex: (v: Index) => void;
}) {
  const [half, pick] = useState(0);
  const { shots, year } = season;
  const shot =
    shots.find((s) => s.half === half) ??
    shots.find((s) => s.paired) ??
    shots.find((s) => s.visible) ??
    shots[0];
  return (
    <section className="dtScenes">
      <div className="atLine fdHead">
        <h3>
          <Satellite aria-hidden="true" />
          {site.name} · Mai {year}
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((k) => (
            <button
              key={k}
              aria-pressed={index === k}
              onClick={() => setIndex(k)}
            >
              {k.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <div className="fdDates" role="group" aria-label="Acquisition Sentinel-2">
        {shots.map((s) => (
          <button
            key={s.half}
            aria-pressed={s.half === shot.half}
            data-paired={s.paired}
            onClick={() => pick(s.half)}
          >
            <i aria-hidden="true" />
            <b>
              {s.date
                ? dateLabel(s.date).replace(/ \d{4}$/, "")
                : (s.half === 1 ? "1ʳᵉ" : "2ᵉ") + " quinzaine"}
            </b>
            <span>
              {s.paired ? "Retenue" : s.visible ? "Écartée" : "Indisponible"}
            </span>
          </button>
        ))}
      </div>
      {shot.visible ? (
        <>
          <div className="dtTriptych">
            {site.zones.map((zone, i) => {
              const label = "Zone " + (i + 1);
              const measure = shot.windows[i];
              const path = [
                "dated",
                data.crop,
                "image",
                site.code,
                year,
                shot.half,
                i,
                index + ".png",
              ].join("/");
              return (
                <figure key={i}>
                  <figcaption>
                    {label}
                    <b>{number(measure?.[index] ?? null, 3)}</b>
                  </figcaption>
                  <div className="fdImage">
                    <PilotImage
                      key={path}
                      path={path}
                      token={token}
                      alt={
                        index.toUpperCase() +
                        " · " +
                        label +
                        " · " +
                        site.name +
                        " · " +
                        dateLabel(shot.date!)
                      }
                    />
                  </div>
                  <small data-low={measure?.status !== "ok"}>
                    {measure?.coverage_pct != null
                      ? number(measure.coverage_pct, 1) + " % valides"
                      : "Sans mesure"}
                  </small>
                  <small
                    title={
                      number(zone.lat, 3) + "° · " + number(zone.lon, 3) + "°"
                    }
                  >
                    {offset(zone)}
                  </small>
                </figure>
              );
            })}
          </div>
          <PilotLegend colors={data.legends[index]} index={index} />
        </>
      ) : (
        <p className="dtMissing">Image indisponible au 1er juillet {year}.</p>
      )}
      {shot.reason && <p className="dtReason">{shot.reason}</p>}
      <div className="fdCaption">
        <span>{available(shot.available)}</span>
        {shot.visible && shot.url && (
          <a href={shot.url} target="_blank" rel="noreferrer">
            Scène Sentinel-2 <ArrowUpRight />
          </a>
        )}
      </div>
      <p>
        Chaque zone mesure 2,56 km de côté. Le premier calcul utilise la zone 1,
        le second la moyenne des trois zones à poids égaux.
      </p>
      <small>Copernicus Sentinel modifié · {year}</small>
    </section>
  );
}

function Prediction({ season, crop }: { season: Season; crop: Crop }) {
  const { model, model_reason } = season;
  return (
    <section className="dtForecast">
      <div className="atLine">
        <h3>Prévision pour la récolte</h3>
        <small>{crops[crop]}</small>
      </div>
      {model ? (
        <>
          <p>Probabilité estimée d’une baisse de rendement d’au moins 10 %.</p>
          <div className="dtProb">
            <span>
              Avec 1 zone <b>{number(100 * model.p_single, 1)} %</b>
            </span>
            <span>
              Avec 3 zones <b>{number(100 * model.p_multi, 1)} %</b>
            </span>
          </div>
          <p>
            Régression logistique sur {model.train_n} récoltes hors région,
            jusqu’en {model.last_year}. Fréquence des baisses dans cet
            échantillon · {number(100 * model.p_frequency, 1)} %.
          </p>
        </>
      ) : (
        <p className="dtMissing">
          <b>Aucune prévision chiffrée.</b> {model_reason}
        </p>
      )}
    </section>
  );
}

function Outcome({
  season,
  site,
  crop,
  choose,
}: {
  season: Season;
  site: Site;
  crop: Crop;
  choose: (year: number) => void;
}) {
  const { year, actual, change_pct, signal } = season;
  const href =
    "?" +
    new URLSearchParams({
      view: "recoltes",
      crop,
      year: String(year),
      zone: site.code,
    });
  return (
    <section className="dtOutcome">
      <div className="atLine">
        <h3>Après la récolte</h3>
        <a href={href}>
          Récoltes <ArrowUpRight />
        </a>
      </div>
      <div className="dtObserved" data-drop={actual === 1}>
        <div>
          <b>
            {crops[crop]} · {year}
          </b>
          <span>
            {actual == null
              ? "Récolte non vérifiable"
              : actual === 1
                ? "Baisse d’au moins 10 %"
                : "Pas de baisse de 10 % ou plus"}
          </span>
        </div>
        <strong>{percent(change_pct)}</strong>
      </div>
      <p>
        Rendement départemental comparé à la moyenne des cinq récoltes
        précédentes.
      </p>
      <div
        className="dtYears"
        role="group"
        aria-label="Écart de rendement par campagne"
      >
        {site.seasons.map((s) => (
          <button
            key={s.year}
            onClick={() => choose(s.year)}
            aria-pressed={year === s.year}
            data-drop={s.actual === 1}
          >
            {s.year}
            <b>{percent(s.change_pct)}</b>
          </button>
        ))}
      </div>
      {signal && actual != null && (
        <p className="dtVerdict">
          {signal.multi.alert
            ? actual
              ? "La règle à trois zones a repéré la baisse."
              : "La règle à trois zones a produit une fausse alerte."
            : actual
              ? "La règle à trois zones a manqué la baisse."
              : "Aucune alerte avec trois zones et aucune baisse d’au moins 10 %."}
        </p>
      )}
    </section>
  );
}

function Evaluation({ data, year }: { data: Report; year: number }) {
  const [annual, restrict] = useState(false);
  const stats = annual ? data.annual[year] : data.summary;
  return (
    <section className="dtComparison fdComparison">
      <div className="atLine">
        <h3>Bilan de vigilance</h3>
        <select
          aria-label="Périmètre du bilan"
          value={annual ? "year" : "all"}
          onChange={(e) => restrict(e.target.value === "year")}
        >
          <option value="all">
            {data.years[0]}–{data.years.at(-1)}
          </option>
          <option value="year">{year}</option>
        </select>
      </div>
      <p>
        {stats.eligible} cas avec un signal sur {stats.total} · {stats.n}{" "}
        vérifiable{stats.n !== 1 ? "s" : ""} pour cette culture ·{" "}
        {stats.positives} baisse
        {stats.positives !== 1 ? "s" : ""}.
      </p>
      {stats.n ? (
        <>
          <table aria-label="Détection des baisses sur les mêmes récoltes">
            <thead>
              <tr>
                <th>Observation</th>
                <th>Repérées</th>
                <th>Manquées</th>
                <th>Fausses alertes</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(methods) as Method[]).map((key) => {
                const { tp, fp, fn } = stats.methods[key];
                return (
                  <tr key={key} data-method={key}>
                    <th scope="row">{methods[key]}</th>
                    <td>
                      {stats.positives ? tp + " / " + stats.positives : "—"}
                    </td>
                    <td>{fn}</td>
                    <td>{fp}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            {stats.positives === 0 && "Aucune baisse dans cet échantillon. "}Les
            trois règles portent sur les mêmes récoltes vérifiables. Les cas
            sans signal sont écartés.
          </p>
        </>
      ) : (
        <p className="dtMissing">
          Aucune récolte comparable sur cette période.
        </p>
      )}
      {stats.model_n > 0 && (
        <p className="dtBrier">
          Sur {stats.model_n} prévision{stats.model_n === 1 ? "" : "s"} chiffrée
          {stats.model_n === 1 ? "" : "s"}, le score de Brier atteint{" "}
          <b>{number(stats.brier.single, 4)}</b> avec une zone,{" "}
          <b>{number(stats.brier.multi, 4)}</b> avec trois zones et{" "}
          <b>{number(stats.brier.frequency, 4)}</b> avec la fréquence
          historique. Plus il est bas, plus les probabilités sont précises.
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
  const [index, setIndex] = useState<Index>(() =>
    new URLSearchParams(location.search).get("index") === "ndmi"
      ? "ndmi"
      : "ndvi",
  );
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const season =
    site?.seasons.find((y) => y.year === picked) ?? site?.seasons.at(-1);
  if (!site || !season)
    return <p className="csNotice">Aucune campagne à cette date.</p>;
  const { year } = season;
  const locationFor = (s: Site) => ({ department: s.code, name: s.name });
  return (
    <>
      <PilotControls
        token={token}
        view="adate"
        data={data}
        changeCrop={(crop) => {
          select(site.code);
          changeCrop(crop);
        }}
        code={code}
        choose={choose}
        select={select}
        choices={Object.keys(crops) as Crop[]}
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
          <div className="atLine fdHead">
            <h3>
              <CalendarDays aria-hidden="true" />
              Au 1er juillet {year} · {place(site.code)}
            </h3>
            <b className="dtCutoff">Observations jusqu’au 31 mai</b>
          </div>
          <p>La vigilance est commune à toutes les cultures du territoire.</p>
          <Signals season={season} policy={data.policy} />
          <Scenes
            key={site.code + year}
            token={token}
            data={data}
            site={site}
            season={season}
            index={index}
            setIndex={setIndex}
          />
        </div>
        <div className="fdResults">
          <Prediction season={season} crop={data.crop} />
          <Outcome
            season={season}
            site={site}
            crop={data.crop}
            choose={choose}
          />
          <Evaluation data={data} year={year} />
          <section className="fdNotes">
            <details>
              <summary>Données retenues et versions écartées</summary>
              <p>
                Les trois zones doivent présenter au moins{" "}
                {number(data.policy.min_clear * 100)} % de cellules claires le
                même jour. Les dates retenues sont communes aux trois zones. Il
                faut au moins {data.policy.min_history} mois de mai antérieurs
                comparables pour calculer les écarts.
              </p>
              <p>
                Pour chaque acquisition, la date de version est la plus récente
                des dates du catalogue et des quatre bandes Sentinel-2. Les
                versions datées du 1er juillet ou après et celles sans date
                vérifiable sont exclues.
              </p>
              <p>
                La station Météo-France reste fixe depuis 2018. On compare la
                température moyenne de mai et les indices de végétation (NDVI)
                et d’humidité (NDMI) aux mêmes années de référence.
              </p>
              <p>
                Les déclarations de parcelles du registre parcellaire graphique
                sont exclues faute de preuve sur la version disponible à
                l’échéance. Le signal de territoire reste indépendant du
                rendement constaté.
              </p>
            </details>
          </section>
        </div>
      </div>
    </>
  );
}

export function Dated(props: PilotProps) {
  const { token, crop } = props;
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(token, crop, ctrl.signal, {}, "dated")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt]);
  return (
    <div className="csWorkspace dtWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report?.crop === crop ? (
        <Study key={report.version} {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Vérification des données disponibles…
        </div>
      )}
    </div>
  );
}
