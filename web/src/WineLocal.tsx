import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  ChartNoAxesCombined,
  Download,
  MapPin,
} from "lucide-react";
import { archive } from "./cropSceneData";
import { number, percent } from "./harvestData";
import { months, type Selection } from "./trainingData";
import { api, dateLabel } from "./worldData";
import { date, rate } from "./wineCalendarData";
import { points } from "./wineCalibrationData";
import {
  assessment,
  descriptions,
  indicators,
  labels,
  panels,
  ranked,
  reading,
  verdict,
  type Assessment,
  type Model,
  type Panel,
  type Report,
} from "./wineLocalData";
import "./wineLocal.css";

type Props = Selection & { token: string };
type StudySettings = {
  panel: Panel;
  model: Model;
  month: number;
  year: number;
};

function Estimate({ item, panel }: { item: Assessment; panel: Panel }) {
  const { site, season, risk, issue } = item;
  return (
    <div className="wlEstimate">
      <b>
        {site.code} · {site.name}
      </b>
      <strong>{rate(risk)}</strong>
      <div aria-hidden="true">
        {risk != null && <i style={{ width: risk * 100 + "%" }} />}
      </div>
      <span>
        Variation observée{" "}
        <b data-drop={season.actual === 1}>{percent(season.change_pct)}</b>
      </span>
      {issue[panel].reason && <p>{issue[panel].reason}</p>}
    </div>
  );
}

