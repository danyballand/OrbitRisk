import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, FlaskConical, Info } from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import departments from "./harvestDepartments.json";
import { number, percent, place } from "./harvestData";
import {
  months,
  targets,
  type Selection,
  type Dataset,
  type Row,
} from "./trainingData";
import { api } from "./worldData";
import "./forecast.css";

type Model = "baseline" | "linear" | "forest";
const models: Model[] = ["baseline", "linear", "forest"];
const layers = {
  predicted: "Estimation",
  actual: "Observation",
  error: "Erreur",
};
type Layer = keyof typeof layers;
type Scores = Record<Model, Record<string, number | null>>;
type Prediction = { predictions: Record<Model, number>; outside: string[] };
type Evaluation = Pick<
  Row,
  | "id"
  | "year"
  | "department"
  | "split"
  | "reasons"
  | "small_area"
  | "observed_through"
> & {
  x: Record<string, number>;
  predictions: Prediction["predictions"] | null;
  outside: string[];
  actual: number | null;
};
export type Report = Pick<
  Dataset,
  | "options"
  | "version"
  | "features"
  | "years"
  | "reason_labels"
  | "diagnostics"
  | "limitations"
  | "yield_unit"
> & {
  reference: string;
  scores: { validation: Scores; test: Scores };
  annual: Record<string, Scores | null>;
  rows: Evaluation[];
  primary_metric: "brier" | "mae";
  train: {
    n: number;
    first_year: number;
    last_year: number;
    skipped_late: string[];
  };
};
const binary = (data: Report) => data.options.target === "drop_10";
const label = (model: Model, data: Report) =>
  model === "baseline"
    ? "Référence"
    : model === "forest"
      ? "Forêt aléatoire"
      : binary(data)
        ? "Régression logistique"
        : "Régression linéaire";
const value = (n: number | null, data: Report, actual = false) => {
  if (n == null) return "—";
  if (binary(data))
    return actual ? (n ? "Oui" : "Non") : number(100 * n, 1) + " %";
  return data.options.target === "change_pct"
    ? percent(n)
    : number(n) + " " + data.yield_unit;
};
const residual = (d: Report, r: Evaluation, m: Model) => {
  if (!r.predictions || r.actual == null) return null;
  return (r.predictions[m] - r.actual) * (binary(d) ? 100 : 1);
};
const unit = (data: Report) =>
  data.options.target === "yield_ha" ? data.yield_unit : "pts";
