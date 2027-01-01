import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUpRight,
  CalendarDays,
  ChartNoAxesCombined,
  Download,
  Satellite,
  Snowflake,
} from "lucide-react";
import { archive } from "./cropSceneData";
import type { Index } from "./fieldsData";
import { number, percent } from "./harvestData";
import { months, type Selection } from "./trainingData";
import { api, dateLabel } from "./worldData";
import { rate } from "./wineCalendarData";
import {
  days,
  decode,
  delta,
  hasPairs,
  paint,
  paired,
  positionName,
  span,
  viewport,
  type Episode,
  type Pair,
  type Parcel,
  type Raster,
  type Report,
  type Season,
  type Site,
  type Stage,
  type Stop,
} from "./wineFrostData";
import "./wineFrost.css";

type Props = Selection & { token: string };
const stages = { before: "Avant", after: "Après", delta: "Variation" };
const indices = { ndvi: "NDVI", ndmi: "NDMI" };
const legendColor = (s: Stop[]) =>
  s
    .map(
      (p) =>
        p.color +
        " " +
        (100 * (p.value - s[0].value)) / (s.at(-1)!.value - s[0].value) +
        "%",
    )
    .join(", ");

function ImageGrid({
  raster,
  stage,
  stops,
  parcel,
  select,
  title,
}: {
  raster: Raster;
  stage: Stage;
  stops: Stop[];
  parcel?: Parcel;
  select: (label: number) => void;
  title: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const view = viewport(raster, parcel?.label);
  useEffect(() => {
    const c = ref.current?.getContext("2d");
    if (c) paint(c, raster, stops, stage, parcel?.label);
  }, [raster, stops, stage, parcel]);
  return (
    <canvas
      ref={ref}
      role="img"
      aria-label={title}
      width={view.size}
      height={view.size}
      onClick={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        const x = Math.floor(((e.clientX - box.left) * view.size) / box.width);
        const y = Math.floor(((e.clientY - box.top) * view.size) / box.height);
        if (x >= 0 && y >= 0 && x < view.size && y < view.size) {
          const label = raster.labels[(y + view.y) * raster.side + x + view.x];
          if (label) select(label);
        }
      }}
    />
  );
}

function Scale({ name, stops }: { name: string; stops: Stop[] }) {
  return (
    <div className="wfScale">
      <span>{name}</span>
      <b>{number(stops[0].value)}</b>
      <i
        style={{
          background: "linear-gradient(90deg, " + legendColor(stops) + ")",
        }}
      />
      <b>{number(stops.at(-1)!.value)}</b>
    </div>
  );
}

