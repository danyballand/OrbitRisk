import {
  CalendarDays,
  ChartNoAxesCombined,
  CloudSun,
  Grape,
  Satellite,
} from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { number } from "./harvestData";
import { keyOf, lookup, sign, type Props } from "./observatoryData";
import {
  approaches,
  dates,
  day,
  layers,
  panels,
  periods,
  type Issue,
  type Method,
  type Panel,
  type Layer,
  type PreharvestData,
} from "./preharvestData";
import "./preharvest.css";

type View = Props<PreharvestData>;
type Selection = { panel: Panel; month: number; method: Method; year: number };
const percent = (n: number) => number(100 * n, 1) + " %";
const yieldText = (v: number) => number(v) + " hl/ha";

function Signals({
  data,
  row,
  panel,
}: {
  data: PreharvestData;
  row: Issue;
  panel: Panel;
}) {
  const site = data.sites[row.code];
  const weather = row.weather;
  const scene = row.shots.at(-1);
  const photos = data.pictures[[row.code, row.year, row.month].join("-")];
  return (
    <article>
      <header>
        <h3>
          <CloudSun />
          Données disponibles
        </h3>
        <span>Avant le {day(row.as_of)}</span>
      </header>
      {weather ? (
        <>
          <p>
            <b>{site.station_name}</b> · SYNOP {site.station}, à{" "}
            {number(site.distance_km, 1)} km du point de référence. Observations
            du 1er mars au {day(weather.through)}, édition du{" "}
            {day(weather.available)}.
          </p>
          <div className="obMetrics">
            <div>
              Gel<strong>{weather.x.frost_days} j</strong>
            </div>
            <div>
              Jours secs<strong>{weather.x.dry_days} j</strong>
            </div>
            <div>
              Série sèche<strong>{weather.x.dry_spell} j</strong>
            </div>
            <div>
              Pic sur 5 jours<strong>{number(weather.x.peak5_mm, 1)} mm</strong>
            </div>
          </div>
          <details>
            <summary>Qualité et seuils météo</summary>
            <p>
              Jours complets pour la température · {number(weather.temp_pct)} %.
              Pour la pluie · {number(weather.rain_pct)} %. On exige au moins 95
              % dans chaque série. Un jour sec reçoit moins de 1 mm. Le cumul du
              dernier jour nécessiterait le mois suivant et reste exclu.
            </p>
          </details>
        </>
      ) : (
        <p className="obNote">
          Relevés météo incomplets ou non disponibles à l’échéance.
        </p>
      )}
      {panel === "image" && scene && (
        <>
          <header>
            <h3>
              <Satellite />
              Sentinel-2 · {row.square}
            </h3>
            <span>Carré de 2,56 km de côté</span>
          </header>
          {photos && (
            <div className="pvPictures">
              {(["ndvi", "ndmi"] as const).map((index) => (
                <figure key={index}>
                  <img
                    src={photos[index]}
                    alt={
                      (index === "ndvi"
                        ? "Végétation"
                        : "Humidité du couvert") +
                      " au " +
                      day(scene.date)
                    }
                  />
                  <figcaption>
                    {index === "ndvi" ? "Végétation · NDVI" : "Humidité · NDMI"}
                    <b>{number(scene[index], 3)}</b>
                  </figcaption>
                </figure>
              ))}
            </div>
          )}
          <p>
            Dernière prise du {day(scene.date)}, disponible le{" "}
            {day(scene.available)}. Les pixels gris sont exclus. Le carré inclut
            toutes les végétations. Le NDMI renseigne sur l’humidité du couvert
            végétal.
          </p>
          <details>
            <summary>
              {row.shots.length} acquisition{row.shots.length > 1 ? "s" : ""}{" "}
              retenue{row.shots.length > 1 ? "s" : ""} en {periods[row.month]}
            </summary>
            <p>
              Les indices sont moyennés à poids égal entre les prises. Au moins
              60 % des pixels doivent être exploitables.
            </p>
            {row.shots.map((s) => (
              <p key={s.scene_id} className="pvScene">
                <b>{s.scene_id}</b>
                <br />
                {day(s.date)} · édition du {day(s.available)} ·{" "}
                {percent(s.valid_pixels / 16384)} utilisables · NDVI{" "}
                {number(s.ndvi, 3)} · NDMI {number(s.ndmi, 3)}
              </p>
            ))}
          </details>
        </>
      )}
      {row.history.length > 0 && (
        <details>
          <summary>Cinq rendements servant de référence</summary>
          <table aria-label="Rendements déjà publiés">
            <thead>
              <tr>
                <th>Campagne</th>
                <th>Rendement</th>
                <th>Édition</th>
              </tr>
            </thead>
            <tbody>
              {row.history.map((r) => (
                <tr key={r.year}>
                  <th>{r.year}</th>
                  <td>{yieldText(r.value)}</td>
                  <td>{day(r.available)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            Les cinq dernières récoltes utilisables sur huit ans. La plus
            récente doit dater de trois ans au plus.
          </p>
        </details>
      )}
    </article>
  );
}

function Scores({
  data,
  query,
  update,
  panel,
  month,
  method,
  year,
}: Pick<View, "data" | "query" | "update"> & Selection) {
  const summaries = data.summaries[panel];
  const scope = keyOf(["all", "annual", "paired"] as const, query.scope, "all");
  const stats = (m: number) =>
    scope === "annual" ? summaries[m].annual[year] : summaries[m][scope];
  const metrics = stats(month);
  return (
    <article aria-label="Bilan des prévisions">
      <header>
        <h3>
          <ChartNoAxesCombined />
          Précision avant récolte
        </h3>
        <span>France · {dates[month]}</span>
      </header>
      <label>
        Échantillon comparé
        <select
          aria-label="Échantillon comparé"
          value={scope}
          onChange={(e) => update({ scope: e.target.value })}
        >
          <option value="all">Toutes les campagnes · 2021–2025</option>
          <option value="annual">Campagne {year}</option>
          <option value="paired">Mêmes récoltes aux trois dates</option>
        </select>
      </label>
      <p>
        {metrics.emitted} estimations émises · {metrics.n} rendements
        vérifiables · {metrics.drops} baisses d’au moins 10 %. Les modèles
        utilisent les mêmes exemples au sein du volet choisi.
      </p>
      {metrics.n > 0 ? (
        <table aria-label="Comparaison des méthodes" className="obMethods">
          <thead>
            <tr>
              <th>Modèle</th>
              <th>Erreur¹</th>
              <th>Brier</th>
              <th>Couverture</th>
            </tr>
          </thead>
          <tbody>
            {data.panels[panel].map((k) => {
              const s = metrics.scores[k]!;
              return (
                <tr key={k} data-active={k === method}>
                  <th>
                    <button
                      aria-pressed={k === method}
                      onClick={() => update({ method: k })}
                    >
                      {approaches[k]}
                    </button>
                  </th>
                  <td>{number(s.mae, 2)}</td>
                  <td>{number(s.brier, 3)}</td>
                  <td>{number(s.coverage, 1)} %</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      ) : (
        <p className="obNote">
          Aucune prévision vérifiable pour cette sélection.
        </p>
      )}
      <p>
        ¹ Erreur absolue moyenne en hl/ha. Le score de Brier mesure l’erreur du
        risque de baisse. Plus ces deux valeurs sont petites, mieux c’est. La
        couverture indique la part des rendements dans la fourchette.
      </p>
      <table className="obMethods" aria-label="Précision par échéance">
        <caption>{approaches[method]} · comparaison des échéances</caption>
        <thead>
          <tr>
            <th>Échéance</th>
            <th>Cas</th>
            <th>Erreur¹</th>
            <th>Biais</th>
          </tr>
        </thead>
        <tbody>
          {data.months.map((m) => {
            const a = stats(m);
            const v = a.scores[method];
            return (
              <tr key={m} data-active={m === month}>
                <th>
                  <button
                    aria-pressed={m === month}
                    onClick={() => update({ month: String(m) })}
                  >
                    {dates[m]}
                  </button>
                </th>
                <td>{a.n}</td>
                <td>{v ? number(v.mae) : "—"}</td>
                <td>{v ? sign(v.bias, 2) : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        {scope === "paired"
          ? "Chaque ligne concerne les mêmes départements et campagnes. Les références peuvent évoluer entre deux publications."
          : "Les effectifs changent avec la date. Choisissez « Mêmes récoltes aux trois dates » pour les comparer à périmètre constant."}{" "}
        Un biais positif indique une surestimation.
      </p>
    </article>
  );
}

export function Preharvest({ data, query, update, download }: View) {
  const year = lookup(data.years, (y) => y, query.year, 2025);
  const month = lookup(data.months, (m) => m, query.month, 7);
  const panel = keyOf(Object.keys(panels) as Panel[], query.panel, "image");
  const code = keyOf(Object.keys(data.sites), query.zone, "33");
  const method = keyOf(
    data.panels[panel],
    query.method,
    panel === "image" ? "satellite" : "water",
  );
  const layer = keyOf(Object.keys(layers) as Layer[], query.layer, "change");
  const active = data.rows.filter((r) => r.month === month && r.year === year);
  const row = active.find((r) => r.code === code)!;
  const run = row[panel];
  const p = run.predictions?.[method];
  const reveal = query.result === "yes";
  const select = (zone: string) => update({ zone });
  const values = Object.fromEntries(
    active.map((r) => {
      const v = r[panel].predictions?.[method];
      return [r.code, !v ? null : layer === "risk" ? v.risk * 100 : v[layer]];
    }),
  );
  const other = data.rows.filter((r) => r.year === year && r.code === code);
  return (
    <>
      <div className="obTools">
        <label>
          Sources comparées
          <select
            aria-label="Sources comparées"
            value={panel}
            onChange={(e) => update({ panel: e.target.value, method: "" })}
          >
            {Object.entries(panels).map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne viticole
          <select
            aria-label="Campagne viticole"
            value={year}
            onChange={(e) => update({ year: e.target.value, result: "" })}
          >
            {data.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Date d’émission
          <select
            aria-label="Date d’émission"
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
        <label>
          Département
          <select
            aria-label="Département"
            value={code}
            onChange={(e) => select(e.target.value)}
          >
            {Object.keys(data.sites)
              .sort()
              .map((k) => (
                <option key={k} value={k}>
                  {k} · {data.sites[k].name}
                </option>
              ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid pvGrid">
        <div className="obCol">
          <article>
            <header>
              <h3>
                <Grape />
                Rendement viticole
              </h3>
              <span>
                {dates[month]} {year} ·{" "}
                {active.filter((r) => r[panel].predictions).length} départements
                estimés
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
                  {Object.entries(layers).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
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
                      {approaches[k]}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="pvMap">
              <HarvestMap
                {...{ values, year, select }}
                selected={code}
                unit={layer === "value" ? "hl/ha" : "%"}
                delta={layer === "change"}
                mode={layer === "risk" ? "risk" : undefined}
                fixedCuts={layer === "value" ? [25, 40, 55, 70] : undefined}
                ariaLabel={"France · " + layers[layer]}
              />
            </div>
            <p>
              Simulation historique au {dates[month]} {year}. Les observations
              s’arrêtent fin {periods[month]}.{" "}
              {panel === "image"
                ? "Les images couvrent 30 carrés fixes en France. "
                : ""}
              Une zone grise peut être sélectionnée pour connaître la raison
              d’une absence d’estimation.
            </p>
          </article>
          <Scores {...{ data, query, update, panel, month, method, year }} />
        </div>
        <div className="obCol">
          <article aria-label="Bulletin avant récolte">
            <header>
              <h3>
                <CalendarDays />
                {data.sites[code].name} · {year}
              </h3>
              <span>{approaches[method]}</span>
            </header>
            {p && run.predictions ? (
              <>
                <div className="obMetrics">
                  <div>
                    Estimation<strong>{yieldText(p.value)}</strong>
                  </div>
                  <div>
                    Variation<strong>{sign(p.change, 1)} %</strong>
                  </div>
                  <div>
                    Risque de baisse ≥ 10 %<strong>{percent(p.risk)}</strong>
                  </div>
                </div>
                <p>
                  Fourchette indicative de{" "}
                  <b>
                    {number(p.low)} à {yieldText(p.high)}
                  </b>
                  . La référence locale est de {yieldText(row.base!)} sur les
                  cinq dernières récoltes publiées et utilisables.
                </p>
                <details>
                  <summary>Origine de l’estimation et du risque</summary>
                  <p>
                    {run.n} exemples hors de la région et de ses stations, sur
                    les campagnes {run.years.join(", ")}. Dernière édition
                    d’apprentissage le {day(run.latest)}. L’apprentissage
                    s’arrête au plus tard deux ans avant la campagne.
                  </p>
                  <p>
                    On retire chaque campagne d’apprentissage à tour de rôle
                    pour mesurer les écarts. La fourchette ajoute à l’estimation
                    les centiles 10 et 90 de ces écarts. Le risque compte les
                    écarts qui conduiraient à une baisse d’au moins 10 %. Cette
                    fréquence empirique ne garantit pas la précision future.
                  </p>
                </details>
              </>
            ) : (
              <p className="obNote">{run.reason}</p>
            )}
            <table aria-label="Bulletins successifs" className="obMethods">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Référence</th>
                  <th>Estimé</th>
                  <th>Risque</th>
                </tr>
              </thead>
              <tbody>
                {other.map((r) => {
                  const pred = r[panel].predictions?.[method];
                  return (
                    <tr key={r.month} data-active={r.month === month}>
                      <th>
                        <button
                          aria-pressed={r.month === month}
                          onClick={() => update({ month: String(r.month) })}
                        >
                          {dates[r.month]}
                        </button>
                      </th>
                      <td>{number(r.base)}</td>
                      <td>{pred ? number(pred.value) : "—"}</td>
                      <td>{pred ? percent(pred.risk) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <div className="pvReveal">
              <button
                aria-expanded={reveal}
                onClick={() => update({ result: reveal ? "" : "yes" })}
              >
                {reveal ? "Masquer la récolte" : "Voir la récolte observée"}
              </button>
              <span>Vins et moûts · hl/ha</span>
            </div>
            {reveal && (
              <div className="pvActual" role="status">
                {row.actual == null ? (
                  "Récolte indisponible pour le contrôle."
                ) : (
                  <>
                    <strong>{yieldText(row.actual)} observés</strong>
                    <p>
                      {row.release
                        ? "Édition DGDDI du " + day(row.release) + ". "
                        : ""}
                      {p
                        ? "Écart entre estimation et récolte · " +
                          sign(p.value - row.actual, 2) +
                          " hl/ha. "
                        : ""}
                      {row.change !== null
                        ? "Variation observée · " + sign(row.change, 1) + " %."
                        : ""}
                    </p>
                  </>
                )}
              </div>
            )}
          </article>
          <Signals {...{ data, row, panel }} />
        </div>
      </div>
    </>
  );
}
