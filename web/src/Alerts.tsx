import { useState } from "react";
import { ArrowUpRight, TriangleAlert } from "lucide-react";
import { number, percent } from "./harvestData";
import departments from "./harvestDepartments.json";
import { months } from "./trainingData";
import { dateLabel } from "./worldData";
import type { PilotProps } from "./PilotControls";
import {
  AlertWorkspace,
  AlertMap,
  date,
  type AlertProps,
} from "./AlertWorkspace";
import {
  methods,
  pct,
  reading,
  rules,
  type Method,
  type Period,
  type Report,
  type Summary,
} from "./alertData";
type RuleProps = { method: Method; change: (m: Method) => void };
type PeriodProps = { period: Period; method: Method };
function MapPanel({
  period,
  summary,
  method,
  code,
  select,
  change,
}: PeriodProps &
  RuleProps &
  Pick<PilotProps, "code" | "select"> & { summary: Summary }) {
  const { year, rows, calibration } = period;
  const decisionMissing =
    (method === "alert" && calibration.status !== "ok") ||
    (method === "calibrated" && calibration.status === "insufficient");
  const rates = [
    { label: String(year), value: period.scores.alert.fpr },
    { label: "cas communs", value: summary.scores.alert.fpr },
  ].filter((r) => r.value != null && r.value > 0.2);

  return (
    <AlertMap
      period={period}
      code={code}
      select={select}
      decisionMissing={decisionMissing}
      read={(row) => reading(row, method)}
      riskLabel={
        method === "raw" || method === "balanced"
          ? "Score brut"
          : "Risque calibré"
      }
    >
      {(decisionMissing || period.error) && (
        <div className="alMissing" role="status">
          <span>
            {period.error || (
              <>
                <b>
                  {calibration.status === "abstain"
                    ? "Abstention. "
                    : "Historique insuffisant. "}
                </b>
                {calibration.reason}
              </>
            )}
          </span>
          {rows.length > 0 && (
            <button onClick={() => change("raw")}>Forêt standard</button>
          )}
        </div>
      )}
      {method === "alert" && rates.length > 0 && (
        <div className="alWarning" role="status">
          <TriangleAlert />
          <span>
            <b>Plafond de calibration de 20 % dépassé en test.</b> Fausses
            alertes parmi les non-baisses ·{" "}
            {rates.map((r) => pct(r.value) + " (" + r.label + ")").join(" · ")}.
          </span>
        </div>
      )}
    </AlertMap>
  );
}

function Local({
  period,
  method,
  data,
  code,
  select,
  pick,
}: PeriodProps &
  Pick<PilotProps, "code" | "select"> & {
    data: Report;
    pick: (month: number) => void;
  }) {
  const row = period.rows.find((r) => r.department === code);
  const result = row && reading(row, method);
  const local = data.periods
    .filter((p) => p.year === period.year)
    .sort((a, b) => a.month - b.month);
  const href =
    "?" +
    new URLSearchParams({
      view: "saison",
      crop: data.crop,
      zone: code,
      year: String(period.year),
    });
  return (
    <section className="alLocal">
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
        {data.pilot_codes.includes(code) && (
          <a href={href} target="_blank" rel="noreferrer">
            Voir la saison <ArrowUpRight />
          </a>
        )}
      </div>
      {row && result ? (
        <>
          <div className="alStatus">
            <b data-status={result.kind}>
              {result.kind === "abstain" &&
              period.calibration.status === "abstain"
                ? "Abstention"
                : result.category.label}
            </b>
            <span>
              Écart à la moyenne sur 5 ans{" "}
              <strong>{percent(row.change_pct)}</strong>
            </span>
          </div>
          <div className="alValues">
            <div data-active={method === "raw"}>
              <small>Standard</small>
              <b>{pct(row.raw)}</b>
            </div>
            <div data-active={method === "balanced"}>
              <small>Pondérée</small>
              <b>{pct(row.balanced)}</b>
            </div>
            <div data-active={method === "calibrated" || method === "alert"}>
              <small>
                {period.calibration.status === "abstain"
                  ? "Fréquence"
                  : "Calibrée"}
              </small>
              <b>{pct(row.calibrated)}</b>
            </div>
            <div>
              <small>Seuil actif</small>
              <b>{pct(result.threshold)}</b>
            </div>
          </div>
        </>
      ) : (
        <p>
          Aucune observation comparable pour ce département au{" "}
          {date(period.month)} {period.year}.
        </p>
      )}
      <div
        className="alHistory"
        role="group"
        aria-label="Risque et seuil par mois"
      >
        <div>
          <span>Simulation</span>
          <span>0 → 100 %</span>
          <span>Risque</span>
          <span>Seuil</span>
        </div>
        {local.map((p) => {
          const item = p.rows.find((r) => r.department === code);
          const point = item && reading(item, method);
          const label =
            date(p.month) +
            " " +
            period.year +
            (point
              ? " · " +
                point.category.label +
                " · Risque " +
                pct(point.value, 2) +
                " · Seuil " +
                pct(point.threshold, 2)
              : " · Sans données");
          return (
            <button
              key={p.month}
              aria-pressed={p.month === period.month}
              onClick={() => pick(p.month)}
              title={label}
              aria-label={label}
            >
              <span>{date(p.month)}</span>
              <span className="alTrack">
                {point?.value != null && (
                  <i style={{ width: point.value * 100 + "%" }} />
                )}
                {point?.threshold != null && (
                  <i
                    className="alMark"
                    style={{ left: point.threshold * 100 + "%" }}
                  />
                )}
              </span>
              <b>{pct(point?.value ?? null)}</b>
              <span>{pct(point?.threshold ?? null)}</span>
            </button>
          );
        })}
      </div>
      <a
        className="alTransfer"
        href={
          "?" +
          new URLSearchParams({
            view: "fiabilite",
            crop: data.crop,
            zone: code,
            year: String(period.year),
            month: String(period.month),
          })
        }
        target="_blank"
        rel="noreferrer"
      >
        Tester sans la région et voir les facteurs <ArrowUpRight />
      </a>
      {row && (
        <p>
          {row.paired
            ? "Département inclus dans le bilan commun aux quatre dates."
            : "Observation hors du bilan commun aux quatre dates."}
        </p>
      )}
    </section>
  );
}

