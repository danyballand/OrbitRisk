import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, MapPinOff, TriangleAlert } from "lucide-react";
import {
  AlertWorkspace,
  AlertMap,
  date,
  type AlertProps,
} from "./AlertWorkspace";
import { outcome, pct, type Counts } from "./alertData";
import { number, percent, type Crop } from "./harvestData";
import departments from "./harvestDepartments.json";
import type { PilotProps } from "./PilotControls";
import type { Dataset } from "./trainingData";
import { dateLabel } from "./worldData";
import "./reliability.css";

const methods = {
  strict: "Plafond 10 % · hors région",
  alert: "Plafond 20 % · hors région",
};
type Method = keyof typeof methods;
type Scores = Record<
  Method | "national",
  Counts & { abstentions: number; missed_while_abstaining: number }
>;
type Row = {
  department: string;
  region: string;
  actual: 0 | 1;
  change_pct: number;
  paired: boolean;
  balanced: number;
  base: number;
  x: Record<string, number>;
  contributions: Record<string, number>;
  calibrated: number | null;
  threshold: number | null;
  strict_threshold: number | null;
  alert: boolean | null;
  strict: boolean | null;
  reason: string | null;
  strict_reason: string | null;
  train_n: number;
  last_year: number;
  calibration_n: number;
  calibration_undated: number;
};
type Summary = {
  month: number;
  scores: Scores;
  annual: Record<string, Scores>;
  regional: Record<string, Scores>;
  without_year: Record<string, Scores>;
};
type Report = {
  crop: Crop;
  version: string;
  years: number[];
  months: number[];
  regions: Record<string, string>;
  features: Dataset["features"];
  periods: {
    year: number;
    month: number;
    observed_through: string;
    rows: Row[];
  }[];
  summary: Summary[];
};
type Props = AlertProps<Report, Method>;

function Drivers({
  row,
  features,
}: {
  row: Row;
  features: Report["features"];
}) {
  const list = features
    .map((f) => ({ ...f, delta: row.contributions[f.key] }))
    .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
  const maximum = Math.abs(list[0].delta) || 1;
  return (
    <section className="rlDrivers">
      <div className="atLine">
        <h3>Comment se forme le score brut ?</h3>
        <small>En points de pourcentage</small>
      </div>
      <div className="rlAxis" aria-hidden="true">
        <span>Mesure</span>
        <span>Valeur</span>
        <span>← −</span>
        <span>+ →</span>
        <span>Points</span>
      </div>
      <ul>
        {list.map(({ key, label, unit, group, delta }) => (
          <li
            key={key}
            data-feature={key}
            data-direction={delta < 0 ? "down" : "up"}
          >
            <span>{label}</span>
            <span>
              {number(row.x[key], group === "ndvi" ? 3 : 2)} {unit}
            </span>
            <span className="rlBar" aria-hidden="true">
              <i style={{ width: (Math.abs(delta) / maximum) * 50 + "%" }} />
            </span>
            <b>
              {delta > 0 ? "+" : ""}
              {number(100 * delta, 2)}
            </b>
          </li>
        ))}
      </ul>
      <p>
        Le score de départ de {pct(row.base, 2)} est la moyenne des scores à la
        racine des arbres. En ajoutant les contributions, on obtient{" "}
        {pct(row.balanced, 2)} avant calibrage. Ces calculs ne démontrent aucun
        lien de causalité.
      </p>
    </section>
  );
}

