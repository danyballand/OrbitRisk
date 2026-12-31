import { useEffect, useState } from "react";
import { ArrowUpRight, Download, Play } from "lucide-react";
import { HorizonChart, ReliabilityChart } from "./BacktestCharts";
import {
  asQuery,
  settings,
  showValue,
  type Specs,
  type Result,
  type Method,
  type Horizon,
} from "./backtestData";
import { crops, number, regions, place } from "./harvestData";
import {
  download,
  months,
  packs,
  targets,
  type Options,
  type Selection,
} from "./trainingData";
import { api } from "./worldData";
import departments from "./harvestDepartments.json";
import "./backtests.css";

function Calendar({ result, month }: { result: Result; month: number }) {
  const c = result.calendar;
  return (
    <section className="btCalendar">
      {c ? (
        <>
          <b>Mi-récolte · {c.name} uniquement</b>
          <p>
            Délai entre le 1er {months[month - 1]} et la récolte de 50 % des
            surfaces régionales. Dates Céré’Obs relevées après la campagne.
          </p>
          <div>
            {c.records.map((r) => {
              const delay = r.days[month];
              return (
                <a
                  key={r.year}
                  href={r.url + "#page=" + r.page}
                  rel="noreferrer"
                  target="_blank"
                >
                  {new Date(r.date + "T12:00:00").toLocaleDateString("fr-FR", {
                    day: "numeric",
                    month: "short",
                    year: "numeric",
                  })}
                  <b>
                    {delay === 0
                      ? "Le même jour"
                      : Math.abs(delay) +
                        " j " +
                        (delay > 0 ? "avant" : "après")}{" "}
                    <ArrowUpRight size={12} />
                  </b>
                </a>
              );
            })}
          </div>
        </>
      ) : (
        <p>
          Dates locales de récolte indisponibles pour cette sélection. Les
          délais réels avant récolte restent inconnus.
        </p>
      )}
    </section>
  );
}

function Local({
  result,
  h,
  model,
  code,
  picked,
  select,
  choose,
}: Selection & { result: Result; h: Horizon; model: Method }) {
  const choices = departments.filter(
    (d) =>
      result.options.holdout === "all" || d.region === result.options.holdout,
  );
  const current =
    choices.find((d) => d.code === code)?.code ??
    choices.find((d) => h.rows.some((r) => r.department === d.code))?.code ??
    choices[0].code;
  const year = result.years.includes(picked) ? picked : result.years.at(-1)!;
  const row = h.rows.find((r) => r.department === current && r.year === year);
  const risk = result.primary_metric === "brier";
  return (
    <section className="btLocal">
      <div className="atLine">
        <select
          aria-label="Département étudié"
          value={current}
          onChange={(e) => select(e.target.value)}
        >
          {choices.map((d) => (
            <option key={d.code} value={d.code}>
              {d.name} ({d.code})
            </option>
          ))}
        </select>
        <select
          aria-label="Campagne étudiée"
          value={year}
          onChange={(e) => choose(Number(e.target.value))}
        >
          {result.years.map((y) => (
            <option key={y}>{y}</option>
          ))}
        </select>
      </div>
      {row ? (
        <>
          <div className="btTriplet">
            <div>
              <small>{risk ? "Risque estimé" : "Estimation"}</small>
              <b>{showValue(row.predictions[model], result)}</b>
            </div>
            <div>
              <small>Référence</small>
              <b>{showValue(row.predictions.baseline, result)}</b>
            </div>
            <div>
              <small>{risk ? "Baisse réelle" : "Observation"}</small>
              <b>{showValue(row.actual, result, true)}</b>
            </div>
          </div>
          {row.small_area && <p>Surface déclarée inférieure à 10 ha.</p>}
          {row.outside.length > 0 && (
            <p>Au moins une variable sort des plages d’apprentissage.</p>
          )}
        </>
      ) : (
        <p>
          Aucune observation comparable aux cinq dates pour {place(current)} en{" "}
          {year}.
        </p>
      )}
    </section>
  );
}

