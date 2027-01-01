import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ChartNoAxesCombined,
  Download,
  Droplets,
  MapPin,
  Satellite,
} from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { PilotImage, PilotLegend } from "./PilotControls";
import { archive } from "./cropSceneData";
import type { Index } from "./fieldsData";
import { number, percent, place } from "./harvestData";
import { months, type Selection } from "./trainingData";
import { date, rate } from "./wineCalendarData";
import { points } from "./wineRisksData";
import { api, dateLabel } from "./worldData";
import {
  defaultMethod,
  gap,
  inPanel,
  layers,
  mapValue,
  methods,
  panels,
  scales,
  type Issue,
  type Layer,
  type Method,
  type Panel,
  type Report,
  type Result,
  type Scope,
  type Score,
  type Sentinel,
  type Site,
} from "./wineFusionData";
import "./wineFusion.css";

type Props = Selection & { token: string };

function History({
  site,
  year,
  month,
  panel,
  method,
  choose,
}: {
  site: Site;
  year: number;
  month: number;
  panel: Panel;
  method: Method;
  choose: (year: number) => void;
}) {
  const series = site.seasons.map((row) => ({
    year: row.year,
    delta: gap(
      row.issues.find((i) => i.horizon === month)!.panels[panel],
      method,
    ),
  }));
  const max = Math.max(0.01, ...series.map((s) => Math.abs(s.delta ?? 0)));
  return (
    <section className="fuHistory">
      <div className="wrHeading">
        <h3>
          <ChartNoAxesCombined /> {site.name} · écart au {date(month)}
        </h3>
        <span>{methods[method]}</span>
      </div>
      <div role="group" aria-label="Écart de risque par campagne">
        {series.map((s) => (
          <button
            key={s.year}
            onClick={() => choose(s.year)}
            aria-pressed={year === s.year}
            aria-label={
              s.year +
              " · " +
              (s.delta == null ? "Sans estimation" : points(s.delta))
            }
          >
            <b>{s.year}</b>
            <span className="fuBar">
              {s.delta != null && (
                <i
                  style={{ height: (Math.abs(s.delta) / max) * 50 + "%" }}
                  data-up={s.delta > 0}
                />
              )}
            </span>
            {points(s.delta)}
          </button>
        ))}
      </div>
    </section>
  );
}

