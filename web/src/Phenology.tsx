import { useEffect, useRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import {
  AlertMap,
  AlertWorkspace,
  date,
  type AlertProps,
} from "./AlertWorkspace";
import { outcome, pct } from "./alertData";
import { number, percent } from "./harvestData";
import departments from "./harvestDepartments.json";
import {
  type Method,
  type Period,
  type Point,
  type Report,
  type Summary,
  methods,
  descriptions,
} from "./phenologyData";
import type { PilotProps } from "./PilotControls";
import { brier } from "./signalData";
import { months } from "./trainingData";
import { dateLabel } from "./worldData";
import "./phenology.css";

type Props = AlertProps<Report, Method>;
const signed = (value: number | null, digits = 1) =>
  (value != null && value > 0 ? "+" : "") + number(value, digits);

function Vegetation({ series, year }: { series: Point[]; year: number }) {
  // Give missing observations no mark. Only join consecutive, measured months.
  const latest = series.at(-1);
  const step = 390 / series.length;
  const x = (i: number) => 34 + step * (i + 0.5);
  const y = (v: number) => 101 - v * 90;
  return (
    <figure className="pnVegetation">
      <figcaption>
        <strong>Végétation · NDVI</strong>
        <span>{year}</span>
        <span>Historique</span>
      </figcaption>
      <svg
        viewBox="0 0 430 125"
        role="img"
        aria-label={
          "NDVI mensuel du département en " +
          year +
          " et moyenne des mêmes mois depuis 2009 jusqu’en " +
          (year - 1)
        }
      >
        {series.map((p, i) => (
          <g key={p.month}>
            {p.active && (
              <rect
                x={x(i) - step / 2}
                y="11"
                width={step}
                height="90"
                fill="#e1f4ef"
              />
            )}
            <text x={x(i)} y="119" textAnchor="middle">
              {["janv.", "févr.", "mars", "avril", "mai", "juin"][p.month - 1]}
            </text>
          </g>
        ))}
        {[0, 0.5, 1].map((t) => (
          <g key={t}>
            <line
              x1="34"
              y1={y(t)}
              x2="424"
              y2={y(t)}
              stroke="#d4deea"
              strokeWidth="1"
            />
            <text x="26" y={y(t) + 4} textAnchor="end">
              {number(t)}
            </text>
          </g>
        ))}
        {(["normal", "ndvi"] as const).map((field) => (
          <g
            key={field}
            stroke={field === "normal" ? "#596f94" : "#087867"}
            fill="white"
            strokeWidth="2.4"
          >
            {series.map((p, i) => {
              const v = p[field],
                prev = series[i - 1];
              if (v == null) return null;
              return (
                <g key={p.month}>
                  {prev &&
                    prev[field] != null &&
                    prev.month + 1 === p.month && (
                      <line
                        x1={x(i - 1)}
                        y1={y(prev[field])}
                        x2={x(i)}
                        y2={y(v)}
                        strokeDasharray={field === "normal" ? "5 4" : undefined}
                      />
                    )}
                  <circle cx={x(i)} cy={y(v)} r="3.3">
                    <title>
                      {months[p.month - 1]} ·{" "}
                      {field === "normal" ? "Moyenne" : year} · {number(v, 3)}
                    </title>
                  </circle>
                </g>
              );
            })}
          </g>
        ))}
      </svg>
      {latest && latest.ndvi != null && latest.normal != null && (
        <p className="pnDifference">
          En {months[latest.month - 1]}, NDVI de <b>{number(latest.ndvi, 3)}</b>{" "}
          contre {number(latest.normal, 3)} sur {latest.years} ans, soit un
          écart de {signed(latest.ndvi - latest.normal, 3)}.
        </p>
      )}
      <details>
        <summary>Relevés mensuels et effectifs</summary>
        <table aria-label="Valeurs du NDVI">
          <thead>
            <tr>
              <th>Mois</th>
              <th>{year}</th>
              <th>Historique</th>
              <th>Années</th>
              <th>Écart</th>
            </tr>
          </thead>
          <tbody>
            {series.map((p) => (
              <tr key={p.month}>
                <td>{months[p.month - 1]}</td>
                <td>{number(p.ndvi, 3)}</td>
                <td>{number(p.normal, 3)}</td>
                <td>{p.years}</td>
                <td>
                  {p.ndvi == null || p.normal == null
                    ? "—"
                    : signed(p.ndvi - p.normal, 3)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Pour chaque mois, la référence utilise les années valides de 2009 à{" "}
          {year - 1}. Elle exige trois années au minimum. Un tiret indique une
          valeur indisponible.
        </p>
      </details>
    </figure>
  );
}

function Local({
  data,
  code,
  select,
  year,
  period,
  month,
  pick,
  method,
}: Pick<
  Props,
  "data" | "code" | "select" | "year" | "month" | "pick" | "method"
> & { period?: Period }) {
  const row = period?.rows.find((r) => r.department === code);
  const result = row && outcome(row.actual, row.selected[method]);
  const timeline = data.months.map((m) => ({
    m,
    current: data.periods
      .find((p) => p.month === m && p.year === year)
      ?.rows.find((r) => r.department === code),
  }));
  const first = timeline.find(({ current }) => current?.selected[method]);
  const { calendar } = data;
  const params = new URLSearchParams({
    view: "recoltes",
    crop: data.crop,
    zone: code,
    year: String(year),
    mode: "ecart",
  });
  return (
    <section className="alLocal alComparison pnLocal">
      <div className="atLine">
        <select
          aria-label="Département étudié"
          value={code}
          onChange={(e) => select(e.target.value)}
        >
          {departments.map((d) => (
            <option key={d.code} value={d.code}>
              {d.code} · {d.name}
            </option>
          ))}
        </select>
        <a target="_blank" rel="noreferrer" href={"?" + params}>
          Récoltes <ArrowUpRight />
        </a>
      </div>
      {row && period && result ? (
        <>
          <div className="alStatus">
            <b data-status={result.kind}>{result.category.label}</b>
            <span>
              {row.selected[method] ? "Sous surveillance" : "Hors surveillance"}{" "}
              · {data.regions[row.region]}
            </span>
          </div>
          <div className="alValues">
            <div data-active>
              <small>Risque estimé</small>
              <b>{pct(row.predictions[method])}</b>
            </div>
            <div>
              <small>Fréquence</small>
              <b>{pct(row.frequency)}</b>
            </div>
            <div>
              <small>Écart observé</small>
              <b>{percent(row.change_pct)}</b>
            </div>
          </div>
          <p>
            {descriptions[method]} Mesures jusqu’au{" "}
            {dateLabel(period.observed_through)}.
          </p>
          <Vegetation series={row.series} year={year} />
          <p className="pnWindow">
            <strong>{calendar.label}</strong> ·{" "}
            {row.series.some((p) => p.active)
              ? "La zone verte indique les mois observés depuis " +
                months[calendar.start - 1] +
                "."
              : "La fenêtre commence en " +
                months[calendar.start - 1] +
                ". Seules les mesures antérieures sont disponibles."}
          </p>
          {row.x.heat != null && (
            <>
              <div className="alMetrics pnMetrics">
                <span>
                  Chaleur<b>{number(row.x.heat, 1)} °C·j</b>
                </span>
                <span>
                  Écart thermique<b>{signed(row.x.heat_anomaly)} °C·j</b>
                </span>
                <span>
                  Écart de pluie<b>{signed(row.x.rain_anomaly)} mm</b>
                </span>
                <span>
                  Écart d’eau du sol<b>{signed(row.x.water_anomaly)} mm</b>
                </span>
              </div>
              <p>
                Chaleur cumulée en base {number(calendar.base_c)} °C. Écarts par
                rapport à la même période de 2009 à {year - 1} dans le
                département.
              </p>
            </>
          )}
          <p>
            Fréquence calculée sur {number(row.train_n)} cas hors région
            jusqu’en {row.last_year}.
          </p>
        </>
      ) : (
        <p role="status">
          Aucune donnée comparable pour ce département au {date(month)} {year}.
        </p>
      )}
      <div
        className="pnDates"
        role="group"
        aria-label={"Suivi de la campagne " + year}
      >
        {timeline.map(({ m, current }) => {
          const decision =
            current && outcome(current.actual, current.selected[method]);
          return (
            <button
              key={m}
              aria-pressed={month === m}
              onClick={() => pick(m)}
              aria-label={
                date(m) + " · " + (decision?.category.label ?? "Sans données")
              }
            >
              {date(m)}
              <strong>
                <i style={{ background: decision?.category.color }} />
                {current ? pct(current.predictions[method]) : "—"}
              </strong>
            </button>
          );
        })}
      </div>
      {timeline.some((t) => t.current) && (
        <p className="pnFirst">
          {first
            ? "Première alerte de la campagne le " +
              date(first.m) +
              " " +
              year +
              "."
            : "Aucune alerte aux dates disponibles pour cette campagne."}
        </p>
      )}
    </section>
  );
}

function Comparison({
  data,
  summary,
  year,
  region,
  method,
  change,
}: Pick<Props, "year" | "method" | "change" | "data"> & {
  summary: Summary;
  region: string;
}) {
  const scopes = {
    all: "Toutes les campagnes",
    recent: "2022–2025",
    year: "Campagne " + year,
    region: data.regions[region],
  };
  const [scope, setScope] = useState<keyof typeof scopes>("all");
  const scores = {
    all: summary.scores,
    recent: summary.recent,
    year: summary.annual[year],
    region: summary.regional[region],
  }[scope];
  const metrics = scores?.methods[method];
  return (
    <section className="alComparison pnComparison">
      <div className="atLine">
        <h3>Bilan au {date(summary.month)}</h3>
        <select
          aria-label="Périmètre du bilan"
          value={scope}
          onChange={(e) => setScope(e.target.value as keyof typeof scopes)}
        >
          {Object.entries(scopes).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {scores?.n && metrics ? (
        <>
          <p>
            {number(scores.n)} cas comparables · {number(scores.positives)}{" "}
            baisses observées
            {scope === "all" || scope === "region" ? " de 2019 à 2025" : ""}.
          </p>
          <table
            className="alScores"
            aria-label="Comparaison des modèles à date identique"
          >
            <thead>
              <tr>
                <th>Modèle</th>
                <th>Brier</th>
                <th>Alertes</th>
                <th>Baisses détectées</th>
                <th>Fausses alertes</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(methods) as Method[]).map((k) => {
                const s = scores.methods[k];
                return (
                  <tr
                    key={k}
                    data-method={k}
                    data-selected={k === method}
                    onClick={() => change(k)}
                  >
                    <td>
                      <button aria-pressed={method === k}>
                        <i />
                        {methods[k]}
                      </button>
                    </td>
                    <td>{brier(s.brier)}</td>
                    <td>{s.selected}</td>
                    <td>{s.tp}</td>
                    <td>{s.fp}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            Le score de Brier mesure l’erreur des probabilités. Plus il est bas,
            mieux c’est. La fréquence historique obtient{" "}
            {brier(scores.frequency_brier)}.
          </p>
          <div className="alMetrics pnMetrics">
            <span>
              Précision<b>{pct(metrics.precision)}</b>
            </span>
            <span>
              Rappel<b>{pct(metrics.recall)}</b>
            </span>
            <span>
              Baisses manquées<b>{metrics.fn}</b>
            </span>
          </div>
          <p className="alEarly">
            <b>{metrics.tp} baisses détectées</b> pour {metrics.selected}{" "}
            alertes avec {methods[method]}. Un tirage au hasard en détecterait
            en moyenne {number(metrics.expected, 1)}.
          </p>
        </>
      ) : (
        <p>Aucun cas comparable sur ce périmètre.</p>
      )}
    </section>
  );
}

function Results({
  data,
  code,
  select,
  year,
  month,
  method,
  change,
  pick,
}: Props) {
  const detail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (detail.current) detail.current.scrollTop = 0;
  }, [code, year, month]);
  const period = data.periods.find((p) => p.month === month && p.year === year);
  const summary = data.summary.find((s) => s.month === month);
  const region = departments.find((d) => d.code === code)!.region;
  return (
    <div className="alBody">
      <AlertMap
        period={{ year, month, rows: period?.rows ?? [] }}
        code={code}
        select={select}
        riskLabel="Risque estimé"
        read={(r) => ({
          value: r.predictions[method],
          ...outcome(r.actual, r.selected[method]),
        })}
      >
        <div className="pnBudget">
          <strong>{period?.budget ?? 0} départements sous surveillance</strong>
          <span>Les 10 % les plus à risque</span>
        </div>
      </AlertMap>
      <div className="alDetail" ref={detail}>
        <Local {...{ data, period, code, select, year, month, method, pick }} />
        {summary && (
          <Comparison {...{ data, summary, year, region, method, change }} />
        )}
        <section className="alAudit">
          <h3>Méthode et limites</h3>
          <p>
            Une baisse correspond à une perte de rendement d’au moins 10 % par
            rapport aux cinq campagnes précédentes. À chaque date, on surveille
            les 10 % des départements évaluables les plus à risque pour la
            culture, arrondis à l’entier supérieur.
          </p>
          <p>
            Chaque régression logistique exclut la région étudiée et utilise les
            récoltes jusqu’en {year - 2} au plus tard. Le modèle mixte pondère
            la trajectoire à 25 % et la fréquence à 75 %. Les scores restent
            expérimentaux.
          </p>
          <p>
            Le NDVI MODIS décrit la végétation de tout le département. Le modèle
            Calendrier + MODIS utilise le dernier écart à la moyenne historique,
            la moyenne des écarts, leur tendance et leur minimum. Il inclut
            jusqu’à deux mois avant la fenêtre ou utilise le profil hivernal si
            elle n’a pas débuté.
          </p>
          <p>
            La fenêtre nationale est indicative et ne donne pas les stades réels
            des cultures. Certaines dates de publication sont inconnues.
          </p>
        </section>
      </div>
    </div>
  );
}

export function Phenology(props: PilotProps) {
  const requested = new URLSearchParams(location.search).get("method");
  const initial =
    requested && Object.hasOwn(methods, requested)
      ? (requested as Method)
      : "trajectory";
  return (
    <AlertWorkspace<Report, Method>
      {...props}
      view="calendrier"
      methods={methods}
      initial={initial}
      defaultMonth={6}
      Results={Results}
    />
  );
}
