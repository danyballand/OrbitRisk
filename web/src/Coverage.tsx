import { useEffect, useState } from "react";
import { ArrowUpRight, Download, Grape } from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { number, percent, place } from "./harvestData";
import { archive } from "./cropSceneData";
import { api } from "./worldData";
import type { Selection } from "./trainingData";
import {
  methods,
  scenarios,
  scopes,
  probability,
  type Report,
  type Scope,
  type Site,
  type Season,
  type Method,
  type WeatherMethod,
} from "./coverageData";
import "./coverage.css";

const layers = { risk: "Prévision", event: "Observation", error: "Erreur" };
const mapMethods = { frequency: methods.frequency, ...scenarios };
type Layer = keyof typeof layers;
type Props = Selection & { token: string };
const rates = (p: number | null) =>
  p == null ? "—" : number(p * 100, 1) + " %";

function mapValue(row: Season, method: WeatherMethod, layer: Layer) {
  if (layer === "event") return row.actual;
  const p = probability(row, method);
  if (p == null) return null;
  if (layer === "risk") return 100 * p;
  return row.actual == null ? null : 100 * (p - row.actual);
}

function choice<T extends string>(
  key: string,
  values: Record<T, string>,
  fallback: T,
): T {
  const search = new URLSearchParams(location.search);
  const candidate = search.get(key);
  return search.get("view") === "reseau" &&
    candidate &&
    Object.hasOwn(values, candidate)
    ? (candidate as T)
    : fallback;
}

function outcome(actual: Season["actual"], p: number | null) {
  if (actual == null) return "Écart indisponible";
  if (p == null) return actual ? "Baisse ≥ 10 %" : "Seuil non atteint";
  if (actual) return p >= 0.5 ? "Baisse repérée" : "Baisse manquée";
  return p >= 0.5 ? "Fausse alerte" : "Seuil non atteint";
}

type Case = { site: Site; row: Season; method: WeatherMethod };