function Comparison({
  data,
  model,
  select,
}: {
  data: Report;
  model: Model;
  select: (m: Model) => void;
}) {
  const k = data.primary_metric;
  const { validation, test } = data.scores;
  const base = test.baseline[k]!;
  const loss = test[model][k]!;
  const gain = base ? (100 * (base - loss)) / base : 0;
  const digits = binary(data) ? 3 : 2;
  const last = data.years.at(-1)!;
  const start = data.options.test_from;
  return (
    <section className="fcComparison">
      <div className="atLine">
        <h3>Comparaison des modèles</h3>
        <span>{number(test[model].n)} cas de test</span>
      </div>
      <p>
        {binary(data)
          ? "Score de Brier"
          : "Erreur absolue moyenne (" + unit(data) + ")"}{" "}
        · Plus la valeur est basse, mieux c’est.
      </p>
      <table className="fcScores">
        <thead>
          <tr>
            <th>Modèle</th>
            <th>
              Validation
              <br />
              {start - 1}
            </th>
            <th>
              Test
              <br />
              {start}
              {start < last && "–" + last}
            </th>
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m} data-selected={model === m} onClick={() => select(m)}>
              <td>
                <button aria-pressed={model === m} onClick={() => select(m)}>
                  <i />
                  {label(m, data)}
                </button>
              </td>
              <td>{number(validation[m][k], digits)}</td>
              <td>
                <b>{number(test[m][k], digits)}</b>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {model !== "baseline" && base > 0 ? (
        <p className="fcGain" data-improved={gain >= 0}>
          Sur le test, {binary(data) ? "le score" : "l’erreur"}{" "}
          {Math.abs(gain) < 0.05
            ? "est identique à la référence à 0,1 % près"
            : (gain > 0 ? "baisse" : "augmente") +
              " de " +
              number(Math.abs(gain), 1) +
              " % par rapport à la référence"}
          .
        </p>
      ) : (
        <p>{data.reference}</p>
      )}
      <details className="fcExtra">
        <summary>Indicateurs de test</summary>
        {binary(data) ? (
          <>
            <p>
              Sur {test[model].positives} baisses observées, le modèle en
              détecte {test[model].tp} au seuil de 50 %. Il produit{" "}
              {test[model].fp} fausses alertes.
            </p>
            <p>
              Le score de Brier mesure la moyenne des écarts au carré entre
              probabilité estimée et résultat réel (0 ou 1). Un score nul est
              parfait.
            </p>
            {[
              ["auc", "Aire sous la courbe ROC"],
              ["precision", "Précision"],
              ["recall", "Rappel"],
              ["accuracy", "Exactitude"],
            ].map(([key, title]) => (
              <div key={key} className="atLine">
                <span>{title}</span>
                <b>{number(test[model][key], 3)}</b>
              </div>
            ))}
          </>
        ) : (
          <>
            {[
              ["bias", "Biais moyen"],
              ["median_ae", "Erreur absolue médiane"],
              ["rmse", "Racine de l’erreur quadratique moyenne"],
              ["r2", "R²"],
            ].map(([key, title]) => (
              <div key={key} className="atLine">
                <span>{title}</span>
                <b>
                  {number(test[model][key], 3)} {key === "r2" ? "" : unit(data)}
                </b>
              </div>
            ))}
          </>
        )}
        <table className="fcBreakdown">
          <caption>Test par campagne · {label(model, data)}</caption>
          <thead>
            <tr>
              <th>Année</th>
              <th>Effectif</th>
              <th>{binary(data) ? "Brier" : "Erreur absolue moy."}</th>
              {binary(data) ? (
                <>
                  <th>Baisses détectées</th>
                  <th>Fausses alertes</th>
                </>
              ) : (
                <th>Référence</th>
              )}
            </tr>
          </thead>
          <tbody>
            {data.years
              .filter((y) => y >= start)
              .map((y) => {
                const annual = data.annual[y];
                if (!annual) return null;
                const metrics = annual[model];
                return (
                  <tr key={y}>
                    <td>{y}</td>
                    <td>{metrics.n}</td>
                    <td>{number(metrics[k], digits)}</td>
                    {binary(data) ? (
                      <>
                        <td>
                          {metrics.tp} / {metrics.positives}
                        </td>
                        <td>{metrics.fp}</td>
                      </>
                    ) : (
                      <td>{number(annual.baseline[k], digits)}</td>
                    )}
                  </tr>
                );
              })}
          </tbody>
        </table>
        <p>
          Référence · {data.reference} Les mesures non définies sont signalées
          par un tiret.
        </p>
      </details>
    </section>
  );
}

function Scenario({
  data,
  row,
  token,
  query,
}: {
  data: Report;
  row: Evaluation;
  token: string;
  query: string;
}) {
  const [rain, setRain] = useState(String(row.x.rain_mm));
  const [temp, setTemp] = useState(String(row.x.temp_c));
  const [answer, setAnswer] = useState<Prediction>();
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  function clear() {
    setAnswer(undefined);
    warn("");
  }
  async function simulate() {
    const ctrl = new AbortController();
    controller.current = ctrl;
    wait(true);
    clear();
    try {
      const reply = await api<Prediction>(
        token,
        "forecast/scenario?" + query,
        ctrl.signal,
        {
          method: "POST",
          body: JSON.stringify({
            version: data.version,
            department: row.department,
            x: { ...row.x, rain_mm: Number(rain), temp_c: Number(temp) },
          }),
        },
        "atlas",
      );
      if (!ctrl.signal.aborted) setAnswer(reply);
    } catch (e) {
      if (!ctrl.signal.aborted) warn((e as Error).message);
    } finally {
      if (!ctrl.signal.aborted) wait(false);
    }
  }
  return (
    <details className="fcScenario">
      <summary>Simuler une autre météo</summary>
      <p>
        Modifie les valeurs de janvier à {months[data.options.as_of - 3]}. Les
        autres variables, dont le dernier mois et le déficit hydrique, restent
        fixes. Cette simulation mesure la réaction du modèle et ne démontre
        aucun lien causal.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          simulate();
        }}
      >
        <label>
          Pluie cumulée (mm)
          <input
            type="number"
            step="any"
            min={row.x.rain_last_mm}
            max={100000}
            required
            disabled={busy}
            value={rain}
            onChange={(e) => {
              clear();
              setRain(e.target.value);
            }}
          />
        </label>
        <label>
          Température moy. (°C)
          <input
            type="number"
            step="any"
            min={-90}
            max={65}
            required
            disabled={busy}
            value={temp}
            onChange={(e) => {
              clear();
              setTemp(e.target.value);
            }}
          />
        </label>
        <small>
          Pluie du dernier mois incluse · {number(row.x.rain_last_mm)} mm
        </small>
        <div className="atLine">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              clear();
              setRain(String(row.x.rain_mm));
              setTemp(String(row.x.temp_c));
            }}
          >
            Réinitialiser
          </button>
          <button className="atPrimary" disabled={busy}>
            <FlaskConical size={15} /> Simuler
          </button>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {answer && (
        <div className="fcSimulation" role="status">
          <b>Estimation initiale → Simulation</b>
          {models.map((m) => (
            <div className="atLine" key={m}>
              <span>{label(m, data)}</span>
              <b>
                {value(row.predictions![m], data)} →{" "}
                {value(answer.predictions[m], data)}
              </b>
            </div>
          ))}
          {answer.outside.length > 0 && (
            <p className="fcAlert">
              Hors des plages d’apprentissage ·{" "}
              {data.features
                .filter((f) => answer.outside.includes(f.key))
                .map((f) => f.label)
                .join(", ")}
              .
            </p>
          )}
        </div>
      )}
    </details>
  );
}

