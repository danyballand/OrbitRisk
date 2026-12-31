import {
  SiteSettings,
  SiteMethod,
  Factors,
  FixedInfo,
  Ground,
} from "./AtlasSite";
import {
  fixedMetric,
  completeSite,
  provider,
  readRules,
  soilKeys,
  terrainKeys,
} from "./siteData";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  FileJson,
  Pause,
  Play,
  Satellite,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { AtlasMap } from "./AtlasMap";
import presets from "./atlasAreas.json";
import { number as n } from "./data";
import {
  annual,
  compare,
  diff,
  exportAtlas,
  format,
  isLand,
  localCuts,
  metrics,
  period,
  profiles,
  scale,
  unit,
  windowValues,
  type Metric,
  type Profile,
  type Report,
} from "./atlasData";

const noop = () => {};
const keys = Object.keys(metrics) as Metric[];
function Calendar({ report, profile }: { report: Report; profile: Profile }) {
  const north = report.cells.some((c) => c.properties.lat >= 0),
    south = report.cells.some((c) => c.properties.lat < 0);
  const long = profile.season === "long";
  const a = long ? "avril à octobre" : "avril à juillet",
    b = long ? "octobre à avril" : "octobre à janvier";
  return (
    <>
      {north && south
        ? "Nord · " + a + " / Sud · " + b
        : north
          ? a
          : b + " (année de fin)"}
    </>
  );
}
function Settings({
  profile,
  combined,
  apply,
  close,
}: {
  profile: Profile;
  combined: boolean;
  apply: (v: Profile) => void;
  close: () => void;
}) {
  const [bad, warn] = useState("");
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    form.current?.scrollIntoView({ block: "nearest" });
  }, []);
  const fields = [
    ["low", "Température minimale"],
    ["high", "Température maximale"],
    ["dry", "Pluie minimale"],
    ["wet", "Pluie maximale"],
  ] as const;
  return (
    <form
      ref={form}
      className="atTuning"
      onSubmit={(e) => {
        e.preventDefault();
        const inputs = new FormData(e.currentTarget);
        const v = { ...profile };
        for (const [k] of fields) v[k] = Number(inputs.get(k));
        v.weight = Number(inputs.get("weight"));
        if (v.low > v.high || v.dry > v.wet) {
          warn("Le minimum doit être inférieur ou égal au maximum.");
          return;
        }
        if (combined) {
          const settings = readRules(inputs, profile);
          if (!settings) {
            warn(
              "Vérifie les plages et garde un poids positif pour le climat ou le soleil.",
            );
            return;
          }
          v.rules = settings;
        }
        apply(v);
        close();
      }}
    >
      <div className="atLine">
        <b>Plages cibles</b>
        <button type="button" aria-label="Fermer les réglages" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        Les plages portent sur la température moyenne de saison et la pluie
        annuelle. Chaque critère donne tous ses points dans sa plage. Les points
        diminuent ensuite jusqu’à zéro à 4 °C ou 400 mm de la limite la plus
        proche.
      </p>
      <div className="atParams">
        {fields.map(([k, label], i) => (
          <label key={k}>
            {label} ({i < 2 ? "°C" : "mm"})
            <input
              required
              type="number"
              step={i < 2 ? 0.1 : 1}
              min={i < 2 ? -60 : 0}
              max={i < 2 ? 60 : 20000}
              name={k}
              defaultValue={profile[k]}
            />
          </label>
        ))}
      </div>
      <label>
        Poids de la température (%)
        <input
          type="number"
          name="weight"
          min="0"
          max="100"
          step="1"
          defaultValue={profile.weight}
          required
        />
      </label>
      <small>La pluie reçoit les points restants.</small>
      {combined && <SiteSettings profile={profile} />}
      {bad && <p role="alert">{bad}</p>}
      <div className="atLine">
        <button
          type="button"
          onClick={() => {
            apply(profiles.find((p) => p.title === profile.title)!);
            close();
          }}
        >
          Réinitialiser
        </button>
        <button className="atPrimary">Appliquer</button>
      </div>
    </form>
  );
}