function ScoresTable({
  data,
  panel,
  stats,
  month,
  year,
  scope,
  setScope,
  result,
  order,
  method,
  setMethod,
}: {
  data: Report;
  panel: Panel;
  stats: Score;
  month: number;
  year: number;
  scope: Scope;
  setScope: (s: Scope) => void;
  result: Result;
  order: Method[];
  method: Method;
  setMethod: (m: Method) => void;
}) {
  const base = stats.brier.multi,
    current = stats.brier[method];
  const years = data.years.filter((y) => data.annual[panel][y][month].n > 0);
  const checks = data.stability.filter(
    (s) =>
      s.panel === panel &&
      s.horizon === month &&
      s.model === method &&
      s.except_year != null &&
      s.n > 0 &&
      s.n < stats.n,
  );
  return (
    <section className="wrScores">
      <div className="wrHeading">
        <h3>Bilan au {date(month)}</h3>
        <select
          aria-label="Échantillon du bilan"
          value={scope}
          onChange={(e) => setScope(e.target.value as Scope)}
        >
          <option value="summary">2021 à 2025</option>
          <option value="annual">{year} uniquement</option>
          <option value="common">Quatre échéances</option>
        </select>
      </div>
      <p>
        {stats.issued} estimations · <b>{stats.n} récoltes vérifiables</b> dans{" "}
        {stats.departments} départements · {stats.positives} baisses.
      </p>
      {scope === "common" && (
        <p>
          Récoltes estimées aux quatre échéances de la campagne, de 2021 à 2025.
        </p>
      )}
      <table>
        <thead>
          <tr>
            <th>Modèle</th>
            <th>Risque local</th>
            <th>Brier</th>
            <th>Gain</th>
          </tr>
        </thead>
        <tbody>
          {order.map((m) => {
            const score = stats.brier[m];
            const gain =
              m !== "multi" && score != null && base != null
                ? base - score
                : null;
            return (
              <tr data-multi={method === m} key={m}>
                <th scope="row">
                  {m === "multi" ? (
                    methods[m]
                  ) : (
                    <button
                      aria-pressed={method === m}
                      onClick={() => setMethod(m)}
                    >
                      {methods[m]}
                    </button>
                  )}
                </th>
                <td>{rate(result.probabilities?.[m])}</td>
                <td>{number(score, 4)}</td>
                <td>
                  {gain != null && gain >= 0.00005 ? "+" : ""}
                  {number(gain, 4)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {stats.brier.frequency != null && (
        <p className="fuReference">
          Brier de la fréquence historique seule ·{" "}
          <b>{number(stats.brier.frequency, 4)}</b>. Ce repère utilise la
          fréquence des baisses dans l’apprentissage.
        </p>
      )}
      <p>
        {base != null && current != null ? (
          <>
            <b>
              {current < base
                ? "Erreur plus faible"
                : current > base
                  ? "Erreur plus élevée"
                  : "Même erreur"}{" "}
              avec les ajouts sélectionnés.
            </b>{" "}
            Un Brier plus bas donne un gain positif par rapport au multirisque.
          </>
        ) : (
          "Aucune récolte vérifiable dans ce bilan. Le score de Brier ne peut pas être calculé."
        )}{" "}
        Le bilan porte sur le réseau, le risque local sur la sélection.
      </p>
      {scope === "summary" && checks.length > 0 && (
        <p className="fuStability">
          Campagnes vérifiées · {years.join(", ")}. En retirant chaque campagne
          du bilan à tour de rôle, le gain est positif dans{" "}
          <b>
            {
              checks.filter(
                (s) => s.gain_vs_multi != null && s.gain_vs_multi > 0,
              ).length
            }{" "}
            cas sur {checks.length}
          </b>
          , sans réentraînement.
        </p>
      )}
      <details>
        <summary>Comment comparer les modèles ?</summary>
        <p>
          Chaque ligne ajoute des données au multirisque météo, réentraîné sur
          les mêmes récoltes pour cette comparaison. Sélectionnez une ligne pour
          voir son effet sur la carte. Changer le bilan conserve les estimations
          locales.
        </p>
        <p>
          Les trois comparaisons portent sur des échantillons différents. Les
          petites séries ne suffisent pas pour conclure à un gain durable. Les
          écarts ne prouvent aucun lien de cause à effet.
        </p>
      </details>
    </section>
  );
}

function Soil({ issue }: { issue: Issue }) {
  const { x, years } = issue.environment;
  const unit = (v: number | null | undefined, u = "", sign = false) =>
    v == null ? "—" : (sign && v > 0 ? "+" : "") + number(v, u ? 1 : 3) + u;
  return (
    <section className="fuSoil">
      <div className="wrHeading">
        <h3>
          <Droplets /> Sol et végétation
        </h3>
        <span>{months[issue.horizon - 3]} · rétrospectif</span>
      </div>
      <div className="fuMetrics">
        <div>
          <span>Eau du sol</span>
          <strong>{unit(x.soil_mm, " mm")}</strong>
          <small>Écart {unit(x.soil_anomaly, " mm", true)}</small>
        </div>
        <div>
          <span>Saturation racinaire</span>
          <strong>{unit(x.root_pct, " %")}</strong>
          <small>Écart {unit(x.root_anomaly, " pt", true)}</small>
        </div>
        <div>
          <span>NDVI MODIS</span>
          <strong>{unit(x.ndvi)}</strong>
          <small>Écart {unit(x.ndvi_anomaly, "", true)}</small>
        </div>
      </div>
      <p>
        Écart de croissance du NDVI depuis le mois précédent ·{" "}
        <b>{unit(x.growth_anomaly, "", true)}</b>. Les écarts sont calculés par
        rapport aux mêmes mois des cinq années précédentes, avec au moins trois
        années valides pour le NDVI.
      </p>
      <details>
        <summary>Origine des mesures</summary>
        <p>
          TerraClimate modélise le stock d’eau du département. NASA POWER estime
          la saturation du sol dans la zone racinaire en un point. Le NDVI de
          MODIS Aqua est estimé à partir des couleurs des images NASA GIBS sur
          l’ensemble de la végétation départementale.
        </p>
        <p>
          Années de référence du NDVI · {years.join(", ") || "aucune"}. La
          disponibilité de ces séries à l’échéance n’est pas garantie.
        </p>
      </details>
    </section>
  );
}

function Imagery({
  token,
  site,
  year,
  month,
  panel,
  sentinel,
  legends,
  index,
  setIndex,
}: {
  token: string;
  site: Site;
  year: number;
  month: number;
  panel: Panel;
  sentinel: Sentinel;
  legends: Report["legends"];
  index: Index;
  setIndex: (i: Index) => void;
}) {
  const { x, preview, dates, windows, mask_year } = sentinel;
  const path = [
    "wine-fusion/wine/image",
    site.code,
    year,
    month,
    panel,
    index + ".png",
  ].join("/");
  return (
    <section className="fuImagery">
      <div className="wrHeading">
        <h3>
          <Satellite /> Vignes · Sentinel-2
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((i) => (
            <button
              key={i}
              aria-pressed={index === i}
              onClick={() => setIndex(i)}
            >
              {i.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <div className="fuShot">
        <div className="fdImage">
          <PilotImage
            key={path}
            token={token}
            path={path}
            alt={
              index.toUpperCase() +
              " des vignes · " +
              site.name +
              " · " +
              dateLabel(preview.date)
            }
          />
        </div>
        <div>
          <b>
            {months[month - 3]} {year} · {windows}{" "}
            {windows > 1 ? "carrés" : "carré"} · {dates.length}{" "}
            {dates.length > 1 ? "dates" : "date"}
          </b>
          <p>
            Végétation (NDVI) <b>{number(x.s2_ndvi, 3)}</b>
            <br />
            Humidité du couvert (NDMI) <b>{number(x.s2_ndmi, 3)}</b>
          </p>
          <p>
            Extrait du {dateLabel(preview.date)} · {preview.valid_pixels}{" "}
            cellules de vigne exploitables ({number(preview.coverage_pct, 1)}{" "}
            %). {index.toUpperCase()} de cet extrait{" "}
            <b>{number(preview[index], 3)}</b>.
          </p>
        </div>
      </div>
      <PilotLegend index={index} colors={legends[index]} />
      <details>
        <summary>Images et dates de publication</summary>
        <p>
          Prises du mois · {dates.map(dateLabel).join(", ")}. Dernière édition
          retenue le {dateLabel(sentinel.available)}. L’extrait montre un carré
          de 2,56 km de côté. Le NDMI renseigne sur le couvert végétal. L’eau du
          sol est estimée séparément.
        </p>
        <p>
          Masque des vignes déclarées en {mask_year}. Sa date exacte de
          publication n’est pas garantie. Les carrés observés ne représentent
          qu’une partie du vignoble.
        </p>
        <p>
          Scène {preview.scene_id} · édition du {dateLabel(preview.available)}.
        </p>
      </details>
    </section>
  );
}

function Study({
  token,
  data,
  code,
  picked,
  choose,
  select,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const requested = params.get("panel") as Panel;
  const [panel, setPanel] = useState<Panel>(() =>
    Object.hasOwn(panels, requested) ? requested : "regional",
  );
  const order = (Object.keys(methods) as Method[]).filter((m) =>
    Object.hasOwn(data.models[panel], m),
  );
  const [method, setMethod] = useState<Method>(() => {
    const m = params.get("model") as Method;
    return m !== "multi" && order.includes(m) ? m : defaultMethod[panel];
  });
  const [layer, setLayer] = useState<Layer>(() =>
    Object.hasOwn(layers, params.get("layer") ?? "") &&
    inPanel(params.get("layer") as Layer, panel)
      ? (params.get("layer") as Layer)
      : "gap",
  );
  const [month, setMonth] = useState(() =>
    data.horizons.includes(Number(params.get("month")))
      ? Number(params.get("month"))
      : 8,
  );
  const [scope, setScope] = useState<Scope>(() =>
    ["common", "annual"].includes(params.get("scope") ?? "")
      ? (params.get("scope") as Scope)
      : "summary",
  );
  const [index, setIndex] = useState<Index>(() =>
    params.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const [busy, downloading] = useState(false),
    [error, warn] = useState("");
  const site =
    data.sites.find((s) => s.code === code) ??
    data.sites.find((s) => s.code === "33") ??
    data.sites[0];
  const row =
    site.seasons.find((s) => s.year === picked) ?? site.seasons.at(-1)!;
  const { year } = row;
  const issue = row.issues.find((i) => i.horizon === month)!;
  const result = issue.panels[panel];
  const stats = (
    scope === "annual" ? data.annual[panel][year] : data[scope][panel]
  )[month];
  const path =
    "?" +
    new URLSearchParams({
      view: "fusion",
      crop: "wine",
      zone: site.code,
      year: String(year),
      month: String(month),
      panel,
      model: method,
      layer,
      scope,
      ...(panel !== "regional" ? { index } : {}),
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "fusion");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  const pilotOnly =
    panel !== "regional" &&
    layer !== "event" &&
    (!Object.hasOwn(scales, layer) || layer.startsWith("s2_"));
  const roster = pilotOnly ? data.sites.filter((s) => s.vineyard) : data.sites;
  const mode =
    layer === "multi"
      ? "risk"
      : layer === "risk" || layer === "event" || layer === "gap"
        ? layer
        : undefined;
  const scale = mode ? null : scales[layer as keyof typeof scales];
  const values = Object.fromEntries(
    roster.map((s) => [
      s.code,
      mapValue(
        s.seasons.find((r) => r.year === year)!,
        month,
        panel,
        method,
        layer,
      ),
    ]),
  );
  const available = Object.values(values).filter((v) => v != null).length;
  const sample = result.probabilities
    ? undefined
    : [site, ...data.sites]
        .map((s) => ({
          site: s,
          season: s.seasons.find((y) =>
            y.issues.some(
              (i) => i.horizon === month && i.panels[panel].probabilities,
            ),
          ),
        }))
        .find((r) => r.season);
  const comparison =
    panel === "dated"
      ? "Éditions datées · 10 pilotes"
      : panel === "combined"
        ? "Rétrospectif · 10 pilotes"
        : "Rétrospectif · métropole";
  return (
    <>
      <div className="fuNav">
        <a
          href={`?view=multirisque&crop=wine&zone=${site.code}&year=${year}&month=${month}`}
        >
          <ArrowLeft /> Multirisque
        </a>
        <div className="atSwitch" role="group" aria-label="Sources à comparer">
          {(Object.keys(panels) as Panel[]).map((p) => (
            <button
              key={p}
              aria-pressed={p === panel}
              onClick={() => {
                if (panel !== p) {
                  setPanel(p);
                  setMethod(defaultMethod[p]);
                  if (!inPanel(layer, p)) setLayer("gap");
                }
              }}
            >
              {panels[p]}
            </button>
          ))}
        </div>
        <strong data-dated={panel === "dated"}>{comparison}</strong>
      </div>
      <div className="csControls">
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
                {panel !== "regional" && s.vineyard ? " · pilote" : ""}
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
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Échéance
          <select
            aria-label="Échéance étudiée"
            value={month}
            onChange={(e) => setMonth(Number(e.target.value))}
          >
            {data.horizons.map((m) => (
              <option key={m} value={m}>
                {date(m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Carte
          <select
            aria-label="Indicateur cartographié"
            value={layer}
            onChange={(e) => setLayer(e.target.value as Layer)}
          >
            {Object.entries(layers)
              .filter(([v]) => inPanel(v as Layer, panel))
              .map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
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
      {year !== picked && (
        <p className="csNotice">
          La campagne {picked} est hors période. Affichage de {year}.
        </p>
      )}
      <div className="wrBody">
        <div className="wrLeft">
          <div className="wrHeading wrMapHead">
            <h3>
              <MapPin />
              {layers[layer]}
              {scale && " · " + months[month - 3]}
            </h3>
            <span>
              {available} / {roster.length}{" "}
              {pilotOnly ? "pilotes" : "départements"}
            </span>
          </div>
          <div className="wrMap">
            <HarvestMap
              selected={site.code}
              select={select}
              year={year}
              values={values}
              mode={layer.endsWith("_anomaly") ? "anomaly" : mode}
              delta={false}
              unit={scale?.unit ?? "pt"}
              fixedCuts={scale?.cuts}
              abstention={
                pilotOnly
                  ? {
                      label: scale
                        ? "Pilote sans image"
                        : "Pilote sans estimation",
                      color: "#9d90be",
                    }
                  : undefined
              }
              ariaLabel={layers[layer] + " · " + year}
            />
          </div>
          <History {...{ site, year, month, panel, method, choose }} />
        </div>
        <div className="wrRight">
          <section className="fuLocal">
            <div className="wrHeading">
              <h3>
                {site.code} · {site.name}
              </h3>
              <span>
                Vigne · {date(month)} {year}
              </span>
            </div>
            <p>
              Risque d’une baisse de rendement d’au moins 10 % par rapport à la
              moyenne des cinq récoltes précédentes.
            </p>
            <div className="fuMetrics">
              <div>
                <span>Multirisque</span>
                <strong>{rate(result.probabilities?.multi)}</strong>
              </div>
              <div>
                <span>{methods[method]}</span>
                <strong>{rate(result.probabilities?.[method])}</strong>
              </div>
              <div>
                <span>Écart de risque</span>
                <strong>{points(gap(result, method))}</strong>
              </div>
            </div>
            {result.reason && (
              <p className="wrReason" role="status">
                {result.reason}
                {sample?.season && (
                  <button
                    onClick={() => {
                      select(sample.site.code);
                      choose(sample.season!.year);
                    }}
                  >
                    Voir {sample.site.name} en {sample.season.year}
                  </button>
                )}
              </p>
            )}
            <p>
              {row.actual == null ? (
                "Récolte non vérifiable."
              ) : (
                <>
                  Rendement observé · <b>{percent(row.change_pct)}</b>{" "}
                  {row.actual === 1 ? " · baisse d’au moins 10 %" : ""}
                </>
              )}
            </p>
            <p className="fuNote">
              {panel === "dated"
                ? "Seules les images publiées avant l’échéance sont retenues. Le calendrier a été reconstitué et la date de publication du masque des vignes reste incertaine."
                : panel === "combined"
                  ? "Séries reconstituées après coup, y compris les images supplémentaires ciblées autour des gels."
                  : "Les éditions historiques du sol et de MODIS ne sont pas garanties à l’échéance. Cette comparaison est rétrospective."}
            </p>
            <details>
              <summary>Météo et apprentissage</summary>
              <p>
                Station {site.station_name} à {number(site.distance_km, 1)} km
                du point de référence. Aléas de{" "}
                {month === 5 ? "mars" : "mars à " + months[month - 3]} · gel,
                sécheresse, chaleur et fortes pluies.
              </p>
              {result.probabilities && (
                <p>
                  {result.train_n} récoltes jusqu’en {result.last_year}, hors
                  région {place("r" + site.region)} et stations partagées.
                  L’apprentissage est identique pour tous les modèles de ce
                  bilan.
                </p>
              )}
            </details>
          </section>
          {panel !== "regional" && result.sentinel && (
            <Imagery
              {...{ token, site, year, month, panel, index, setIndex }}
              sentinel={result.sentinel}
              legends={data.legends}
            />
          )}
          <ScoresTable
            {...{
              data,
              panel,
              stats,
              month,
              year,
              scope,
              setScope,
              result,
              order,
              method,
              setMethod,
            }}
          />
          {panel !== "dated" && <Soil issue={issue} />}
        </div>
      </div>
    </>
  );
}

export function WineFusion(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-fusion")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace wrWorkspace fuWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error}
          <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des comparaisons météo et satellite…
        </div>
      )}
    </div>
  );
}