function Timeline({
  site,
  row,
  method,
  choose,
}: Case & Pick<Selection, "choose">) {
  return (
    <div className="cvTimeline">
      <div className="atLine">
        <b>{site.name} · risque de baisse</b>
        <span>Seuil d’alerte à 50 %</span>
      </div>
      <div role="group" aria-label="Campagnes du département">
        {site.seasons.map((y) => {
          const p = probability(y, method);
          return (
            <button
              key={y.year}
              aria-pressed={row.year === y.year}
              onClick={() => choose(y.year)}
            >
              {y.year}
              <strong>{rates(p)}</strong>
              <span className="cvTrack" aria-hidden="true">
                {p != null && (
                  <i style={{ width: p * 100 + "%" }} data-alert={p >= 0.5} />
                )}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

function Reading({ site, row, method }: Case) {
  const fit = row.forecasts[method === "frequency" ? "full" : method];
  const p = probability(row, method);
  const links = "&crop=wine&zone=" + site.code + "&year=" + row.year;
  return (
    <section className="cvReading">
      <div className="atLine">
        <h3>
          {site.name} · {row.year}
        </h3>
        <span className="cvLinks">
          {site.pilot && row.year >= 2022 && (
            <a href={"?view=printemps" + links}>
              Printemps <ArrowUpRight />
            </a>
          )}
          <a href={"?view=recoltes" + links}>
            Récoltes <ArrowUpRight />
          </a>
        </span>
      </div>
      <div className="cvStats" aria-live="polite">
        <div data-alert={p != null && p >= 0.5}>
          <span>Risque au 1er juillet</span>
          <strong>{rates(p)}</strong>
          <span>
            {p == null ? "Sans prévision" : p >= 0.5 ? "Alerte" : "Sans alerte"}
          </span>
        </div>
        <div data-alert={row.actual === 1}>
          <span>Rendement observé</span>
          <strong>{percent(row.change_pct)}</strong>
          <span>{outcome(row.actual, p)}</span>
        </div>
      </div>
      {p == null ? (
        <p className="cvMissing">
          {row.reason ||
            fit.reason ||
            "Informations insuffisantes avant le 1er juillet."}
        </p>
      ) : (
        <p>
          Entraînement sur {number(fit.train_n)} récoltes jusqu’en{" "}
          {fit.last_year} · hors région {place("r" + site.region)}.
        </p>
      )}
      <p className="cvStation">
        Mars à mai · {site.station_name} à {number(site.distance_km, 1)} km
      </p>
      <dl>
        {(
          [
            ["Mai", row.temp_c, " °C"],
            ["Pluie", row.rain_mm, " mm"],
            ["Gel", row.frost_days, " j"],
            ["≥ 25 °C", row.hot_days, " j"],
            ["En série", row.hot_spell, " j"],
          ] as const
        ).map(([label, v, u]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{v == null ? "—" : number(v, 1) + u}</dd>
          </div>
        ))}
      </dl>
      <details>
        <summary>Données du département</summary>
        <p>
          Point de référence · {site.anchor}. Station SYNOP {site.station}, de
          mars à mai.{" "}
          {row.rain_coverage_pct != null &&
            "Pluie mesurée sur " +
              number(row.rain_coverage_pct) +
              " % des intervalles."}
        </p>
        <p>
          La température moyenne de mai est associée à la pluie du printemps, au
          nombre de jours de gel, aux jours atteignant 25 °C et à la plus longue
          série de jours chauds. Les relevés espacés de trois heures peuvent
          manquer certains extrêmes.
        </p>
        <p>
          {row.area_ha == null
            ? "Aucune surface viticole positive documentée entre " +
              (row.year - 6) +
              " et " +
              (row.year - 2) +
              "."
            : "Dernière surface viticole positive connue entre " +
              (row.year - 6) +
              " et " +
              (row.year - 2) +
              " · " +
              number(row.area_ha) +
              " ha en " +
              row.area_year +
              "."}{" "}
          Le rendement départemental par hectare est comparé à la moyenne des
          cinq récoltes antérieures.
        </p>
        {row.trajectory != null && (
          <p>
            Sur ce site pilote, la trajectoire de végétation et d’humidité avec
            météo donne un risque de {rates(row.trajectory)}. La combinaison
            avec le réseau élargi donne {rates(row.blend)}.
          </p>
        )}
      </details>
    </section>
  );
}

function Results({
  data,
  year,
  method,
}: {
  data: Report;
  year: number;
  method: WeatherMethod;
}) {
  const [scope, setScope] = useState<Scope>("national");
  const [period, setPeriod] = useState("all");
  const stats = (period === "all" ? data.summary : data.annual[year])[scope];
  const score = stats.methods[method];
  const detected = data.years.filter(
    (y) => data.annual[y][scope].methods[method].tp > 0,
  );
  const gain = score.gain_vs_frequency;
  const periodLabel = scope === "national" ? "2021–2025" : "2022–2025";
  const observed = Object.keys(methods) as Method[];
  return (
    <section className="cvResults">
      <div className="atLine">
        <h3>Bilan des modèles</h3>
        <div className="cvFilters">
          <select
            aria-label="Périmètre du bilan"
            value={scope}
            onChange={(e) => setScope(e.target.value as Scope)}
          >
            {Object.entries(scopes).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
          <select
            aria-label="Période du bilan"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          >
            <option value="all">{periodLabel}</option>
            <option value="year">{year}</option>
          </select>
        </div>
      </div>
      {stats.n === 0 ? (
        <p className="cvMissing" role="status">
          Aucune récolte vérifiable sur ce périmètre en {year}.{" "}
          {scope !== "national" && year === 2021
            ? "Les comparaisons du pilote commencent en 2022."
            : ""}
        </p>
      ) : (
        <>
          <p>
            {stats.predicted} prévisions sur {stats.total} cas · {stats.n}{" "}
            récoltes vérifiables en commun · {stats.positives} baisses.
          </p>
          <table>
            <thead>
              <tr>
                <th>Apprentissage</th>
                <th>Brier ↓</th>
                <th>Repérées</th>
                <th>Fausses alertes</th>
              </tr>
            </thead>
            <tbody>
              {observed.map((key) => {
                const s = stats.methods[key];
                return (
                  s && (
                    <tr
                      key={key}
                      data-method={key}
                      data-selected={method === key}
                    >
                      <th scope="row">{methods[key]}</th>
                      <td>{number(s.brier, 4)}</td>
                      <td>
                        {stats.positives ? s.tp + " / " + stats.positives : "—"}
                      </td>
                      <td>{s.fp}</td>
                    </tr>
                  )
                );
              })}
            </tbody>
          </table>
          {gain != null && (
            <div className="cvFinding" data-warning={score.fn > score.tp}>
              <strong>
                {methods[method]} ·{" "}
                {stats.positives === 0
                  ? "Aucune baisse à détecter."
                  : score.tp === 0
                    ? "Aucune des " + stats.positives + " baisses repérée."
                    : period === "all" && detected.length === 1
                      ? "Baisses repérées uniquement en " + detected[0] + "."
                      : score.fn +
                        " baisses manquées sur " +
                        stats.positives +
                        "."}
              </strong>
              {(score.tp > 1 || score.unverified_alerts > 0) && (
                <span>
                  {score.tp > 1 && (
                    <>
                      Les {score.tp} baisses repérées correspondent à{" "}
                      {score.tp_station_years}{" "}
                      {score.tp_station_years === 1 ? "couple" : "couples"}{" "}
                      station et année.{" "}
                    </>
                  )}
                  {score.unverified_alerts > 0 && (
                    <>
                      {score.unverified_alerts}{" "}
                      {score.unverified_alerts === 1 ? "alerte" : "alertes"}{" "}
                      sans récolte vérifiable.
                    </>
                  )}
                </span>
              )}
              {method === "frequency" ? (
                <span>
                  La référence mesure la part de baisses sur les 96 sites depuis
                  2014, hors région testée.
                </span>
              ) : (
                <span>
                  Gain de Brier face à la fréquence historique ·{" "}
                  {gain > 0 ? "+" : ""}
                  {number(gain, 4)}.
                </span>
              )}
              {method !== "frequency" && score.gain_range && (
                <span>
                  En retirant une campagne à la fois, il va de{" "}
                  {number(score.gain_range[0], 4)} à{" "}
                  {number(score.gain_range[1], 4)}.
                </span>
              )}
            </div>
          )}
          <p>
            Plus le score de Brier est faible, plus les probabilités sont
            proches des résultats observés.{" "}
            {scope === "satellite" &&
              "La combinaison fait la moyenne du risque du réseau élargi et de celui du modèle avec images."}
          </p>
        </>
      )}
      <details>
        <summary>Méthode et limites</summary>
        {score.station_brier != null && (
          <p>
            Les {stats.n} récoltes vérifiables se répartissent sur{" "}
            {stats.station_years} couples station et année. En donnant le même
            poids à chacun de ces couples, le score de Brier du modèle
            sélectionné vaut {number(score.station_brier, 4)}.
          </p>
        )}
        <p>
          Chaque modèle météo utilise les cinq mêmes variables, avec 30 ou 96
          sites et deux dates de début. La région testée est exclue et les
          données d’apprentissage s’arrêtent au plus tard deux ans avant la
          campagne. La fréquence historique correspond aux baisses dans
          l’apprentissage sur 96 sites depuis 2014.
        </p>
        <p>
          Pour « stations exclues », on écarte aussi toutes les stations de la
          région testée du réseau de 96 sites depuis 2014. Les deux périmètres
          pilotes comparent les mêmes récoltes que dans Printemps, quand les
          données le permettent.
        </p>
        <p>
          Les prévisions utilisent les éditions datées avant le 1er juillet. Les
          points supplémentaires ont été choisis après coup sur les contours de
          2019. Une station peut être éloignée des vignes et représenter
          plusieurs départements. Cette étude historique sert à comparer les
          modèles.
        </p>
      </details>
    </section>
  );
}

function Study({
  data,
  token,
  code,
  picked,
  select,
  choose,
}: Props & { data: Report }) {
  const [method, setMethod] = useState<WeatherMethod>(() =>
    choice("method", mapMethods, "full"),
  );
  const [layer, setLayer] = useState<Layer>(() =>
    choice("layer", layers, "risk"),
  );
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const year = data.years.includes(picked) ? picked : data.years.at(-1)!;
  const row = site.seasons.find((y) => y.year === year)!;
  // Make a selected map shareable and keep the original training URL on tab exit.
  useEffect(() => {
    const previous = location.href;
    const search = new URLSearchParams({
      view: "reseau",
      crop: "wine",
      zone: site.code,
      year: String(year),
    });
    if (method !== "full") search.set("method", method);
    if (layer !== "risk") search.set("layer", layer);
    history.replaceState(history.state, "", "?" + search);
    return () => history.replaceState(history.state, "", previous);
  }, [site.code, year, method, layer]);
  const values = Object.fromEntries(
    data.sites.map((s) => [
      s.code,
      mapValue(
        s.seasons.find((y) => y.year === year)!,
        method,
        layer,
      ),
    ]),
  );
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "reseau");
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
          Modèle de la carte
          <select
            aria-label="Modèle de la carte"
            value={method}
            onChange={(e) => setMethod(e.target.value as WeatherMethod)}
          >
            {Object.entries(mapMethods).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Département
          <select
            aria-label="Département étudié"
            value={site.code}
            onChange={(e) => select(e.target.value)}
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
            value={year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {data.years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </label>
        <button className="atPrimary" disabled={busy} onClick={save}>
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {error && (
        <p role="alert" className="csNotice">
          {error}
        </p>
      )}
      {picked !== year && (
        <p className="csNotice">
          La campagne {picked} est hors de la période testée. Affichage de{" "}
          {year}.
        </p>
      )}
      <div className="cvBody">
        <div className="cvLeft">
          <div className="cvBar atLine">
            <h3>
              <Grape aria-hidden="true" /> Rendement de la vigne
            </h3>
            <div
              role="group"
              className="atSwitch"
              aria-label="Données de la carte"
            >
              {Object.entries(layers).map(([key, label]) => (
                <button
                  key={key}
                  aria-pressed={layer === key}
                  onClick={() => setLayer(key as Layer)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="cvMap">
            <HarvestMap
              values={values}
              selected={site.code}
              select={select}
              unit="pts"
              year={year}
              delta={false}
              mode={layer}
            />
          </div>
          <Timeline site={site} row={row} method={method} choose={choose} />
        </div>
        <div className="cvRight">
          <Reading site={site} row={row} method={method} />
          <Results data={data} year={year} method={method} />
        </div>
      </div>
    </>
  );
}

export function Coverage(props: Props) {
  const { token } = props;
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(token, "wine", ctrl.signal, {}, "coverage")
      .then((d) => {
        if (!ctrl.signal.aborted) store(d);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, attempt]);
  return (
    <div className="csWorkspace cvWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study data={report} {...props} />
      ) : (
        <div className="trLoading" role="status">
          Vérification des campagnes viticoles…
        </div>
      )}
    </div>
  );
}
