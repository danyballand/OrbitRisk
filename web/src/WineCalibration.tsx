import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  CalendarDays,
  ChartNoAxesCombined,
  Download,
} from "lucide-react";
import { archive } from "./cropSceneData";
import { number, percent } from "./harvestData";
import type { Selection } from "./trainingData";
import { api, dateLabel } from "./worldData";
import { date, rate } from "./wineCalendarData";
import {
  labels,
  points,
  type Campaign,
  type Issue,
  type Model,
  type Report,
  type Site,
  type Stats,
} from "./wineCalibrationData";
import "./wineCalibration.css";

type Props = Selection & { token: string };

function Local({
  site,
  row,
  issue,
  setMonth,
}: {
  site: Site;
  row: Campaign;
  issue: Issue;
  setMonth: (month: number) => void;
}) {
  const { network, blended, calibrated } = issue;
  return (
    <div className="fdViewer">
      <div className="atLine fdHead">
        <h3>
          <CalendarDays />
          {site.name} · {row.year}
        </h3>
        <span className="dtCutoff">Météo seule</span>
      </div>
      <p>
        Risque de perdre au moins 10 % du rendement viticole par hectare par
        rapport à la moyenne des cinq récoltes précédentes.
      </p>
      <div className="clLegend">
        <span>Prévision brute</span>
        <span>Après calibration</span>
      </div>
      <div className="wcDates" role="group" aria-label="Échéance de prévision">
        {row.issues.map((i) => (
          <button
            key={i.horizon}
            onClick={() => setMonth(i.horizon)}
            aria-pressed={i === issue}
            aria-label={[
              date(i.horizon),
              i.raw == null ? "Sans prévision" : "Brute " + rate(i.raw),
              i.calibrated == null
                ? "Sans calibration"
                : "Corrigée " + rate(i.calibrated),
            ].join(" · ")}
          >
            {date(i.horizon)}
            <span className="wcGauge" aria-hidden="true">
              {i.raw != null && <i style={{ height: 100 * i.raw + "%" }} />}
              {i.calibrated != null && (
                <i style={{ height: 100 * i.calibrated + "%" }} />
              )}
            </span>
            <small>{rate(i.raw)}</small>
            <strong>{rate(i.calibrated)}</strong>
          </button>
        ))}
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
      <section className="clLocal">
        <h3>Quelle part du risque est locale ?</h3>
        {network != null && blended != null && calibrated != null ? (
          <>
            <div className="fdValues">
              <div>
                <span>Réseau hors région</span>
                <strong>{rate(network)}</strong>
              </div>
              <div>
                <span>Part locale retenue</span>
                <strong>{points(blended - network)}</strong>
              </div>
              <div>
                <span>Prévision mixte</span>
                <strong>{rate(blended)}</strong>
              </div>
            </div>
            <p>
              Au {date(issue.horizon)}, le réseau donne la moyenne des risques
              corrigés de {issue.network_n} départements hors de la région
              étudiée. L’écart du département avec ce repère est de{" "}
              <b>{points(calibrated - network)}</b>. La prévision mixte en
              retient <b>{rate(issue.weight)}</b>, d’après les campagnes
              passées.
            </p>
            <p className="clHistory">
              Calibration sur {issue.history_n} récoltes de{" "}
              {issue.history_years.join(", ")}.{" "}
              {issue.history_available && (
                <>
                  Dernières données disponibles le{" "}
                  {dateLabel(issue.history_available)}.
                </>
              )}
            </p>
          </>
        ) : (
          <p className="wcNotice">
            <b>
              {issue.raw == null
                ? "Sans prévision."
                : "Calibration indisponible."}
            </b>{" "}
            {issue.reason}
          </p>
        )}
        <a
          href={
            "?view=seuils&crop=wine&zone=" +
            site.code +
            "&year=" +
            row.year +
            "&month=" +
            issue.horizon +
            "&panel=weather&model=logit&threshold=50"
          }
        >
          Tester les seuils sur la prévision brute <ArrowUpRight />
        </a>
      </section>
      <details className="fdNotes">
        <summary>
          Données disponibles au {date(issue.horizon)} {row.year}
        </summary>
        <p>
          La prévision brute vient d’une régression logistique utilisant la
          météo de mars jusqu’à deux mois avant l’échéance. La fréquence
          historique correspond à la part des baisses dans son apprentissage
          {issue.frequency != null && <> ({rate(issue.frequency)})</>}.
        </p>
        <p>
          Pour corriger le risque, on utilise au moins 30 récoltes des deux
          classes sur deux campagnes ou plus, jusqu’en {row.year - 2}. Chaque
          résultat doit être connu avant la prévision.
        </p>
        <p>
          La région étudiée est exclue de l’apprentissage et de la calibration.
          Les prévisions des autres départements excluent aussi leur propre
          région. La correction décale le logarithme du rapport des chances
          {issue.offset != null && <> de {number(issue.offset, 3)}</>}. Le poids
          local minimise l’erreur de Brier passée, entre 0 et 100 %.
        </p>
      </details>
    </div>
  );
}

