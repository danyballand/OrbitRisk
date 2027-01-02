import { ChartNoAxesCombined, CloudRain, MapPinned, Wheat } from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { crops, number, regions } from "./harvestData";
import { keyOf, lookup, sign, type Props } from "./observatoryData";
import { dates, periods, day } from "./preharvestData";
import {
  cohorts,
  layers,
  methods,
  valueOf,
  type Layer,
  type Method,
  type Panel,
  type Trial,
  type YieldData,
} from "./seasonYieldData";
import "./seasonYields.css";

type View = Props<YieldData>;
type Selection = { panel: Panel; method: Method; month: number; year: number };
const scopeNames = {
  all: "Toutes les récoltes",
  paired: "Mêmes récoltes aux trois dates",
  annual: "Campagne sélectionnée",
};
const fixed = {
  temperature: [-2, -0.5, 0.5, 2],
  rain: [-50, -10, 10, 50],
  soil: [-40, -10, 10, 40],
  moisture: [15, 20, 25, 30],
} as const;
const display = (v: number | null | undefined, u: string, d = 2) =>
  v == null ? "—" : number(v, d) + " " + u;

function Comparison({
  data,
  query,
  update,
  panel,
  method,
  month,
  year,
}: View & Selection) {
  const scope = keyOf(
    Object.keys(scopeNames) as (keyof typeof scopeNames)[],
    query.scope,
    "all",
  );
  const summary = data.summaries[panel][month];
  const group = scope === "annual" ? summary.annual[year] : summary[scope];
  const active = group.metrics[method];
  const region = active?.without_region;
  const campaign = active?.without_year;
  const unit = data.unit;
  const annual = data.years.map((y) => ({
    y,
    gain: summary.annual[y].metrics[method]?.gain,
  }));
  const max = Math.max(...annual.map((a) => Math.abs(a.gain ?? 0)), 0.000001);
  const names = data.panels[panel];
  const previous =
    method === "baseline"
      ? undefined
      : group.metrics[names[names.indexOf(method) - 1]];
  return (
    <article aria-label="Comparaison des rendements">
      <header>
        <h3>
          <ChartNoAxesCombined />
          Précision nationale
        </h3>
        <span>
          {dates[month]} · {unit}
        </span>
      </header>
      <div className="sySample">
        <select
          aria-label="Récoltes comparées"
          value={scope}
          onChange={(e) => update({ scope: e.target.value })}
        >
          {Object.entries(scopeNames).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <b>
          {group.n} récoltes · {group.years} campagne
          {group.years === 1 ? "" : "s"}
        </b>
      </div>
      {active ? (
        <>
          <table className="obMethods" aria-label="Erreur par modèle">
            <thead>
              <tr>
                <th>Modèle</th>
                <th>Erreur abs.</th>
                <th>Biais</th>
                <th>Gain</th>
              </tr>
            </thead>
            <tbody>
              {names.map((k) => {
                const m = group.metrics[k]!;
                return (
                  <tr key={k} data-active={k === method}>
                    <th>
                      <button
                        aria-pressed={k === method}
                        onClick={() => update({ method: k })}
                      >
                        {methods[k]}
                      </button>
                    </th>
                    <td>{number(m.mae, 3)}</td>
                    <td>{sign(m.bias, 3)}</td>
                    <td
                      data-status={
                        m.gain > 0 ? "rise" : m.gain < 0 ? "drop" : undefined
                      }
                    >
                      {k === "baseline" ? "—" : sign(m.gain, 3)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            Un gain positif réduit l’erreur absolue moyenne par rapport à la
            moyenne locale. Le biais est positif quand le modèle surestime la
            récolte.
          </p>
          {previous && (
            <div className="syContrast">
              <span>
                {methods[method]} comparé à «{" "}
                {methods[names[names.indexOf(method) - 1]]} »
              </span>
              <strong>
                {sign(previous.mae - active.mae, 3)} {unit}
              </strong>
            </div>
          )}
          {method !== "baseline" && (
            <>
              <p
                className={
                  active.gain <= 0 ||
                  !campaign ||
                  !region ||
                  campaign.gain <= 0 ||
                  region.gain <= 0
                    ? "obNote"
                    : "obBadge"
                }
              >
                {active.gain <= 0
                  ? "La moyenne locale reste au moins aussi précise."
                  : !campaign || !region
                    ? "Recul insuffisant pour tester la stabilité du gain."
                    : campaign.gain <= 0 || region.gain <= 0
                      ? "Le gain dépend des campagnes ou des régions retenues."
                      : "Le gain reste positif dans les contrôles par retrait."}{" "}
                {active.wins} récoltes sur {group.n} sont mieux estimées.
              </p>
              {campaign && region && (
                <p>
                  Gain minimal sans une campagne ·{" "}
                  <b>
                    {sign(campaign.gain, 3)} {unit}
                  </b>{" "}
                  en retirant {campaign.omitted}. Sans une région ·{" "}
                  <b>
                    {sign(region.gain, 3)} {unit}
                  </b>{" "}
                  en retirant{" "}
                  {regions.find(([k]) => k === "r" + region.omitted)?.[1] ??
                    region.omitted}
                  .
                </p>
              )}
            </>
          )}
        </>
      ) : (
        <p className="obNote">
          Aucune récolte vérifiable dans cette sélection.
        </p>
      )}
      {method !== "baseline" && (
        <section className="syChart" aria-label="Gain par campagne">
          <strong>Gain annuel face à la moyenne locale</strong>
          <span>
            Toutes les récoltes vérifiables du {dates[month]} · {unit}
          </span>
          {annual.map(({ y, gain }) => (
            <button
              key={y}
              aria-pressed={y === year}
              onClick={() => update({ year: String(y) })}
            >
              <span>{y}</span>
              <span className="syTrack">
                {gain != null && (
                  <i
                    style={{
                      width: (Math.abs(gain) / max) * 49 + "%",
                      ...(gain < 0
                        ? { right: "50%", background: "#bd5737" }
                        : { left: "50%" }),
                    }}
                  />
                )}
              </span>
              <b>{sign(gain ?? null, 3)}</b>
            </button>
          ))}
        </section>
      )}
      <details>
        <summary>Comment lire le test ?</summary>
        <p>
          Chaque ligne utilise les mêmes récoltes et les mêmes exemples
          d’apprentissage. Les lignes « + » ajoutent une famille de variables à
          la précédente. Le modèle non linéaire exploite les mêmes entrées que
          le dernier modèle linéaire. Les réglages sont fixés avant le test.
        </p>
        <p>
          Le contrôle retire les résultats d’une campagne ou d’une région à la
          fois, sans recalculer les prévisions. Les modèles sont évalués sur{" "}
          {group.n} des {group.issued} estimations émises dans la sélection.
          Aucun modèle n’est activé automatiquement.
        </p>
      </details>
    </article>
  );
}

function Signals({
  row,
  data,
  panel,
}: {
  row: Trial;
  data: YieldData;
  panel: Panel;
}) {
  const c = row.climate;
  const g = row.ground;
  const site = data.sites[row.code];
  return (
    <article aria-label="Mesures du printemps">
      <header>
        <h3>
          <CloudRain />
          Le printemps en chiffres
        </h3>
        <span>
          {site.name} · {row.year}
        </span>
      </header>
      {c ? (
        <>
          <p>
            Du 1er mars au {day(c.through)} · station {site.station_name} (
            {site.station}). Écarts sur les jours comparables de{" "}
            {c.years.length} printemps précédents, depuis {c.years[0]}.
          </p>
          <div className="obMetrics">
            <div>
              Température<strong>{sign(c.x.temp_anomaly_c)} °C</strong>
            </div>
            <div>
              Pluie<strong>{sign(c.x.rain_anomaly_mm)} mm</strong>
            </div>
            <div>
              Jours secs<strong>{sign(c.x.dry_anomaly_days)} j</strong>
            </div>
            <div>
              Gel<strong>{sign(c.x.frost_anomaly_days)} j</strong>
            </div>
          </div>
        </>
      ) : (
        <p>Historique ou observations météo insuffisants.</p>
      )}
      {panel !== "dated" && (
        <>
          <h3>État du sol en {periods[row.month]}</h3>
          <div className="obMetrics">
            <div>
              Réserve modélisée<strong>{display(g.soil_mm, "mm", 1)}</strong>
            </div>
            <div>
              Écart sur {g.soil_n} ans
              <strong>
                {g.soil_anomaly_mm == null
                  ? "—"
                  : sign(g.soil_anomaly_mm) + " mm"}
              </strong>
            </div>
            <div>
              Humidité de surface
              <strong>
                {display(g.moisture == null ? null : g.moisture * 100, "%", 1)}
              </strong>
            </div>
          </div>
          <p>
            TerraClimate estime le stock en eau. Le satellite mesure l’humidité
            volumique en surface.{" "}
            {g.moisture != null ? (
              <>
                ESA CCI · {g.moisture_days} jours retenus,{" "}
                {display(g.moisture_coverage, "%", 1)} de surface couverte en
                moyenne.
              </>
            ) : row.year === 2025 ? (
              "La série ESA intégrée s’arrête en 2024."
            ) : (
              "Couverture ESA insuffisante."
            )}{" "}
            {panel === "reserve" &&
              "La mesure satellite est affichée pour comparaison et exclue du calcul."}
          </p>
        </>
      )}
    </article>
  );
}

export function SeasonYields(props: View) {
  const { data, query, update, download } = props;
  const year = lookup(data.years, (y) => y, query.year, 2024);
  const month = lookup(data.months, (m) => m, query.month, 7);
  const panel = keyOf(
    Object.keys(data.panels) as Panel[],
    query.panel,
    "microwave",
  );
  const method = keyOf(data.panels[panel], query.method, "nonlinear");
  const allowed = (Object.keys(layers) as Layer[]).filter(
    (k) => panel !== "dated" || (k !== "moisture" && k !== "soil"),
  );
  const layer = keyOf(allowed, query.layer, "change");
  const codes = Object.keys(data.sites).sort();
  const zone = keyOf(codes, query.zone, data.crop === "wine" ? "33" : "28");
  const active = data.rows.filter((r) => r.month === month && r.year === year);
  const row = active.find((r) => r.code === zone)!;
  const run = row[panel];
  const estimate = run.predictions?.[method];
  const unit = data.unit;
  const selection = { panel, method, year, month };
  const values = Object.fromEntries(
    active.map((r) => [r.code, valueOf(r, panel, method, layer)]),
  );
  const mapUnit =
    layer === "moisture" || layer === "change"
      ? "%"
      : layer === "soil" || layer === "rain"
        ? "mm"
        : layer === "temperature"
          ? "°C"
          : unit;
  const anomaly =
    layer === "temperature" || layer === "rain" || layer === "soil";
  const select = (zone: string) => update({ zone });
  return (
    <>
      <div className="obTools">
        <label>
          Culture
          <select
            aria-label="Culture"
            value={data.crop}
            onChange={(e) =>
              update({
                crop: e.target.value,
                zone: "",
                panel: panel === "dated" ? "microwave" : panel,
              })
            }
          >
            {Object.entries(crops).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          Données utilisées
          <select
            aria-label="Données utilisées"
            value={panel}
            onChange={(e) =>
              update({ panel: e.target.value, method: "", layer: "" })
            }
          >
            {(Object.keys(data.panels) as Panel[]).map((k) => (
              <option key={k} value={k}>
                {cohorts[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne"
            value={year}
            onChange={(e) => update({ year: e.target.value })}
          >
            {data.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Échéance
          <select
            aria-label="Échéance"
            value={month}
            onChange={(e) => update({ month: e.target.value })}
          >
            {data.months.map((m) => (
              <option key={m} value={m}>
                {dates[m]}
              </option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="syStatus" data-dated={panel === "dated"}>
        {panel === "dated"
          ? "Simulation datée · Seules les éditions disponibles avant l’échéance entrent dans le calcul."
          : "Étude rétrospective · Les séries révisées de sol et de récoltes ne reproduisent pas les informations disponibles à l’époque."}
        {panel === "microwave" && year === 2025 && (
          <button
            onClick={() =>
              update({ panel: "reserve", method: "", layer: "change" })
            }
          >
            Étudier 2025 sans satellite
          </button>
        )}
      </div>
      <div className="obGrid syGrid">
        <div className="obCol">
          <article aria-label="Carte des rendements">
            <header>
              <h3>
                <MapPinned />
                {layers[layer]}
              </h3>
              <span>
                {dates[month]} {year} ·{" "}
                {Object.values(values).filter((v) => v != null).length}{" "}
                départements
              </span>
            </header>
            <div className="pvChoice">
              <label>
                Carte
                <select
                  aria-label="Carte"
                  value={layer}
                  onChange={(e) => update({ layer: e.target.value })}
                >
                  {allowed.map((k) => (
                    <option key={k} value={k}>
                      {layers[k]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Modèle
                <select
                  aria-label="Modèle"
                  value={method}
                  onChange={(e) => update({ method: e.target.value })}
                >
                  {data.panels[panel].map((k) => (
                    <option key={k} value={k}>
                      {methods[k]}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="pvMap">
              <HarvestMap
                key={layer + method + month + year}
                values={values}
                selected={zone}
                select={select}
                unit={mapUnit}
                year={year}
                delta={layer === "change"}
                mode={
                  layer === "error" ? "error" : anomaly ? "anomaly" : undefined
                }
                fixedCuts={
                  layer === "moisture" || anomaly ? fixed[layer] : undefined
                }
                ariaLabel={"France · " + layers[layer]}
              />
            </div>
            {layer === "change" && (
              <p>
                Variation par rapport à la moyenne locale des cinq récoltes
                antérieures retenues. Le gris indique une estimation
                indisponible.
              </p>
            )}
            {layer === "moisture" && (
              <p>
                Part du volume occupée par l’eau en surface · {periods[month]}{" "}
                {year}. ESA CCI v09.2 · maille de 0,25°.
              </p>
            )}
          </article>
          <Signals row={row} data={data} panel={panel} />
        </div>
        <div className="obCol">
          <article aria-label="Rendement du département">
            <header>
              <h3>
                <Wheat />
                {data.sites[zone].name}
              </h3>
              <span>
                {dates[month]} {year} · {unit}
              </span>
            </header>
            <select
              aria-label="Département"
              value={zone}
              onChange={(e) => select(e.target.value)}
            >
              {codes.map((c) => (
                <option key={c} value={c}>
                  {c} · {data.sites[c].name}
                </option>
              ))}
            </select>
            <div className="obMetrics">
              <div>
                Moyenne locale
                <strong>{display(run.predictions?.baseline, unit)}</strong>
              </div>
              <div>
                Estimation<strong>{display(estimate, unit)}</strong>
              </div>
              <div>
                Récolte observée<strong>{display(row.actual, unit)}</strong>
              </div>
            </div>
            {run.reason ? (
              <p className="obNote">{run.reason}</p>
            ) : (
              <>
                <p>
                  {methods[method]} ·{" "}
                  {sign(valueOf(row, panel, method, "change"))} % par rapport à
                  la moyenne.{" "}
                  {row.actual != null && (
                    <>
                      Écart à la récolte observée ·{" "}
                      <b>
                        {sign(estimate! - row.actual, 2)} {unit}
                      </b>
                      .
                    </>
                  )}
                </p>
                <details>
                  <summary>Historique et apprentissage</summary>
                  <p>
                    Référence · {run.history.join(", ")}. Apprentissage sur{" "}
                    {run.n} exemples de {run.years?.join(", ")}. La région
                    testée et ses stations sont exclues.
                  </p>
                  <p>
                    {panel === "dated"
                      ? "Dernière publication utilisée pour l’apprentissage"
                      : "Dernière édition météo utilisée pour l’apprentissage"}{" "}
                    · {day(run.latest!)}. Les récoltes de la campagne et de
                    l’année précédente ne sont jamais des cibles
                    d’apprentissage.
                  </p>
                </details>
              </>
            )}
          </article>
          <Comparison {...props} {...selection} />
        </div>
      </div>
    </>
  );
}
