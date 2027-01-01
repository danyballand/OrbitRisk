import { useEffect, useState, type CSSProperties } from "react";
import {
  ArrowUpRight,
  CalendarDays,
  ChartNoAxesCombined,
  Download,
  SlidersHorizontal,
} from "lucide-react";
import { archive } from "./cropSceneData";
import { number, percent } from "./harvestData";
import { api } from "./worldData";
import type { Selection } from "./trainingData";
import { date, rate, type Panel } from "./wineCalendarData";
import {
  groups,
  measurements,
  modelKeys,
  modelLabels,
  models,
  signed,
  verdict,
  type Campaign,
  type Forecast,
  type Issue,
  type Method,
  type Model,
  type Report,
  type Site,
  type Stats,
} from "./wineModelsData";
import "./wineModels.css";

type Props = Selection & { token: string };
type Focus = {
  issue: Issue;
  row: Campaign;
  panel: Panel;
  model: Model;
  threshold: number;
};
type Control = {
  setThreshold: (v: number) => void;
  setModel: (m: Model) => void;
};

function Timeline({
  site,
  row,
  issue,
  panel,
  model,
  threshold,
  setMonth,
}: Focus & { site: Site; setMonth: (m: number) => void }) {
  const forecast = issue[panel];
  const first = row.issues.find(
    (i) => (i[panel].probabilities?.[model] ?? -1) >= threshold / 100,
  );
  const issued = row.issues.filter((i) => i[panel].probabilities).length;
  return (
    <section className="wmTimeline">
      <div className="atLine fdHead">
        <h3>
          <CalendarDays />
          {site.name} · {row.year}
        </h3>
        <span className="dtCutoff">
          {first
            ? "Première alerte le " + date(first.horizon)
            : issued
              ? "Aucune alerte"
              : "Sans prévision"}
        </span>
      </div>
      <p>
        Risque de perdre au moins 10 % du rendement viticole par hectare par
        rapport aux cinq récoltes précédentes. Le pointillé indique le seuil de{" "}
        {threshold} %.
      </p>
      <div
        className="wcDates"
        role="group"
        aria-label="Risque par date de prévision"
        style={{ "--threshold": threshold + "%" } as CSSProperties}
      >
        {row.issues.map((i) => {
          const p = i[panel].probabilities?.[model];
          const label = verdict(p, row.actual, threshold);
          return (
            <button
              key={i.horizon}
              onClick={() => setMonth(i.horizon)}
              aria-pressed={i === issue}
              data-alert={p != null && p >= threshold / 100}
              aria-label={[date(i.horizon), rate(p), label].join(" · ")}
            >
              {date(i.horizon)}
              <span className="wcGauge" aria-hidden="true">
                {p != null && <i style={{ height: 100 * p + "%" }} />}
              </span>
              <strong>{rate(p)}</strong>
              <small>{label}</small>
            </button>
          );
        })}
      </div>
      <div className="dtObserved" data-drop={row.actual === 1}>
        <div>
          <b>Récolte {row.year}</b>
          <span>
            {row.actual == null
              ? "Variation invérifiable"
              : row.actual
                ? "Baisse d’au moins 10 %"
                : "Pas de baisse de 10 % ou plus"}
          </span>
        </div>
        <strong>{percent(row.change_pct)}</strong>
      </div>
      {forecast.probabilities ? (
        <p>
          Au {date(issue.horizon)}, le calcul utilise {forecast.train_n}{" "}
          récoltes jusqu’en {forecast.last_year}, hors de la région étudiée.
        </p>
      ) : (
        <p className="dtReason">
          {forecast.reason ?? "Aucune prévision disponible."}
        </p>
      )}
      {panel === "satellite" && (
        <p className="wcNotice">
          <b>Étude rétrospective.</b> Peu de récoltes sont vérifiables. La date
          de diffusion exacte des déclarations viticoles reste inconnue.
        </p>
      )}
      <a
        className="wmLink"
        href={
          "?view=echeances&crop=wine&zone=" +
          site.code +
          "&year=" +
          row.year +
          "&month=" +
          issue.horizon +
          "&panel=" +
          panel
        }
      >
        {panel === "weather"
          ? "Voir les mesures météo"
          : "Voir les images et les mesures"}
        <ArrowUpRight />
      </a>
    </section>
  );
}

