import { useEffect, useState } from "react";
import { CalendarDays, CloudSun, Download, Satellite } from "lucide-react";
import { PilotImage, PilotLegend, PilotOutcome } from "./PilotControls";
import { archive } from "./cropSceneData";
import { number } from "./harvestData";
import { api, dateLabel } from "./worldData";
import { months, type Selection } from "./trainingData";
import type { Index } from "./fieldsData";
import {
  date,
  firstAlert,
  mainModel,
  models,
  rate,
  risk,
  verdict,
  type Campaign,
  type Imagery,
  type Issue,
  type Panel,
  type Report,
  type Site,
} from "./wineCalendarData";
import "./wineCalendar.css";

type Props = Selection & { token: string };
type Focus = {
  panel: Panel;
  issue: Issue;
  setMonth: (month: number) => void;
};
const observed = (horizon: number) =>
  horizon === 5 ? "mars" : "mars à " + months[horizon - 3];

function Timeline({
  site,
  row,
  issue,
  panel,
  setMonth,
}: Focus & { site: Site; row: Campaign }) {
  const forecast = issue[panel];
  return (
    <section className="wcTimeline">
      <div className="atLine fdHead">
        <h3>
          <CalendarDays /> {site.name} · {row.year}
        </h3>
        <span className="dtCutoff">{firstAlert(row, panel)}</span>
      </div>
      <p>
        Risque de perdre au moins 10 % de rendement viticole par rapport à la
        moyenne des cinq récoltes précédentes. Alerte dès 50 %.
      </p>
      <div
        className="wcDates"
        role="group"
        aria-label="Risque par date de prévision"
      >
        {row.issues.map((i) => {
          const p = risk(i, panel);
          const label = verdict(p, row.actual);
          return (
            <button
              key={i.horizon}
              onClick={() => setMonth(i.horizon)}
              aria-pressed={i.horizon === issue.horizon}
              data-alert={p != null && p >= 0.5}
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
      <div aria-live="polite">
        <b>
          Au {date(issue.horizon)} · mesures de {observed(issue.horizon)}
        </b>
        {forecast.probabilities ? (
          <p>
            Fréquence dans l’apprentissage{" "}
            {rate(forecast.probabilities.frequency)}
            {panel === "satellite" && (
              <> · météo seule {rate(forecast.probabilities.weather)}</>
            )}{" "}
            · {forecast.train_n} récoltes jusqu’en {forecast.last_year}.
          </p>
        ) : (
          <p className="dtReason">
            {forecast.reason ?? "Aucune prévision disponible."}
          </p>
        )}
      </div>
    </section>
  );
}

function Climate({ site, issue }: { site: Site; issue: Issue }) {
  const values = issue.features;
  const last = months[issue.horizon - 3];
  return (
    <section className="wcClimate">
      <div className="atLine fdHead">
        <h3>
          <CloudSun /> Météo de {observed(issue.horizon)}
        </h3>
      </div>
      <p>
        Station {site.station_name} à {number(site.distance_km, 1)} km du point
        de référence.
      </p>
      {values ? (
        <dl>
          <div>
            <dt>Moyenne de {last}</dt>
            <dd>{number(values.temp_c, 1)} °C</dd>
          </div>
          <div>
            <dt>Pluie cumulée</dt>
            <dd>{number(values.rain_mm, 1)} mm</dd>
          </div>
          <div>
            <dt>Sous 0 °C</dt>
            <dd>{values.frost_days} j</dd>
          </div>
          <div>
            <dt>25 °C ou plus</dt>
            <dd>{values.hot_days} j</dd>
          </div>
          <div>
            <dt>Série à 25 °C ou plus</dt>
            <dd>{values.hot_spell} j</dd>
          </div>
        </dl>
      ) : (
        <p className="dtReason">
          {issue.weather.reason ?? "Mesures météo insuffisantes."}
        </p>
      )}
    </section>
  );
}

function Growth({
  site,
  row,
  issue,
  images,
  token,
  data,
  index,
  setIndex,
}: {
  site: Site;
  row: Campaign;
  issue: Issue;
  images: Imagery;
  token: string;
  data: Report;
  index: Index;
  setIndex: (index: Index) => void;
}) {
  const illustrated = images.months.some((m) => m.shots > 0);
  return (
    <section className="wcGrowth">
      <div className="atLine fdHead">
        <h3>
          <Satellite /> Vignes déclarées en {images.mask_year}
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((k) => (
            <button
              key={k}
              onClick={() => setIndex(k)}
              aria-pressed={index === k}
            >
              {k.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <p>
        {number(images.parcels)} parcelles · {number(images.pixels * 0.04)} ha
        de cellules intérieures · {images.windows}{" "}
        {images.windows === 1 ? "carré" : "carrés"} de 2,56 km de côté. Seuil de
        25 cellules atteint dans {images.eligible_windows} sur {images.windows}.
      </p>
      <div className="wcGallery">
        {images.months.map((m) => {
          const path = [
            "wine-calendar/wine/image",
            site.code,
            row.year,
            issue.horizon,
            m.month,
            index + ".png",
          ].join("/");
          return (
            <figure key={m.month}>
              <figcaption>
                {months[m.month - 1]} <b>{number(m[index], 3)}</b>
              </figcaption>
              <div className="fdImage">
                {m.shots > 0 ? (
                  <PilotImage
                    token={token}
                    key={path}
                    path={path}
                    alt={
                      index.toUpperCase() +
                      " des vignes en " +
                      months[m.month - 1] +
                      " " +
                      row.year
                    }
                  />
                ) : (
                  "Aucune prise retenue"
                )}
              </div>
              {m.date && (
                <small>
                  {dateLabel(m.date)} ·{" "}
                  {m.position === 0 ? "centre" : "voisin " + m.position}
                </small>
              )}
              {m.shots > 0 && (
                <small>
                  {m.shots} {m.shots === 1 ? "prise" : "prises"} · {m.windows}{" "}
                  {m.windows === 1 ? "carré" : "carrés"}
                </small>
              )}
            </figure>
          );
        })}
      </div>
      {illustrated && (
        <PilotLegend index={index} colors={data.legends[index]} />
      )}
      <p>
        {index === "ndvi" ? "Végétation (NDVI)" : "Humidité (NDMI)"} · moyenne
        des prises retenues chaque mois.
        {illustrated &&
          " Chaque image montre le carré et la date qui comptent le plus de cellules exploitables."}{" "}
        Un mois sans mesure reste vide. Ces indices seuls ne permettent pas de
        dater les stades de croissance de la vigne.
      </p>
    </section>
  );
}

function Scores({ data, issue, panel, setMonth }: Focus & { data: Report }) {
  const [scope, setScope] = useState<"common" | "all">("common");
  const calendar = data.summary[panel];
  const current = calendar.find((s) => s.horizon === issue.horizon)!;
  const stats = current[scope];
  const method = mainModel(panel);
  const pending = current.all.methods[method]!.unverified_alerts;
  const fixed = data.fixed_training.find(
    (s) => s.horizon === issue.horizon,
  )!.common;
  return (
    <section className="wcScores dtSignals">
      <div className="atLine">
        <h3>
          {panel === "weather" ? "Réseau météo" : "Sites viticoles pilotes"} ·{" "}
          {data.years[0]}–{data.years.at(-1)}
        </h3>
      </div>
      <p>Combien de baisses repère-t-on au seuil de 50 % ?</p>
      <div className="atSwitch" role="group" aria-label="Récoltes du bilan">
        <button
          onClick={() => setScope("common")}
          aria-pressed={scope === "common"}
        >
          Mêmes récoltes
        </button>
        <button onClick={() => setScope("all")} aria-pressed={scope === "all"}>
          Toutes par date
        </button>
      </div>
      <table aria-label="Résultats aux quatre échéances">
        <thead>
          <tr>
            <th>Échéance</th>
            <th>Récoltes</th>
            <th>Brier</th>
            <th>Baisses repérées</th>
            <th>Fausses alertes</th>
          </tr>
        </thead>
        <tbody>
          {calendar.map((s) => {
            const cohort = s[scope];
            const m = cohort.methods[method]!;
            return (
              <tr key={s.horizon} data-focus={s.horizon === issue.horizon}>
                <th scope="row">
                  <button
                    onClick={() => setMonth(s.horizon)}
                    aria-pressed={s.horizon === issue.horizon}
                  >
                    {date(s.horizon)}
                  </button>
                </th>
                <td>{cohort.n}</td>
                <td>{number(m.brier, 4)}</td>
                <td>
                  {cohort.positives ? m.tp + " / " + cohort.positives : "—"}
                </td>
                <td>{cohort.n ? m.fp : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        {scope === "common"
          ? "Seules les récoltes vérifiables avec une prévision aux quatre dates sont comparées."
          : "Toutes les prévisions vérifiables de chaque date sont incluses. Les récoltes peuvent changer d’une ligne à l’autre."}
      </p>
      {scope === "common" && stats.n > 0 && (
        <p className="dtVerdict">
          Premières alertes au {date(issue.horizon)} · {current.first_tp}{" "}
          {current.first_tp === 1 ? "baisse détectée" : "baisses détectées"} et{" "}
          {current.first_fp}{" "}
          {current.first_fp === 1 ? "fausse alerte" : "fausses alertes"}.
        </p>
      )}
      <div className="wcCompare">
        <b>Erreur de probabilité au {date(issue.horizon)}</b>
        {stats.n ? (
          <>
            {Object.keys(models).map((k) => {
              const model = k as keyof typeof models;
              const measure = stats.methods[model];
              if (measure?.brier == null) return null;
              return (
                <div key={k} data-model={k} data-focus={model === method}>
                  <span>{models[model]}</span>
                  <i
                    aria-hidden="true"
                    style={{ width: 100 * measure.brier + "%" }}
                  />
                  <b>{number(measure.brier, 4)}</b>
                </div>
              );
            })}
            <p>
              Plus le score de Brier est proche de zéro, plus les probabilités
              sont précises. Les références sont recalculées sur les mêmes cas
              d’apprentissage.
            </p>
            {panel === "weather" && scope === "common" && (
              <p className="wcFixed">
                À titre de contrôle, en gardant les mêmes récoltes pour
                entraîner les quatre modèles météo, on obtient un Brier de{" "}
                <b>{number(fixed.methods.weather.brier, 4)}</b> au{" "}
                {date(issue.horizon)} et{" "}
                <b>
                  {fixed.methods.weather.tp} / {fixed.positives}
                </b>{" "}
                baisses repérées.
              </p>
            )}
          </>
        ) : (
          <p className="dtReason">
            Aucune récolte vérifiable dans cette sélection.
          </p>
        )}
      </div>
      <p>
        Sur {current.all.total} cas étudiés au {date(issue.horizon)},{" "}
        {current.all.predicted} prévisions dont {current.all.n} vérifiables.{" "}
        {pending > 0 && (
          <>
            {pending}{" "}
            {pending === 1
              ? "alerte reste invérifiable"
              : "alertes restent invérifiables"}
            .
          </>
        )}
      </p>
    </section>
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
  const direct = params.get("view") === "echeances";
  const [month, setMonth] = useState(direct ? Number(params.get("month")) : 7);
  const [index, setIndex] = useState<Index>(
    direct && params.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const row =
    site.seasons.find((s) => s.year === picked) ?? site.seasons.at(-1)!;
  const issue =
    row.issues.find((i) => i.horizon === month) ??
    row.issues.find((i) => i.horizon === 7)!;
  const [choice, change] = useState<Panel | null>(() => {
    const requested = params.get("panel");
    return direct && (requested === "weather" || requested === "satellite")
      ? requested
      : null;
  });
  const panel = choice ?? (site.vineyard ? "satellite" : "weather");
  const overlap = data.overlap.find(
    (r) => r.department === site.code && r.year === row.year,
  );
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const search = new URLSearchParams({
    view: "echeances",
    crop: "wine",
    zone: site.code,
    year: String(row.year),
    month: String(issue.horizon),
  });
  if (choice) search.set("panel", choice);
  if (panel === "satellite") search.set("index", index);
  const path = "?" + search;
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "echeances");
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
                      {s.vineyard ? " · " + s.anchor : ""}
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
          Modèle
          <select
            aria-label="Modèle étudié"
            value={panel}
            onChange={(e) => change(e.target.value as Panel)}
          >
            <option value="weather">Météo seule</option>
            <option value="satellite">Météo + vignes</option>
          </select>
        </label>
        <button className="atPrimary" onClick={save} disabled={busy}>
          <Download /> {busy ? "Préparation…" : "Télécharger ZIP"}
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
        <div className="fdViewer">
          <Timeline {...{ site, row, issue, panel, setMonth }} />
          {panel === "satellite" && (
            <>
              <p className="wcNotice">
                <b>Étude rétrospective.</b> Peu de récoltes sont vérifiables. La
                date de diffusion exacte des déclarations parcellaires reste
                inconnue.
              </p>
              {issue.imagery?.windows ? (
                <Growth
                  {...{ site, row, issue, token, data, index, setIndex }}
                  images={issue.imagery}
                />
              ) : (
                <div className="dtMissing">
                  Aucune série viticole pour cette campagne sur le site.{" "}
                  <button onClick={() => change("weather")}>
                    Voir la météo seule
                  </button>
                </div>
              )}
            </>
          )}
          <Climate {...{ site, issue }} />
        </div>
        <div className="fdResults">
          <Scores {...{ data, issue, panel, setMonth }} />
          <PilotOutcome site={site} crop="wine" season={row} choose={choose}>
            {panel === "satellite" && overlap && (
              <details className="wcOverlap fdNotes">
                <summary>
                  Les mêmes surfaces sont-elles encore déclarées ?
                </summary>
                <p>
                  Dans le carré central de {site.anchor}, quelle part des
                  cellules de vigne de chaque année de référence retrouve-t-on
                  dans les déclarations de {row.year} ?
                </p>
                <div className="dtProb">
                  <span>
                    Vignes de 2018 <b>{rate(overlap.fixed.precision)}</b>
                  </span>
                  <span>
                    Vignes de {row.year - 2}{" "}
                    <b>{rate(overlap.lagged.precision)}</b>
                  </span>
                </div>
                <p>
                  Les déclarations de {row.year} servent uniquement à ce
                  contrôle après récolte. Une différence de déclaration ne
                  prouve pas un arrachage.{" "}
                  <a
                    href={
                      "?view=vignes&crop=wine&zone=" +
                      site.code +
                      "&year=" +
                      row.year
                    }
                  >
                    Voir la carte dans Vignes
                  </a>
                </p>
              </details>
            )}
          </PilotOutcome>
          <section className="fdNotes">
            <details>
              <summary>Méthode et limites</summary>
              <p>
                Chaque prévision utilise les mesures depuis mars jusqu’à la fin
                du mois situé deux mois avant l’échéance. La température moyenne
                porte sur le dernier mois. Les précipitations, les jours de gel,
                les jours atteignant 25 °C et leur plus longue série couvrent
                toute la période.
              </p>
              <p>
                Les images Sentinel-2 suivent les vignes du registre parcellaire
                graphique de deux ans auparavant. Le modèle exige les indices du
                dernier mois. À partir de juin, il ajoute leurs moyennes sur les
                mois disponibles, de même poids. Quelques carrés et une station
                représentent imparfaitement un département.
              </p>
              <p>
                La région évaluée est exclue de l’apprentissage. Les récoltes
                utilisées pour l’entraînement remontent au moins à deux ans
                avant l’échéance. Une absence de prévision reste distincte d’une
                absence d’alerte. Ces simulations ne justifient pas de
                déclencher des alertes automatiques.
              </p>
            </details>
          </section>
        </div>
      </div>
    </>
  );
}

export function WineCalendar(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    store(undefined);
    api<Report>(props.token, "wine", ctrl.signal, {}, "wine-calendar")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace wcWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des échéances viticoles…
        </div>
      )}
    </div>
  );
}
