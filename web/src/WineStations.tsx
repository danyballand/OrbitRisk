import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  Download,
  Layers,
  MapPin,
  Satellite,
  ThermometerSnowflake,
} from "lucide-react";
import { archive } from "./cropSceneData";
import type { Index } from "./fieldsData";
import { number, percent } from "./harvestData";
import { months, type Selection } from "./trainingData";
import { api } from "./worldData";
import { rate } from "./wineCalendarData";
import { FrostComparison } from "./WineFrost";
import {
  days,
  delta,
  positionName,
  type Pair,
  type Panel,
} from "./wineFrostData";
import { WineStationTimeline } from "./WineStationTimeline";
import {
  choices,
  enhanced,
  episodeStart,
  matchForDate,
  nearby,
  variant,
  variants,
  type Match,
  type Report,
  type Season,
  type Station,
  type Variant,
  type Vineyard,
} from "./wineStationsData";
import "./wineStations.css";

type Props = Selection & { token: string };
function useStationData<T>(path: string | undefined, token: string) {
  const [request, set] = useState<{ path: string; data?: T; error?: string }>();
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(token, path, controller.signal, {}, "wine-stations")
      .then((data) => {
        if (!controller.signal.aborted) set({ path, data });
      })
      .catch((e) => {
        if (!controller.signal.aborted) set({ path, error: e.message });
      });
    return () => controller.abort();
  }, [path, token, attempt]);
  const current = request?.path === path ? request : undefined;
  const message = current?.error ? (
    <div role="alert" className="csNotice">
      {current.error}{" "}
      <button
        onClick={() => {
          set(undefined);
          retry((n) => n + 1);
        }}
      >
        Réessayer
      </button>
    </div>
  ) : null;
  return { data: current?.data, message };
}

function Count({ station }: { station: Station }) {
  if (station.missing_months.length === 4) return <>Relevés incomplets</>;
  const n = station.frost_dates.length;
  return (
    <>
      {n} jour{n > 1 ? "s" : ""} de gel
      {station.missing_months.length ? "*" : ""}
    </>
  );
}

function Stations({
  site,
  year,
  selected,
  change,
  match,
  day,
}: {
  site: Vineyard;
  year: number;
  selected: Variant;
  change: (v: Variant, episode?: string) => void;
  match?: Match;
  day?: string | null;
}) {
  const full = enhanced(selected);
  const local = nearby(selected);
  const original = site.shots.filter((s) => !s.extra).length;
  return (
    <>
      <div className="atLine fdHead">
        <h3>
          <ThermometerSnowflake />
          Gel et minima quotidiens
        </h3>
        <span className="wsMinor">Mars – juin {year}</span>
      </div>
      <div role="group" aria-label="Station météo" className="wsChoices">
        {[site.synop, site.local].map((s, i) => (
          <button
            key={i}
            disabled={!s}
            onClick={() => change(variant(!!i, full))}
            aria-pressed={local === !!i}
          >
            <span>
              <b>{i ? "Proximité" : "SYNOP"}</b>{" "}
              {s && <strong>{number(s.distance_km, 1)} km</strong>}
            </span>
            {s ? (
              <>
                <span>{s.name}</span>
                <small>
                  <Count station={s} /> ·{" "}
                  {i ? "minimum journalier" : "toutes les 3 h"}
                </small>
              </>
            ) : (
              <span>Station indisponible</span>
            )}
          </button>
        ))}
      </div>
      <WineStationTimeline
        key={match?.id ?? selected}
        day={day}
        change={change}
        site={site}
        year={year}
        match={match}
        enriched={full}
      />
      <div className="atLine wsShots">
        <strong>Images par fenêtre</strong>
        <div role="group" aria-label="Série satellite" className="atSwitch">
          <button
            aria-pressed={!full}
            onClick={() => change(variant(local, false))}
          >
            Initiales · {original}
          </button>
          <button
            aria-pressed={full}
            onClick={() => change(variant(local, true))}
          >
            Enrichies · {site.shots.length}
          </button>
        </div>
      </div>
      {[site.synop, site.local].map(
        (s, i) =>
          s &&
          s.missing_months.length > 0 && (
            <p key={i}>
              * {i ? "Proximité" : "SYNOP"} · mois exclus du comptage du gel en
              raison de mesures incomplètes ·{" "}
              {s.missing_months.map((m) => months[m - 1]).join(", ")}.
            </p>
          ),
      )}
      <details className="fdNotes">
        <summary>Comment lire le calendrier et les distances ?</summary>
        <p>
          La courbe verte indique la température minimale de la station de
          proximité. Sélectionnez une date dans le graphique ou utilisez les
          flèches du clavier. Les bandes colorées signalent les jours de gel et
          les acquisitions satellite, y compris les images peu dégagées.
        </p>
        <p>
          SYNOP retient les relevés sous 0 °C toutes les trois heures par jour
          UTC. Météo-France fournit un minimum sur la journée climatologique. La
          fréquence et les horaires peuvent expliquer une différence, même à
          faible distance.
        </p>
        <p>
          Les distances sont mesurées depuis le centre de la fenêtre (
          {number(site.lat, 4)}°, {number(site.lon, 4)}°). Un gel en station ne
          prouve ni le gel sur les parcelles ni la cause d’une variation de
          végétation.
        </p>
        {[site.synop, site.local].map(
          (s, i) =>
            s && (
              <p key={i}>
                <b>
                  {s.name} · {s.id}
                </b>{" "}
                ·{" "}
                {s.frost_dates.map(days).join(", ") ||
                  "Aucun gel relevé sur les mois disponibles."}
              </p>
            ),
        )}
      </details>
    </>
  );
}