function Sparkline({
  values,
  years,
  from,
  to,
  span,
  metric,
}: {
  values: (number | null)[];
  years: number[];
  from: number;
  to: number;
  span: number;
  metric: Metric;
}) {
  const valid = values.filter((v): v is number => v != null);
  const [index, focus] = useState<number>();
  if (!valid.length) return <small>Aucune donnée sur cette maille.</small>;
  const lo = Math.min(...valid),
    hi = Math.max(...valid);
  const current = index ?? to + span - 1;
  return (
    <div className="atSpark">
      <div className="atLine">
        <small>Valeurs annuelles</small>
        <b>
          {years[current]} · {format(values[current], metric)}
        </b>
      </div>
      <div className="atBars" onMouseLeave={() => focus(undefined)}>
        {years.map((year, i) => {
          const v = values[i];
          const label = year + " · " + format(v, metric);
          return (
            <button
              key={year}
              aria-label={label}
              title={label}
              onFocus={() => focus(i)}
              onBlur={() => focus(undefined)}
              onMouseEnter={() => focus(i)}
              onClick={() => focus(i)}
              data-window={
                i >= to && i < to + span
                  ? "after"
                  : i >= from && i < from + span
                    ? "before"
                    : "rest"
              }
            >
              <i
                style={{
                  height:
                    (v == null
                      ? 0
                      : lo === hi
                        ? 50
                        : 9 + (91 * (v - lo)) / (hi - lo)) + "%",
                }}
              />
            </button>
          );
        })}
      </div>
      <div className="atLine">
        <small>{years[0]}</small>
        <small>
          {format(lo, metric)} à {format(hi, metric)}
        </small>
        <small>{years.at(-1)}</small>
      </div>
    </div>
  );
}

