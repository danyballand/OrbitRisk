import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  CloudSun,
  Droplets,
  MapPin,
  Orbit,
  Pause,
  Play,
  Thermometer,
} from "lucide-react";
import { ComparisonStudy } from "./ComparisonStudy";
import { HarvestMap } from "./HarvestMap";
import { PilotControls, type PilotProps } from "./PilotControls";
import { crops, number, percent, place } from "./harvestData";
import { rate } from "./wineCalendarData";
import { points } from "./wineRisksData";
import {
  anomalies,
  formatted,
  layers,
  models,
  reading,
  type Anomaly,
  type Layer,
  type Model,
  type Report,
  type Score,
  type Season,
  type Site,
} from "./cropComparisonData";
import "./cropComparison.css";

const keys = Object.keys(models) as Model[];
const icons = {
  rain_anomaly: CloudSun,
  temp_anomaly: Thermometer,
  ndvi_anomaly: Orbit,
  soil_anomaly: Droplets,
};
type Focus = { layer: Layer; model: Model; year: number; site: Site };
type Choose = (year: number) => void;

function Timeline({
  site,
  year,
  model,
  layer,
  choose,
  playing,
  toggle,
}: Focus & {
  choose: Choose;
  playing: boolean;
  toggle: () => void;
}) {
  const values = site.seasons.map((row) => reading(row, layer, model));
  const binary = layer === "event";
  const signed = !binary && layer !== "risk";
  const max = signed
    ? Math.max(0.001, ...values.map((v) => Math.abs(v ?? 0)))
    : binary
      ? 1
      : 100;
  const Icon = playing ? Pause : Play;
  return (
    <section className="fuHistory cpHistory">
      <div className="wrHeading">
        <h3>
          <ChartNoAxesCombined /> {site.name} ·{" "}
          {layer === "risk" ? models[model] : layers[layer]}
        </h3>
        <button onClick={toggle}>
          <Icon />
          {playing ? "Pause" : "Lire les années"}
        </button>
      </div>
      <div role="group" aria-label="Historique par campagne">
        {site.seasons.map((r, i) => {
          const v = values[i];
          return (
            <button
              key={r.year}
              aria-pressed={year === r.year}
              onClick={() => choose(r.year)}
              aria-label={
                r.year +
                " · " +
                (v == null ? "Sans donnée" : formatted(v, layer))
              }
            >
              <b>{r.year}</b>
              <span className="cpBar" data-signed={signed} data-layer={layer}>
                {v != null && (
                  <i
                    data-positive={v >= 0}
                    data-event={binary ? v : undefined}
                    style={{
                      height: binary
                        ? "100%"
                        : (Math.abs(v) / max) * (signed ? 50 : 100) + "%",
                    }}
                  />
                )}
              </span>
              {formatted(v, layer)}
            </button>
          );
        })}
      </div>
    </section>
  );
}