function Effects({
  forecast,
  model,
  issue,
}: {
  forecast: Forecast;
  model: Model;
  issue: Issue;
}) {
  if (!forecast.probabilities) return null;
  const ranked = Object.entries(forecast.effects[model] ?? {}).sort(
    (a, b) => Math.abs(b[1]) - Math.abs(a[1]),
  );
  const max = Math.max(0.01, ...ranked.map(([, v]) => Math.abs(v)));
  const units = measurements(issue.horizon);
  return (
    <section className="wmEffects">
      <div className="atLine fdHead">
        <h3>Qu’est-ce qui modifie le risque local ?</h3>
        <b>{date(issue.horizon)}</b>
      </div>
      {!ranked.length ? (
        <p>
          La fréquence correspond à la part des baisses observées dans les
          récoltes d’apprentissage. Elle n’utilise aucune mesure locale.
        </p>
      ) : (
        <>
          <p>
            On compare le risque affiché à celui obtenu en remplaçant un seul
            groupe de mesures par ses médianes d’apprentissage.
          </p>
          <div
            className="wmLocal"
            aria-label="Variation du risque en points de pourcentage"
          >
            {ranked.map(([k, v]) => (
              <div key={k} data-group={k} data-up={v > 0}>
                <span>{groups[k]}</span>
                <div aria-hidden="true">
                  <i
                    style={{
                      width: (50 * Math.abs(v)) / max + "%",
                      [v < 0 ? "right" : "left"]: "50%",
                    }}
                  />
                </div>
                <b>{signed(100 * v, 2)} pt</b>
              </div>
            ))}
          </div>
          <p>
            Un écart positif indique un risque plus élevé avec les mesures
            observées. Les effets ne s’additionnent pas et n’établissent pas de
            lien de causalité.
          </p>
          <details className="fdNotes dtSignals">
            <summary>Comparer les mesures aux médianes</summary>
            <table aria-label="Mesures et médianes">
              <thead>
                <tr>
                  <th>Mesure</th>
                  <th>Observée</th>
                  <th>Médiane</th>
                </tr>
              </thead>
              <tbody>
                {ranked.flatMap(([k]) =>
                  Object.entries(forecast.reference[k]).map(([key, v]) => {
                    const [label, unit, digits] = units[key];
                    return (
                      <tr key={key}>
                        <th scope="row">{label}</th>
                        <td>
                          {number(forecast.x[key], digits)} {unit}
                        </td>
                        <td>
                          {number(v, digits)} {unit}
                        </td>
                      </tr>
                    );
                  }),
                )}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}

type Scenario = { stats: Stats; model: Model; threshold: number };
function Curve({
  stats,
  model,
  threshold,
  setThreshold,
}: Scenario & Pick<Control, "setThreshold">) {
  const curve = stats.methods[model].curve;
  const point = curve.find((s) => s.threshold === threshold)!;
  const baseline = curve.find((s) => s.threshold === 50)!;
  return (
    <div className="wmCurve">
      <div className="wmMetrics" aria-live="polite">
        <div>
          <b>
            {point.tp} / {stats.positives}
          </b>
          Baisses repérées
        </div>
        <div>
          <b>{point.fp}</b>Fausses alertes
        </div>
        <div>
          <b>{rate(point.precision)}</b>Alertes justes
        </div>
      </div>
      <div
        className="wmPlot"
        role="group"
        aria-label="Détections et fausses alertes par seuil"
      >
        {curve.map((s) => {
          const label =
            s.threshold +
            " % · " +
            s.tp +
            " baisses repérées · " +
            s.fp +
            " fausses alertes";
          return (
            <button
              key={s.threshold}
              aria-pressed={s.threshold === threshold}
              title={label}
              aria-label={label}
              onClick={() => setThreshold(s.threshold)}
            >
              <span aria-hidden="true">
                <i style={{ height: (100 * s.fp) / stats.n + "%" }} />
                <i style={{ height: (100 * s.tp) / stats.n + "%" }} />
              </span>
              <small>{s.threshold}</small>
            </button>
          );
        })}
      </div>
      <div className="wmLegend">
        <span>Seuil en %</span>
        <span>Baisses repérées</span>
        <span>Fausses alertes</span>
      </div>
      <p>
        Chaque barre compte les alertes vérifiées parmi {stats.n} récoltes. Au
        seuil de {threshold} %, {point.fn}{" "}
        {point.fn === 1 ? "baisse reste manquée" : "baisses restent manquées"}.
        {threshold !== 50 && (
          <strong>
            {" "}
            Écart avec le seuil de 50 % · {signed(
              point.tp - baseline.tp,
              0,
            )}{" "}
            détections et {signed(point.fp - baseline.fp, 0)} fausses alertes.
          </strong>
        )}
      </p>
    </div>
  );
}

function Comparison({
  stats,
  model,
  threshold,
  setModel,
  forecast,
}: Scenario & Pick<Control, "setModel"> & { forecast: Forecast }) {
  const season = stats.horizon == null;
  const selected = stats.methods[model];
  return (
    <div className="dtSignals wmCompare">
      <table aria-label="Résultats des modèles sur les mêmes récoltes">
        <thead>
          <tr>
            <th>Modèle</th>
            {!season && (
              <>
                <th>Risque local</th>
                <th>Brier</th>
              </>
            )}
            <th>Repérées</th>
            <th>Fausses alertes</th>
          </tr>
        </thead>
        <tbody>
          {modelKeys.map((k) => {
            const method = stats.methods[k],
              point = method.curve.find((s) => s.threshold === threshold)!;
            return (
              <tr key={k} data-focus={k === model}>
                <th scope="row">
                  <button
                    onClick={() => setModel(k)}
                    aria-pressed={k === model}
                  >
                    {models[k]}
                  </button>
                </th>
                {!season && (
                  <>
                    <td>{rate(forecast.probabilities?.[k])}</td>
                    <td>{number(method.brier, 4)}</td>
                  </>
                )}
                <td>
                  {point.tp} / {stats.positives}
                </td>
                <td>{point.fp}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {!season && (
        <>
          <p>
            Le risque local concerne le département et la campagne sélectionnés.
            Un score de Brier plus bas indique des probabilités plus précises.
          </p>
          <div className="wmAuc">
            <div>
              AUC globale <b>{number(selected.auc, 3)}</b>
            </div>
            <div>
              AUC à année égale <b>{number(selected.within_year_auc, 3)}</b>
            </div>
          </div>
          <p>
            L’AUC mesure la capacité du modèle à classer une récolte en baisse
            devant une autre sans baisse. À année égale, seuls les départements
            d’une même campagne sont comparés. Le hasard vaut 0,5. Un tiret
            indique qu’aucune paire n’est comparable.
          </p>
          <details className="fdNotes">
            <summary>Probabilités de référence · {models[model]}</summary>
            <p>
              Risque moyen de {rate(selected.mean_probability)} pour{" "}
              {rate(stats.positives / stats.n)} de baisses observées. Gain de
              Brier par rapport à la fréquence historique de{" "}
              {selected.gain_vs_frequency == null
                ? "—"
                : signed(selected.gain_vs_frequency, 4)}
              .
            </p>
            <p>
              En donnant le même poids à chaque couple station et année, le
              Brier vaut {number(selected.station_brier, 4)}.
            </p>
          </details>
        </>
      )}
    </div>
  );
}

function Importance({ method }: { method: Method }) {
  const ranked = Object.entries(method.importance).sort(
    (a, b) => b[1].brier_gain - a[1].brier_gain,
  );
  if (!ranked.length) return null;
  return (
    <section className="wmImportance dtSignals">
      <div className="atLine fdHead">
        <h3>Quels groupes améliorent les prévisions ?</h3>
      </div>
      <p>
        Sur les mêmes récoltes, on mesure l’effet moyen en valeur absolue et le
        gain de Brier par rapport au remplacement par les médianes.
      </p>
      <table aria-label="Influence des variables sur le bilan">
        <thead>
          <tr>
            <th>Groupe</th>
            <th>Effet moyen</th>
            <th>Gain de Brier</th>
          </tr>
        </thead>
        <tbody>
          {ranked.map(([k, v]) => (
            <tr key={k} data-group={k}>
              <th scope="row">{groups[k]}</th>
              <td>{number(v.mean_abs * 100, 2)} pt</td>
              <td data-positive={v.brier_gain > 0}>
                {signed(v.brier_gain, 4)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Un gain positif signifie que les valeurs observées réduisent l’erreur.
        Le seuil ne modifie pas les probabilités.
      </p>
      {ranked.some(([, v]) => v.gain_min != null) && (
        <details className="fdNotes">
          <summary>Le gain dépend-il des années ?</summary>
          <p>
            On retire une année à la fois du bilan, sans réentraîner le modèle.
            Si le gain change de signe, le bénéfice du groupe dépend des
            campagnes retenues.
          </p>
          <table aria-label="Sensibilité du gain de Brier aux années">
            <thead>
              <tr>
                <th>Groupe</th>
                <th>Minimum</th>
                <th>Maximum</th>
              </tr>
            </thead>
            <tbody>
              {ranked.map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{groups[k]}</th>
                  <td>{v.gain_min == null ? "—" : signed(v.gain_min, 4)}</td>
                  <td>{v.gain_max == null ? "—" : signed(v.gain_max, 4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}

type Filters = { scope: "common" | "all"; season: boolean; annual: boolean };
function Scores({
  data,
  issue,
  row,
  panel,
  model,
  threshold,
  setThreshold,
  setModel,
  filters,
  adjust,
}: Focus &
  Control & { data: Report; filters: Filters; adjust: (f: Filters) => void }) {
  const { scope, season, annual } = filters;
  const group = (annual ? data.annual[row.year] : data.summary)[panel][scope];
  const stats = season
    ? group.season
    : group.dates.find((s) => s.horizon === issue.horizon)!;
  const method = stats.methods[model],
    point = method.curve.find((s) => s.threshold === threshold)!;
  return (
    <>
      <section className="wmScores">
        <div className="atLine fdHead">
          <h3>
            <ChartNoAxesCombined />
            {panel === "weather" ? "Réseau météo" : "Sites viticoles pilotes"}
          </h3>
          <select
            aria-label="Campagnes du bilan"
            value={annual ? "year" : "all"}
            onChange={(e) =>
              adjust({ ...filters, annual: e.target.value === "year" })
            }
          >
            <option value="all">
              {data.years[0]}–{data.years.at(-1)}
            </option>
            <option value="year">{row.year} uniquement</option>
          </select>
        </div>
        <div className="wmScope">
          <div className="atSwitch" role="group" aria-label="Période du bilan">
            <button
              aria-pressed={!season}
              onClick={() => adjust({ ...filters, season: false })}
            >
              {date(issue.horizon)}
            </button>
            <button
              aria-pressed={season}
              onClick={() => adjust({ ...filters, season: true })}
            >
              Saison
            </button>
          </div>
          <div className="atSwitch" role="group" aria-label="Récoltes du bilan">
            <button
              aria-pressed={scope === "common"}
              onClick={() => adjust({ ...filters, scope: "common" })}
            >
              Mêmes récoltes
            </button>
            <button
              aria-pressed={scope === "all"}
              onClick={() => adjust({ ...filters, scope: "all" })}
            >
              Toutes
            </button>
          </div>
        </div>
        <p>
          {scope === "common"
            ? "Récoltes vérifiables avec une prévision aux quatre dates."
            : "Toutes les prévisions vérifiables de la période, même si d’autres dates manquent."}{" "}
          {season
            ? "Une récolte compte une seule fois dès la première alerte entre mai et août."
            : ""}
        </p>
        {stats.n > 0 ? (
          <>
            <Curve {...{ stats, model, threshold, setThreshold }} />
            <Comparison
              {...{ stats, model, threshold, setModel }}
              forecast={issue[panel]}
            />
            <p>
              {stats.predicted} prévisions pour {stats.total} cas étudiés.{" "}
              {point.unverified_alerts > 0 && (
                <b>
                  {point.unverified_alerts}{" "}
                  {point.unverified_alerts === 1
                    ? "alerte reste invérifiable."
                    : "alertes restent invérifiables."}
                </b>
              )}
            </p>
          </>
        ) : (
          <p className="dtReason">
            Aucune récolte vérifiable dans cette sélection.
          </p>
        )}
      </section>
      {!season && stats.n > 0 && <Importance method={method} />}
      <section className="fdNotes">
        <details>
          <summary>Méthode et limites</summary>
          <p>
            Les quatre modèles partagent les mêmes cas. La fréquence utilise la
            part des baisses à l’entraînement. Les autres modèles apprennent à
            partir des mesures météo et, pour les sites pilotes, des indices
            Sentinel-2.
          </p>
          <p>
            Les mesures vont de mars à la fin du mois situé deux mois avant
            l’échéance. Le registre viticole utilisé remonte à deux ans.
            L’apprentissage exclut la région cible et les deux campagnes les
            plus récentes, année simulée comprise.
          </p>
          <p>
            Les seuils sont exploratoires. Choisir le meilleur après avoir vu
            les récoltes surestime la performance attendue sur de nouvelles
            campagnes. Des départements peuvent partager la même station.
          </p>
        </details>
      </section>
    </>
  );
}

function Study({
  data,
  code,
  select,
  picked,
  choose,
  token,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const direct = params.get("view") === "seuils";
  const [filters, adjust] = useState<Filters>(() => ({
    scope: direct && params.get("scope") === "all" ? "all" : "common",
    annual: direct && params.get("annual") === "1",
    season: direct && params.get("period") === "season",
  }));
  const [model, setModel] = useState<Model>(() =>
    direct
      ? (modelKeys.find((k) => k === params.get("model")) ?? "forest")
      : "forest",
  );
  const [month, setMonth] = useState(() =>
    direct
      ? (data.horizons.find((h) => h === Number(params.get("month"))) ?? 5)
      : 5,
  );
  const [threshold, setThreshold] = useState(() =>
    direct
      ? (data.thresholds.find((t) => t === Number(params.get("threshold"))) ??
        50)
      : 50,
  );
  const [panel, setPanel] = useState<Panel>(() =>
    direct && params.get("panel") === "satellite" ? "satellite" : "weather",
  );
  const [busy, downloading] = useState(false),
    [error, warn] = useState("");
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const row =
    site.seasons.find((s) => s.year === picked) ?? site.seasons.at(-1)!;
  const issue = row.issues.find((i) => i.horizon === month)!;
  const path =
    "?" +
    new URLSearchParams({
      view: "seuils",
      crop: "wine",
      zone: site.code,
      year: String(row.year),
      month: String(month),
      panel,
      model,
      threshold: String(threshold),
      ...(filters.scope === "all" ? { scope: "all" } : {}),
      ...(filters.annual ? { annual: "1" } : {}),
      ...(filters.season ? { period: "season" } : {}),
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
      await archive(token, data, "seuils");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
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
            {[true, false].map((active) => (
              <optgroup
                key={String(active)}
                label={active ? "Vignes et météo" : "Météo seule"}
              >
                {data.sites
                  .filter((s) => s.vineyard === active)
                  .map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.code} · {s.name}
                    </option>
                  ))}
              </optgroup>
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
          Données
          <select
            aria-label="Données du modèle"
            value={panel}
            onChange={(e) => setPanel(e.target.value as Panel)}
          >
            <option value="weather">Météo seule</option>
            <option value="satellite">Météo + vignes</option>
          </select>
        </label>
        <label>
          Modèle
          <select
            aria-label="Modèle étudié"
            value={model}
            onChange={(e) => setModel(e.target.value as Model)}
          >
            {modelKeys.map((k) => (
              <option value={k} key={k}>
                {modelLabels[k]}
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
      <div className="wmThreshold">
        <label htmlFor="wm-level">
          <SlidersHorizontal size={16} />
          Seuil d’alerte <strong>{threshold} %</strong>
        </label>
        <span>{data.thresholds[0]} %</span>
        <input
          type="range"
          id="wm-level"
          aria-label="Seuil d’alerte"
          value={threshold}
          aria-valuetext={threshold + " %"}
          min={data.thresholds[0]}
          max={data.thresholds.at(-1)}
          step={5}
          onChange={(e) => setThreshold(Number(e.target.value))}
        />
        <span>{data.thresholds.at(-1)} %</span>
        <button onClick={() => setThreshold(50)} disabled={threshold === 50}>
          Revenir à 50 %
        </button>
      </div>
      <div className="fdWorkspace fdBody dtBody">
        <div className="fdViewer">
          <Timeline
            {...{ site, row, issue, panel, model, threshold, setMonth }}
          />
          {panel === "satellite" && !site.vineyard && (
            <div className="dtMissing">
              Ce département n’a pas de site viticole pilote.{" "}
              <button onClick={() => setPanel("weather")}>
                Voir la météo seule
              </button>
            </div>
          )}
          <Effects forecast={issue[panel]} {...{ model, issue }} />
        </div>
        <div className="fdResults">
          <Scores
            {...{
              data,
              issue,
              row,
              panel,
              model,
              threshold,
              setThreshold,
              setModel,
              filters,
              adjust,
            }}
          />
        </div>
      </div>
    </>
  );
}

export function WineModels(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-models")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace wcWorkspace wmWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des seuils d’alerte…
        </div>
      )}
    </div>
  );
}