function Results({
  result,
  model,
  change,
  month,
  pickMonth,
  save,
  busy,
  ...selection
}: Selection & {
  result: Result;
  model: Method;
  change: (m: Method) => void;
  month: number;
  pickMonth: (m: number) => void;
  save: () => void;
  busy: boolean;
}) {
  const k = result.primary_metric,
    risk = k === "brier",
    digits = risk ? 3 : 2;
  const unit = risk
    ? "Brier"
    : result.options.target === "yield_ha"
      ? result.yield_unit
      : "pts";
  const h = result.horizons.find((d) => d.month === month)!;
  const stats = h.comparisons[model];
  const first = result.horizons.find((d) => d.comparisons[model].repeated);
  const score = h.scores[model];
  const folds = result.folds.filter((f) => f.month === month);
  const points = result.horizons.map((d) => ({
    month: d.month,
    baseline: d.scores.baseline[k],
    model: d.scores[model][k],
  }));
  const gain = stats.improvement_pct;
  const years = result.years;
  const peak =
    risk && years.length > 1
      ? years.find((y) => h.annual[y][model].tp > score.tp / 2)
      : undefined;
  const current = years.includes(selection.picked)
    ? selection.picked
    : years.at(-1)!;
  const area =
    result.options.holdout === "all"
      ? "France métropolitaine"
      : place("r" + result.options.holdout);
  return (
    <div className="btBody">
      <div className="btTop">
        <div>
          <h3>
            {result.crop_label} · {area}
          </h3>
          <small>
            {number(result.counts.paired)} observations communes sur{" "}
            {number(result.counts.published)} · {years.length} campagne
            {years.length > 1 ? "s" : ""} · {result.counts.excluded} écartées
          </small>
        </div>
        <select
          aria-label="Modèle évalué"
          value={model}
          onChange={(e) => change(e.target.value as Method)}
        >
          <option value="forest">Forêt aléatoire</option>
          <option value="linear">
            {risk ? "Régression logistique" : "Régression linéaire"}
          </option>
        </select>
        <button className="atPrimary" onClick={save} disabled={busy}>
          <Download size={15} />
          Télécharger ZIP
        </button>
      </div>
      <div className="btPanels">
        <div className="btLeft">
          <section className="btDates">
            <div className="atLine">
              <h3>
                {risk ? "Score de Brier" : "Erreur absolue moyenne"} par date
              </h3>
              <span>
                {years[0]}
                {years.length > 1 && "–" + years.at(-1)}
              </span>
            </div>
            <HorizonChart
              key={result.version}
              points={points}
              month={month}
              select={pickMonth}
              unit={unit}
            />
            <div className="btSignal">
              <b>
                {first
                  ? "Premier gain régulier sur le score le 1er " +
                    months[first.month - 1]
                  : years.length < 3
                    ? "Trois campagnes requises pour juger la régularité"
                    : "Aucune date avec un gain régulier sur le score"}
              </b>
              <small>
                Le modèle doit faire mieux que la référence au moins deux années
                sur trois et conserver son avantage global quand on retire
                chaque année à tour de rôle.
              </small>
            </div>
          </section>
          {risk ? (
            <section className="btCalibrate">
              <h3>
                Les probabilités correspondent-elles aux baisses observées ?
              </h3>
              <ReliabilityChart
                key={result.version + model + month}
                bins={h.calibration[model]}
              />
            </section>
          ) : (
            <section className="btCalibrate">
              <h3>
                Erreurs au 1er {months[month - 1]} · {unit}
              </h3>
              <table>
                <thead>
                  <tr>
                    <th>Mesure</th>
                    <th>Référence</th>
                    <th>Modèle</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ["bias", "Biais moyen"],
                    ["median_ae", "Erreur absolue médiane"],
                    ["rmse", "Erreur quadratique moyenne (racine)"],
                    ["r2", "R² · sans unité"],
                  ].map(([key, title]) => (
                    <tr key={key}>
                      <td>{title}</td>
                      <td>{number(h.scores.baseline[key])}</td>
                      <td>{number(score[key])}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
          <Calendar result={result} month={month} />
        </div>
        <aside className="btRight">
          <div className="btCurrent">
            <div className="atLine">
              <h3>Au 1er {months[month - 1]}</h3>
              <span>Données jusqu’à fin {months[month - 3]}</span>
            </div>
            <div className="btTriplet">
              <div>
                <small>{risk ? "Score de Brier" : "Erreur · " + unit}</small>
                <b>{number(score[k], digits)}</b>
              </div>
              <div>
                <small>Gain relatif</small>
                <b>
                  {gain == null
                    ? "—"
                    : (gain > 0 ? "+" : "") + number(gain, 1) + " %"}
                </b>
              </div>
              <div>
                <small>Années en progrès</small>
                <b>
                  {stats.years_better} / {years.length}
                </b>
              </div>
            </div>
            {risk && (
              <p>
                Au seuil de 50 %, le modèle détecte {score.tp} baisse
                {score.tp > 1 ? "s" : ""} sur {score.positives}, en manque{" "}
                {score.fn} et déclenche {score.fp} fausse
                {score.fp > 1 ? "s" : ""} alerte{score.fp > 1 ? "s" : ""}.
              </p>
            )}
            {risk && score.positives < 10 ? (
              <p className="btCaution">
                Moins de dix baisses observées. Les résultats restent fragiles.
              </p>
            ) : peak && score.tp > 1 ? (
              <p className="btCaution">
                {h.annual[peak][model].tp} des {score.tp} baisses détectées
                concernent la seule campagne {peak}.
              </p>
            ) : null}
          </div>
          <section className="btAnnual">
            <h3>Résultats par campagne</h3>
            <table>
              <thead>
                <tr>
                  <th>Année</th>
                  <th>Cas</th>
                  <th>Réf.</th>
                  <th>Modèle</th>
                  {risk && (
                    <>
                      <th>Détectées</th>
                      <th>
                        Fausses
                        <br />
                        alertes
                      </th>
                    </>
                  )}
                </tr>
              </thead>
              <tbody>
                {years.map((y) => {
                  const scores = h.annual[y],
                    s = scores[model],
                    ref = scores.baseline[k];
                  return (
                    <tr
                      key={y}
                      data-current={y === current}
                      onClick={() => selection.choose(y)}
                    >
                      <td>
                        <button
                          aria-pressed={y === current}
                          onClick={() => selection.choose(y)}
                        >
                          {y}
                        </button>
                      </td>
                      <td>{s.n}</td>
                      <td>{number(ref, digits)}</td>
                      <td data-better={s[k] < ref}>{number(s[k], digits)}</td>
                      {risk && (
                        <>
                          <td>
                            {s.tp} / {s.positives}
                          </td>
                          <td>{s.fp}</td>
                        </>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
          <Local {...selection} model={model} result={result} h={h} />
          <details className="btAudit">
            <summary>Vérifier les dates d’apprentissage</summary>
            <p>
              Pour chaque campagne, le modèle et la référence sont recalculés
              sur les années précédentes. Les cinq dates partagent les mêmes cas
              de test. Les observations mensuelles s’arrêtent un mois entier
              avant la simulation.
            </p>
            {risk && (
              <p>
                Le score de Brier mesure la moyenne des écarts au carré entre
                probabilité et résultat observé (0 ou 1). Il tient compte de
                toutes les probabilités, quel que soit le seuil d’alerte.
              </p>
            )}
            <p>{result.reference}</p>
            {result.options.holdout !== "all" && (
              <p>
                Les départements de la région {area} sont réservés au test et
                absents de l’apprentissage et de la référence.
              </p>
            )}
            <table>
              <thead>
                <tr>
                  <th>Test</th>
                  <th>
                    Dernière
                    <br />
                    récolte
                  </th>
                  <th>Lignes</th>
                  <th>
                    Sans
                    <br />
                    notice
                  </th>
                  <th>
                    Tardives
                    <br />
                    écartées
                  </th>
                </tr>
              </thead>
              <tbody>
                {folds.map((f) => (
                  <tr key={f.year}>
                    <td>{f.year}</td>
                    <td>{f.last_year ?? "—"}</td>
                    <td>{f.train_n}</td>
                    <td>{f.unknown_included}</td>
                    <td>{f.late}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {folds
              .filter((f) => f.error)
              .map((f) => (
                <p key={f.year}>
                  {f.year} · {f.error}
                </p>
              ))}
            <p>
              {result.limitations} Les alertes portent sur une baisse d’au moins
              10 % du rendement par rapport aux cinq campagnes précédentes.
            </p>
          </details>
        </aside>
      </div>
      <div className="btFoot">
        Simulation rétrospective ·{" "}
        {folds.some((f) => f.unknown_included)
          ? "Dates de diffusion de certaines récoltes inconnues. "
          : ""}
        Les versions historiques des sources restent à vérifier.
      </div>
    </div>
  );
}

export function Backtests({
  token,
  options,
  set,
  ...selection
}: Selection & { token: string; options: Options; set: (o: Options) => void }) {
  const [draft, edit] = useState<Specs>(() => settings(options));
  const [request, submit] = useState(draft);
  const [report, store] = useState<Result>();
  const [error, warn] = useState("");
  const [loading, wait] = useState(true);
  const [model, change] = useState<Method>("forest");
  const [busy, downloading] = useState(false);
  const query = asQuery(request);
  const modified = asQuery(draft) !== query;
  useEffect(() => {
    const ctrl = new AbortController();
    wait(true);
    warn("");
    store(undefined);
    api<Result>(token, "backtest?" + query, ctrl.signal, {}, "atlas")
      .then((r) => {
        if (!ctrl.signal.aborted) store(r);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) wait(false);
      });
    return () => ctrl.abort();
  }, [request, token, query]);
  async function save() {
    if (!report) return;
    downloading(true);
    warn("");
    try {
      await download(token, query, report, "backtest");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  function run() {
    set({
      ...options,
      crop: draft.crop,
      target: draft.target,
      features: draft.features,
    });
    submit({ ...draft });
  }
  return (
    <div className="btWorkspace">
      <div className="btControls">
        <label>
          Culture
          <select
            aria-label="Culture"
            value={draft.crop}
            onChange={(e) =>
              edit({ ...draft, crop: e.target.value as Specs["crop"] })
            }
          >
            {Object.entries(crops).map(([v, s]) => (
              <option key={v} value={v}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label>
          Cible
          <select
            aria-label="Cible"
            value={draft.target}
            onChange={(e) =>
              edit({ ...draft, target: e.target.value as Specs["target"] })
            }
          >
            {Object.entries(targets).map(([v, s]) => (
              <option key={v} value={v}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label>
          Variables
          <select
            aria-label="Variables"
            value={draft.features}
            onChange={(e) =>
              edit({
                ...draft,
                features: e.target.value as Specs["features"],
                match_features:
                  e.target.value !== "all" && draft.match_features,
              })
            }
          >
            {Object.entries(packs).map(([v, s]) => (
              <option key={v} value={v}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label>
          Première campagne
          <select
            aria-label="Première campagne"
            value={draft.test_from}
            onChange={(e) =>
              edit({ ...draft, test_from: Number(e.target.value) })
            }
          >
            {[2019, 2020, 2021, 2022, 2023, 2024, 2025].map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Dernière récolte admise
          <select
            aria-label="Dernière récolte admise"
            value={draft.lag}
            onChange={(e) => edit({ ...draft, lag: Number(e.target.value) })}
          >
            <option value="2">Deux ans avant</option>
            <option value="1">Année précédente</option>
          </select>
        </label>
        <label>
          Région réservée au test
          <select
            aria-label="Région exclue de l’apprentissage"
            value={draft.holdout}
            onChange={(e) => edit({ ...draft, holdout: e.target.value })}
          >
            <option value="all">Aucune</option>
            {regions.map(([k, v]) => (
              <option key={k} value={k.slice(1)}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <button className="atPrimary" onClick={run} disabled={loading || busy}>
          <Play size={14} />
          Lancer le backtest
        </button>
        <div className="btChecks">
          <label className="btCheck">
            <input
              type="checkbox"
              checked={draft.dated_only}
              onChange={(e) => edit({ ...draft, dated_only: e.target.checked })}
            />
            Exiger des notices de récolte datées pour l’apprentissage
          </label>
          {draft.features !== "all" && (
            <label className="btCheck">
              <input
                type="checkbox"
                checked={draft.match_features}
                onChange={(e) =>
                  edit({ ...draft, match_features: e.target.checked })
                }
              />
              Comparer sur les mêmes observations qu’avec toutes les variables
            </label>
          )}
        </div>
      </div>
      {loading ? (
        <div className="btLoading" role="status">
          Recalcul des cinq dates sur {2026 - request.test_from} campagne
          {request.test_from < 2025 ? "s" : ""}…
        </div>
      ) : modified ? (
        <div className="btLoading">
          <p>
            Les réglages ont changé. Lance le backtest pour comparer les cinq
            dates.
          </p>
          <button onClick={() => edit(request)}>Rétablir les réglages</button>
        </div>
      ) : (
        <>
          {error && (
            <p className="btError" role="alert">
              {error}
            </p>
          )}
          {report && (
            <Results
              result={report}
              model={model}
              change={change}
              month={options.as_of}
              pickMonth={(as_of) => set({ ...options, as_of })}
              save={save}
              busy={busy}
              {...selection}
            />
          )}
        </>
      )}
    </div>
  );
}