function Scores({
  stats,
  model,
  show,
}: {
  stats: Score;
  model: Model;
  show?: (model: Model) => void;
}) {
  const observed = stats.n ? stats.positives / stats.n : null;
  const max = Math.max(0.001, ...keys.map((k) => stats.brier[k] ?? 0));
  return (
    <>
      <p>
        <b>{stats.n} récoltes vérifiables</b> sur {stats.issued} estimations ·{" "}
        {stats.positives} baisses{" "}
        {observed != null && <b>({rate(observed)})</b>}
      </p>
      <table
        aria-label={
          show ? "Scores sur les mêmes récoltes" : "Scores du contrôle daté"
        }
      >
        <thead>
          <tr>
            <th>Modèle</th>
            <th>Brier ↓</th>
            <th>Risque moyen</th>
            <th>Écart</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const error = stats.brier[k];
            const mean = stats.mean[k];
            return (
              <tr key={k} data-multi={model === k}>
                <th scope="row">
                  {show ? (
                    <button aria-pressed={model === k} onClick={() => show(k)}>
                      {models[k]}
                    </button>
                  ) : (
                    models[k]
                  )}
                </th>
                <td>
                  <span className="wnScoreBar">
                    {error != null && (
                      <i style={{ width: (100 * error) / max + "%" }} />
                    )}
                  </span>
                  {number(error, 5)}
                </td>
                <td>{rate(mean)}</td>
                <td>
                  {mean == null || observed == null
                    ? "—"
                    : points(mean - observed)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        {stats.calibrated_n} cas recalibrés, dont {stats.signal_n} avec un
        signal local.
        {stats.calibrated_n < stats.n &&
          " Pour les " +
            (stats.n - stats.calibrated_n) +
            " autres vérifications, la ligne recalibrée reprend la fréquence historique."}
      </p>
    </>
  );
}

function Annual({
  data,
  model,
  year,
  choose,
}: {
  data: Report;
  model: Model;
  year: number;
  choose: Choose;
}) {
  return (
    <section className="cpAnnual">
      <div className="wrHeading">
        <h3>
          <ChartNoAxesCombined /> Tendance nationale
        </h3>
        <span>{models[model]}</span>
      </div>
      <div className="cpKey">
        <span>Risque moyen</span>
        <span>Part de baisses observées</span>
      </div>
      <div role="group" aria-label="Prévisions et observations annuelles">
        {data.years.map((y) => {
          const a = data.annual[y];
          const risk = a.mean[model];
          const seen = a.n ? a.positives / a.n : null;
          return (
            <button
              key={y}
              onClick={() => choose(y)}
              aria-pressed={y === year}
              aria-label={
                y +
                " · risque " +
                rate(risk) +
                " · baisses " +
                rate(seen) +
                " · " +
                a.n +
                " vérifications"
              }
            >
              <span className="cpPair">
                <i style={{ height: (risk ?? 0) * 100 + "%" }} />
                <i style={{ height: (seen ?? 0) * 100 + "%" }} />
              </span>
              <b>{y}</b>
              <span>{rate(risk)}</span>
              <span>{rate(seen)}</span>
            </button>
          );
        })}
      </div>
      <p>
        Sélectionne une année pour afficher son bilan. Le nombre de départements
        vérifiables varie selon la campagne.
      </p>
    </section>
  );
}

function Local({
  row,
  site,
  model,
}: {
  row: Season;
  site: Site;
  model: Model;
}) {
  const p = row.probabilities;
  const reference =
    model === "calibrated"
      ? "logistic"
      : model === "frequency"
        ? "weather"
        : "frequency";
  return (
    <section className="fuLocal cpLocal">
      <div className="wrHeading">
        <h3>
          {site.code} · {site.name} · 1er juillet {row.year}
        </h3>
        <span data-event={row.actual}>
          {row.actual == null
            ? "Non vérifiable"
            : row.actual
              ? "Baisse ≥ 10 %"
              : "Seuil non atteint"}
        </span>
      </div>
      <p>
        Risque de baisse du rendement par hectare d’au moins 10 % par rapport à
        la moyenne des cinq récoltes précédentes.
      </p>
      <div className="fuMetrics">
        <div>
          <span>{models[reference]}</span>
          <strong>{rate(p?.[reference])}</strong>
        </div>
        <div>
          <span>{models[model]}</span>
          <strong>{rate(p?.[model])}</strong>
        </div>
        <div>
          <span>Variation observée</span>
          <strong>{percent(row.change_pct)}</strong>
        </div>
      </div>
      {row.reason && <p className="wrReason">{row.reason}</p>}
      {p && model === "calibrated" && !row.calibrated && (
        <p className="wrReason">{row.calibration_reason}</p>
      )}
      {model === "calibrated" && row.calibration_weight === 0 && (
        <p className="cpDiscard">
          Correction de la fréquence seule, le modèle écarte le signal local.
        </p>
      )}
      <p className="fuNote">
        Simulation rétrospective · les données ont pu être révisées après le 1er
        juillet.
      </p>
      <details>
        <summary>Surfaces et apprentissage</summary>
        <p>
          Surface de référence en {row.year - 2} · {number(row.reference_ha)}{" "}
          ha. Surface déclarée en {row.year} · {number(row.area_ha)} ha.
        </p>
        <p>
          La logistique enrichie et les modèles à arbres utilisent la météo, la
          végétation et l’eau du sol. Le recalibrage ajuste la logistique
          enrichie à partir de simulations sur les campagnes passées.
        </p>
        {p && (
          <p>
            {row.train_n} récoltes jusqu’en {row.last_year}, hors région{" "}
            {place("r" + site.region)}. {row.calibration_n} validations sur des
            campagnes antérieures. {row.calibration_reason}
            {row.calibrated &&
              " Poids du signal local après recalibrage · " +
                rate(row.calibration_weight) +
                "."}
          </p>
        )}
      </details>
    </section>
  );
}

function Environment({
  row,
  labels,
  layer,
  setLayer,
}: {
  row: Season;
  labels: Report["labels"];
  layer: Layer;
  setLayer: (layer: Layer) => void;
}) {
  return (
    <section className="cpEnvironment">
      <div className="wrHeading">
        <h3>Écarts à la moyenne locale</h3>
        <span>
          {row.year - 5}–{row.year - 1}
        </span>
      </div>
      <div className="wrFactors">
        {(Object.keys(anomalies) as Anomaly[]).map((k) => {
          const Icon = icons[k];
          return (
            <button
              key={k}
              onClick={() => setLayer(k)}
              aria-pressed={layer === k}
            >
              <span>
                <Icon />
                {layers[k]}
              </span>
              <strong>{formatted(row.features[k], k)}</strong>
            </button>
          );
        })}
      </div>
      <p>
        Les mesures décrivent tout le département. Le NDVI mesure la végétation
        à partir des images MODIS. Sa référence exige au moins trois années
        valides sur cinq.
      </p>
      <details>
        <summary>Voir les {Object.keys(labels).length} variables</summary>
        <dl>
          {Object.entries(labels).map(([k, label]) => (
            <div key={k}>
              <dt>{label}</dt>
              <dd>{number(row.features[k], 3)}</dd>
            </div>
          ))}
        </dl>
      </details>
    </section>
  );
}

function initial<T extends string>(
  key: string,
  choices: Record<T, string>,
  fallback: T,
) {
  const value = new URLSearchParams(location.search).get(key);
  return value && Object.hasOwn(choices, value) ? (value as T) : fallback;
}

type Period = "all" | "annual" | "adjusted";

export function CropComparison(props: PilotProps) {
  const [layer, setLayer] = useState<Layer>(() =>
    initial("layer", layers, "risk"),
  );
  const [model, setModel] = useState<Model>(() =>
    layer === "gap" ? "calibrated" : initial("model", models, "calibrated"),
  );
  const [period, restrict] = useState<Period>(() => {
    const s = new URLSearchParams(location.search).get("scope");
    return s === "annual" || s === "adjusted" ? s : "all";
  });
  function show(k: Model) {
    setModel(k);
    setLayer("risk");
  }
  function display(k: Layer) {
    setLayer(k);
    if (k === "gap") setModel("calibrated");
  }
  return (
    <ComparisonStudy<Report>
      key={props.crop}
      token={props.token}
      scope="crop-comparison"
      crop={props.crop}
      className="cpWorkspace"
    >
      {(data) => (
        <Explorer
          {...props}
          {...{ data, model, layer, show, period, restrict }}
          setLayer={display}
        />
      )}
    </ComparisonStudy>
  );
}

function Explorer({
  crop,
  changeCrop,
  select,
  code,
  choose,
  picked,
  token,
  data,
  model,
  layer,
  show,
  setLayer,
  period,
  restrict,
}: PilotProps & {
  data: Report;
  model: Model;
  layer: Layer;
  show: (k: Model) => void;
  setLayer: (k: Layer) => void;
  period: Period;
  restrict: (scope: Period) => void;
}) {
  const [playing, play] = useState(false);
  function go(year: number) {
    play(false);
    choose(year);
  }
  const { years } = data;
  const year = years.includes(picked) ? picked : years.at(-1)!;
  const next = years[years.indexOf(year) + 1];
  useEffect(() => {
    if (!playing) return;
    if (!next) {
      play(false);
      return;
    }
    const timer = window.setTimeout(() => choose(next), 1450);
    return () => window.clearTimeout(timer);
  }, [playing, next, choose]);
  function toggle() {
    if (!playing && !next) choose(years[0]);
    play(!playing);
  }
  const path =
    "?" +
    new URLSearchParams({
      view: "comparateur",
      crop,
      zone: code,
      year: String(year),
      model,
      layer,
      scope: period,
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  const sites = data.sites.map((s) => ({
    department: s.code,
    name: s.name,
  }));
  const site = data.sites.find((s) => s.code === code)!;
  const row = site.seasons.find((s) => s.year === year)!;
  const values = Object.fromEntries(
    data.sites.map((s) => [
      s.code,
      reading(
        s.seasons.find((r) => r.year === year)!,
        layer,
        model,
      ),
    ]),
  );
  const count = Object.values(values).filter((v) => v != null).length;
  const scale = Object.hasOwn(anomalies, layer)
    ? anomalies[layer as Anomaly]
    : null;
  const mode =
    layer === "change"
      ? undefined
      : layer === "risk" || layer === "event" || layer === "gap"
        ? layer
        : "anomaly";
  const stats =
    period === "annual"
      ? data.annual[year]
      : period === "adjusted"
        ? data.adjusted
        : data.summary;
  const comparisons = Object.values(data.without_year).filter(
    (s) => s.n > 0 && s.n < stats.n,
  );
  return (
    <>
      <PilotControls
        token={token}
        view="comparateur"
        data={data}
        choices={Object.keys(crops) as Report["crop"][]}
        site={{ department: site.code, name: site.name }}
        changeCrop={(c) => {
          play(false);
          select(code);
          changeCrop(c);
        }}
        choose={go}
        {...{ code, sites, select, year }}
        years={data.years}
      >
        <label>
          Modèle
          <select
            aria-label="Modèle"
            value={model}
            onChange={(e) => show(e.target.value as Model)}
          >
            {keys.map((k) => (
              <option key={k} value={k}>
                {models[k]}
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
            {(Object.keys(layers) as Layer[]).map((k) => (
              <option key={k} value={k}>
                {layers[k]}
              </option>
            ))}
          </select>
        </label>
      </PilotControls>
      {year !== picked && (
        <p className="csNotice">
          Campagne {picked} hors période. Affichage de {year}.
        </p>
      )}
      <div className="wrBody">
        <div className="wrLeft">
          <div className="wrHeading wrMapHead">
            <h3>
              <MapPin />
              {scale && "Écart · "}
              {layers[layer]} · {year}
            </h3>
            <span>
              {count} / {sites.length} départements
            </span>
          </div>
          <div className="wrMap">
            <HarvestMap
              selected={code}
              {...{ select, values, year, mode }}
              delta={layer === "change"}
              unit={scale?.unit ?? (layer === "gap" ? "pt" : "%")}
              gap={{ label: "Après − avant recalibrage", cuts: [5, 20, 40] }}
              fixedCuts={scale?.cuts}
              ariaLabel={layers[layer] + " · " + year}
            />
          </div>
          <Timeline
            {...{ year, model, layer, site, playing, toggle }}
            choose={go}
          />
        </div>
        <div className="wrRight">
          <Local {...{ row, site, model }} />
          <section className="wrScores wnScores cpScores">
            <div className="wrHeading">
              <h3>Bilan national</h3>
              <select
                aria-label="Période du bilan"
                value={period}
                onChange={(e) => restrict(e.target.value as Period)}
              >
                <option value="all">
                  {data.years[0]} à {data.years.at(-1)}
                </option>
                <option value="annual">{year} uniquement</option>
                <option value="adjusted">
                  Cas recalibrés · {years[0]}–{years.at(-1)}
                </option>
              </select>
            </div>
            <Scores {...{ stats, model, show }} />
            <p>
              Un Brier plus bas indique une meilleure prévision. L’écart compare
              le risque moyen à la part de baisses observées. Une valeur
              négative indique une sous-estimation.
            </p>
            {period === "all" &&
              model !== "frequency" &&
              comparisons.length > 0 && (
                <details>
                  <summary>Stabilité du résultat · {models[model]}</summary>
                  <p>
                    En retirant une campagne à tour de rôle du bilan, sans
                    réentraîner le modèle, son score est inférieur à celui de la
                    fréquence historique dans{" "}
                    {
                      comparisons.filter(
                        (s) => s.brier[model]! < s.brier.frequency!,
                      ).length
                    }{" "}
                    cas sur {comparisons.length}.
                  </p>
                </details>
              )}
            {data.dated && (
              <details>
                <summary>Contrôle séparé · Sentinel-2 daté · 2023–2025</summary>
                <p>
                  Vignobles avec météo et images datées, sans mesure du sol. Les
                  récoltes se recoupent avec le bilan rétrospectif. La date de
                  publication du masque des vignes reste incertaine.
                </p>
                <Scores stats={data.dated} model={model} />
                <a
                  href={`?view=reseau-vigne&crop=wine&zone=${code}&year=${year}&panel=dated`}
                >
                  Ouvrir le réseau viticole <ArrowUpRight />
                </a>
              </details>
            )}
          </section>
          <Annual
            {...{ data, model, year }}
            choose={(y) => {
              go(y);
              restrict("annual");
            }}
          />
          <Environment {...{ row, layer, setLayer }} labels={data.labels} />
        </div>
      </div>
    </>
  );
}
