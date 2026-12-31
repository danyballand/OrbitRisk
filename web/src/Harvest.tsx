import { useEffect, useMemo, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Info,
  Wheat,
  ArrowDownRight,
  ArrowUpRight,
} from "lucide-react";
import { api } from "./worldData";
import { HarvestMap } from "./HarvestMap";
import departments from "./harvestDepartments.json";
import {
  crops,
  indicators,
  exportHarvest,
  histories,
  members,
  number,
  percent,
  place,
  regions,
  type Crop,
  type Dataset,
  type Indicator,
  type Season,
} from "./harvestData";
import "./harvest.css";

const notes: Record<Crop, string> = {
  wine: "Total départemental des vins et moûts déclarés, toutes catégories confondues. La surface correspond aux vignes en production. Le total inclut les volumes non commercialisables à partir de 2012.",
  wheat: "Blé tendre d’hiver et de printemps, épeautre compris.",
  maize: "Maïs grain irrigué et non irrigué, hors semences et fourrage.",
  potato:
    "Pommes de terre de consommation, primeurs, nouvelles, de conservation ou de demi-saison. Les plants et la féculerie sont exclus.",
  carrot: "Carottes pour le marché du frais et pour l’industrie, hors jardins.",
};
const keys = Object.keys(indicators) as Indicator[];
function value(v: number | null, unit: string) {
  return v == null
    ? "—"
    : number(
        v,
        unit === "ha" && v < 10 ? 4 : unit.endsWith("/ha") || v < 100 ? 2 : 1,
      ) +
        " " +
        unit;
}
function Deviation({ delta }: { delta: number | null }) {
  if (delta == null) return null;
  return (
    <span
      className="hvChange"
      data-trend={delta > 0 ? "gain" : delta < 0 ? "loss" : "flat"}
    >
      {delta > 0 ? <ArrowUpRight /> : delta < 0 ? <ArrowDownRight /> : null}
      {percent(delta)}
    </span>
  );
}
function Chart({
  list,
  metric,
  unit,
  current,
  choose,
}: {
  list: Season[];
  metric: Indicator;
  unit: string;
  current: Season;
  choose: (year: number) => void;
}) {
  const [hover, inspect] = useState<number>();
  const row = list.find((r) => r.year === hover) ?? current;
  const peak = Math.max(...list.map((r) => r[metric] ?? 0), 0);
  return (
    <section className="hvTrend">
      <div className="atLine">
        <b>{indicators[metric]} par année</b>
        <span>
          {row.year} · {value(row[metric], unit)}
        </span>
      </div>
      <div className="hvBars" onMouseLeave={() => inspect(undefined)}>
        {list.map((r) => {
          const v = r[metric];
          const label =
            r.year + " · " + (v == null ? "Sans donnée" : value(v, unit));
          return (
            <button
              key={r.year}
              title={label}
              aria-label={label}
              aria-pressed={r.year === current.year}
              data-period={
                v == null
                  ? "missing"
                  : r.year >= current.year - 5 && r.year < current.year
                    ? "reference"
                    : "other"
              }
              onMouseEnter={() => inspect(r.year)}
              onFocus={() => inspect(r.year)}
              onBlur={() => inspect(undefined)}
              onClick={() => choose(r.year)}
            >
              {v == null ? (
                <span>–</span>
              ) : (
                <i style={{ height: peak ? (100 * v) / peak + "%" : 0 }} />
              )}
            </button>
          );
        })}
      </div>
      <div className="atLine">
        <small>{list[0].year}</small>
        <small>
          <i />
          Cinq années précédentes
        </small>
        <small>{list.at(-1)!.year}</small>
      </div>
    </section>
  );
}

