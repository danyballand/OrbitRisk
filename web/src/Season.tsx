import { useEffect, useState } from "react";
import { ArrowUpRight, CloudRain, Info, Leaf, Satellite } from "lucide-react";
import { crops, number, place } from "./harvestData";
import { months } from "./trainingData";
import { api, dateLabel } from "./worldData";
import {
  PilotControls,
  PilotImage,
  PilotLegend,
  type PilotProps,
} from "./PilotControls";
import { Matrix, Profile } from "./SeasonCharts";
import {
  formatted,
  models,
  statuses,
  titleMonth,
  type Backtest,
  type Field,
  type Model,
  type Month,
  type Report,
  type Site,
} from "./seasonData";
import "./season.css";

function Reading({
  token,
  field,
  crop,
  site,
  year,
  m,
  legends,
}: {
  token: string;
  field: Field;
  crop: Report["crop"];
  site: Site;
  year: number;
  m: Month;
  legends: Report["legends"];
}) {
  const index = field === "ndvi" ? "ndvi" : "ndmi";
  const href =
    "?" +
    new URLSearchParams({
      view: "parcelles",
      crop,
      zone: site.code,
      year: String(year),
    });
  return (
    <section className="ssReading">
      <div className="atLine">
        <h3>
          {titleMonth(m.month)} {year} · {site.name}
        </h3>
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          title="Ouvrir Parcelles · une image de mai à 10 m"
        >
          Image de mai <ArrowUpRight />
        </a>
      </div>
      <div className="ssValues">
        <div>
          <span>
            <Leaf /> NDVI
          </span>
          <b>{formatted(m.ndvi)}</b>
          <small>Écart {formatted(m.ndvi_delta, true)}</small>
        </div>
        <div>
          <span>
            <Satellite /> NDMI
          </span>
          <b>{formatted(m.ndmi)}</b>
          <small>Écart {formatted(m.ndmi_delta, true)}</small>
        </div>
        <div>
          <span>
            <CloudRain /> Déficit
          </span>
          <b>{m.deficit_mm == null ? "—" : number(m.deficit_mm, 1) + " mm"}</b>
          <small>
            Écart{" "}
            {m.deficit_delta_mm == null
              ? "—"
              : (m.deficit_delta_mm > 0 ? "+" : "") +
                number(m.deficit_delta_mm, 1) +
                " mm"}
          </small>
        </div>
      </div>
      <p>
        Références du même mois depuis 2018 · {m.baseline_years} an
        {m.baseline_years > 1 ? "s" : ""} pour les indices,{" "}
        {m.deficit_baseline_years} pour le déficit départemental.
      </p>
      <div className="atLine ssShotHead">
        <b>Sentinel-2 · {index.toUpperCase()} à 20 m</b>
        <span>
          {m.count} acquisition{m.count > 1 ? "s retenues" : " retenue"} sur 2
        </span>
      </div>
      <div className="ssShots">
        {m.shots.map((s) => {
          const date = s.date
            ? dateLabel(s.date).replace(/ \d{4}$/, "")
            : (s.half === 1 ? "1ʳᵉ" : "2ᵉ") + " quinzaine";
          const path = [
            "season",
            crop,
            "image",
            site.code,
            year,
            m.month,
            s.half,
            index + ".png",
          ].join("/");
          return (
            <div key={s.half} data-status={s.status}>
              {s.scene_id && (
                <div className="ssPicture">
                  <PilotImage
                    key={path}
                    token={token}
                    path={path}
                    alt={
                      index.toUpperCase() +
                      " · " +
                      date +
                      " " +
                      year +
                      " · " +
                      site.name
                    }
                  />
                </div>
              )}
              <div className="ssShot">
                {s.url && s.date ? (
                  <a
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    title={s.scene_id ?? undefined}
                  >
                    {date}
                    <ArrowUpRight />
                  </a>
                ) : (
                  <b>{date}</b>
                )}
                <strong>{statuses[s.status]}</strong>
                <span
                  title={
                    number(s.valid_pixels) +
                    " pixels valides sur " +
                    number(s.pixels)
                  }
                >
                  {s.coverage_pct == null
                    ? "—"
                    : number(s.coverage_pct, 1) + " % valides"}
                </span>
                <span>NDVI {formatted(s.ndvi)}</span>
                <span>NDMI {formatted(s.ndmi)}</span>
              </div>
            </div>
          );
        })}
      </div>
      {m.shots.some((s) => s.scene_id) && (
        <PilotLegend colors={legends[index]} index={index} />
      )}
    </section>
  );
}