function Local({
  row,
  code,
  select,
  method,
  year,
  month,
  data,
}: Pick<Props, "code" | "select" | "method" | "year" | "month" | "data"> & {
  row?: Row;
}) {
  const result = row && outcome(row.actual, row[method]);
  const href =
    "?" +
    new URLSearchParams({
      view: "alertes",
      crop: data.crop,
      zone: code,
      year: String(year),
      month: String(month),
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
        <a href={href} target="_blank" rel="noreferrer">
          Avec la région <ArrowUpRight />
        </a>
      </div>
      {row && result ? (
        <>
          <div className="alStatus">
            <b data-status={result.kind}>
              {result.kind === "abstain"
                ? row.calibrated == null
                  ? "Historique insuffisant"
                  : "Abstention"
                : result.category.label}
            </b>
            <span>
              Écart à la moyenne sur 5 ans{" "}
              <strong>{percent(row.change_pct)}</strong>
            </span>
          </div>
          <div className="alValues">
            <div>
              <small>Base</small>
              <b>{pct(row.base)}</b>
            </div>
            <div>
              <small>Score brut</small>
              <b>{pct(row.balanced)}</b>
            </div>
            <div data-active>
              <small>Recalibré</small>
              <b>{pct(row.calibrated)}</b>
            </div>
            <div>
              <small>Seuil actif</small>
              <b>
                {pct(
                  method === "strict" ? row.strict_threshold : row.threshold,
                )}
              </b>
            </div>
          </div>
          <p className="rlRegion">
            <MapPinOff size={15} /> Région exclue de l’apprentissage et du
            réglage · <b>{data.regions[row.region]}</b>
          </p>
          {row[method] == null && (
            <p className="alReason">
              {(method === "strict" ? row.strict_reason : row.reason) ||
                "Aucun seuil disponible pour ce test."}
            </p>
          )}
          {!row.paired && (
            <p>Cette observation ne fait pas partie du bilan comparatif.</p>
          )}
        </>
      ) : (
        <p>
          Aucune observation comparable pour ce département au {date(month)}{" "}
          {year}.
        </p>
      )}
    </section>
  );
}

const comparisons = {
  national: "Avec région · 20 %",
  alert: "Hors région · 20 %",
  strict: "Hors région · 10 %",
};
function Comparison({
  summary,
  method,
  year,
  region,
  data,
  change,
}: Pick<Props, "method" | "year" | "data" | "change"> & {
  summary: Summary;
  region: string;
}) {
  const [scope, choose] = useState("all");
  const groups: Record<string, Scores | undefined> = {
    all: summary.scores,
    year: summary.annual[year],
    region: summary.regional[region],
    without: summary.without_year[year],
  };
  const scores = groups[scope];
  const active = scores?.[method];
  return (
    <section className="alComparison">
      <div className="atLine">
        <h3>Bilan au {date(summary.month)}</h3>
        <select
          aria-label="Périmètre du bilan"
          value={scope}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="all">Tous les cas communs</option>
          <option value="year">Campagne {year}</option>
          <option value="region">
            {data.regions[region]} · toutes campagnes
          </option>
          <option value="without">Sans la campagne {year}</option>
        </select>
      </div>
      {scores && active?.n ? (
        <>
          <p>
            {number(active.n)} cas comparables dont {active.positives} baisses.
            Pour chaque région exclue, seul le plafond de fausses alertes au
            réglage change entre les deux tests hors région.
          </p>
          <table className="alScores rlScores">
            <thead>
              <tr>
                <th>Réglage</th>
                <th>Détec&shy;tions</th>
                <th>Fausses alertes</th>
                <th>Absten&shy;tions</th>
                <th>Taux FP</th>
              </tr>
            </thead>
            <tbody>
              {(["national", "alert", "strict"] as const).map((key) => {
                const s = scores[key];
                return (
                  <tr key={key} data-selected={method === key}>
                    <td>
                      {key === "national" ? (
                        comparisons[key]
                      ) : (
                        <button
                          aria-pressed={method === key}
                          onClick={() => change(key)}
                        >
                          <i />
                          {comparisons[key]}
                        </button>
                      )}
                    </td>
                    <td>{s.tp}</td>
                    <td>{s.fp}</td>
                    <td>{s.abstentions}</td>
                    <td
                      data-excess={
                        s.fpr != null && s.fpr > (key === "strict" ? 0.1 : 0.2)
                      }
                    >
                      {pct(s.fpr)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="alMetrics">
            <span>
              Baisses manquées <b>{active.fn}</b>
            </span>
            <span>
              Rappel <b>{pct(active.recall)}</b>
            </span>
            <span>
              Précision <b>{pct(active.precision)}</b>
            </span>
          </div>
          <p>
            Le taux FP mesure les fausses alertes parmi les cas sans baisse. Les
            baisses sans signal comptent comme manquées, dont{" "}
            {active.missed_while_abstaining} lors d’une abstention.
          </p>
          {scope === "without" && (
            <p>Seul le bilan écarte {year}. Les modèles restent inchangés.</p>
          )}
        </>
      ) : (
        <p>Aucun cas commun à comparer dans cette sélection.</p>
      )}
    </section>
  );
}

function Results({ data, year, month, method, code, select, change }: Props) {
  const detail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (detail.current) detail.current.scrollTop = 0;
  }, [code, year, month]);
  const period = data.periods.find((p) => p.year === year && p.month === month);
  const summary = data.summary.find((s) => s.month === month);
  if (!period || !summary)
    return (
      <p role="status">Aucune simulation disponible pour cette campagne.</p>
    );
  const row = period.rows.find((r) => r.department === code);
  const region =
    row?.region ?? departments.find((d) => d.code === code)!.region;
  const limit = method === "strict" ? 0.1 : 0.2;
  const rate = summary.scores[method].fpr;
  const noDecisions = period.rows.every((r) => r[method] == null);
  return (
    <div className="alBody">
      <AlertMap
        period={period}
        code={code}
        select={select}
        decisionMissing={noDecisions}
        read={(r) => ({ value: r.calibrated, ...outcome(r.actual, r[method]) })}
      >
        {noDecisions ? (
          <div className="alMissing" role="status">
            Aucune décision à cette date avec la règle choisie. Une abstention
            ne signifie pas que le risque est faible.
          </div>
        ) : rate != null && rate > limit ? (
          <div className="alWarning" role="status">
            <TriangleAlert />
            <span>
              <b>Le taux de fausses alertes dépasse le plafond de réglage.</b>
              {pct(rate)} des cas sans baisse ont déclenché une alerte sur
              l’ensemble des campagnes comparables, pour un plafond de{" "}
              {pct(limit)} au réglage.
            </span>
          </div>
        ) : (
          <div className="rlNote">
            Pour chaque département, le modèle et son seuil sont ajustés sans
            aucune donnée de sa région.
          </div>
        )}
      </AlertMap>
      <div className="alDetail" ref={detail}>
        <Local {...{ row, code, select, method, year, month, data }} />
        {row && <Drivers row={row} features={data.features} />}
        <Comparison {...{ summary, method, year, region, data, change }} />
        <section className="alAudit">
          <h3>Méthode et limites</h3>
          <p>
            Chaque région est retirée à son tour de l’apprentissage et du
            calibrage. Températures, précipitations, déficit hydrique,
            rayonnement et végétation MODIS sont observés jusqu’au{" "}
            {dateLabel(period.observed_through)}.
          </p>
          {row && (
            <p>
              Pour ce département, la forêt pondérée utilise{" "}
              {number(row.train_n)} observations jusqu’en {row.last_year}. Le
              calibrage porte sur {number(row.calibration_n)} cas passés, dont{" "}
              {number(row.calibration_undated)} avec au moins une date de
              publication inconnue.
            </p>
          )}
          <p>
            Les seuils maximisent le score F2, qui favorise la détection des
            baisses. Les plafonds de 10 et 20 % concernent uniquement le
            réglage. Ils peuvent être dépassés en test.
          </p>
          <p>
            Les données révisées et les dates manquantes limitent la portée de
            cette simulation. La fiabilité sur une campagne future reste à
            vérifier.
          </p>
        </section>
      </div>
    </div>
  );
}

export function Reliability(props: PilotProps) {
  return (
    <AlertWorkspace<Report, Method>
      {...props}
      view="fiabilite"
      methods={methods}
      initial="strict"
      defaultMonth={6}
      Results={Results}
    />
  );
}