function Details({
  size,
  data,
  list,
  metric,
  current,
  choose,
}: {
  size: number;
  data: Dataset;
  list: Season[];
  metric: Indicator;
  current: Season;
  choose: (year: number) => void;
}) {
  return (
    <details className="hvTable">
      <summary>Détail annuel · {list.length} ans</summary>
      <table>
        <thead>
          <tr>
            <th>Année</th>
            {size > 1 && <th>Dép.</th>}
            <th>ha</th>
            <th>{data.units.production}</th>
            <th>{data.units.yield_ha}</th>
            <th>Écart¹</th>
          </tr>
        </thead>
        <tbody>
          {[...list].reverse().map((r) => (
            <tr key={r.year} aria-current={r === current ? "true" : undefined}>
              <td>
                <button onClick={() => choose(r.year)}>{r.year}</button>
              </td>
              {size > 1 && (
                <td title={r.covered.join(", ")}>
                  {r.covered.length}/{size}
                </td>
              )}
              <td>{number(r.area, r.area != null && r.area < 10 ? 4 : 1)}</td>
              <td>{number(r.production, 1)}</td>
              <td>{number(r.yield_ha)}</td>
              <td>{percent(r.delta[metric])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <small>
        ¹ {indicators[metric]} par rapport à la moyenne des cinq années
        précédentes. Un tiret indique une valeur indisponible.
      </small>
    </details>
  );
}
function Sources({ data, current }: { data: Dataset; current: Season }) {
  const source = current.sources.length
    ? data.sources[current.sources[0]]
    : undefined;
  return (
    <details className="hvMethod">
      <summary>Sources et méthode</summary>
      <p>
        <a target="_blank" rel="noreferrer" href={data.url}>
          {data.publisher}
        </a>{" "}
        · {notes[data.crop]}
      </p>
      {source && (
        <p>
          <a target="_blank" rel="noreferrer" href={source.url}>
            Fichier source · {current.year} <ExternalLink />
          </a>
          {source.status === "final"
            ? " · chiffres définitifs ou consolidés"
            : ""}
          {source.published &&
            " · notice du " + source.published.split("-").reverse().join("/")}
        </p>
      )}
      <p>
        {data.crop === "wine"
          ? "Le rattachement à une exploitation peut différer du lieu des vignes. Le relevé groupé du Bas-Rhin et du Haut-Rhin en 2020 ne permet pas de les séparer."
          : "Surfaces développées en hectares. Les quintaux récoltés sont convertis en tonnes. Les années 2010 à 2019 ont été révisées selon le recensement de 2020."}{" "}
        Les chiffres sont rétrospectifs et peuvent inclure des révisions
        ultérieures.
      </p>
      <p>
        Le rendement se calcule en divisant la production par les hectares. Pour
        une région, les deux sommes portent sur les départements disposant des
        deux mesures. La comparaison exige un périmètre identique et cinq années
        précédentes complètes, avec une moyenne positive.
      </p>
      <p>
        Les couleurs des valeurs suivent la distribution de chaque année.
        Utilise la vue des écarts pour conserver les mêmes seuils dans le temps.
        Contours{" "}
        <a
          href="https://www.data.gouv.fr/datasets/contours-administratifs"
          target="_blank"
          rel="noreferrer"
        >
          Etalab 2025 · ODbL
        </a>
        . La carte donne des moyennes départementales. Les valeurs d’une
        parcelle ou d’un cépage peuvent être différentes.
      </p>
    </details>
  );
}
export function Harvest({ token }: { token: string }) {
  const params = new URLSearchParams(location.search);
  const requested = params.get("crop") ?? "";
  const initial = params.get("zone") ?? "";
  const [zone, select] = useState(place(initial) ? initial : "33");
  const [crop, switchCrop] = useState<Crop>(
    Object.hasOwn(crops, requested) ? (requested as Crop) : "wine",
  );
  const [metric, measure] = useState<Indicator>("yield_ha");
  const [year, choose] = useState<number>(Number(params.get("year")) || 2025);
  const [delta, show] = useState(params.get("mode") === "ecart");
  const [data, store] = useState<Dataset>();
  const [error, warn] = useState("");
  const [retry, reload] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Dataset>(token, "harvests?crop=" + crop, ctrl.signal, {}, "atlas")
      .then((result) => {
        if (!ctrl.signal.aborted) {
          if (!result.records.length)
            throw Error("Aucune campagne dans cette archive.");
          store(result);
        }
      })
      .catch((e: Error) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [crop, token, retry]);
  const history = useMemo(() => (data ? histories(data) : null), [data]);
  if (error)
    return (
      <div className="atWorkspace">
        <p role="alert">
          {error}{" "}
          <button onClick={() => reload((v) => v + 1)}>Réessayer</button>
        </p>
      </div>
    );
  if (!data || data.crop !== crop || !history)
    return (
      <div className="atWorkspace">
        <p role="status">Lecture des récoltes…</p>
      </div>
    );
  const { years, series } = history;
  const index = Math.max(
    0,
    Math.min(years.length - 1, Math.trunc(year) - years[0]),
  );
  const list = series[zone],
    current = list[index],
    y = current.year;
  const reference = current.reference[metric],
    change = current.delta[metric];
  const unit = data.units[metric];
  const values = Object.fromEntries(
    departments.map((d) => {
      const r = series[d.code][index];
      return [d.code, delta ? r.delta[metric] : r[metric]];
    }),
  );
  const size = members(zone).length,
    region = zone.startsWith("r");
  const active = Object.values(values).filter((v) => v != null).length;
  const department = departments.find((d) => d.code === zone);
  return (
    <div className="atWorkspace hvWorkspace">
      <div className="hvTop">
        <div>
          <h3>
            <Wheat />
            Récoltes observées
          </h3>
          <small>
            France métropolitaine · {years[0]}–{years.at(-1)}
          </small>
        </div>
        <label>
          Culture
          <select
            aria-label="Culture"
            value={crop}
            onChange={(e) => switchCrop(e.target.value as Crop)}
          >
            {Object.entries(crops).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          Indicateur
          <select
            aria-label="Indicateur de récolte"
            value={metric}
            onChange={(e) => measure(e.target.value as Indicator)}
          >
            {keys.map((k) => (
              <option key={k} value={k}>
                {indicators[k]} ({data.units[k]})
              </option>
            ))}
          </select>
        </label>
        <div className="atSwitch">
          <button aria-pressed={!delta} onClick={() => show(false)}>
            Valeurs
          </button>
          <button aria-pressed={delta} onClick={() => show(true)}>
            Écart à la moyenne
          </button>
        </div>
      </div>
      <div className="hvBody">
        <section className="hvLeft">
          <div className="hvMapTitle">
            <b>
              {indicators[metric]} · {y}
            </b>
            <span>
              {delta
                ? index < 5
                  ? "Historique insuffisant"
                  : "Écart à " + (y - 5) + "–" + (y - 1)
                : "Par département"}{" "}
              · {active} sur 96
            </span>
          </div>
          <div className="hvMap">
            <HarvestMap
              values={values}
              selected={zone}
              select={select}
              unit={delta ? "%" : unit}
              year={y}
              delta={delta}
            />
          </div>
          <div className="atPlayer hvPlayer">
            <button
              aria-label="Récolte précédente"
              disabled={index === 0}
              onClick={() => choose(y - 1)}
            >
              <ChevronLeft />
            </button>
            <div>
              <input
                aria-label="Année sur la carte"
                type="range"
                min={years[0]}
                max={years.at(-1)}
                value={y}
                onChange={(e) => choose(Number(e.target.value))}
              />
              <div className="atLine">
                <small>{years[0]}</small>
                <small>{years.at(-1)}</small>
              </div>
            </div>
            <button
              aria-label="Récolte suivante"
              disabled={index === years.length - 1}
              onClick={() => choose(y + 1)}
            >
              <ChevronRight />
            </button>
            <select
              aria-label="Année de récolte"
              value={y}
              onChange={(e) => choose(Number(e.target.value))}
            >
              {years.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </div>
        </section>
        <aside className="hvSide">
          <div className="atLine">
            <b>Territoire</b>
            {department && (
              <button
                className="hvRegion"
                onClick={() => select("r" + department.region)}
              >
                {department.regionName} ↗
              </button>
            )}
          </div>
          <select
            aria-label="Territoire agricole"
            value={zone}
            onChange={(e) => select(e.target.value)}
          >
            <optgroup label="Régions">
              {regions.map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </optgroup>
            <optgroup label="Départements">
              {departments.map((d) => (
                <option key={d.code} value={d.code}>
                  {d.name} ({d.code})
                </option>
              ))}
            </optgroup>
          </select>
          {region && (
            <small className="hvCover">
              {current.covered.length} départements sur {size} renseignés
              {current.covered.length !== size ? " · résultats partiels" : ""}
            </small>
          )}
          {year !== y && (
            <p role="status">
              Année {year} hors série. Affichage de {y}.
            </p>
          )}
          <div className="hvOverview">
            <div className="atLine">
              <b>
                {indicators[metric]} · {y}
              </b>
              <Deviation delta={change} />
            </div>
            <strong>{value(current[metric], unit)}</strong>
            <small>
              {reference != null
                ? "Moyenne " +
                  (y - 5) +
                  "–" +
                  (y - 1) +
                  " · " +
                  value(reference, unit) +
                  (reference === 0 ? " · écart non défini" : "")
                : current[metric] == null
                  ? current.area === 0 && metric === "yield_ha"
                    ? "Aucune surface cultivée déclarée."
                    : "Mesure indisponible pour cette campagne."
                  : "Comparaison impossible sans cinq années complètes à périmètre constant."}
            </small>
          </div>
          <div className="hvStats">
            {keys
              .filter((k) => k !== metric)
              .map((k) => (
                <button key={k} onClick={() => measure(k)}>
                  <span>{indicators[k]}</span>
                  <b>{value(current[k], data.units[k])}</b>
                  <Deviation delta={current.delta[k]} />
                </button>
              ))}
          </div>
          {delta && !active && (
            <p role="status">
              Aucun historique comparable pour {y}. Change d’année ou passe aux
              valeurs.
            </p>
          )}
          {current.area != null && current.area > 0 && current.area < 10 && (
            <p className="hvAlert">
              Moins de 10 ha déclarés. Le rendement peut être très sensible aux
              arrondis.
            </p>
          )}
          {region &&
            list.some((r) => r.covered.join() !== current.covered.join()) && (
              <p>
                La couverture varie selon les années. Consulte le détail annuel
                avant de comparer les valeurs.
              </p>
            )}
          <Chart
            list={list}
            metric={metric}
            unit={unit}
            current={current}
            choose={choose}
          />
          <div className="hvExports">
            <button
              className="atPrimary"
              onClick={() => exportHarvest(data, series, zone)}
            >
              <Download />
              CSV du territoire
            </button>
            <button onClick={() => exportHarvest(data, series)}>
              <Download />
              96 départements
            </button>
          </div>
          {department && (
            <a
              className="hvTraining"
              href={
                "?view=entrainement&crop=" +
                crop +
                "&zone=" +
                zone +
                "&year=" +
                y
              }
            >
              Préparer les données <ExternalLink size={14} />
            </a>
          )}
          <Details
            size={size}
            list={list}
            metric={metric}
            data={data}
            current={current}
            choose={choose}
          />
          <Sources data={data} current={current} />
          <div className="hvSource">
            <Info />
            <span>
              {data.publisher} · Observations historiques, sans prévision.
            </span>
          </div>
        </aside>
      </div>
    </div>
  );
}