function Errors({
  methods,
  models,
}: Pick<Stats, "methods"> & Pick<Report, "models">) {
  const max = Math.max(0.001, ...models.map((m) => methods[m].brier ?? 0));
  return (
    <section className="clErrors">
      <h3>Où se situe l’erreur ?</h3>
      <div className="clLegend">
        <span>Niveau annuel</span>
        <span>Écarts locaux</span>
      </div>
      {models.map((m) => {
        const { level_error: level, local_error: local } = methods[m];
        return (
          <div className="clBreakdown" key={m}>
            <span>{labels[m]}</span>
            <div aria-hidden="true">
              <i style={{ width: ((level ?? 0) * 100) / max + "%" }} />
              <i style={{ width: ((local ?? 0) * 100) / max + "%" }} />
            </div>
            <b aria-label={"Niveau annuel " + number(level, 4)}>
              {number(level, 4)}
            </b>
            <b aria-label={"Écarts locaux " + number(local, 4)}>
              {number(local, 4)}
            </b>
          </div>
        );
      })}
      <p>
        Le score de Brier additionne l’erreur sur la part de baisses de chaque
        année et l’erreur sur les écarts des départements à leur moyenne
        annuelle.
      </p>
    </section>
  );
}

function Bins({ model, stats }: { model: Model; stats: Stats }) {
  const method = stats.methods[model];
  return (
    <section className="clBins fdComparison" id="clBins">
      <h3>Prévision et réalité · {labels[model]}</h3>
      <p className="clThreshold">
        Au seuil de 50 % pour cette échéance, la méthode aurait repéré{" "}
        <b>
          {method.tp_50 === 0
            ? "aucune baisse"
            : method.tp_50 + (method.tp_50 === 1 ? " baisse" : " baisses")}{" "}
          sur {stats.positives}
        </b>{" "}
        et déclenché{" "}
        <b>
          {method.fp_50 === 0
            ? "zéro fausse alerte"
            : method.fp_50 +
              (method.fp_50 === 1 ? " fausse alerte" : " fausses alertes")}
        </b>
        .
      </p>
      <p>
        Parmi les prévisions de chaque tranche, quelle part des récoltes a
        réellement baissé ?
      </p>
      <table>
        <thead>
          <tr>
            <th>Risque</th>
            <th>Cas</th>
            <th>Prévu</th>
            <th>Observé</th>
          </tr>
        </thead>
        <tbody>
          {method.bins.map((bin) => (
            <tr key={bin.low}>
              <th scope="row">
                {number(bin.low * 100)}–{number(bin.high * 100)} %
              </th>
              <td>{bin.n}</td>
              <td>{rate(bin.mean_probability)}</td>
              <td>{rate(bin.observed)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        La borne haute est exclue, sauf à 100 %. En donnant le même poids à
        chaque couple station et année, le score de Brier vaut{" "}
        {number(method.station_brier, 4)}.
      </p>
    </section>
  );
}

function Evaluation({
  data,
  stats,
  year,
  annual,
  setAnnual,
  model,
  setModel,
}: {
  data: Report;
  stats: Stats;
  year: number;
  annual: boolean;
  setAnnual: (annual: boolean) => void;
  model: Model;
  setModel: (model: Model) => void;
}) {
  const years = data.years.filter((y) =>
    data.annual[y].some((s) => s.horizon === stats.horizon && s.n),
  );
  return (
    <div className="fdResults">
      <section className="fdComparison clScores">
        <div className="atLine fdHead">
          <h3>
            <ChartNoAxesCombined />
            Bilan au {date(stats.horizon)}
          </h3>
          <select
            aria-label="Campagnes du bilan"
            value={annual ? "year" : "all"}
            onChange={(e) => setAnnual(e.target.value === "year")}
          >
            <option value="all">Toutes les campagnes</option>
            <option value="year">{year} uniquement</option>
          </select>
        </div>
        <p>
          France métropolitaine · {stats.issued} prévisions brutes sur{" "}
          {stats.total} cas, dont {stats.predicted} corrigées.
        </p>
        {stats.n ? (
          <>
            <p className="clObserved">
              <b>
                {stats.positives} baisses sur {stats.n} récoltes
              </b>
              <strong>{rate(stats.observed)}</strong>
            </p>
            <p>
              Mêmes récoltes vérifiables en {annual ? year : years.join(" et ")}
              . Choisir une méthode pour consulter ses tranches de risque.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Méthode</th>
                  <th>Prévu</th>
                  <th>Biais</th>
                  <th>Brier</th>
                  <th>AUC</th>
                </tr>
              </thead>
              <tbody>
                {data.models.map((m) => {
                  const value = stats.methods[m];
                  return (
                    <tr key={m} data-selected={model === m}>
                      <th scope="row">
                        <button
                          aria-pressed={model === m}
                          aria-controls="clBins"
                          onClick={() => {
                            setModel(m);
                            document
                              .getElementById("clBins")
                              ?.scrollIntoView({ block: "nearest" });
                          }}
                        >
                          {labels[m]}
                        </button>
                      </th>
                      <td>{rate(value.mean_probability)}</td>
                      <td>{points(value.bias)}</td>
                      <td>{number(value.brier, 4)}</td>
                      <td>{number(value.within_year_auc, 3)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <p>
              Un biais positif indique une surestimation. Un Brier proche de
              zéro est préférable. L’AUC compare les départements d’une même
              année. Le hasard donne 0,5 en moyenne.
            </p>
          </>
        ) : (
          <p className="wcNotice">
            Aucune récolte vérifiable avec une prévision corrigée à cette date.
            Choisir une autre campagne ou une autre échéance.
          </p>
        )}
      </section>
      {stats.n > 0 && (
        <>
          <Errors methods={stats.methods} models={data.models} />
          <Bins model={model} stats={stats} />
        </>
      )}
      <section className="fdNotes">
        <b>Étude rétrospective sur un historique court</b>
        <p>
          Le réseau couvre les départements disposant de prévisions et varie
          selon la région exclue. Les résultats portent sur des départements,
          sans pondération par la surface viticole. Plusieurs partagent une
          station météo. Aucun seuil d’alerte n’est validé.
        </p>
      </section>
    </div>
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
  const direct = params.get("view") === "calibration";
  const [month, setMonth] = useState(() =>
    direct
      ? (data.horizons.find((h) => h === Number(params.get("month"))) ?? 7)
      : 7,
  );
  const [annual, setAnnual] = useState(direct && params.get("annual") === "1");
  const [model, setModel] = useState<Model>(() =>
    direct
      ? (data.models.find((m) => m === params.get("model")) ?? "calibrated")
      : "calibrated",
  );
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const row =
    site.seasons.find((s) => s.year === picked) ?? site.seasons.at(-1)!;
  const issue = row.issues.find((i) => i.horizon === month)!;
  const stats = (annual ? data.annual[row.year] : data.summary).find(
    (s) => s.horizon === month,
  )!;
  const path =
    "?" +
    new URLSearchParams({
      view: "calibration",
      crop: "wine",
      zone: site.code,
      year: String(row.year),
      month: String(month),
      model,
      ...(annual ? { annual: "1" } : {}),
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
      await archive(token, data, "calibration");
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
            {data.sites.map((s) => (
              <option key={s.code} value={s.code}>
                {s.code} · {s.name}
              </option>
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
          Prévision au
          <select
            aria-label="Échéance étudiée"
            value={month}
            onChange={(e) => setMonth(Number(e.target.value))}
          >
            {data.horizons.map((m) => (
              <option key={m} value={m}>
                {date(m)}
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
      <div className="fdWorkspace fdBody dtBody">
        <Local {...{ site, row, issue, setMonth }} />
        <Evaluation
          {...{
            data,
            stats,
            year: row.year,
            annual,
            setAnnual,
            model,
            setModel,
          }}
        />
      </div>
    </>
  );
}

export function WineCalibration(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-calibration")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace wcWorkspace clWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des probabilités corrigées…
        </div>
      )}
    </div>
  );
}