function Coverage({
  data,
  selected,
  site,
  change,
}: {
  data: Report;
  selected: Variant;
  site?: Vineyard;
  change: (v: Variant) => void;
}) {
  const summary = data.summary[selected];
  return (
    <section className="fdComparison wsCoverage">
      <div className="atLine fdHead">
        <h3>
          <Layers />
          Couverture des quatre variantes
        </h3>
      </div>
      <p>
        « Ici » désigne la fenêtre choisie. Les totaux couvrent dix départements
        de 2018 à 2025. Sélectionnez une ligne pour changer de sources.
      </p>
      <table>
        <thead>
          <tr>
            <th>Station · images</th>
            <th>Paires ici</th>
            <th>Paires au total</th>
            <th>Campagnes avec paire</th>
          </tr>
        </thead>
        <tbody>
          {choices.map((v) => {
            const row = data.summary[v];
            const available = site && (!nearby(v) || site.local);
            return (
              <tr key={v} data-model={v === selected ? "crop" : undefined}>
                <th>
                  <button
                    disabled={!available}
                    aria-pressed={v === selected}
                    onClick={() => change(v)}
                  >
                    {variants[v]}
                  </button>
                </th>
                <td>{available ? site.pairs[v].length : "—"}</td>
                <td>{number(row.pairs, 0)}</td>
                <td>
                  {row.matched_seasons} / {row.seasons}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        <b>{variants[selected]}</b> · {number(summary.shots, 0)} observations
        sur {summary.windows} fenêtres annuelles.{" "}
        {enhanced(selected) && (
          <>
            {summary.extra_pairs} paires utilisent au moins une prise
            ajoutée.{" "}
          </>
        )}
        {summary.timely_seasons == null
          ? "La date de diffusion des minima locaux reste inconnue."
          : summary.timely_seasons +
            " campagnes avec une paire disponible avant le 1er août."}
      </p>
      <details className="fdNotes">
        <summary>Distances, différences de gel et choix des paires</summary>
        <p>
          La distance médiane passe de{" "}
          {number(data.comparison.synop_median_km, 1)} km avec SYNOP à{" "}
          {number(data.comparison.local_median_km, 1)} km en proximité. Les
          dates de gel diffèrent dans {data.comparison.different} des{" "}
          {data.comparison.complete} fenêtres annuelles avec deux séries
          suffisamment renseignées. Certaines fenêtres partagent une station.
        </p>
        <p>
          Deux images Sentinel-2 encadrent strictement un épisode de gel à 21
          jours au plus de chaque côté. Les cellules claires communes couvrent
          au moins 60 % des vignes de la fenêtre, avec au moins 25 cellules.
        </p>
        <p>
          Les images ajoutées peuvent remplacer une paire plus ancienne par une
          paire plus proche du gel. Une paire utilisée pour plusieurs épisodes
          de la même fenêtre compte une seule fois.
        </p>
      </details>
    </section>
  );
}

function Forecasts({
  data,
  selected,
  season,
  name,
}: {
  data: Report;
  selected: Variant;
  season: Season;
  name: string;
}) {
  const [preference, set] = useState<Panel>("dated");
  const isLocal = nearby(selected);
  const panel = isLocal ? "retrospective" : preference;
  const stats = data.summary[selected][panel]!;
  const result = season.predictions[selected][panel]!;
  return (
    <section className="wfScores fdComparison wsForecast">
      <div className="atLine fdHead">
        <h3>
          <ChartNoAxesCombined />
          Rendement départemental · {season.year}
        </h3>
      </div>
      <div className="wfResult" data-loss={season.actual === 1}>
        <span>
          {name} ·{" "}
          {season.actual === 1
            ? "Baisse d’au moins 10 %"
            : season.actual === 0
              ? "Seuil de baisse non atteint"
              : "Rendement indisponible"}
        </span>
        <b>{percent(season.change_pct)}</b>
      </div>
      <p>
        Écart observé par hectare par rapport aux cinq campagnes précédentes.
        Cette mesure concerne le département entier.
      </p>
      <div className="atLine fdHead wsModel">
        <h3>Test au 1er août</h3>
        <b>{variants[selected]}</b>
      </div>
      <div
        role="group"
        className="atSwitch"
        aria-label="Date des données météo et satellite"
      >
        <button
          disabled={isLocal}
          aria-pressed={panel === "dated"}
          onClick={() => set("dated")}
        >
          Éditions à temps
        </button>
        <button
          aria-pressed={panel === "retrospective"}
          onClick={() => set("retrospective")}
        >
          Rétrospectif
        </button>
      </div>
      <p>
        {isLocal
          ? "Les minima locaux sont réservés au test rétrospectif. La date de publication de leur version historique n’est pas établie."
          : panel === "dated"
            ? "Les éditions météo et satellite devaient être disponibles avant le 1er août."
            : "Ce test accepte aussi des images publiées après le 1er août."}{" "}
        La date de diffusion du registre parcellaire reste incertaine.
      </p>
      <table>
        <thead>
          <tr>
            <th>Modèle</th>
            <th>Risque en {season.year}</th>
            <th>Brier 2021–2025</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>Météo</th>
            <td>{rate(result.weather)}</td>
            <td>{number(stats.brier_weather, 4)}</td>
          </tr>
          <tr>
            <th>Météo + images</th>
            <td>{rate(result.imagery)}</td>
            <td>{number(stats.brier_imagery, 4)}</td>
          </tr>
        </tbody>
      </table>
      <p className="wfPrediction">
        {result.reason ??
          "Modèle entraîné sur " +
            result.train_n +
            " récoltes hors région, jusqu’en " +
            result.last_year +
            "."}
      </p>
      <p>
        <b>
          {stats.n} récolte{stats.n > 1 ? "s" : ""} vérifiable
          {stats.n > 1 ? "s" : ""} · {stats.positives} baisse
          {stats.positives > 1 ? "s" : ""} d’au moins 10 %.
        </b>{" "}
        Ces effectifs ne suffisent pas à valider un gain prédictif.
      </p>
      <p>
        Un score de Brier proche de zéro indique une faible erreur. Seuls les
        deux modèles d’une même variante sont comparés sur les mêmes récoltes.
        Changer de parcelle ou de fenêtre ne modifie pas ce calcul
        départemental.
      </p>
    </section>
  );
}

function Edition({ match, year }: { match: Match; year: number }) {
  return (
    <div className="wfEdition" data-ready={match.timely === true}>
      <b>
        {match.timely === null
          ? "Station de proximité · rétrospectif uniquement"
          : match.timely
            ? "Éditions connues avant le 1er août " + year
            : "Édition trop tardive pour le 1er août " + year}
      </b>
      <span>
        {match.extra ? "Au moins une image ajoutée" : "Deux images initiales"} ·
        gel relevé le {match.frost_dates.map(days).join(", ")}.
      </span>
    </div>
  );
}
function Explore({
  data,
  token,
  code,
  select,
  picked,
  choose,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const [index, setIndex] = useState<Index>(
    params.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const [position, setPosition] = useState(Number(params.get("position")));
  const [preference, setVariant] = useState<Variant>(
    () => choices.find((v) => v === params.get("variant")) ?? "combined",
  );
  const [id, pick] = useState(params.get("pair"));
  const [day, mark] = useState(params.get("episode"));
  const [parcelId, inspect] = useState(params.get("parcel"));
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const department =
    data.sites.find((s) => s.code === code) ??
    data.sites.find((s) => s.code === "33") ??
    data.sites[0];
  const season =
    department.seasons.find((s) => s.year === picked) ??
    department.seasons.find((s) => s.year === 2021) ??
    department.seasons[0];
  const site =
    season.windows.find((w) => w.position === position) ?? season.windows[0];
  const selected =
    site && nearby(preference) && !site.local
      ? variant(false, enhanced(preference))
      : preference;
  const pairs = site?.pairs[selected] ?? [];
  const match =
    pairs.find((m) => m.id === id) ??
    (site && day ? matchForDate(site, selected, day) : undefined) ??
    pairs[0];
  const contrasts = site?.contrasts?.[
    nearby(selected) ? "local" : "synop"
  ].filter(
    (c) =>
      match &&
      (c.initial === match.id || c.enriched === match.id) &&
      c.initial !== c.enriched &&
      c.common != null &&
      c[index],
  );
  const { data: pair, message } = useStationData<Pair>(
    match ? "wine/pairs/" + encodeURIComponent(match.id) : undefined,
    token,
  );
  const parcel = pair?.parcels.find((p) => p.id === parcelId);
  const alternative = site && choices.find((v) => site.pairs[v].length);
  const different = department.seasons.find((s) =>
    s.windows.some((w) => w.pairs[selected].length),
  );
  const path =
    "?" +
    new URLSearchParams({
      view: "stations",
      crop: "wine",
      zone: department.code,
      year: String(season.year),
      ...(site ? { position: String(site.position) } : {}),
      variant: selected,
      index,
      ...(match ? { pair: match.id } : {}),
      ...(parcel ? { parcel: parcel.id } : {}),
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  function reset() {
    inspect(null);
    pick(null);
    mark(null);
  }
  function change(v: Variant, episode?: string) {
    const options = site?.pairs[v] ?? [];
    const wanted =
      episode ??
      (match && site ? episodeStart(site, selected, match) : undefined);
    const next =
      (site && wanted ? matchForDate(site, v, wanted) : undefined) ??
      options.find((p) => p.id === match?.id);
    setVariant(v);
    if (match?.id !== next?.id) inspect(null);
    pick(next?.id ?? null);
    mark(wanted ?? null);
  }
  function visit(year: number, position: number) {
    choose(year);
    setPosition(position);
    reset();
  }
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "stations");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  return (
    <>
      <div className="csControls">
        <label>
          Département
          <select
            aria-label="Département étudié"
            value={department.code}
            onChange={(e) => {
              select(e.target.value);
              visit(season.year, 0);
            }}
          >
            {data.sites.map((s) => (
              <option key={s.code} value={s.code}>
                {s.code} · {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={season.year}
            onChange={(e) => visit(Number(e.target.value), site?.position ?? 0)}
          >
            {department.seasons.map((s) => (
              <option key={s.year} value={s.year}>
                {s.year}
                {s.windows.some((w) => w.pairs[selected].length)
                  ? " · paire"
                  : ""}
              </option>
            ))}
          </select>
        </label>
        <label>
          Fenêtre satellite
          <select
            aria-label="Fenêtre satellite"
            disabled={!site}
            value={site?.position ?? ""}
            onChange={(e) => visit(season.year, Number(e.target.value))}
          >
            {season.windows.map((w) => (
              <option key={w.position} value={w.position}>
                {positionName(w.position)} · {w.pairs[selected].length} paire
                {w.pairs[selected].length > 1 ? "s" : ""}
              </option>
            ))}
            {!site && <option value="">Aucune fenêtre</option>}
          </select>
        </label>
        <label>
          Paire d’images
          <select
            aria-label="Paire d’images"
            value={match?.id ?? ""}
            disabled={!match}
            onChange={(e) => {
              pick(e.target.value);
              inspect(null);
              const target = pairs.find((m) => m.id === e.target.value);
              mark(
                target && site ? episodeStart(site, selected, target) : null,
              );
            }}
          >
            {pairs.map((m) => (
              <option key={m.id} value={m.id}>
                {days(m.before)} – {days(m.after)}
              </option>
            ))}
            {!match && <option value="">Sans paire</option>}
          </select>
        </label>
        <button className="atPrimary" onClick={save} disabled={busy}>
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {error && (
        <p role="alert" className="csNotice">
          {error}
        </p>
      )}
      {(code !== department.code || picked !== season.year) && (
        <p className="csNotice">
          Choix hors du périmètre pilote. Affichage de {department.name} en{" "}
          {season.year}.
        </p>
      )}
      <div className="wfStation">
        <span>
          <MapPin />
          Stations et images
        </span>
        <span>
          {nearby(selected)
            ? "Les minima de proximité servent uniquement à l’analyse rétrospective."
            : "Le gel relevé à la station ne prouve pas qu’il a gelé sur la parcelle."}
        </span>
        <a
          href={
            "?" +
            new URLSearchParams({
              view: "gel",
              crop: "wine",
              zone: department.code,
              year: String(season.year),
              month: "8",
              position: String(site?.position ?? 0),
              index,
              ...(match && site && !nearby(selected)
                ? { episode: episodeStart(site, selected, match) }
                : {}),
            })
          }
        >
          Retour aux épisodes de gel <ArrowUpRight />
        </a>
      </div>
      <div className="fdWorkspace fdBody dtBody">
        <div className="fdViewer">
          {site && (
            <Stations
              key={department.code + "-" + season.year + "-" + site.position}
              {...{ site, selected, change, match, day }}
              year={season.year}
            />
          )}
          {contrasts?.map((c) => (
            <p key={c.start} className="wsContrast">
              <b>Gel du {days(c.start)} · fenêtre entière</b> · Sur{" "}
              {number(c.common, 0)} cellules communes aux deux paires, la
              variation du {index.toUpperCase()} passe de{" "}
              {delta(c[index]!.initial)} avec les prises initiales à{" "}
              {delta(c[index]!.enriched)} avec la série enrichie.
            </p>
          ))}
          {match ? (
            (message ??
            (pair ? (
              <FrostComparison
                {...{ data, pair, index, setIndex, parcel, season }}
                choose={inspect}
                edition={<Edition match={match} year={season.year} />}
              />
            ) : (
              <div className="wfMissing" role="status">
                Chargement des cartes de la paire…
              </div>
            )))
          ) : (
            <div className="wfMissing" role="status">
              <Satellite />
              <h3>
                {site
                  ? "Pas de paire exploitable"
                  : "Aucune fenêtre disponible"}
              </h3>
              <p>
                {!site
                  ? "Aucune fenêtre viticole avec images pour cette campagne."
                  : !(nearby(selected) ? site.local : site.synop)?.frost_dates
                        .length
                    ? "Aucun gel relevé sur les mois disponibles pour cette station."
                    : "Aucune paire ne satisfait à la fois les critères de date et de couverture commune."}
              </p>
              {alternative ? (
                <button className="wfReset" onClick={() => change(alternative)}>
                  Voir les paires · {variants[alternative]}
                </button>
              ) : (
                different && (
                  <button
                    className="wfReset"
                    onClick={() =>
                      visit(
                        different.year,
                        different.windows.find((w) => w.pairs[selected].length)!
                          .position,
                      )
                    }
                  >
                    Voir une paire en {different.year}
                  </button>
                )
              )}
            </div>
          )}
        </div>
        <div className="fdResults">
          <Coverage {...{ data, selected, site, change }} />
          <Forecasts {...{ data, selected, season }} name={department.name} />
        </div>
      </div>
    </>
  );
}

export function WineStations(props: Props) {
  const { data, message } = useStationData<Report>("wine", props.token);
  return (
    <div className="csWorkspace dtWorkspace wfWorkspace wsWorkspace">
      {message ??
        (data ? (
          <Explore data={data} {...props} />
        ) : (
          <div role="status" className="trLoading">
            Chargement des stations et des observations Sentinel-2…
          </div>
        ))}
    </div>
  );
}