function Comparison({
  period,
  summary,
  method,
  change,
}: PeriodProps & RuleProps & { summary: Summary }) {
  const [paired, toggle] = useState(true);
  const scores = paired ? summary.scores : period.scores;
  const active = scores[method],
    early = summary.early;
  const peak = summary.years.find(
    (y) => summary.annual[y][method].tp > active.tp / 2,
  );
  const without = peak && summary.without_year?.[peak]?.[method];
  return (
    <section className="alComparison">
      <div className="atLine">
        <h3>Bilan au {date(period.month)}</h3>
        <div className="atSwitch" role="group" aria-label="Périmètre du bilan">
          <button aria-pressed={paired} onClick={() => toggle(true)}>
            Cas communs
          </button>
          <button aria-pressed={!paired} onClick={() => toggle(false)}>
            {period.year}
          </button>
        </div>
      </div>
      <p>
        {paired
          ? summary.years.length
            ? summary.years.join(", ") + " · mêmes cas aux quatre dates"
            : "Aucune campagne commune"
          : "Carte de " +
            period.year +
            " · Le bilan au seuil historique porte uniquement sur les décisions disponibles"}
        .
      </p>
      <table className="alScores">
        <thead>
          <tr>
            <th>Forêt · seuil</th>
            <th title="Baisses détectées">VP</th>
            <th title="Fausses alertes">FP</th>
            <th title="Baisses manquées">FN</th>
            <th>Rappel</th>
            <th>Précision</th>
          </tr>
        </thead>
        <tbody>
          {rules.map((k) => {
            const s = scores[k];
            return (
              <tr
                key={k}
                data-selected={method === k}
                onClick={() => change(k)}
              >
                <td>
                  <button aria-pressed={k === method} onClick={() => change(k)}>
                    <i />
                    {methods[k]}
                  </button>
                </td>
                <td>{s.n ? s.tp : "—"}</td>
                <td data-excess={k === "alert" && s.fpr != null && s.fpr > 0.2}>
                  {s.n ? s.fp : "—"}
                </td>
                <td>{s.n ? s.fn : "—"}</td>
                <td>{pct(s.recall, 0)}</td>
                <td>{pct(s.precision, 0)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>VP, baisses détectées · FP, fausses alertes · FN, baisses manquées.</p>
      {active.n > 0 ? (
        <div className="alMetrics">
          <span>
            Cas <b>{number(active.n)}</b>
          </span>
          <span>
            Baisses <b>{active.positives}</b>
          </span>
          <span title="Fausses alertes parmi les non-baisses">
            Taux FP <b>{pct(active.fpr)}</b>
          </span>
          <span>
            F2 <b>{number(active.f2, 3)}</b>
          </span>
          <span>
            Brier <b>{number(active.brier, 3)}</b>
          </span>
        </div>
      ) : (
        <p>Aucune décision comparable pour cette règle.</p>
      )}
      {paired && peak && without && (
        <p className="alConcentration">
          <b>
            {summary.annual[peak][method].tp} des {active.tp} détections
            viennent de {peak}.
          </b>{" "}
          Sans cette année, {without.tp} baisse
          {without.tp > 1 ? "s détectées" : " détectée"} sur {without.positives}
          .
        </p>
      )}
      {paired && early.n > 0 && (
        <p className="alEarly">
          <b>Depuis mai, au seuil historique</b> · {early.tp} des{" "}
          {early.positives} baisses signalées et {early.fp} fausses alertes,
          chaque cas compté une seule fois. Premières alertes en{" "}
          {months[period.month - 1]} · {early.first_tp} justifiées et{" "}
          {early.first_fp} fausses.
          {early.no_decisions > 0 && (
            <b>
              {" "}
              {early.no_decisions} cas sur {early.n} sans aucune décision depuis
              mai.
            </b>
          )}
        </p>
      )}
      {paired && early.n > 0 && (
        <p>
          <b>
            {summary.abstentions} abstention{summary.abstentions > 1 ? "s" : ""}{" "}
            en {months[period.month - 1]}.
          </b>{" "}
          Dans ce bilan, une abstention au seuil historique ne déclenche aucun
          signal. Une baisse réelle reste alors manquée.
        </p>
      )}
    </section>
  );
}

function Audit({ period, pilot }: { period: Period; pilot: Report["pilot"] }) {
  const c = period.calibration;
  const overlap = pilot?.horizons.find((h) => h.month === period.month);
  return (
    <section className="alAudit">
      <h3>
        Données disponibles au {date(period.month)} {period.year}
      </h3>
      <p>
        Météo et NDVI MODIS départemental jusqu’au{" "}
        {dateLabel(period.observed_through)}. Apprentissage sur{" "}
        {number(period.train_n)} cas dont {period.train_positives} baisses.
      </p>
      <p>
        Calibration sur {number(c.n)} prévisions hors échantillon dont{" "}
        {c.positives} baisses{c.years.length > 0 && " · " + c.years.join(", ")}.
        Au moins une date de publication manque pour {number(c.undated)} cas.
      </p>
      {c.status === "ok" ? (
        <p>
          Seuil historique de {pct(c.threshold)}. Sur la calibration, F2 de{" "}
          {number(c.historical?.f2 ?? null, 3)} et{" "}
          {pct(c.historical?.fpr ?? null)} de fausses alertes parmi les
          non-baisses.
        </p>
      ) : (
        <p className="alReason">
          {c.reason || "Seuil historique indisponible."}
        </p>
      )}
      <details>
        <summary>Construction et limites des alertes</summary>
        <p>
          Une baisse correspond à un rendement départemental inférieur ou égal à
          90 % de la moyenne des cinq récoltes précédentes. Les prévisions sont
          rejouées sur des campagnes absentes de l’apprentissage.
        </p>
        <p>
          La forêt pondérée donne plus de poids à la classe rare. La calibration
          ajuste son score brut sur au moins trois campagnes hors échantillon,
          arrêtées deux ans avant l’année évaluée. Il faut au moins dix baisses
          et dix non-baisses.
        </p>
        <p>
          Le seuil historique maximise le score F2, qui privilégie le rappel,
          sous une contrainte de 20 % au plus de fausses alertes parmi les
          non-baisses sur la calibration. Ce taux peut être dépassé sur les
          campagnes testées.
        </p>
        <p>
          Le rappel mesure la part des baisses détectées. La précision mesure la
          part d’alertes justifiées. Un score de Brier plus bas indique une
          erreur plus faible des probabilités.
        </p>
        <p>
          Les données révisées et les publications sans date connue sont
          admises. Les résultats décrivent des simulations historiques.
        </p>
      </details>
      {overlap && (
        <details className="alPilot">
          <summary>Comparaison avec les sites Sentinel-2</summary>
          <p>
            {overlap.scores.sentinel.n} observations communes aux deux tests au{" "}
            {date(period.month)}. Les modèles et les données changent aussi.
            L’écart ne peut donc pas être attribué au seul capteur.
          </p>
          <table>
            <thead>
              <tr>
                <th>Modèle</th>
                <th>VP</th>
                <th>FP</th>
                <th>FN</th>
                <th>Brier</th>
              </tr>
            </thead>
            <tbody>
              {(["calibrated", "alert", "sentinel"] as const).map((k) => {
                const stats = overlap.scores[k];
                return (
                  <tr key={k}>
                    <td>
                      {k === "sentinel"
                        ? "Sentinel-2 · 50 %"
                        : "MODIS · " +
                          (k === "calibrated" ? "50 %" : "seuil historique")}
                    </td>
                    <td>{stats.tp}</td>
                    <td>{stats.fp}</td>
                    <td>{stats.fn}</td>
                    <td>{number(stats.brier, 3)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            {overlap.abstentions} abstention{overlap.abstentions > 1 ? "s" : ""}{" "}
            au seuil historique sur les cas comparés.
          </p>
        </details>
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
  pick,
  method,
  change,
}: AlertProps<Report, Method>) {
  const period = data.periods.find((p) => p.year === year && p.month === month);
  const summary = data.summary.find((s) => s.month === month);
  if (!period || !summary)
    return (
      <p role="status">Aucune simulation disponible pour cette campagne.</p>
    );

  return (
    <div className="alBody">
      <MapPanel
        period={period}
        summary={summary}
        method={method}
        change={change}
        code={code}
        select={select}
      />
      <div className="alDetail">
        <Local
          data={data}
          period={period}
          method={method}
          code={code}
          select={select}
          pick={pick}
        />
        <Comparison
          period={period}
          summary={summary}
          method={method}
          change={change}
        />
        <Audit period={period} pilot={data.pilot} />
      </div>
    </div>
  );
}

export function Alerts(props: PilotProps) {
  return (
    <AlertWorkspace<Report, Method>
      {...props}
      view="alertes"
      methods={methods}
      initial="alert"
      defaultMonth={7}
      Results={Results}
    />
  );
}