export function FrostComparison({
  data,
  pair,
  index,
  setIndex,
  parcel,
  choose,
  season,
  edition,
}: {
  data: Pick<Report, "side" | "legends">;
  pair: Pair;
  index: Index;
  setIndex: (i: Index) => void;
  parcel?: Parcel;
  choose: (id: string) => void;
  season: Pick<Season, "year" | "mask_year">;
  edition?: ReactNode;
}) {
  const raster = useMemo(
    () => decode(pair.grid, index, data.side),
    [pair, index, data.side],
  );
  const scope = parcel ?? pair;
  const values = scope[index];
  const caption =
    indices[index] +
    (index === "ndvi" ? " · Végétation" : " · Humidité de la végétation");
  return (
    <>
      <div className="atLine fdHead">
        <h3>
          <Satellite />
          Sentinel-2 · {caption}
        </h3>
        <div role="group" className="atSwitch" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((i) => (
            <button
              key={i}
              aria-pressed={i === index}
              onClick={() => setIndex(i)}
            >
              {indices[i]}
            </button>
          ))}
        </div>
      </div>
      <div className="wfImages">
        {(["before", "after", "delta"] as const).map((stage) => {
          const isDelta = stage === "delta";
          const label = isDelta ? "Après − avant" : days(pair[stage].date);
          const value = isDelta
            ? delta(values.delta)
            : number(values[stage], 3);
          return (
            <figure key={stage}>
              <figcaption>
                <span>
                  {stages[stage]}
                  <small>{label}</small>
                </span>
                <b data-loss={isDelta && values.delta < 0}>{value}</b>
              </figcaption>
              <ImageGrid
                {...{ raster, stage, parcel }}
                stops={data.legends[isDelta ? "delta" : index]}
                title={
                  indices[index] +
                  " · " +
                  stages[stage] +
                  " · " +
                  label +
                  " · " +
                  value
                }
                select={(n) => {
                  const found = pair.parcels.find((p) => p.label === n);
                  if (found) choose(found.id);
                }}
              />
            </figure>
          );
        })}
      </div>
      <div className="wfScales">
        <Scale name={indices[index]} stops={data.legends[index]} />
        <Scale name="Variation" stops={data.legends.delta} />
      </div>
      <div className="wfLegend">
        <span>Gris · non comparable</span>
        <span>Fond clair · hors vigne</span>
        <span>Cellules de 20 m</span>
      </div>
      <div className="wfSelection">
        <label>
          Parcelle de vigne · RPG {season.mask_year}
          <select
            aria-label="Parcelle de vigne"
            value={parcel?.id ?? ""}
            disabled={!pair.parcels.length}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">
              Fenêtre entière · {number(pair.matched, 0)} cellules
            </option>
            {pair.parcels.map((p) => (
              <option key={p.id} value={p.id}>
                N° {p.id} · {p.matched} cellules
              </option>
            ))}
          </select>
        </label>
        {parcel ? (
          <button className="wfReset" onClick={() => choose("")}>
            Vue entière
          </button>
        ) : (
          <span>
            {pair.parcels.length
              ? "Cliquez sur une parcelle admissible ou choisissez-la dans la liste pour agrandir les trois cartes."
              : "Aucune parcelle ne remplit les critères de couverture."}
          </span>
        )}
      </div>
      <div className="fdValues wfQuality">
        <div>
          <span>Cellules communes</span>
          <strong>
            {number(scope.matched, 0)} / {number(scope.pixels, 0)}
          </strong>
        </div>
        <div>
          <span>Couverture commune</span>
          <strong>{number(scope.coverage_pct, 1)} %</strong>
        </div>
        <div>
          <span>En baisse d’au moins 0,05</span>
          <strong>{number(values.declining_pct, 1)} %</strong>
        </div>
      </div>
      <p>
        {parcel
          ? "Parcelle n° " +
            parcel.id +
            " · les autres cellules sont estompées."
          : "Fenêtre de " +
            number((data.side * 20) / 1000, 2) +
            " km de côté · " +
            pair.parcels.length +
            " parcelles consultables."}{" "}
        Chaque moyenne utilise les mêmes cellules claires aux deux dates. La
        baisse de 0,05 est un repère descriptif.
      </p>
      {edition ?? (
        <div className="wfEdition" data-ready={pair.timely}>
          <b>
            {pair.timely
              ? "Éditions connues avant le 1er août " + season.year
              : "Édition trop tardive pour le 1er août " + season.year}
          </b>
          <span>
            Dernière donnée requise le {dateLabel(pair.available)}, hors date de
            publication du RPG.
          </span>
        </div>
      )}
      {pair.controls && (
        <details className="fdNotes fdComparison wfControls">
          <summary>
            {pair.controls?.length
              ? "Comparer la fenêtre aux années sans gel observé sur le même intervalle"
              : "Pas d’année témoin comparable"}
          </summary>
          {!!pair.controls?.length && (
            <table>
              <thead>
                <tr>
                  <th>Témoin</th>
                  <th>Cellules</th>
                  <th>Δ {season.year}</th>
                  <th>Δ témoin</th>
                  <th>Écart</th>
                </tr>
              </thead>
              <tbody>
                {pair.controls.map((c) => (
                  <tr key={c.year}>
                    <th>
                      {c.year}
                      <small>
                        {days(c.before)} – {days(c.after)}
                      </small>
                    </th>
                    <td>{number(c.matched, 0)}</td>
                    <td>{delta(c[index].event)}</td>
                    <td>{delta(c[index].reference)}</td>
                    <td>{delta(c[index].contrast)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p>
            Pour la fenêtre entière, on compare les variations de{" "}
            {indices[index]} à des dates proches (±7 jours) sur les mêmes
            cellules claires des quatre images. Au moins 25 cellules et 60 % des
            vignes de la fenêtre étudiée sont requises.
          </p>
          <p>
            L’écart est la variation de {season.year} moins celle de l’année
            témoin. Cette comparaison peut inclure des années ultérieures. Elle
            reste hors du modèle et ne permet pas d’attribuer une perte au gel.
          </p>
        </details>
      )}
      <details className="fdNotes wfSources">
        <summary>Voir les acquisitions et le découpage parcellaire</summary>
        {[pair.before, pair.after].map((s) => (
          <p key={s.scene_id}>
            <b>{dateLabel(s.date)}</b> · édition du {dateLabel(s.available)} ·{" "}
            {s.scene_id}
          </p>
        ))}
        <p>
          Les couleurs représentent les indices calculés à partir des bandes de
          Sentinel-2 L2A, arrondis au centième par cellule. Les moyennes portent
          sur au moins 25 cellules claires communes et 60 % des vignes de la
          fenêtre.
        </p>
        <p>
          Pour isoler une parcelle, les quatre pixels de 10 m de chaque cellule
          doivent appartenir à son intérieur. Il faut au moins cinq cellules
          communes et 60 % de couverture. Les identifiants sont propres au
          millésime RPG {season.mask_year}.
        </p>
      </details>
    </>
  );
}

function Episodes({
  season,
  current,
  change,
}: {
  season: Season;
  current?: Episode;
  change: (e: Episode) => void;
}) {
  if (!season.episodes.length) return null;
  return (
    <div className="fdTimeline">
      <div className="atLine fdHead">
        <h3>
          <Snowflake />
          Gel à la station · {season.year}
        </h3>
        <span>
          {season.frost_dates.length} jour
          {season.frost_dates.length > 1 ? "s" : ""} sous 0 °C
        </span>
      </div>
      <div
        className="fdMonths wfEpisodes"
        role="group"
        aria-label="Épisodes de gel à la station"
      >
        {season.episodes.map((e) => (
          <button
            key={e.start}
            onClick={() => change(e)}
            aria-pressed={e === current}
          >
            <strong>{span(e)}</strong>
            <small>
              {e.pairs.length
                ? e.pairs.length +
                  (e.pairs.length === 1 ? " fenêtre" : " fenêtres")
                : "Sans paire"}
            </small>
          </button>
        ))}
      </div>
      <p>
        Un épisode regroupe des jours consécutifs de mars à juin avec au moins
        un relevé négatif. Chaque paire d’images est recherchée dans les 21
        jours de part et d’autre, hors épisode.
      </p>
    </div>
  );
}

function Matrix({
  data,
  site,
  year,
  visit,
}: {
  data: Report;
  site: Site;
  year: number;
  visit: (s: Site, y: number) => void;
}) {
  const sum = data.summary;
  return (
    <section className="wfMatrix">
      <div className="atLine fdHead">
        <h3>
          <CalendarDays />
          Où voit-on le vignoble avant et après ?
        </h3>
      </div>
      <p>
        <b>
          {sum.matched_seasons} campagnes départementales sur {sum.seasons}
        </b>{" "}
        avec une paire, dont {sum.timely_seasons} avec une paire datée à temps.
        Choisissez une case pour explorer.
      </p>
      <div className="wfCells">
        <b>Site pilote</b>
        {data.years.map((y) => (
          <b key={y}>{String(y).slice(-2)}</b>
        ))}
        {data.sites.map((s) => (
          <div key={s.code} className="wfRow">
            <span title={s.name} data-code={s.code}>
              {s.code} · {s.name}
            </span>
            {s.seasons.map((c) => {
              const ready = hasPairs(c);
              const state = ready
                ? "Paire disponible"
                : c.episodes.length
                  ? "Gel sans paire"
                  : c.incomplete_months.length
                    ? "Météo partielle"
                    : "Sans épisode";
              const label = s.name + " " + c.year + " · " + state;
              return (
                <button
                  key={c.year}
                  aria-label={label}
                  title={label}
                  data-state={
                    ready
                      ? "pair"
                      : c.episodes.length
                        ? "frost"
                        : c.incomplete_months.length
                          ? "partial"
                          : "none"
                  }
                  aria-pressed={s === site && c.year === year}
                  onClick={() => visit(s, c.year)}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="wfLegend">
        <span data-state="pair">Paire disponible</span>
        <span data-state="frost">Gel sans paire</span>
        <span data-state="none">Sans épisode</span>
        {data.sites.some((s) =>
          s.seasons.some(
            (c) => c.incomplete_months.length && !c.episodes.length,
          ),
        ) && <span data-state="partial">Météo partielle</span>}
      </div>
      <details className="fdNotes">
        <summary>Détail des observations</summary>
        <p>
          Sur {sum.with_frost} campagnes avec gel en station,{" "}
          {sum.matched_episodes} des {sum.episodes} épisodes sont encadrés par
          des images exploitables. Une même paire peut encadrer plusieurs
          épisodes.
        </p>
        <p>
          Après dédoublonnage par fenêtre, {number(sum.pairs, 0)} paires
          d’images et {number(sum.parcels, 0)} observations de parcelle. Une
          même terre peut être observée plusieurs fois.
        </p>
      </details>
    </section>
  );
}

function Yield({ site, season }: { site: Site; season: Season }) {
  return (
    <section className="wfYield">
      <div className="atLine fdHead">
        <h3>
          <ChartNoAxesCombined />
          Rendement départemental · {season.year}
        </h3>
      </div>
      <div className="wfResult" data-loss={season.actual === 1}>
        <span>
          {site.name} ·{" "}
          {season.actual === 1
            ? "Baisse d’au moins 10 %"
            : season.actual === 0
              ? "Seuil de baisse non atteint"
              : "Résultat indisponible"}
        </span>
        <b>{percent(season.change_pct)}</b>
      </div>
      <p>
        Rendement par hectare comparé à la moyenne des cinq campagnes
        précédentes. Les images couvrent une partie du vignoble. Elles ne
        mesurent pas la récolte de la parcelle.
      </p>
      {season.year >= 2021 && (
        <a
          href={
            "?view=voisins&crop=wine&zone=" +
            site.code +
            "&year=" +
            season.year +
            "&month=8&panel=dated&model=frost"
          }
        >
          Comparer les départements voisins <ArrowUpRight />
        </a>
      )}
    </section>
  );
}

function Scores({ data, season }: { data: Report; season: Season }) {
  const [panel, setPanel] = useState<"dated" | "retrospective">("dated");
  const stats = data.summary[panel];
  const result = season.predictions[panel];
  return (
    <section className="fdComparison wfScores">
      <div className="atLine fdHead">
        <h3>Prévisions du 1er août</h3>
      </div>
      <div
        className="atSwitch"
        role="group"
        aria-label="Dates de disponibilité des images"
      >
        <button
          aria-pressed={panel === "dated"}
          onClick={() => setPanel("dated")}
        >
          Éditions à temps
        </button>
        <button
          aria-pressed={panel === "retrospective"}
          onClick={() => setPanel("retrospective")}
        >
          Avec éditions tardives
        </button>
      </div>
      <p>
        {panel === "dated"
          ? "Les éditions météo et satellite doivent être connues avant le 1er août."
          : "Essai rétrospectif incluant les éditions d’images publiées après la date simulée."}{" "}
        La date de publication du RPG est incertaine dans les deux cas.
      </p>
      <table>
        <thead>
          <tr>
            <th>Méthode</th>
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
          "Apprentissage sur " +
            result.train_n +
            " récoltes hors région, jusqu’en " +
            result.last_year +
            "."}
      </p>
      <p>
        <b>
          {stats.n} récolte{stats.n > 1 ? "s" : ""} vérifiable
          {stats.n > 1 ? "s" : ""} sur {stats.predicted} prévision
          {stats.predicted > 1 ? "s" : ""}
        </b>{" "}
        · {stats.positives} baisse{stats.positives > 1 ? "s" : ""}. Le score de
        Brier compare les probabilités aux résultats des mêmes campagnes. Une
        erreur proche de zéro est préférable.
      </p>
      <p>
        Le risque porte sur une baisse de rendement d’au moins 10 %. Les
        effectifs sont trop faibles pour conclure à un apport des images ou
        valider une alerte. La parcelle et l’épisode choisis ne changent pas les
        calculs.
      </p>
      <details className="fdNotes">
        <summary>Comment sont simulées les prévisions ?</summary>
        <p>
          La régression météo utilise le nombre de jours de gel de mars à avril,
          celui d’avril seul et la date du dernier gel sur ces deux mois. Le
          second modèle ajoute les variations du NDVI et du NDMI.
        </p>
        <p>
          Les récoltes d’apprentissage excluent la région cible et s’arrêtent
          deux ans avant chaque campagne testée. Il faut au moins dix cas, deux
          campagnes et des exemples avec et sans baisse.
        </p>
      </details>
    </section>
  );
}

function Study({
  data,
  code,
  select,
  picked,
  choose,
  token,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const direct = params.get("view") === "gel";
  const [index, setIndex] = useState<Index>(
    direct && params.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const [start, mark] = useState(direct ? params.get("episode") : null);
  const [position, setPosition] = useState(
    direct ? Number(params.get("position")) : 0,
  );
  const [parcelId, inspect] = useState(direct ? params.get("parcel") : null);
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const site =
    data.sites.find((s) => s.code === code) ??
    data.sites.find((s) => s.code === "33") ??
    data.sites[0];
  const season =
    site.seasons.find((s) => s.year === picked) ??
    site.seasons.find((s) => s.year === 2021) ??
    site.seasons[0];
  const episode =
    season.episodes.find((e) => e.start === start) ?? paired(season);
  const pair =
    episode?.pairs.find((p) => p.position === position) ??
    episode?.pairs.find((p) => !p.position) ??
    episode?.pairs[0];
  const parcel = pair?.parcels.find((p) => p.id === parcelId);
  const latest = [...site.seasons].reverse().find(hasPairs);
  const path =
    "?" +
    new URLSearchParams({
      view: "gel",
      crop: "wine",
      zone: site.code,
      year: String(season.year),
      month: "8",
      index,
      ...(episode ? { episode: episode.start } : {}),
      ...(pair ? { position: String(pair.position) } : {}),
      ...(parcel ? { parcel: parcel.id } : {}),
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  function change(e?: Episode) {
    mark(e?.start ?? null);
    setPosition(0);
    inspect(null);
  }
  function visit(s: Site, y: number) {
    select(s.code);
    choose(y);
    change();
  }
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "gel");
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
            value={site.code}
            onChange={(e) =>
              visit(
                data.sites.find((s) => s.code === e.target.value)!,
                season.year,
              )
            }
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
            onChange={(e) => visit(site, Number(e.target.value))}
          >
            {site.seasons.map((s) => (
              <option key={s.year} value={s.year}>
                {s.year}
                {hasPairs(s) ? " · images" : ""}
              </option>
            ))}
          </select>
        </label>
        <label>
          Épisode de gel
          <select
            aria-label="Épisode de gel"
            value={episode?.start ?? ""}
            disabled={!episode}
            onChange={(e) =>
              change(season.episodes.find((s) => s.start === e.target.value))
            }
          >
            {season.episodes.map((s) => (
              <option key={s.start} value={s.start}>
                {span(s)}
                {s.pairs.length ? "" : " · sans paire"}
              </option>
            ))}
            {!episode && <option value="">Aucun épisode observé</option>}
          </select>
        </label>
        <label>
          Fenêtre satellite
          <select
            aria-label="Fenêtre satellite"
            value={pair?.position ?? ""}
            disabled={!pair}
            onChange={(e) => {
              setPosition(Number(e.target.value));
              inspect(null);
            }}
          >
            {episode?.pairs.map((p) => (
              <option key={p.position} value={p.position}>
                {positionName(p.position)} · {number(p.coverage_pct, 1)} %
              </option>
            ))}
            {!pair && <option value="">Sans paire</option>}
          </select>
        </label>
        <button className="atPrimary" onClick={save} disabled={busy}>
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {error && (
        <p className="csNotice" role="alert">
          {error}
        </p>
      )}
      {(site.code !== code || picked !== season.year) && (
        <p className="csNotice">
          Sélection hors du périmètre pilote. Affichage de {site.name} en{" "}
          {season.year}.
        </p>
      )}
      <div className="wfStation">
        <span>
          <Snowflake />
          {site.station_name} ·{" "}
          {number(pair?.distance_km ?? site.distance_km, 1)} km{" "}
          {pair ? "de la fenêtre" : "du centre"}
        </span>
        <span>
          Le gel à la station ne prouve ni le gel sur la parcelle, ni la cause
          d’une variation de végétation.
        </span>
        <a
          href={
            "?" +
            new URLSearchParams({
              view: "stations",
              crop: "wine",
              zone: site.code,
              year: String(season.year),
              position: String(pair?.position ?? 0),
              index,
              ...(episode ? { variant: "dense", episode: episode.start } : {}),
            })
          }
        >
          Comparer les stations et les images <ArrowUpRight />
        </a>
      </div>
      <div className="fdWorkspace fdBody dtBody">
        <div className="fdViewer">
          {season.incomplete_months.length > 0 && (
            <p className="csNotice">
              Relevés météo incomplets en{" "}
              {season.incomplete_months.map((m) => months[m - 1]).join(", ")}.
              Seuls les mois suffisamment renseignés sont retenus.
            </p>
          )}
          {pair ? (
            <>
              <FrostComparison
                {...{ data, pair, index, setIndex, parcel, season }}
                choose={inspect}
              />
              <p>
                Gel entre les deux prises de vue ·{" "}
                <b>{pair.frost_dates.map(days).join(", ")}</b>. La croissance
                saisonnière et l’état du sol peuvent aussi modifier les indices.
              </p>
            </>
          ) : (
            <div className="wfMissing" role="status">
              <Satellite />
              <h3>
                {episode ? "Pas de paire exploitable" : "Aucun épisode retenu"}
              </h3>
              <p>
                {episode?.reason ??
                  season.reason ??
                  "Aucune comparaison possible pour cette sélection."}
              </p>
              <p>
                Les cases vertes du tableau indiquent les campagnes avec images
                comparables.
              </p>
              {!hasPairs(season) && latest && (
                <button
                  className="wfReset"
                  onClick={() => visit(site, latest.year)}
                >
                  Voir les images de {latest.year}
                </button>
              )}
              {episode && !episode.pairs.length && hasPairs(season) && (
                <button
                  onClick={() => change(paired(season))}
                  className="wfReset"
                >
                  Voir un épisode avec images
                </button>
              )}
            </div>
          )}
          <Episodes season={season} current={episode} change={change} />
        </div>
        <div className="fdResults">
          <Yield site={site} season={season} />
          <Matrix {...{ data, site, visit }} year={season.year} />
          <Scores {...{ data, season }} />
        </div>
      </div>
    </>
  );
}

export function WineFrost(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-frost")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace wfWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des épisodes de gel et des images Sentinel-2…
        </div>
      )}
    </div>
  );
}
