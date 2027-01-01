import { useEffect, useState, type PointerEvent } from "react";
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  CloudRain,
  Download,
  Droplets,
  MapPin,
  Satellite,
  Snowflake,
  Sun,
} from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { archive } from "./cropSceneData";
import { api, dateLabel } from "./worldData";
import { number, percent, place } from "./harvestData";
import { months, type Selection } from "./trainingData";
import { days } from "./wineFrostData";
import { date, rate } from "./wineCalendarData";
import {
  groups,
  hazards,
  layers,
  models,
  points,
  reading,
  value,
  type Day,
  type Hazard,
  type Issue,
  type Layer,
  type Model,
  type Observation,
  type Report,
  type Scope,
  type Scores,
  type Season,
  type Site,
  type Stability,
} from "./wineRisksData";
import "./wineRisks.css";

type Props = Selection & { token: string };
const icons = { frost: Snowflake, dry: Droplets, heat: Sun, rain: CloudRain };

function Calendar({
  observed,
  series,
}: {
  observed: Observation;
  series: Day[];
}) {
  const [offset, setOffset] = useState(() => {
    const start =
      observed.dates.frost.at(-1) ??
      observed.dates.heat[0] ??
      observed.rain_end;
    return Math.max(
      0,
      series.findIndex((d) => d.date === start),
    );
  });
  const selected = series[offset];
  if (!selected) return null;
  const n = series.length;
  const readout = reading(selected);
  function point(e: PointerEvent<HTMLDivElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    setOffset(
      Math.max(
        0,
        Math.min(n - 1, Math.floor(((e.clientX - box.left) * n) / box.width)),
      ),
    );
  }
  const stamps = series.flatMap((d, i) =>
    d.date.endsWith("-01")
      ? [{ idx: i, month: months[Number(d.date.slice(5, 7)) - 1] }]
      : [],
  );
  return (
    <>
      <div className="wrDaily">
        <div className="wrLabels">
          {groups.map((k) => (
            <span key={k}>
              <i style={{ background: hazards[k].color }} />
              {hazards[k].threshold}
            </span>
          ))}
        </div>
        <div>
          <div className="wrMonths">
            {stamps.map((d, i) => (
              <span
                key={d.month}
                style={{
                  width: (100 * ((stamps[i + 1]?.idx ?? n) - d.idx)) / n + "%",
                }}
              >
                {d.month}
              </span>
            ))}
          </div>
          <div
            className="wrGraph"
            role="slider"
            aria-label="Jour des relevés météo"
            aria-valuetext={readout}
            tabIndex={0}
            aria-valuemin={1}
            aria-valuemax={n}
            aria-valuenow={offset + 1}
            onKeyDown={(e) => {
              const actions: Record<string, number> = {
                ArrowLeft: offset - 1,
                ArrowRight: offset + 1,
                ArrowUp: offset + 1,
                ArrowDown: offset - 1,
                Home: 0,
                End: n - 1,
                PageUp: offset + 7,
                PageDown: offset - 7,
              };
              if (!Object.hasOwn(actions, e.key)) return;
              e.preventDefault();
              setOffset(Math.min(n - 1, Math.max(0, actions[e.key])));
            }}
            onPointerDown={point}
            onPointerMove={(e) => {
              if (e.buttons) point(e);
            }}
          >
            <svg
              width="100%"
              height="72"
              aria-hidden="true"
              viewBox={"0 0 " + n + " 72"}
              preserveAspectRatio="none"
            >
              {groups.map((k, j) => {
                const events = new Set(observed.dates[k]);
                return (
                  <g transform={"translate(0 " + (j * 18 + 3) + ")"} key={k}>
                    <rect width={n} height="12" fill="#ecf1f7" />
                    {series.map((d, i) => {
                      const v =
                        k === "heat"
                          ? d.tmax_c
                          : k === "frost"
                            ? d.tmin_c
                            : d.rain_mm;
                      if (v != null && !events.has(d.date)) return null;
                      return (
                        <rect
                          key={i}
                          x={i}
                          width={1}
                          height="12"
                          fill={v == null ? "#9caec2" : hazards[k].color}
                        />
                      );
                    })}
                  </g>
                );
              })}
              {stamps.slice(1).map((d) => (
                <line
                  key={d.idx}
                  x1={d.idx}
                  x2={d.idx}
                  y1="0"
                  y2="72"
                  stroke="#90a6c8"
                  strokeWidth="1"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
              <line
                x1={offset + 0.5}
                x2={offset + 0.5}
                y1="0"
                y2="72"
                stroke="#0f243f"
                strokeWidth="2"
                vectorEffect="non-scaling-stroke"
              />
            </svg>
          </div>
        </div>
      </div>
      <div className="wrReadout">{readout}</div>
      <p className="wrMinor">
        Couleur · seuil atteint ou franchi. Gris · jour incomplet ou hors
        période. Cliquez sur un jour ou utilisez les flèches.
      </p>
    </>
  );
}

function Exposures({
  issue,
  layer,
  view,
  series,
}: {
  issue: Issue;
  layer: Layer;
  view: (v: Layer) => void;
  series: Day[];
}) {
  const obs = issue.observed;
  if (!obs) return null;
  const x = obs.x;
  const other: Record<Hazard, string> = {
    frost:
      issue.horizon === 5
        ? "Mars uniquement"
        : x.late_frost + " j depuis avril",
    dry: x.dry_days + " j sous 1 mm",
    heat: x.heat_spell + " j de suite",
    rain: x.heavy_days + " j ≥ 20 mm",
  };
  const period = (start: string | null, end: string | null) =>
    start && end ? "du " + days(start) + " au " + days(end) : "indisponible";
  return (
    <section className="wrExposures">
      <div className="wrHeading">
        <h3>Les quatre aléas</h3>
        <span>
          Mars{issue.horizon > 5 ? " – " + months[issue.horizon - 3] : ""}
        </span>
      </div>
      <div
        className="wrFactors"
        role="group"
        aria-label="Afficher un aléa sur la carte"
      >
        {groups.map((k) => {
          const h = hazards[k],
            Icon = icons[k];
          const v = x[h.metric];
          return (
            <button
              key={k}
              aria-pressed={layer === k}
              onClick={() => view(layer === k ? "risk" : k)}
              title={"Carte · " + layers[k]}
            >
              <span>
                <Icon color={h.color} />
                {h.label}
              </span>
              <strong>
                {number(v, 1)} {k === "rain" ? "mm / 5 j" : "j"}
              </strong>
              <small>{other[k]}</small>
            </button>
          );
        })}
      </div>
      <p>
        {number(x.hot_dry_days)}{" "}
        {x.hot_dry_days === 1
          ? "jour à 30 °C ou plus dans une séquence sèche"
          : "jours à 30 °C ou plus dans une séquence sèche"}{" "}
        d’au moins cinq jours.
      </p>
      <Calendar key={obs.series_key} observed={obs} series={series} />
      <details>
        <summary>Seuils, périodes et couverture</summary>
        <p>
          Les températures sont les extrêmes des relevés SYNOP toutes les trois
          heures en UTC. Gel sous 0 °C et forte chaleur dès 30 °C. Journées
          complètes jusqu’au {days(obs.through)} · {number(obs.temp_pct, 1)} %.
        </p>
        <p>
          La plus longue séquence sous 1 mm de pluie par jour indique un épisode
          sec météorologique. L’humidité du sol reste inconnue. Les fortes
          pluies sont repérées dès 20 mm en un jour. Cumuls journaliers jusqu’au{" "}
          {days(obs.rain_through)} · {number(obs.rain_pct, 1)} %.
        </p>
        <p>
          Plus longue séquence sèche {period(obs.dry_start, obs.dry_end)}. Pluie
          maximale sur cinq jours {period(obs.rain_start, obs.rain_end)}. Les
          lacunes interrompent les séquences. Ces seuils d’étude ne prouvent
          aucun dégât.
        </p>
      </details>
    </section>
  );
}
function StabilityNote({ rows }: { rows: Stability[] }) {
  const all = rows.find((r) => r.scope === "all")?.gain_vs_weather;
  const years = rows.filter(
    (r) => r.scope === "only" && r.gain_vs_weather != null,
  );
  if (all == null || !years.length) return null;
  const wins = years.filter((r) => r.gain_vs_weather! > 0).length;
  const changes = rows.filter(
    (r) =>
      r.scope === "except" &&
      r.gain_vs_weather != null &&
      r.gain_vs_weather > 0 !== all > 0,
  );
  const weighted = rows.find((r) => r.scope === "equal_station_year");
  return (
    <div className="wrStability">
      <p>
        Le multirisque bat la météo de référence{" "}
        <b>
          {wins} années sur {years.length}
        </b>
        .{" "}
        {changes.length
          ? (all > 0 ? "L’avantage disparaît" : "L’avantage apparaît") +
            " si on retire du bilan " +
            changes.map((r) => r.year).join(" ou ") +
            ", sans réentraînement."
          : "Retirer une campagne du bilan sans réentraînement ne change pas le classement."}
      </p>
      {weighted && (
        <p>
          À poids égal pour chaque couple station et année, le score de Brier
          atteint <b>{number(weighted.brier_multi, 4)}</b> pour le multirisque
          et {number(weighted.brier_weather, 4)} pour la météo de référence.
        </p>
      )}
    </div>
  );
}
function Benchmarks({
  issue,
  stats,
  stability,
  year,
  scope,
  change,
}: {
  issue: Issue;
  stats: Scores;
  stability?: Stability[];
  year: number;
  scope: Scope;
  change: (v: Scope) => void;
}) {
  return (
    <section className="wrScores">
      <div className="wrHeading">
        <h3>Backtest au {date(issue.horizon)}</h3>
        <select
          aria-label="Échantillon du bilan"
          value={scope}
          onChange={(e) => change(e.target.value as Scope)}
        >
          <option value="summary">Toutes les campagnes</option>
          <option value="annual">{year} uniquement</option>
          <option value="common">Quatre échéances</option>
          <option value="large">Au moins 1 000 ha</option>
          <option value="high_coverage">Couverture ≥ 98 %</option>
        </select>
      </div>
      <p>
        France métropolitaine · {scope === "annual" ? year : "2021 à 2025"} ·{" "}
        <b>
          {stats.positives} baisses sur {stats.n} récoltes vérifiables
        </b>{" "}
        pour {stats.issued} prévisions émises. {stats.departments} départements
        et {stats.station_years} couples station et année.
      </p>
      {scope === "common" && (
        <p>
          Seules les récoltes avec une prévision aux quatre échéances sont
          retenues après coup. Le score concerne l’échéance choisie.
        </p>
      )}
      {scope === "common" && stability && (
        <StabilityNote
          rows={stability.filter((r) => r.horizon === issue.horizon)}
        />
      )}
      {scope === "large" && (
        <p>
          Surface de référence du vignoble départemental d’au moins 1 000 ha.
        </p>
      )}
      {scope === "high_coverage" && (
        <p>
          Au moins 98 % des jours avec relevés complets pour la pluie comme pour
          les températures.
        </p>
      )}
      <table>
        <thead>
          <tr>
            <th>Modèle</th>
            <th>Risque ici</th>
            <th>Écart</th>
            <th>Brier</th>
          </tr>
        </thead>
        <tbody>
          {(Object.keys(models) as Model[]).map((model) => {
            const key = groups.find((k) => model === "no_" + k);
            const score = stats.brier[model];
            return (
              <tr key={model} data-multi={model === "multi"}>
                <th scope="row">{models[model]}</th>
                <td>{rate(issue.probabilities?.[model])}</td>
                <td>{key ? points(issue.effects?.[key]) : "—"}</td>
                <td>{number(score, 4)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        <b>Écart local</b> · Prévision multirisque moins risque après
        réentraînement sans l’aléa, en points de pourcentage. Le bilan choisi ne
        modifie pas les prévisions locales. Ces écarts ne s’additionnent pas et
        ne démontrent aucun lien de cause à effet.
      </p>
      <p>
        <b>Score de Brier</b> · Plus il est bas, plus les prévisions sont
        proches des résultats sur les mêmes récoltes du bilan.
      </p>
      <details>
        <summary>Comment les modèles sont-ils évalués ?</summary>
        <p>
          La fréquence correspond aux baisses dans l’apprentissage. La météo de
          référence utilise la température moyenne du dernier mois, la pluie
          cumulée, le gel et la chaleur dès 25 °C. Les autres modèles utilisent
          tout ou partie des quatre aléas. Le compteur de chaleur en période
          sèche est retiré si l’un de ces deux aléas est exclu.
        </p>
        <p>
          Les régressions logistiques sont ajustées sur les mêmes campagnes
          antérieures jusqu’en {year - 2} pour {year}, hors de la région ciblée
          et des stations qui la desservent. Les relevés des stations peuvent
          différer de ceux des vignes. Les prévisions d’un même printemps ne
          sont pas indépendantes.
        </p>
      </details>
    </section>
  );
}

function Matrix({
  site,
  row,
  issue,
  show,
}: {
  site: Site;
  row: Season;
  issue: Issue;
  show: (y: number, m: number) => void;
}) {
  return (
    <div className="wrMatrix">
      <div className="wrHeading">
        <h3>
          <ChartNoAxesCombined />
          {site.name} · risque de baisse
        </h3>
        <span>Selon l’échéance</span>
      </div>
      <div
        className="wrCells"
        role="group"
        aria-label="Prévisions par campagne et échéance"
      >
        <span />
        {site.seasons.map((s) => (
          <b key={s.year}>{s.year}</b>
        ))}
        {row.issues.map((item, j) => (
          <div key={item.horizon}>
            <span>{date(item.horizon)}</span>
            {site.seasons.map((s) => {
              const p = s.issues[j].probabilities?.multi;
              return (
                <button
                  key={s.year}
                  onClick={() => show(s.year, item.horizon)}
                  aria-pressed={s.year === row.year && item === issue}
                  aria-label={
                    date(item.horizon) +
                    " " +
                    s.year +
                    " · " +
                    (p == null ? "Sans prévision" : rate(p))
                  }
                  data-band={
                    p == null
                      ? "none"
                      : p >= 0.75
                        ? 4
                        : p >= 0.5
                          ? 3
                          : p >= 0.25
                            ? 2
                            : p >= 0.1
                              ? 1
                              : 0
                  }
                >
                  {rate(p)}
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

function Study({
  data,
  code,
  select,
  choose,
  picked,
  token,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const direct = params.get("view") === "multirisque";
  const [scope, setScope] = useState<Scope>(() => {
    const selected = params.get("scope") as Scope;
    return direct &&
      ["annual", "common", "large", "high_coverage"].includes(selected)
      ? selected
      : "summary";
  });
  const [month, setMonth] = useState(() =>
    direct && data.horizons.includes(Number(params.get("month")))
      ? Number(params.get("month"))
      : 8,
  );
  const [layer, view] = useState<Layer>(() =>
    direct && Object.hasOwn(layers, params.get("layer") ?? "")
      ? (params.get("layer") as Layer)
      : "risk",
  );
  const [busy, downloading] = useState(false),
    [error, warn] = useState("");
  const site =
    data.sites.find((s) => s.code === code) ??
    data.sites.find((s) => s.code === "33") ??
    data.sites[0];
  const row =
    site.seasons.find((r) => r.year === picked) ?? site.seasons.at(-1)!;
  const issue = row.issues.find((i) => i.horizon === month)!;
  const stats = (scope === "annual" ? data.annual[row.year] : data[scope])[
    month
  ];
  const path =
    "?" +
    new URLSearchParams({
      view: "multirisque",
      crop: "wine",
      zone: site.code,
      year: String(row.year),
      month: String(month),
      layer,
      ...(scope === "summary" ? {} : { scope }),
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
      await archive(token, data, "multirisque");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  const values = Object.fromEntries(
    data.sites.map((s) => {
      const y = s.seasons.find((y) => y.year === row.year)!;
      return [
        s.code,
        value(
          layer,
          y,
          y.issues.find((i) => i.horizon === month)!,
        ),
      ];
    }),
  );
  const hazard = layer === "risk" || layer === "event" ? null : hazards[layer];
  return (
    <>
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
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={row.year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {data.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Prévision au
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
            onChange={(e) => view(e.target.value as Layer)}
          >
            {Object.entries(layers).map(([v, label]) => (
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
        <p className="csNotice" role="alert">
          {error}
        </p>
      )}
      {row.year !== picked && (
        <p className="csNotice">
          La campagne {picked} est hors période. Affichage de {row.year}.
        </p>
      )}
      <div className="wrBody">
        <div className="wrLeft">
          <div className="wrHeading wrMapHead">
            <h3>
              <MapPin />
              {layers[layer]}
            </h3>
            <span>
              {Object.values(values).filter((v) => v != null).length} /{" "}
              {data.sites.length} départements
            </span>
          </div>
          <div className="wrMap">
            <HarvestMap
              selected={site.code}
              select={select}
              year={row.year}
              values={values}
              mode={layer === "risk" || layer === "event" ? layer : undefined}
              delta={false}
              unit={layer === "rain" ? "mm" : "jours"}
              fixedCuts={hazard?.limits}
              ariaLabel={layers[layer] + " · " + row.year}
            />
          </div>
          <Matrix
            {...{ site, row, issue }}
            show={(y, m) => {
              choose(y);
              setMonth(m);
            }}
          />
        </div>
        <div className="wrRight">
          <section className="wrLocal">
            <div className="wrHeading">
              <h3>
                {site.code} · {site.name}
              </h3>
              <span>
                Vigne · {date(month)} {row.year}
              </span>
            </div>
            <div className="wrCompare">
              <div>
                <span>Prévision multirisque</span>
                <strong>{rate(issue.probabilities?.multi)}</strong>
                <small>Baisse d’au moins 10 %</small>
              </div>
              <div data-loss={row.actual === 1}>
                <span>Rendement observé</span>
                <strong>{percent(row.change_pct)}</strong>
                <small>Par rapport aux cinq années précédentes</small>
              </div>
            </div>
            {issue.reason && (
              <p className="wrReason" role="status">
                {issue.reason}
              </p>
            )}
            <p>
              {site.station_name} · station SYNOP à{" "}
              {number(site.distance_km, 1)} km du point de référence.
            </p>
            <a
              className="wrFusion"
              href={`?view=fusion&crop=wine&zone=${site.code}&year=${row.year}&month=${month}&panel=regional`}
            >
              <Satellite /> Comparer avec le sol et les images satellites{" "}
              <ArrowUpRight />
            </a>
            <details>
              <summary>Données de la prévision</summary>
              <p>
                Récolte départementale par hectare. Surface viticole de
                référence {issue.area_year} ·{" "}
                {issue.area_ha == null
                  ? "indisponible"
                  : number(issue.area_ha, 1) + " ha"}
                .
              </p>
              {issue.probabilities && (
                <p>
                  Apprentissage sur {issue.train_n} récoltes jusqu’en{" "}
                  {issue.last_year}, hors région {place("r" + site.region)} et
                  stations partagées.{" "}
                  {issue.available && (
                    <>
                      Dernière édition utilisée le {dateLabel(issue.available)}.
                    </>
                  )}
                </p>
              )}
              <p>
                Seules les observations disponibles avant l’échéance peuvent
                être utilisées. Ce modèle combine les relevés météorologiques.
                La vue de comparaison ajoute le sol et les images satellites.
              </p>
              {site.vineyard && (
                <a
                  href={
                    "?view=stations&crop=wine&zone=" +
                    site.code +
                    "&year=" +
                    row.year
                  }
                >
                  Explorer les stations et les images de vigne <ArrowUpRight />
                </a>
              )}
            </details>
          </section>
          <Exposures
            {...{ issue, layer, view }}
            series={
              issue.observed ? data.series[issue.observed.series_key] : []
            }
          />
          <Benchmarks
            {...{ issue, stats, scope }}
            year={row.year}
            stability={data.stability}
            change={setScope}
          />
        </div>
      </div>
    </>
  );
}

export function WineRisks(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-risks")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace wrWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des risques viticoles…
        </div>
      )}
    </div>
  );
}