export function AtlasResults({ report }: { report: Report }) {
  // Only link preset boundaries. A study name is user-editable and a custom
  // polygon must never be treated as an entire administrative unit.
  const preset = useMemo(() => {
    const geometry = JSON.stringify(report.query.zone.geometry.coordinates);
    return presets.find(
      (area) =>
        area.geometry.type === report.query.zone.geometry.type &&
        JSON.stringify(area.geometry.coordinates) === geometry,
    );
  }, [report]);
  const enriched = completeSite(report);
  const primary = enriched ? "combined" : "score";
  const [metric, change] = useState<Metric>(primary);
  const fixed = fixedMetric(metric);
  const combined = metric === "combined";
  const [profile, setProfile] = useState(profiles[0]);
  const [edit, tune] = useState(false);
  const [cell, pick] = useState<number>();
  const [mode, show] = useState<"change" | "after">("change");
  const [local, contrast] = useState(false);
  const side = useRef<HTMLElement>(null);
  const [playing, play] = useState(false);
  const land = isLand(metric);
  const data = useMemo(
    () => annual(report, metric, profile),
    [report, metric, profile],
  );
  const { years } = data;
  const count = fixed ? 1 : years.length;
  const [duration, size] = useState(report.years.length >= 20 ? 10 : 1);
  const [reference, start] = useState(0);
  const [comparison, end] = useState(count - duration);
  const [from, to, span] = fixed
    ? [0, 0, 1]
    : [reference, comparison, duration];
  const single = count === 1;
  const delta = !single && mode === "change";
  const earliest = single ? 0 : from + span;
  const last = count - span;
  const a = fixed ? "" : period(years[from], span),
    b = fixed ? "Référence fixe" : period(years[to], span);
  const summary = useMemo(
    () => compare(data, metric, from, to, span),
    [data, metric, from, to, span],
  );
  const availableCuts = useMemo(
    () =>
      !delta && (fixed || combined || metric === "solar")
        ? localCuts(data, span)
        : undefined,
    [delta, fixed, combined, metric, data, span],
  );
  const legend = useMemo(
    () => scale(metric, delta, local ? availableCuts : undefined),
    [metric, delta, local, availableCuts],
  );
  const grid = useMemo(
    () => ({
      type: "FeatureCollection" as const,
      features: report.cells.map((c, i) => {
        const row = summary.rows[i],
          value = delta ? row.change : row.after;
        return {
          type: c.type,
          geometry: c.geometry,
          properties: {
            id: i,
            label:
              "Maille " +
              (i + 1) +
              " · " +
              (value === null ? "Sans données" : format(value, metric, delta)),
            color: legend.color(value),
          },
        };
      }),
    }),
    [report, summary, legend, metric, delta],
  );
  useEffect(() => {
    if (!playing) return;
    if (to >= last) {
      play(false);
      return;
    }
    const timeout = window.setTimeout(() => end(to + 1), 750);
    return () => window.clearTimeout(timeout);
  }, [playing, to, last]);
  function range(length: number, width: number) {
    play(false);
    size(width);
    start(0);
    end(length - width);
  }
  function choose(k: Metric) {
    if (isLand(k) !== land) {
      const n = isLand(k) ? report.landYears.length : report.years.length;
      range(n, n >= 20 ? 10 : 1);
    }
    play(false);
    change(k);
    if (side.current) side.current.scrollTop = 0;
    tune(false);
  }
  const selected =
    cell === undefined ? undefined : report.cells[cell].properties;
  const inspected = cell === undefined ? summary : summary.rows[cell];
  const siteSeries =
    cell === undefined ? data.mean : data.series.map((line) => line[cell]);
  const percent = (km: number) =>
    summary.area ? n((km * 100) / summary.area, 1) + " %" : "—";
  const { gain, loss, area } = summary;
  const cut = metrics[metric].middle;
  const score = metric === "score" || combined;
  function exportData(type: "csv" | "geojson") {
    exportAtlas(type, report, metric, profile, data, summary, from, to, span);
  }
  return (
    <div className="atResult">
      <div className="atOptions">
        <label>
          Profil agricole
          <select
            aria-label="Profil agricole"
            value={profile.title}
            onChange={(e) => {
              setProfile(profiles.find((p) => p.title === e.target.value)!);
              choose(metric === "score" ? "score" : primary);
            }}
          >
            {profiles.map((p) => (
              <option key={p.title}>{p.title}</option>
            ))}
          </select>
        </label>
        <label>
          Indicateur
          <select
            aria-label="Indicateur régional"
            value={metric}
            onChange={(e) => choose(e.target.value as Metric)}
          >
            {keys
              .filter(
                (k) =>
                  !fixedMetric(k) &&
                  !isLand(k) &&
                  (k !== "combined" || enriched) &&
                  (k !== "solar" || report.site?.solar),
              )
              .map((k) => (
                <option key={k} value={k}>
                  {metrics[k].name}
                </option>
              ))}
            {report.site?.soil && (
              <optgroup label="Sol · 0–5 cm">
                {soilKeys.map((k) => (
                  <option key={k} value={k}>
                    {metrics[k].name}
                  </option>
                ))}
              </optgroup>
            )}
            {report.site?.terrain && (
              <optgroup label="Relief">
                {terrainKeys.map((k) => (
                  <option key={k} value={k}>
                    {metrics[k].name}
                  </option>
                ))}
              </optgroup>
            )}
            {!!report.landYears.length && (
              <optgroup label="Satellite">
                {keys.filter(isLand).map((k) => (
                  <option key={k} value={k}>
                    {metrics[k].name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        {fixed ? (
          <FixedInfo metric={metric} />
        ) : (
          <>
            <label>
              Moyenne
              <select
                aria-label="Durée de comparaison"
                value={span}
                onChange={(e) => range(count, Number(e.target.value))}
              >
                {[1, 3, 5, 10, 15, 20]
                  .filter((y) => y === 1 || y * 2 <= count)
                  .map((y) => (
                    <option key={y} value={y}>
                      {y === 1 ? "1 an" : y + " ans"}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Référence
              <select
                aria-label="Référence régionale"
                disabled={single}
                value={from}
                onChange={(e) => {
                  const i = Number(e.target.value);
                  play(false);
                  start(i);
                  end(Math.max(i + span, to));
                }}
              >
                {years
                  .slice(0, Math.max(1, count - 2 * span + 1))
                  .map((year, i) => (
                    <option key={year} value={i}>
                      {period(year, span)}
                    </option>
                  ))}
              </select>
            </label>
            <div className="atSwitch">
              <button
                aria-pressed={delta}
                disabled={single}
                onClick={() => show("change")}
              >
                Évolution
              </button>
              <button aria-pressed={!delta} onClick={() => show("after")}>
                Valeurs
              </button>
            </div>
          </>
        )}
      </div>
      {report.warnings.map((msg) => (
        <p role="status" key={msg}>
          {msg}
        </p>
      ))}
      <div className="atBody">
        <div className="atLeft">
          <div className="atStage">
            <AtlasMap
              zone={report.query.zone}
              selected={cell}
              select={pick}
              grid={grid}
              add={noop}
            />
          </div>
          <div className="atLegend">
            {availableCuts && (
              <label title="Seuils calculés sur les mailles de la première et de la dernière fenêtre. Décoche pour comparer les couleurs entre régions.">
                <input
                  type="checkbox"
                  checked={local}
                  onChange={(e) => contrast(e.target.checked)}
                />
                Échelle locale
              </label>
            )}
            <span>
              {delta ? "Écart" : "Valeur"} · {unit(metric, delta)}
            </span>
            <div>
              <div className="atPalette">
                {legend.palette.map((c) => (
                  <i style={{ background: c }} key={c} />
                ))}
              </div>
              <div className="atTicks">
                {legend.cuts.map((v) => (
                  <span key={v}>
                    {v > 0 && delta ? "+" : ""}
                    {n(v, 2)}
                  </span>
                ))}
              </div>
            </div>
            <span>
              <i style={{ background: legend.noValue }} />
              Sans données
            </span>
          </div>
          {fixed ? (
            <div className="atFixedFoot">
              <b>
                {n(area)} km² renseignés · {n((area * 100) / report.km2, 1)} %
                de la zone.{" "}
              </b>
              Moyenne des points valides par maille. Les données de sol et de
              relief restent constantes sur toute la période.
            </div>
          ) : (
            <div className="atPlayer">
              <button
                aria-label={playing ? "Pause" : "Animer la carte"}
                disabled={earliest === last}
                className="atPrimary"
                onClick={() => {
                  if (!playing && to === last) end(earliest);
                  play(!playing);
                }}
              >
                {playing ? <Pause /> : <Play />}
              </button>
              <button
                disabled={to <= earliest}
                aria-label="Période précédente"
                onClick={() => {
                  play(false);
                  end(to - 1);
                }}
              >
                <ChevronLeft />
              </button>
              <div>
                <input
                  aria-label="Période observée"
                  aria-valuetext={b}
                  type="range"
                  min={earliest}
                  max={last}
                  value={to}
                  disabled={earliest === last}
                  onChange={(e) => {
                    play(false);
                    end(Number(e.target.value));
                  }}
                />
                <div className="atLine">
                  <small>{period(years[earliest], span)}</small>
                  {last !== earliest && (
                    <small>{period(years[last], span)}</small>
                  )}
                </div>
              </div>
              <button
                disabled={to >= last}
                aria-label="Période suivante"
                onClick={() => {
                  play(false);
                  end(to + 1);
                }}
              >
                <ChevronRight />
              </button>
              <select
                aria-label="Comparaison régionale"
                value={to}
                onChange={(e) => {
                  play(false);
                  end(Number(e.target.value));
                }}
              >
                {years.slice(earliest, last + 1).map((y, i) => (
                  <option key={y} value={i + earliest}>
                    {period(y, span)}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        <aside className="atSide" ref={side}>
          <div className="atLine">
            <h3>
              {selected ? "Maille " + (selected.id + 1) : report.query.name}
            </h3>
            {selected && (
              <button
                aria-label="Retour au territoire"
                onClick={() => pick(undefined)}
              >
                <X />
              </button>
            )}
          </div>
          <small>
            {selected
              ? selected.lat +
                "°, " +
                selected.lon +
                "° · " +
                n(selected.km2, 2) +
                " km²"
              : n(report.cells.length) + " mailles · " + n(report.km2) + " km²"}
          </small>
          <div className="atOverview">
            <b>{metrics[metric].name}</b>
            <div className="atValues" data-solar={metric === "solar"}>
              {!single && (
                <>
                  <div>
                    <small>{a}</small>
                    <strong>{format(inspected.before, metric)}</strong>
                  </div>
                  <ArrowRight />
                </>
              )}
              <div>
                <small>{b}</small>
                <strong>{format(inspected.after, metric)}</strong>
              </div>
              {!single && (
                <b data-dir={(inspected.change ?? 0) < 0 ? "minus" : "plus"}>
                  {format(inspected.change, metric, true)}
                </b>
              )}
            </div>
          </div>
          {score && (
            <div className="atNote">
              Score indicatif sur 100 ·{" "}
              <Calendar report={report} profile={profile} />.{" "}
              {combined
                ? "Seuls le climat et le soleil varient dans le temps. Le score ne prédit pas le rendement."
                : "Le rendement dépend aussi du sol et des pratiques."}
            </div>
          )}
          {!score && !land && !fixed && (
            <div className="atNote">
              {metric === "rain" ? (
                "Cumul sur l’année civile."
              ) : (
                <>
                  Saison étudiée ·{" "}
                  <Calendar report={report} profile={profile} />.
                  {metric === "solar" &&
                    " Énergie moyenne reçue par jour sur une surface horizontale, sans correction du relief."}
                </>
              )}
            </div>
          )}
          {land && (
            <div className="atNote">
              Sentinel-2 · part des échantillons classés sur les mêmes
              emplacements.{metric === "crop" && " Toutes cultures confondues."}
            </div>
          )}
          {fixed ? (
            <>
              <div className="atNote">
                {metric === "exposure"
                  ? "Part des points inclinés d’au moins 2° vers l’équateur (±60°). Le relief plat est inclus dans le total."
                  : provider(metric) === "soil"
                    ? "Estimations des 5 premiers centimètres du sol. Les fractions de texture sont exprimées en masse."
                    : "Modèle de surface qui inclut la végétation et le bâti. Les eaux sont exclues."}
                {!selected && " Clique sur une maille pour voir sa couverture."}
              </div>
              <Ground
                report={report}
                cell={cell}
                metric={metric}
                choose={choose}
              />
            </>
          ) : selected ? (
            <>
              <div className="atDetail">
                {(land
                  ? (["crop", "built", "water"] as const)
                  : ([
                      "temp",
                      "rain",
                      "deficit",
                      ...(report.site?.solar ? ["solar" as const] : []),
                    ] as const)
                ).map((k) => {
                  const series =
                    report.layers[
                      k === "temp" || k === "deficit" || k === "solar"
                        ? k + "_" + profile.season
                        : k
                    ];
                  const before = windowValues(series, selected.id, from, span),
                    after = windowValues(series, selected.id, to, span);
                  return (
                    <button key={k} onClick={() => choose(k)}>
                      <span>{metrics[k].name}</span>
                      <b>{format(after, k)}</b>
                      {!single && (
                        <span>{format(diff(before, after), k, true)}</span>
                      )}
                    </button>
                  );
                })}
              </div>
              {land && (
                <small>
                  {n(selected.samples ?? 0)} points valides · couverture{" "}
                  {selected.coverage == null
                    ? "inconnue"
                    : n(selected.coverage, 1) + " %"}
                </small>
              )}
              <a
                className="atPhotoLink"
                href={
                  "?view=monde&lat=" +
                  selected.lat +
                  "&lon=" +
                  selected.lon +
                  "&year=" +
                  years[to + span - 1]
                }
                target="_blank"
                rel="noreferrer"
              >
                <Satellite />
                Étudier ce point dans Satellite et météo
              </a>
            </>
          ) : (
            <>
              {!single && area > 0 && (
                <div className="atShares">
                  <div>
                    {[
                      [gain, "Hausse"],
                      [Math.max(0, area - gain - loss), "Stable"],
                      [loss, "Baisse"],
                    ].map(([v, label]) => (
                      <div key={label}>
                        <small>{label}</small>
                        <b>{percent(Number(v))}</b>
                      </div>
                    ))}
                  </div>
                  <div className="atStack">
                    {[gain, Math.max(0, area - gain - loss), loss].map(
                      (s, i) => (
                        <i key={i} style={{ width: (s / area) * 100 + "%" }} />
                      ),
                    )}
                  </div>
                  <small>
                    Stable à ±{n(cut, 2)} {unit(metric, true)} · {n(area)} km²
                    comparables
                  </small>
                </div>
              )}
              {!area && (
                <p role="status">Aucune maille complète sur la période.</p>
              )}
              <small>Clique sur une maille pour examiner ses mesures.</small>
            </>
          )}
          {!fixed && (
            <Sparkline
              key={metric}
              values={siteSeries}
              years={years}
              from={from}
              to={to}
              span={span}
              metric={metric}
            />
          )}
          {score && (
            <div className="atRule">
              <div className="atLine">
                <b>{profile.title}</b>
                <button
                  aria-pressed={edit}
                  onClick={() => {
                    tune(!edit);
                    play(false);
                  }}
                >
                  <SlidersHorizontal />
                  Régler
                </button>
              </div>
              <small>
                {combined && "Climat · "}
                {n(profile.low, 1)} à {n(profile.high, 1)} °C ({profile.weight}{" "}
                %) · {profile.dry} à {profile.wet} mm/an ({100 - profile.weight}{" "}
                %)
              </small>
              {edit && (
                <Settings
                  combined={combined}
                  profile={profile}
                  close={() => tune(false)}
                  apply={setProfile}
                />
              )}
            </div>
          )}
          {combined && (
            <Factors
              report={report}
              ids={data.ids}
              profile={profile}
              cell={cell}
              to={to}
              span={span}
              from={from}
              delta={delta}
              period={b}
              choose={choose}
            />
          )}
          {preset && (
            <a
              className="atPhotoLink"
              href={
                "?view=recoltes&zone=" +
                (preset.properties.code === "53"
                  ? "r53"
                  : preset.properties.code) +
                "&crop=" +
                (profile.eco === 1971
                  ? "potato"
                  : profile.eco === 871
                    ? "carrot"
                    : "wine") +
                "&year=" +
                (fixed ? report.query.end : years[to + span - 1])
              }
            >
              Récoltes observées · {preset.properties.name}
            </a>
          )}
          <div className="atDownload">
            <button onClick={() => exportData("csv")}>
              <Download />
              CSV
            </button>
            <button onClick={() => exportData("geojson")}>
              <FileJson />
              GeoJSON
            </button>
          </div>
          <details className="atMethod">
            <summary>Sources et méthode</summary>
            {!fixed && (
              <p>
                Les périodes ont la même durée et ne se recouvrent pas. La
                courbe donne les valeurs annuelles. La carte montre la moyenne
                de la période sélectionnée ou son écart à la référence.
              </p>
            )}
            <p>
              {fixed
                ? "Calcul sur les mailles renseignées."
                : "Calcul sur les mailles renseignées chaque année pour cet indicateur."}{" "}
              Pondération selon la surface découpée dans le contour. Les mailles
              côtières et les zones très petites restent approximatives.
            </p>
            <p>
              <a target="_blank" rel="noreferrer" href={report.weather.url}>
                {report.weather.source}
              </a>{" "}
              · grille de 1/30° (~3,7 km nord-sud). Moyennes de température
              pondérées par le nombre de jours. Déficit hydrique cumulé sur la
              saison. Pluie cumulée sur l’année civile.
            </p>
            <p>
              Le score moyen résume la proximité annuelle des deux plages
              retenues. Les plages s’inspirent de{" "}
              <a
                href={
                  "https://ecocrop.apps.fao.org/ecocrop/srv/en/dataSheet?id=" +
                  profile.eco
                }
                target="_blank"
                rel="noreferrer"
              >
                FAO EcoCrop
              </a>{" "}
              et, pour la vigne, de{" "}
              <a
                href="https://ives-openscience.eu/wp-content/uploads/2023/03/Climate_Grape_Wine_Jones.pdf"
                target="_blank"
                rel="noreferrer"
              >
                G. Jones
              </a>
              . Les saisons, pondérations et pénalités sont exploratoires. Les
              classes satellite restent indépendantes du score.
            </p>
            {report.site && <SiteMethod site={report.site} />}
            {availableCuts && (
              <p>
                L’échelle locale répartit les moyennes des mailles des première
                et dernière fenêtres en sept classes d’effectifs proches. Les
                couleurs restent comparables pendant la lecture. Décoche cette
                option pour comparer plusieurs territoires.
              </p>
            )}
            {report.land && (
              <p>
                <a target="_blank" rel="noreferrer" href={report.land.url}>
                  {report.land.source}
                </a>{" "}
                · {report.landYears[0]}–{report.landYears.at(-1)}. Aperçus à
                environ 160 m. Minimum de 10 points et de 70 % de couverture
                commune par maille. Les classes ne permettent pas d’identifier
                la variété cultivée.
              </p>
            )}
            <p>
              Exemples de contours administratifs simplifiés à 1 km ·{" "}
              <a
                target="_blank"
                rel="noreferrer"
                href="https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/2025/geojson/"
              >
                Etalab 2025
              </a>
              .
            </p>
          </details>
        </aside>
      </div>
    </div>
  );
}
