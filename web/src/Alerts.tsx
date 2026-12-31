import { useEffect, useState } from "react";
import { ArrowUpRight, Download, Info, TriangleAlert } from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { type Crop, crops, number, percent } from "./harvestData";
import departments from "./harvestDepartments.json";
import { months } from "./trainingData";
import { api, dateLabel } from "./worldData";
import { archive } from "./cropSceneData";
import type { PilotProps } from "./PilotControls";
import {
  categories,
  methods,
  pct,
  reading,
  rules,
  type Method,
  type Period,
  type Report,
  type Summary,
} from "./alertData";
import "./alerts.css";

const layers = { outcome: "Alertes", risk: "Risque", event: "Observation" };
type Layer = keyof typeof layers;
type RuleProps = { method: Method; change: (m: Method) => void };
type PeriodProps = { period: Period; method: Method };
const date = (month: number) => "1er " + months[month - 1];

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
  const [layer, show] = useState<Layer>("outcome");
  const { year, month, rows, calibration } = period;
  const counts = categories.map(() => 0);
  const values: Record<string, number | null> = {};
  for (const row of rows) {
    const result = reading(row, method);
    const category = categories.indexOf(result.category);
    counts[category]++;
    values[row.department] =
      layer === "risk"
        ? result.value == null
          ? null
          : result.value * 100
        : layer === "event"
          ? row.actual
          : category;
  }
  const decisionMissing =
    (method === "alert" && calibration.status !== "ok") ||
    (method === "calibrated" && calibration.status === "insufficient");
  const rates = [
    { label: String(year), value: period.scores.alert.fpr },
    { label: "cas communs", value: summary.scores.alert.fpr },
  ].filter((r) => r.value != null && r.value > 0.2);
  return (
    <section className="alMapPanel">
      <div className="alMapHeader">
        <div>
          <h3>Baisse du rendement ≥ 10 %</h3>
          <small>
            {date(month)} {year} · {rows.length} départements
          </small>
        </div>
        <div
          role="group"
          aria-label="Affichage de la carte"
          className="atSwitch"
        >
          {(Object.keys(layers) as Layer[]).map((k) => (
            <button key={k} aria-pressed={layer === k} onClick={() => show(k)}>
              {layers[k]}
            </button>
          ))}
        </div>
      </div>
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
      <div className="alMap">
        <HarvestMap
          values={values}
          selected={code}
          select={select}
          unit="%"
          year={year}
          delta={false}
          categories={layer === "outcome" ? categories : undefined}
          mode={layer === "outcome" ? undefined : layer}
          riskLabel={
            method === "raw" || method === "balanced"
              ? "Score brut"
              : "Risque calibré"
          }
          ariaLabel={
            layers[layer] + " par département · " + date(month) + " " + year
          }
        />
      </div>
      {layer === "outcome" && (
        <div className="alLegend">
          {categories.map((c, i) =>
            !counts[i] && (i === 4 || decisionMissing) ? null : (
              <span key={c.label}>
                <b>
                  <i style={{ background: c.color }} />
                  {counts[i]}
                </b>
                {c.legend}
              </span>
            ),
          )}
          <span>
            <b>
              <i />
              {departments.length - rows.length}
            </b>
            Sans données
          </span>
        </div>
      )}
      <div className="alNote">
        <Info />
        Simulation historique sur données révisées. La date simulée peut suivre
        la récolte.
      </div>
    </section>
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
  token,
  changeCrop,
  code,
  picked,
  choose,
  select,
}: PilotProps & { data: Report }) {
  const [method, change] = useState<Method>("alert");
  const [month, pick] = useState(() => {
    const requested = Number(new URLSearchParams(location.search).get("month"));
    return data.months.includes(requested) ? requested : 7;
  });
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const year = data.years.includes(picked) ? picked : data.years.at(-1);
  const period = data.periods.find((p) => p.year === year && p.month === month);
  const summary = data.summary.find((s) => s.month === month);
  if (!period || !summary)
    return (
      <p role="status">Aucune simulation disponible pour cette campagne.</p>
    );
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "alertes");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  return (
    <>
      <div className="alControls">
        <label>
          Culture
          <select
            aria-label="Culture"
            value={data.crop}
            onChange={(e) => changeCrop(e.target.value as Crop)}
          >
            {Object.entries(crops).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {data.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Date simulée
          <select
            aria-label="Date simulée"
            value={month}
            onChange={(e) => pick(Number(e.target.value))}
          >
            {data.months.map((m) => (
              <option key={m} value={m}>
                {date(m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Règle d’alerte
          <select
            aria-label="Règle d’alerte"
            value={method}
            onChange={(e) => change(e.target.value as Method)}
          >
            {rules.map((k) => (
              <option key={k} value={k}>
                {methods[k]}
              </option>
            ))}
          </select>
        </label>
        <button
          className="atPrimary"
          onClick={save}
          disabled={busy}
          aria-label={busy ? "Préparation…" : "Télécharger ZIP"}
        >
          <Download />
          <span>{busy ? "Préparation…" : "Télécharger ZIP"}</span>
          <span>{busy ? "…" : "ZIP"}</span>
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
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
    </>
  );
}

export function Alerts(props: PilotProps) {
  const { token, crop } = props;
  const [loaded, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(token, crop, ctrl.signal, {}, "alerts")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt]);
  return (
    <div className="alWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : loaded?.crop === crop ? (
        <Results key={loaded.version} {...props} data={loaded} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des alertes départementales…
        </div>
      )}
    </div>
  );
}