function Comparison({
  items,
  panel,
  month,
  year,
  km,
  model,
}: StudySettings & { items: Assessment[]; km: number | undefined }) {
  const result = items.length === 2 ? verdict(items[0], items[1]) : null;
  const last = months[month - 3];
  return (
    <div className="fdViewer">
      <div className="atLine fdHead">
        <h3>
          <MapPin />
          Risque de baisse · {date(month)} {year}
        </h3>
        {km != null && <span className="dtCutoff">{number(km, 1)} km</span>}
      </div>
      <p>
        Perte d’au moins 10 % du rendement viticole par hectare par rapport à la
        moyenne des cinq récoltes précédentes.
      </p>
      <div className="wlPair">
        {items.map((item) => (
          <Estimate key={item.site.code} {...{ item, panel }} />
        ))}
      </div>
      <div className="wlVerdict" role="status" data-result={result}>
        <b>{result ?? "Aucun voisin dans le rayon étudié"}</b>
        <span>
          {result && ranked(result)
            ? result === "Égalité"
              ? "Un demi-point pour cette paire."
              : "Seul le département " +
                (items[0].season.actual ? items[0] : items[1]).site.code +
                " a perdu au moins 10 % de rendement."
            : "Comparaison hors classement."}
        </span>
      </div>
      <div className="wlMeasures fdComparison">
        <h3>Mesures locales · {month === 5 ? "mars" : "mars à " + last}</h3>
        <p>
          Les écarts sous les mesures météo se rapportent à la médiane des mêmes
          mois à la même station sur les cinq années précédentes.
        </p>
        {panel === "extended" && (
          <p>
            Les écarts pour le sol et le NDVI se rapportent à la moyenne du mois
            de {last} sur les cinq années précédentes.
          </p>
        )}
        <table>
          <thead>
            <tr>
              <th>Mesure</th>
              {items.map(({ site }) => (
                <th key={site.code}>{site.name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {indicators(month, panel).map((item) => (
              <tr key={item.key}>
                <th scope="row">{item.label}</th>
                {items.map(({ issue, site }) => (
                  <td key={site.code}>
                    {reading(issue, item)}
                    {item.delta && (
                      <small>Écart {reading(issue, item, true)}</small>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Une valeur absente est indiquée par un tiret. Le gel correspond à une
          température inférieure à 0 °C.
        </p>
      </div>
      <details className="fdNotes">
        <summary>Stations, épisodes de gel et apprentissage</summary>
        {items.map(({ site, issue }) => {
          const forecast = issue[panel];
          return (
            <div key={site.code}>
              <p>
                <b>
                  {site.name} · {site.station_name}
                </b>
              </p>
              <p>
                Jours de gel ·{" "}
                {issue.frost_dates.map(dateLabel).join(", ") ||
                  (issue.x.frost_days === 0 ? "Aucun" : "Données manquantes")}
              </p>
              <p>
                Références météo · {issue.years.join(", ") || "Indisponibles"}
                {issue.available && (
                  <> · Dernière édition datée du {dateLabel(issue.available)}</>
                )}
              </p>
              {panel === "extended" && (
                <p>
                  Références MODIS ·{" "}
                  {issue.ndvi_years.join(", ") || "Indisponibles"}
                </p>
              )}
              {forecast.last_year != null && (
                <p>
                  {labels[model]} · {forecast.train_n} récoltes d’apprentissage
                  jusqu’en {forecast.last_year}, hors de la région étudiée.
                </p>
              )}
            </div>
          );
        })}
      </details>
      <a
        href={
          "?view=calibration&crop=wine&zone=" +
          items[0].site.code +
          "&year=" +
          year +
          "&month=" +
          month +
          "&model=calibrated"
        }
      >
        Voir la calibration pour {items[0].site.name} <ArrowUpRight />
      </a>
    </div>
  );
}

function Scores({
  data,
  year,
  month,
  panel,
  model,
  setModel,
  annual,
  setAnnual,
  choose,
}: StudySettings & {
  data: Report;
  setModel: (m: Model) => void;
  annual: boolean;
  setAnnual: (v: boolean) => void;
  choose: (year: number) => void;
}) {
  const index = data.horizons.indexOf(month);
  const stats = (annual ? data.annual[year] : data.summary)[panel][index];
  const score = stats.methods[model];
  return (
    <div className="fdResults">
      <section className="wlScore fdComparison">
        <div className="atLine fdHead">
          <h3>
            <ChartNoAxesCombined />
            Voisins à {data.radius_km} km ou moins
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
          France métropolitaine · {date(month)}. Une paire compte si les
          stations diffèrent et si un seul département subit une baisse d’au
          moins 10 % la même année.
        </p>
        <div className="wlMetric">
          <span>
            <b>{labels[model]}</b>
            <span>
              {stats.pairs} paires · {stats.departments} départements
            </span>
          </span>
          <strong>{rate(score.near_auc)}</strong>
        </div>
        {stats.pairs ? (
          <>
            <div className="wlOutcomes" aria-hidden="true">
              {[score.wins, score.ties, score.losses].map((n, i) => (
                <i key={i} style={{ width: (n / stats.pairs) * 100 + "%" }} />
              ))}
            </div>
            <div className="wlKey">
              <span>Corrects {score.wins}</span>
              <span>Égalités {score.ties}</span>
              <span>Inversés {score.losses}</span>
            </div>
            <p>
              Un classement correct vaut un point et une égalité un demi-point.
              Le hasard donne 50 % en moyenne.
            </p>
          </>
        ) : (
          <p>Aucune paire admissible à cette date.</p>
        )}
        <table>
          <thead>
            <tr>
              <th>Méthode</th>
              <th>Voisins</th>
              <th>Tous</th>
              <th>Brier</th>
            </tr>
          </thead>
          <tbody>
            {data.models[panel].map((m) => {
              const v = stats.methods[m];
              return (
                <tr key={m} data-selected={m === model}>
                  <th scope="row">
                    <button
                      onClick={() => setModel(m)}
                      aria-pressed={model === m}
                    >
                      {labels[m]}
                    </button>
                  </th>
                  <td>{rate(v.near_auc)}</td>
                  <td>{rate(v.within_year_auc)}</td>
                  <td>{number(v.brier, 4)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p>
          <b>{labels[model]}</b> · {descriptions[model]}{" "}
          {model !== "raw" && score.gain_vs_raw != null && (
            <>
              Écart par rapport au score de proximité de la météo brute{" "}
              <b>{points(score.gain_vs_raw)}</b>.
            </>
          )}
        </p>
        <p>
          « Tous » compare les départements de la même campagne sans limite de
          distance. Un score de Brier plus faible indique moins d’erreur sur les
          probabilités.
        </p>
      </section>
      <section className="wlTrend">
        <h3>Classement des voisins par campagne</h3>
        <p>
          Sélectionner une année pour revoir la paire à cette date. Le repère
          indique 50 %.
        </p>
        {data.years.map((y) => {
          const stats = data.annual[y][panel][index];
          const value = stats.methods[model].near_auc;
          return (
            <button key={y} onClick={() => choose(y)} aria-pressed={y === year}>
              <b>{y}</b>
              <span>{stats.pairs} paires</span>
              <i aria-hidden="true">
                {value != null && <span style={{ width: 100 * value + "%" }} />}
              </i>
              <b>{rate(value)}</b>
            </button>
          );
        })}
      </section>
      <section className="fdNotes">
        <b>Périmètre du bilan</b>
        <p>
          Sur {stats.total} cas, {stats.predicted} prévisions dont {stats.n}{" "}
          vérifiables et {stats.positives} baisses. Les modèles du volet sont
          ajustés et comparés sur les mêmes cas.
        </p>
        <p>
          {stats.same_station} paires opposées partagent une station et{" "}
          {stats.same_outcome} paires de stations distinctes ont la même issue.
          Elles sont exclues du classement de proximité.
        </p>
        <p>
          Le premier voisin comparable est proposé par défaut, d’après les
          résultats connus. Ce choix ne modifie aucune prévision. La distance
          relie les points de référence fixes du réseau. Chaque paire compte une
          fois par campagne. Un département peut participer à plusieurs paires.
        </p>
        <p>
          Les régressions logistiques excluent la région cible et utilisent les
          récoltes jusqu’en {year - 2} pour prévoir {year}. Les observations
          vont de mars à {months[month - 3]}. Au moins trois années de référence
          sont requises pour les écarts météo.
        </p>
        {panel === "extended" && (
          <p>
            TerraClimate estime l’eau du sol et NASA POWER la saturation
            racinaire. Le NDVI de MODIS couvre le département, toutes surfaces
            confondues. Ces signaux ne sont pas spécifiques aux vignes.
          </p>
        )}
        <p>
          Étude exploratoire. Les résultats ne prouvent aucun lien de causalité.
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
  const direct = params.get("view") === "voisins";
  const [month, setMonth] = useState(() =>
    direct
      ? (data.horizons.find((h) => h === Number(params.get("month"))) ?? 7)
      : 7,
  );
  const [annual, setAnnual] = useState(direct && params.get("annual") === "1");
  const [panel, setPanel] = useState<Panel>(
    direct && params.get("panel") === "extended" ? "extended" : "dated",
  );
  const [model, setModel] = useState<Model>(
    () =>
      (direct && data.models[panel].find((m) => m === params.get("model"))) ||
      (panel === "extended" ? "combined" : "local"),
  );
  const [neighbor, compare] = useState(direct ? params.get("neighbor") : null);
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const year = data.years.includes(picked) ? picked : data.years.at(-1)!;
  const settings = { year, month, panel, model };
  const item = assessment(site, year, month, panel, model);
  const neighbors = site.neighbors.map(({ code, km }) => {
    const other = assessment(
      data.sites.find((s) => s.code === code)!,
      year,
      month,
      panel,
      model,
    );
    return { code, km, other, valid: ranked(verdict(item, other)) };
  });
  const selected =
    neighbors.find((n) => n.code === neighbor) ??
    neighbors.find((n) => n.valid) ??
    neighbors[0];
  const path =
    "?" +
    new URLSearchParams({
      view: "voisins",
      crop: "wine",
      zone: site.code,
      year: String(year),
      month: String(month),
      panel,
      model,
      ...(selected ? { neighbor: selected.code } : {}),
      ...(annual ? { annual: "1" } : {}),
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  function pinNeighbor() {
    compare(selected?.code ?? null);
  }
  function changeYear(y: number) {
    pinNeighbor();
    choose(y);
  }
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "voisins");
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
            onChange={(e) => {
              select(e.target.value);
              compare(null);
            }}
          >
            {data.sites.map((s) => (
              <option key={s.code} value={s.code}>
                {s.code} · {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Voisin
          <select
            aria-label="Département voisin"
            disabled={!selected}
            value={selected?.code ?? ""}
            onChange={(e) => compare(e.target.value)}
          >
            {!selected && <option value="">Aucun voisin</option>}
            {neighbors.map((n) => (
              <option key={n.code} value={n.code}>
                {n.code} · {n.other.site.name} · {number(n.km, 1)} km
                {n.valid ? " · comparable" : ""}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={year}
            onChange={(e) => changeYear(Number(e.target.value))}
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
            onChange={(e) => {
              pinNeighbor();
              setMonth(Number(e.target.value));
            }}
          >
            {data.horizons.map((m) => (
              <option key={m} value={m}>
                {date(m)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Données
          <select
            aria-label="Données étudiées"
            value={panel}
            onChange={(e) => {
              pinNeighbor();
              const next = e.target.value as Panel;
              setPanel(next);
              setModel(next === "extended" ? "combined" : "local");
            }}
          >
            {Object.entries(panels).map(([v, name]) => (
              <option value={v} key={v}>
                {name}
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
      {year !== picked && (
        <p className="csNotice">
          La campagne {picked} est hors période. Affichage de {year}.
        </p>
      )}
      <div className="wlMethod">
        <label>
          Modèle
          <select
            aria-label="Modèle étudié"
            value={model}
            onChange={(e) => setModel(e.target.value as Model)}
          >
            {data.models[panel].map((m) => (
              <option key={m} value={m}>
                {labels[m]}
              </option>
            ))}
          </select>
        </label>
        {panel === "extended" ? (
          <span>
            <b>Essai rétrospectif.</b> La disponibilité des données du sol et de
            MODIS à la date simulée reste incertaine.
          </span>
        ) : (
          <span>
            Seules les éditions disponibles avant le {date(month)} {year} sont
            admises.
          </span>
        )}
      </div>
      <div className="fdWorkspace fdBody dtBody">
        <Comparison
          {...settings}
          items={selected ? [item, selected.other] : [item]}
          km={selected?.km}
        />
        <Scores
          {...settings}
          {...{ data, setModel, annual, setAnnual, choose: changeYear }}
        />
      </div>
    </>
  );
}

export function WineLocal(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    store(undefined);
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-local")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace wlWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des comparaisons locales…
        </div>
      )}
    </div>
  );
}