export function Forecast({
  data,
  token,
  query,
  code,
  select,
  picked,
  choose,
}: Selection & { data: Report; token: string; query: string }) {
  const [model, change] = useState<Model>("forest");
  const [layer, show] = useState<Layer>("predicted");
  const year = data.years.includes(picked) ? picked : data.years.at(-1)!;
  const rows = data.rows.filter((r) => r.year === year);
  const row = rows.find((r) => r.department === code);
  const pred = row?.predictions?.[model];
  const error = row ? residual(data, row, model) : null;
  const risk = binary(data);
  const values: Record<string, number | null> = {};
  for (const r of rows) {
    if (!r.predictions) continue;
    values[r.department] =
      layer === "error"
        ? residual(data, r, model)
        : layer === "actual"
          ? r.actual
          : r.predictions[model] * (risk ? 100 : 1);
  }
  const mode =
    layer === "error"
      ? "error"
      : risk
        ? layer === "predicted"
          ? "risk"
          : "event"
        : undefined;
  const results = data.annual[year]?.[model];
  const title = targets[data.options.target];
  const split = year < data.options.test_from ? "Validation" : "Test";
  return (
    <div className="fcBody">
      <div className="fcLeft">
        <div className="fcToolbar">
          <div>
            <h3>{title}</h3>
            <small>
              {label(model, data)} · {split} {year}
            </small>
          </div>
          <div
            className="atSwitch"
            role="group"
            aria-label="Couche de la carte"
          >
            {(Object.keys(layers) as Layer[]).map((k) => (
              <button
                key={k}
                aria-pressed={k === layer}
                onClick={() => show(k)}
              >
                {layers[k]}
              </button>
            ))}
          </div>
          <select
            aria-label="Année évaluée"
            value={year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {data.years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </div>
        <div className="fcMap">
          <HarvestMap
            key={data.version + layer + year + model}
            values={values}
            selected={code}
            select={select}
            year={year}
            ariaLabel={layers[layer] + " · " + title + " · " + year}
            mode={mode}
            delta={layer !== "error" && data.options.target === "change_pct"}
            unit={unit(data)}
          />
        </div>
        <div className="fcAnnual">
          <div className="atLine">
            <b>
              {split} {year}
            </b>
            <span>
              {results
                ? number(results.n) +
                  " départements · " +
                  (risk ? "Brier " : "Erreur absolue moyenne ") +
                  number(results[data.primary_metric], risk ? 3 : 2) +
                  (risk
                    ? " · Baisses détectées " +
                      results.tp +
                      "/" +
                      results.positives
                    : " " + unit(data))
                : "Aucune observation admissible"}
            </span>
          </div>
          <div>
            {data.years.map((y) => (
              <button
                key={y}
                aria-pressed={y === year}
                onClick={() => choose(y)}
              >
                {y}
              </button>
            ))}
          </div>
        </div>
        <div className="fcNote">
          <Info size={15} />
          <span>
            Apprentissage sur {number(data.train.n)} observations de{" "}
            {data.train.first_year} à {data.train.last_year}. Les données
            historiques ont pu être révisées depuis la date simulée.
          </span>
        </div>
      </div>
      <aside className="fcDetail">
        <div className="atLine">
          <select
            aria-label="Département étudié"
            value={code}
            onChange={(e) => select(e.target.value)}
          >
            {departments.map((d) => (
              <option key={d.code} value={d.code}>
                {d.name} ({d.code})
              </option>
            ))}
          </select>
          <a
            href={
              "?view=recoltes&zone=" +
              code +
              "&year=" +
              year +
              "&crop=" +
              data.options.crop
            }
          >
            Récoltes <ArrowUpRight size={14} />
          </a>
        </div>
        <div className="fcReading">
          <div className="atLine">
            <b>
              {place(code)} · {year}
            </b>
            <span>{split}</span>
          </div>
          {row && pred != null ? (
            <>
              <div className="fcValues">
                <div>
                  <span>{risk ? "Risque estimé" : "Estimation"}</span>
                  <strong>{value(pred, data)}</strong>
                </div>
                <div>
                  <span>{risk ? "Baisse observée" : "Observation"}</span>
                  <strong>{value(row.actual, data, true)}</strong>
                </div>
              </div>
              <small>
                {risk
                  ? "Probabilité brute · seuil d’alerte de 50 %"
                  : "Erreur signée · " +
                    (error! > 0 ? "+" : "") +
                    number(error) +
                    " " +
                    unit(data)}
              </small>
            </>
          ) : (
            <p>
              {row
                ? row.reasons.map((key) => data.reason_labels[key]).join(" · ")
                : "Aucune récolte publiée pour ce département et cette campagne."}
            </p>
          )}
        </div>
        {!data.years.includes(picked) && (
          <p className="fcAlert">
            La campagne {picked} précède la validation. Affichage de {year}.
          </p>
        )}
        {row?.small_area && (
          <p className="fcAlert">
            Surface déclarée inférieure à 10 ha. Le rendement peut être
            atypique.
          </p>
        )}
        {row && row.outside.length > 0 && (
          <p className="fcAlert">
            Hors des plages d’apprentissage ·{" "}
            {data.features
              .filter((f) => row.outside.includes(f.key))
              .map((f) => f.label)
              .join(", ")}
            .
          </p>
        )}
        <Comparison data={data} model={model} select={change} />
        {row?.predictions && (
          <Scenario
            key={data.version + row.id}
            data={data}
            row={row}
            token={token}
            query={query}
          />
        )}
        <details className="fcMethod">
          <summary>Méthode et limites</summary>
          <p>
            Simulation au 1er {months[data.options.as_of - 1]}. Les observations
            mensuelles s’arrêtent fin {months[data.options.as_of - 3]}.{" "}
            {data.features.length} variables servent à estimer la récolte.
            L’entraînement et la normalisation utilisent uniquement les
            campagnes d’apprentissage.
          </p>
          <p>
            La forêt regroupe 96 arbres. La régression{" "}
            {risk ? "logistique" : "linéaire Ridge"} travaille sur des variables
            standardisées. Les deux modèles sont figés avant la validation. La
            cible de baisse vaut 1 lorsque le rendement est inférieur ou égal à
            90 % de sa moyenne sur les cinq campagnes précédentes.
          </p>
          <p>
            {data.limitations} Les scores ne garantissent pas la précision pour
            une future campagne. Les probabilités restent à calibrer.
          </p>
          <p>
            {data.train.skipped_late.length} lignes d’apprentissage écartées à
            cause de notices tardives. Les dates de publication inconnues
            restent une limite.
          </p>
          {data.diagnostics.late_notices_before_test_split > 0 && (
            <p className="fcAlert">
              {data.diagnostics.late_notices_before_test_split} lignes
              admissibles avant le test ont une notice publiée après son début.
            </p>
          )}
          <p>
            Le ZIP inclut les paramètres des modèles, les données
            d’apprentissage, les estimations départementales, les scores et les
            sources. Version {data.version.slice(0, 10)}.
          </p>
        </details>
      </aside>
    </div>
  );
}