const keys = Object.keys(models) as Model[];

function Risk({
  result,
  code,
  year,
}: {
  result: Backtest | null;
  code: string;
  year: number;
}) {
  const [cutoff, pick] = useState(7);
  const h =
    result?.horizons.find((d) => d.month === cutoff) ?? result?.horizons[0];
  if (!result || !h)
    return (
      <section className="ssRisk">
        <h3>Simulation du risque indisponible</h3>
        <p>
          {result?.warning ||
            "Pas assez d’observations communes aux trois dates."}
        </p>
      </section>
    );
  const row = h.rows.find((r) => r.year === year && r.department === code);
  const fold = h.folds.find((f) => f.year === year && !f.error);
  const model = h.scores.trajectory;
  const contrast = h.comparisons.growth;
  const gain = h.scores.growth.brier - model.brier;
  return (
    <section className="ssRisk">
      <div className="atLine">
        <h3>Risque de baisse du rendement ≥ 10 %</h3>
        <span>
          {result.positives} baisse{result.positives > 1 ? "s" : ""} sur{" "}
          {result.n} cas
        </span>
      </div>
      <p>
        Score de Brier · Plus bas = mieux · Les quatre modèles utilisent la
        météo.
      </p>
      <table className="ssScores">
        <thead>
          <tr>
            <th>Simulation</th>
            {keys.map((k) => (
              <th key={k}>{models[k]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.horizons.map((r) => {
            const best = Math.min(...keys.map((k) => r.scores[k].brier));
            return (
              <tr
                key={r.month}
                data-current={h.month === r.month}
                onClick={() => pick(r.month)}
              >
                <td>
                  <button
                    aria-pressed={h.month === r.month}
                    onClick={() => pick(r.month)}
                  >
                    1er {months[r.month - 1]}
                  </button>
                </td>
                {keys.map((k) => (
                  <td key={k} data-best={best === r.scores[k].brier}>
                    {formatted(r.scores[k].brier)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
        {row && (
          <tfoot>
            <tr>
              <th>
                {code} · {year}
              </th>
              {keys.map((k) => (
                <td key={k}>{number(row[k] * 100, 1)} %</td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
      <p className="ssContrast">
        Avec le NDMI en plus de la série NDVI, le score de Brier
        {Math.abs(gain) < 0.0005
          ? " reste stable à trois décimales"
          : (gain > 0 ? " baisse" : " augmente") +
            " de " +
            formatted(Math.abs(gain))}
        . Le modèle à deux indices fait mieux sur{" "}
        <b>
          {contrast.years_better} campagne{contrast.years_better > 1 ? "s" : ""}{" "}
          sur {result.years.length}
        </b>
        .
      </p>
      <p className="ssOutcome">
        <b>
          {place(code)} · {year}
        </b>{" "}
        {row
          ? row.actual
            ? "Baisse observée."
            : "Pas de baisse de 10 %."
          : "Hors de l’échantillon évalué."}
        {row &&
          row.missing_months.length > 0 &&
          " Données partielles ou absentes en " +
            row.missing_months.map((m) => months[m - 1]).join(", ") +
            "."}
      </p>
      <p>
        Au 1er {months[h.month - 1]}, les modèles utilisent les observations
        jusqu’à fin {months[h.month - 3]}. Au seuil de 50 %, la série NDVI +
        NDMI détecte{" "}
        <b>
          {model.tp} baisse{model.tp > 1 ? "s" : ""} sur {result.positives}
        </b>{" "}
        avec {model.fp} fausse{model.fp > 1 ? "s" : ""} alerte
        {model.fp > 1 ? "s" : ""}.
      </p>
      <div className="ssWarning">
        <Info />
        <span>
          {fold && (
            <b>
              En {year}, le modèle a appris sur {fold.train_n} cas, dont{" "}
              {fold.train_positives} baisse{fold.train_positives > 1 ? "s" : ""}
              .{" "}
            </b>
          )}
          {result.warning}
        </span>
      </div>
      <details>
        <summary>Comment lire les simulations ?</summary>
        <p>
          Le risque concerne une baisse du rendement départemental d’au moins 10
          % par rapport à la moyenne des cinq récoltes précédentes. Les
          pourcentages donnent le risque simulé pour le département et l’année
          choisis. Les scores agrègent toutes les zones du test sur{" "}
          {result.years.join(", ")}.
        </p>
        <p>
          La fréquence historique sert de référence. Quatre régressions
          logistiques comparent la météo seule, la météo avec le NDVI du dernier
          mois admis, puis la météo avec la série NDVI depuis mars, seule ou
          complétée par le NDMI. Les récoltes d’apprentissage s’arrêtent deux
          ans avant chaque campagne testée.
        </p>
        {contrast.min_without_year != null && (
          <p>
            En retirant tour à tour une année, le gain de Brier lié au NDMI
            varie de {formatted(contrast.min_without_year, true)} à{" "}
            {formatted(contrast.max_without_year, true)}. Un gain positif
            indique une réduction de l’erreur.
          </p>
        )}
        <p>
          Un NDVI au moins en mars ou avril est nécessaire. Le modèle signale
          les valeurs absentes et les remplace par la médiane d’apprentissage
          pour le mois et l’indice concernés. Au 1er {months[h.month - 1]}, la
          météo complétée par les seuls indicateurs d’absence, sans les valeurs
          des indices, donne un score de Brier de{" "}
          {formatted(h.scores.availability.brier)}.
        </p>
      </details>
    </section>
  );
}

function Study({
  data,
  token,
  crop,
  code,
  picked,
  choose,
  select,
  changeCrop,
}: PilotProps & { data: Report }) {
  const [month, pick] = useState(5);
  const [field, change] = useState<Field>("ndvi");
  const [anomaly, toggle] = useState(true);
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const current =
    site?.seasons.find((s) => s.year === picked) ?? site?.seasons.at(-1);
  const m = current?.months.find((m) => m.month === month);
  if (!site || !current || !m)
    return (
      <p className="csNotice">
        Aucune campagne disponible pour cette sélection.
      </p>
    );
  const graph = { field, current, month, pick };
  return (
    <>
      <PilotControls
        view="saison"
        token={token}
        data={data}
        changeCrop={changeCrop}
        choose={choose}
        select={select}
        choices={["wheat", "wine"]}
        code={code}
        sites={data.sites.map((s) => ({ department: s.code, name: s.name }))}
        site={{ department: site.code, name: site.name }}
        years={site.seasons.map((s) => s.year)}
        year={current.year}
      />
      {crop !== data.crop && (
        <p className="csNotice">
          « {crops[crop]} » n’est pas encore suivi. Affichage du blé tendre.
        </p>
      )}
      <div className="ssBody" data-field={field}>
        <div className="ssLeft">
          <Profile {...graph} change={change} />
          <Matrix
            {...graph}
            seasons={site.seasons}
            choose={choose}
            anomaly={anomaly}
            toggle={toggle}
          />
          <section className="ssSource">
            <h3>Mesures et couverture</h3>
            <p>{data.note} Les zones pilotes mesurent 2,56 km de côté.</p>
            <p>
              Une tentative par quinzaine, sur les parcelles déclarées au
              registre parcellaire graphique (RPG). Chaque acquisition retenue
              couvre au moins 60 % des pixels de culture, avec au moins 25
              pixels valides de 20 m. Les prises de vue retenues ont le même
              poids dans la moyenne mensuelle. Les pixels clairs des
              acquisitions écartées restent visibles à titre indicatif.
            </p>
            <p>
              Le NDVI traduit la vigueur de la végétation et le NDMI renseigne
              sur l’humidité du couvert. Le déficit hydrique mensuel
              TerraClimate est départemental. L’image de mai dans Parcelles est
              une observation à 10 m dont la date peut différer.
            </p>
            <small>
              Contient des données Copernicus Sentinel modifiées (2018–2025) ·
              RPG IGN / ASP · TerraClimate.
            </small>
          </section>
        </div>
        <div className="ssRight">
          <Reading
            legends={data.legends}
            token={token}
            field={field}
            crop={data.crop}
            site={site}
            year={current.year}
            m={m}
          />
          <Risk result={data.backtest} code={site.code} year={current.year} />
        </div>
      </div>
    </>
  );
}

export function Season(props: PilotProps) {
  const crop = props.crop === "wine" ? "wine" : "wheat";
  const [loaded, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(props.token, crop, ctrl.signal, {}, "season")
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, crop, attempt]);
  return (
    <div className="csWorkspace ssWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : loaded?.crop === crop ? (
        <Study key={loaded.version} {...props} data={loaded} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des séries saisonnières…
        </div>
      )}
    </div>
  );
}
