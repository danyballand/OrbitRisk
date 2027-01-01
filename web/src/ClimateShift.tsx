import { useEffect, useState } from "react";
import { ArrowLeftRight, Pause, Play } from "lucide-react";
import { AnalogMap } from "./AnalogMap";
import { number } from "./harvestData";
import {
  climateProfiles,
  keyOf,
  lookup,
  sign,
  type Climate,
  type ClimateSite,
  type ClimateRow,
  type Props,
} from "./observatoryData";

function windowMean(rows: (ClimateRow & { year: number })[], end: number) {
  const window = rows.filter((r) => r.year <= end && r.year > end - 10);
  function mean(key: keyof ClimateRow) {
    return window.reduce((a, r) => a + r[key], 0) / window.length;
  }
  return {
    score: mean("score"),
    score50: mean("score50"),
    score90: mean("score90"),
    temp: mean("temp"),
    rain: mean("rain"),
    hot: mean("hot"),
    soil: mean("soil"),
  };
}
const weights = { score50: "50 %", score: "70 %", score90: "90 %" };
const indicators = [
  ["temp", "Température", "°C"],
  ["rain", "Pluie annuelle", "mm"],
  ["hot", "Jours ≥ 30 °C", "j"],
  ["soil", "Saturation racinaire", "%"],
] as const;
export function ClimateShift({
  data,
  query,
  update,
  download,
}: Props<Climate>) {
  const [playing, toggle] = useState(false);
  const profile = keyOf(climateProfiles, query.profile, "pinot");
  const weight = keyOf(
    Object.keys(weights) as (keyof typeof weights)[],
    query.weight,
    "score",
  );
  const p = data.profiles[profile];
  const { sites, baseline } = data;
  const site = lookup(sites, (s) => s.id, query.site || "dinard");
  const other = sites.filter((s) => s.id !== site.id);
  const comparison = lookup(other, (s) => s.id, query.compare || "bordeaux");
  const periods = data.years.filter((y) => y >= baseline[1] + 10);
  const year = lookup(periods, (y) => y, query.year, periods.at(-1)!);
  const period = String(year - 9) + "–" + year;
  const first = baseline.join("–");
  const current = (s: ClimateSite) =>
    windowMean(s.profiles[profile].annual, year);
  const change = (s: ClimateSite) =>
    current(s)[weight] - s.profiles[profile].baseline[weight];
  const ordered = [...sites].sort((a, b) => change(b) - change(a));
  const [base, now] = [site.profiles[profile].baseline, current(site)];
  const [peerBase, peerNow] = [
    comparison.profiles[profile].baseline,
    current(comparison),
  ];
  const points = sites.map((s) => ({
    id: s.id,
    lat: s.lat,
    lon: s.lon,
    name: s.name,
    score: change(s),
  }));
  function select(id: string) {
    update({
      site: id,
      compare: id === comparison.id ? site.id : comparison.id,
    });
  }
  const next = periods[periods.indexOf(year) + 1];
  useEffect(() => {
    if (!playing) return;
    if (!next) {
      toggle(false);
      return;
    }
    const t = window.setTimeout(() => update({ year: String(next) }), 850);
    return () => window.clearTimeout(t);
  }, [playing, next, update]);
  function choose(y: number) {
    toggle(false);
    update({ year: String(y) });
  }
  const chartYears = data.years.filter((y) => y >= baseline[1]);
  const x = (y: number) =>
    32 + ((y - baseline[1]) / (chartYears.length - 1)) * 535;
  const y = (s: number) => 127 - s * 1.14;
  function track(s: ClimateSite) {
    const series = s.profiles[profile].annual;
    return chartYears
      .map((t) => [x(t), y(windowMean(series, t)[weight])].join(","))
      .join(" ");
  }
  const season =
    site.lat < 0
      ? p.season === "long"
        ? "octobre à avril"
        : "octobre à janvier"
      : p.season === "long"
        ? "avril à octobre"
        : "avril à juillet";
  return (
    <>
      <div className="obTools">
        <label>
          Profil climatique
          <select
            value={profile}
            onChange={(e) => update({ profile: e.target.value })}
          >
            {climateProfiles.map((k) => (
              <option key={k} value={k}>
                {data.profiles[k].title}
              </option>
            ))}
          </select>
        </label>
        <label>
          Site étudié
          <select value={site.id} onChange={(e) => select(e.target.value)}>
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} · {s.country}
              </option>
            ))}
          </select>
        </label>
        <label>
          Comparer à
          <select
            value={comparison.id}
            onChange={(e) => update({ compare: e.target.value })}
          >
            {other.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} · {s.country}
              </option>
            ))}
          </select>
        </label>
        <label>
          Poids de la température
          <select
            value={weight}
            onChange={(e) => update({ weight: e.target.value })}
          >
            {Object.entries(weights).map(([v, n]) => (
              <option value={v} key={v}>
                {n}
              </option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid">
        <div className="obCol">
          <article>
            <header>
              <h3>Évolution de la compatibilité climatique</h3>
              <span>
                {sites.length} sites ·{" "}
                {new Set(sites.map((s) => s.country)).size} pays
              </span>
            </header>
            <div className="obWorld">
              <AnalogMap
                points={points}
                selected={site.id}
                reference=""
                onSelect={select}
                changes
              />
            </div>
            <div className="obPeriod">
              <button
                aria-label={playing ? "Suspendre" : "Lire les décennies"}
                onClick={() => {
                  if (!playing && !next) choose(periods[0]);
                  toggle(!playing);
                }}
              >
                {playing ? <Pause /> : <Play />}
              </button>
              <label>
                <span>
                  Référence {first} <b>{period}</b>
                </span>
                <input
                  aria-label="Dernière année de la décennie"
                  type="range"
                  min={periods[0]}
                  max={periods.at(-1)}
                  value={year}
                  onChange={(e) => choose(Number(e.target.value))}
                />
              </label>
            </div>
          </article>
          <article>
            <header>
              <h3>Score sur dix saisons glissantes</h3>
              <span>Sur 100</span>
            </header>
            <div className="obLegend">
              <b>
                {site.name} · {number(now[weight], 1)}
              </b>
              <b>
                {comparison.name} · {number(peerNow[weight], 1)}
              </b>
            </div>
            <svg
              className="obLines"
              viewBox="0 0 595 151"
              role="img"
              aria-label="Évolution des scores par dernière année de la décennie"
            >
              {[0, 25, 50, 75, 100].map((n) => (
                <g key={n}>
                  <text x={25} y={y(n) + 4} textAnchor="end">
                    {n}
                  </text>
                  <line x1={32} x2={567} y1={y(n)} y2={y(n)} />
                </g>
              ))}
              {[baseline[1], 2000, 2010, 2020, chartYears.at(-1)!].map((t) => (
                <text x={x(t)} y={146} key={t} textAnchor="middle">
                  {t}
                </text>
              ))}
              <line
                className="obGuide"
                x1={x(year)}
                x2={x(year)}
                y1="8"
                y2="130"
              />
              {[site, comparison].map((s, i) => (
                <g key={s.id} style={{ color: i ? "#6548b2" : "#007866" }}>
                  <polyline points={track(s)} />
                  <circle
                    cx={x(year)}
                    cy={y(current(s)[weight])}
                    r={4}
                    fill="currentColor"
                  />
                </g>
              ))}
            </svg>
          </article>
        </div>
        <div className="obCol">
          <article>
            <header>
              <h3>
                {site.name} · {site.country}
              </h3>
              <button onClick={() => select(comparison.id)}>
                <ArrowLeftRight /> Inverser
              </button>
            </header>
            <div className="obMetrics">
              <div>
                {first}
                <strong>{number(base[weight], 2)}</strong>
              </div>
              <div>
                {period}
                <strong>{number(now[weight], 2)}</strong>
              </div>
              <div>
                Écart<strong>{sign(change(site), 2)} pt</strong>
              </div>
            </div>
            <p>
              {comparison.name} · le score passe de {number(peerBase[weight])} à{" "}
              {number(peerNow[weight])} sur 100 ({sign(change(comparison), 2)}{" "}
              pt).
            </p>
            <table>
              <caption>
                Conditions locales · {site.name} · {season}
              </caption>
              <thead>
                <tr>
                  <th>Mesure</th>
                  <th>{first}</th>
                  <th>{period}</th>
                  <th>Écart</th>
                </tr>
              </thead>
              <tbody>
                {indicators.map(([k, label, unit]) => (
                  <tr key={k}>
                    <th>
                      {label} ({unit})
                    </th>
                    <td>{number(base[k], 1)}</td>
                    <td>{number(now[k], 1)}</td>
                    <td>{sign(now[k] - base[k])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              Le profil choisi vise {p.low} à {p.high} °C en saison et {p.dry} à{" "}
              {p.wet} mm de pluie par an. Les jours chauds et l’eau du sol
              apportent du contexte. Le score ne prédit pas le rendement.
            </p>
            <details>
              <summary>Sources et sensibilité du score</summary>
              <p>
                NASA POWER · MERRA-2, point à {number(site.lat, 3)}°,{" "}
                {number(site.lon, 3)}°. Les valeurs sont des estimations sur
                grille. Chaque point représente son environnement proche. Les
                saisons du sud commencent en octobre de l’année précédente. La
                pluie couvre l’année civile.
              </p>
              <p>
                On calcule le score chaque année avant de prendre la moyenne sur
                dix ans. L’effet thermique décroît jusqu’à zéro à 4 °C hors
                plage et celui de la pluie à 400 mm. Les écarts pour les trois
                poids de température sont les suivants.
              </p>
              <div className="obMetrics">
                {Object.entries(weights).map(([k, label]) => (
                  <div key={k}>
                    {label}
                    <strong>
                      {sign(
                        now[k as keyof typeof weights] -
                          base[k as keyof typeof weights],
                        2,
                      )}{" "}
                      pt
                    </strong>
                  </div>
                ))}
              </div>
            </details>
          </article>
          <article>
            <header>
              <h3>Sites classés par évolution</h3>
              <span>{period}</span>
            </header>
            <div className="obList">
              {ordered.map((s) => (
                <button
                  key={s.id}
                  aria-pressed={site.id === s.id}
                  onClick={() => select(s.id)}
                >
                  <span>
                    {s.name} · {s.country}
                  </span>
                  <b>{sign(change(s), 2)} pt</b>
                </button>
              ))}
            </div>
          </article>
        </div>
      </div>
    </>
  );
}
