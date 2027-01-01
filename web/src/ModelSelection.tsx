import { useEffect, useRef } from "react";
import { ArrowUpRight } from "lucide-react";
import {
  AlertMap,
  AlertWorkspace,
  date,
  useSample,
  type AlertProps,
} from "./AlertWorkspace";
import { pct } from "./alertData";
import { number, percent } from "./harvestData";
import departments from "./harvestDepartments.json";
import type { PilotProps } from "./PilotControls";
import { brier, changeLabel, variants } from "./signalData";
import { dateLabel } from "./worldData";
import {
  abstention,
  decisions,
  model,
  reading,
  scopes,
  type Decision,
  type Panel,
  type Period,
  type Report,
  type Scope,
  type Summary,
} from "./selectionData";
import "./selection.css";

type Props = AlertProps<Report, Scope>;

function Ranking({ decision }: { decision: Decision }) {
  const d = decision;
  return (
    <details className="slRanking">
      <summary>Classement et contrôle hors région</summary>
      <p>
        Classement sur {number(d.rank_n)} cas dont {d.rank_positives} baisses
        {d.rank_years.length > 0 && " · " + d.rank_years.join(", ")}.
        {d.rank_frequency != null &&
          " Brier de la fréquence historique · " +
            brier(d.rank_frequency) +
            "."}
      </p>
      {d.ranking.length > 0 && (
        <table aria-label="Classement avant contrôle">
          <thead>
            <tr>
              <th>Candidat</th>
              <th>Brier</th>
              <th>Gain</th>
              <th>Années gagnées</th>
            </tr>
          </thead>
          <tbody>
            {d.ranking.map((r) => {
              const { algorithm, variant } = model(r.candidate);
              return (
                <tr key={r.candidate} data-first={r.candidate === d.candidate}>
                  <td>
                    {algorithm === "forest" ? "Forêt" : "Logistique"} ·{" "}
                    {variants[variant]}
                  </td>
                  <td>{brier(r.brier)}</td>
                  <td>{changeLabel(r.gain)}</td>
                  <td>
                    {r.wins} / {d.rank_years.length}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p>
        Un gain positif correspond à une erreur inférieure à celle de la
        fréquence historique. Les années gagnées sont celles où le candidat fait
        mieux que cette référence.
      </p>
      {d.check_year != null && (
        <p>
          <strong>
            Contrôle indépendant en {d.check_year} · {d.check_n} cas.
          </strong>{" "}
          {d.check_brier != null && d.check_frequency != null
            ? "Brier du candidat " +
              brier(d.check_brier) +
              " contre " +
              brier(d.check_frequency) +
              " pour la fréquence historique."
            : "Comparaison indisponible."}
        </p>
      )}
      {!!d.undated && (
        <p>
          Au moins une date de publication est inconnue pour {number(d.undated)}{" "}
          cas de validation.
        </p>
      )}
    </details>
  );
}

function Local({
  data,
  code,
  select,
  year,
  month,
  pick,
  panel,
  period,
}: Pick<Props, "data" | "code" | "select" | "year" | "month" | "pick"> & {
  panel: Panel;
  period?: Period;
}) {
  const row = period?.rows.find((r) => r.department === code);
  const decision = row && period?.decisions[row.region];
  const candidate = decision?.candidate && model(decision.candidate);
  const link = new URLSearchParams({
    view: "signaux",
    crop: data.crop,
    zone: code,
    year: String(year),
    month: String(month),
  });
  if (panel.key === "pilot") link.set("panel", "pilot");
  if (candidate) {
    link.set("algorithm", candidate.algorithm);
    if (candidate.variant !== "base") link.set("variant", candidate.variant);
  }
  return (
    <section className="alLocal slLocal">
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
        <a href={"?" + link} target="_blank" rel="noreferrer">
          Signaux <ArrowUpRight />
        </a>
      </div>
      {row && decision && period ? (
        <>
          <div className="alStatus">
            <b
              data-status={
                row.alert == null ? "abstain" : row.alert ? "alert" : "below"
              }
            >
              {reading(row).category.label}
            </b>
            <span>
              {data.regions[row.region]} · seuil de {pct(data.policy.threshold)}
            </span>
          </div>
          <div className="alValues">
            <div data-active>
              <small>Risque émis</small>
              <b>{pct(row.probability)}</b>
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
          <p className="slReason" data-reason={decision.status} role="status">
            {decision.reason}
          </p>
          {candidate && (
            <p className="slCandidate" data-model={decision.candidate}>
              <strong>
                {decision.status === "issued"
                  ? "Modèle retenu"
                  : "Candidat écarté"}{" "}
                · {candidate.label}
              </strong>
              <br />
              {candidate.features}
            </p>
          )}
          <p>
            {row.site && row.site + " · "}Mesures jusqu’au{" "}
            {dateLabel(period.observed_through)}. Fréquence historique sur{" "}
            {number(row.train_n)} cas hors région jusqu’en {row.last_year}.
          </p>
          <Ranking decision={decision} />
        </>
      ) : (
        <p role="status">
          Aucune donnée pour ce département au {date(month)} {year}.
          {panel.key === "pilot" &&
            " Choisis un site coloré sur la carte ou repasse à l’analyse nationale."}
        </p>
      )}
      <div
        className="slTimeline"
        role="group"
        aria-label={"Décisions en " + year}
      >
        {data.months.map((m) => {
          const r = panel.periods
            .find((p) => p.month === m && p.year === year)
            ?.rows.find((r) => r.department === code);
          const outcome = r && reading(r).category;
          return (
            <button
              key={m}
              aria-pressed={month === m}
              onClick={() => pick(m)}
              aria-label={
                date(m) +
                " · " +
                (outcome?.label ?? "Sans données") +
                (r?.probability == null ? "" : " · " + pct(r.probability))
              }
            >
              <span>
                <i style={{ background: outcome?.color }} />
                {date(m)}
              </span>
              <strong>
                {!r
                  ? "Sans données"
                  : r.alert == null
                    ? abstention.label
                    : pct(r.probability)}
              </strong>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function Comparison({
  summary,
  method,
  data,
  year,
  region,
  panel,
}: Pick<Props, "data" | "method" | "year"> & {
  summary: Summary;
  region: string;
  panel: Panel;
}) {
  const [label, stats] = (
    {
      all: ["Toutes les campagnes", summary.scores],
      year: ["Campagne " + year, summary.annual[year]],
      region: [
        data.regions[region] + " · toutes campagnes",
        summary.regional[region],
      ],
      without: ["Sans la campagne " + year, summary.without_year[year]],
    } as const
  )[method];
  return (
    <section className="alComparison slComparison">
      <div className="atLine">
        <h3>Bilan au {date(summary.month)}</h3>
        <small>{label}</small>
      </div>
      {stats?.n ? (
        <>
          <div className="slCoverage">
            <strong>Couverture · {pct(stats.coverage)}</strong>
            <span>
              {number(stats.issued)} / {number(stats.n)} prévisions émises
            </span>
            <div>
              <i style={{ width: (stats.coverage ?? 0) * 100 + "%" }} />
            </div>
          </div>
          <p>
            Le score de Brier mesure l’erreur des probabilités. Sur les mêmes
            cas, le score le plus bas gagne.
          </p>
          <table
            className="slScores"
            aria-label="Score de Brier sur cas communs"
          >
            <thead>
              <tr>
                <th>Cas communs</th>
                <th>Sélection</th>
                <th>Fréquence</th>
                <th>Gain</th>
              </tr>
            </thead>
            <tbody>
              {(
                [
                  [
                    "Décisions",
                    stats.issued,
                    stats.brier,
                    stats.frequency_brier,
                  ],
                  [
                    "Tous les cas",
                    stats.n,
                    stats.combined_brier,
                    stats.overall_frequency,
                  ],
                ] as const
              ).map(([name, n, score, base]) => {
                const gain =
                  score == null || base == null ? null : base - score;
                return (
                  <tr key={name}>
                    <td>
                      {name} ({number(n)})
                    </td>
                    <td>{brier(score)}</td>
                    <td>{brier(base)}</td>
                    <td data-gain={Math.sign(gain ?? 0)}>
                      {changeLabel(gain)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p>
            Sur tous les cas, la fréquence historique remplace les{" "}
            {stats.abstentions} abstentions uniquement pour calculer l’erreur.
          </p>
          <div className="alMetrics slMetrics">
            <span>
              Baisses détectées
              <b>
                {stats.tp} / {stats.positives}
              </b>
            </span>
            <span>
              Fausses alertes<b>{stats.fp}</b>
            </span>
            <span>
              Précision<b>{pct(stats.precision)}</b>
            </span>
            <span>
              Rappel<b>{pct(stats.recall)}</b>
            </span>
          </div>
          <p>
            Baisses manquées au seuil de {pct(data.policy.threshold)} ·{" "}
            {stats.fn}, dont {stats.missed_abstaining} lors d’une abstention.
          </p>
          <p>
            Sur les {stats.n} cas, la forêt de référence (
            {panel.key === "pilot"
              ? "tous les ajouts hors Sentinel-2"
              : variants.base}
            ) obtient un Brier de {brier(stats.base_brier)}. Sans filtre, le
            premier candidat obtient {brier(stats.unfiltered_brier)}, avec la
            fréquence en repli si aucun classement n’est disponible.
          </p>
        </>
      ) : (
        <p>Aucun cas comparable sur ce périmètre.</p>
      )}
    </section>
  );
}

function Results({ data, method, code, select, year, month, pick }: Props) {
  const { panel, sampleSwitch } = useSample(data.panels, {
    code,
    select,
    year,
    month,
  });
  const detail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (detail.current) detail.current.scrollTop = 0;
  }, [code, year, month, panel.key]);
  const period = panel.periods.find(
    (p) => p.year === year && p.month === month,
  );
  const rows = period?.rows ?? [];
  const summary = panel.summary.find((s) => s.month === month);
  const region = departments.find((d) => d.code === code)!.region;
  const issued = rows.filter((r) => r.alert != null).length;
  const { policy } = data;

  return (
    <div className="alBody">
      <AlertMap
        period={{ month, year, rows }}
        code={code}
        select={select}
        read={reading}
        outcomes={decisions}
        outcomeLabel="Décision"
        abstention={abstention}
        riskLabel="Risque émis"
      >
        <div className="sgOptions">
          {sampleSwitch}
          {rows.length > 0 && (
            <small>
              Couverture en {year} ·{" "}
              <strong>{pct(issued / rows.length)}</strong>
            </small>
          )}
        </div>
        {!rows.length && (
          <div role="status" className="alMissing">
            Aucun cas à cette date dans cet échantillon.
          </div>
        )}
      </AlertMap>
      <div className="alDetail" ref={detail}>
        <Local {...{ data, code, select, year, month, pick, panel, period }} />
        {summary && (
          <Comparison {...{ summary, method, data, year, region, panel }} />
        )}
        <section className="alAudit">
          <h3>Méthode et limites</h3>
          <p>
            Le risque concerne une baisse du rendement départemental d’au moins
            10 % par rapport à la moyenne des cinq campagnes précédentes.
          </p>
          <p>
            La sélection exclut la région étudiée et utilise les résultats
            disponibles au plus tard pour la campagne {year - policy.lag}. Le
            classement exige au moins {policy.min_rank_years} campagnes,{" "}
            {policy.min_rank_n} cas et {policy.min_per_class} observations de
            chaque classe. Le candidat doit battre la fréquence historique en
            moyenne et sur au moins la moitié des campagnes.
          </p>
          <p>
            La dernière campagne de validation sert de contrôle indépendant. Il
            faut au moins {policy.min_check_n} cas et une erreur inférieure à
            celle de la fréquence. En cas d’abstention, aucune probabilité n’est
            émise.
          </p>
          {panel.key === "pilot" && (
            <p>
              Les sites pilotes comparent les modèles avec et sans Sentinel-2
              sur les mêmes parcelles. Les cultures du RPG sont connues
              rétrospectivement. Cet échantillon ne représente pas la France.
            </p>
          )}
          <p>
            Les données révisées, les dates de publication inconnues et les
            mesures parfois postérieures à la récolte, notamment en août,
            limitent la portée de cette simulation.
          </p>
        </section>
      </div>
    </div>
  );
}

export function ModelSelection(props: PilotProps) {
  return (
    <AlertWorkspace<Report, Scope>
      {...props}
      view="selection"
      methods={scopes}
      initial="all"
      defaultMonth={6}
      Results={Results}
    />
  );
}
