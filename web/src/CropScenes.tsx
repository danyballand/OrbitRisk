import { useEffect, useId, useState } from "react";
import { ArrowUpRight, Info, Satellite } from "lucide-react";
import { number, place } from "./harvestData";
import {
  PilotImage,
  PilotControls,
  PilotLegend,
  type PilotProps,
} from "./PilotControls";
import { dateLabel } from "./worldData";
import {
  methods,
  scenes,
  type Comparison,
  type Data,
  type Scene,
  type Site,
} from "./cropSceneData";

const fixed = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
}).format;
const ndvi = (v: number | null) => (v == null ? "—" : fixed(v));
const stamp = (s: Scene) => (s.date ? dateLabel(s.date) : "Mai " + s.year);

function Viewer({
  token,
  data,
  site,
  scene,
  masked,
  mask,
}: {
  token: string;
  data: Data;
  site: Site;
  scene: Scene;
  masked: boolean;
  mask: (v: boolean) => void;
}) {
  const cutout = useId();
  const parcels = [...scene.parcels].sort(
    (a, b) => b.pixels - a.pixels || b.total - a.total,
  );
  const [id, inspect] = useState(parcels[0]?.id);
  const active = parcels.find((p) => p.id === id);
  return (
    <section className="csViewer">
      <div className="atLine">
        <div>
          <h3>
            <Satellite />
            {stamp(scene)}
          </h3>
          <small>Sentinel-2 · 10 m par pixel</small>
        </div>
        <div
          className="atSwitch"
          role="group"
          aria-label="Affichage de l’image"
        >
          <button aria-pressed={!masked} onClick={() => mask(false)}>
            Zone entière
          </button>
          <button aria-pressed={masked} onClick={() => mask(true)}>
            Masque RPG
          </button>
        </div>
      </div>
      <div className="csStage">
        <div className="csImage">
          {scene.date ? (
            <PilotImage
              token={token}
              path={
                "atlas/parcel-image?" +
                new URLSearchParams({
                  crop: data.crop,
                  department: site.department,
                  year: String(scene.year),
                })
              }
              alt={"NDVI Sentinel-2 · " + site.name + " · " + stamp(scene)}
            />
          ) : (
            <span>Aucune image en mai {scene.year}.</span>
          )}
          {scene.date && (
            <svg viewBox="0 0 256 256" aria-hidden="true" className="csOverlay">
              {masked && parcels.length > 0 && (
                <>
                  <defs>
                    <mask id={cutout}>
                      <rect width="256" height="256" fill="white" />
                      {parcels.map((p) => (
                        <path
                          key={p.id}
                          d={p.path}
                          fill="black"
                          fillRule="evenodd"
                        />
                      ))}
                    </mask>
                  </defs>
                  <rect
                    width="256"
                    height="256"
                    fill="#091e35"
                    opacity=".66"
                    mask={"url(#" + cutout + ")"}
                  />
                </>
              )}
              {parcels.map((p) => (
                <path
                  key={p.id}
                  d={p.path}
                  fillRule="evenodd"
                  className="csField"
                  data-id={p.id}
                  data-masked={masked}
                  onClick={() => {
                    inspect(p.id);
                    mask(true);
                  }}
                >
                  <title>
                    {p.code} · {p.id} · NDVI {ndvi(p.ndvi)}
                  </title>
                </path>
              ))}
              {masked && active && (
                <path className="csMarked" d={active.path} fillRule="evenodd" />
              )}
            </svg>
          )}
          {scene.date && (
            <>
              <span className="csNorth">↑ N</span>
              <span className="csDistance">500 m</span>
            </>
          )}
        </div>
      </div>
      <PilotLegend index="ndvi" colors={data.legend} />
      {active ? (
        <div className="csInspect">
          <label>
            Code et parcelle RPG
            <select
              aria-label="Parcelle RPG"
              value={active.id}
              onChange={(e) => {
                inspect(e.target.value);
                mask(true);
              }}
            >
              {parcels.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} · {p.id}
                </option>
              ))}
            </select>
          </label>
          <div>
            <small>Pixels valides</small>
            <b>
              {number(active.pixels)} / {number(active.total)}
            </b>
          </div>
          <div>
            <small>NDVI</small>
            <b>{ndvi(active.ndvi)}</b>
          </div>
        </div>
      ) : (
        <p>Aucune parcelle de cette culture à inspecter en {scene.year}.</p>
      )}
      <div className="csLinks">
        <span>
          <b>{site.name}</b> · {number(site.lat, 4)}°, {number(site.lon, 4)}° ·
          2,56 km de côté
        </span>
        <a href={scene.rpg_url} target="_blank" rel="noreferrer">
          RPG {scene.year}
          <ArrowUpRight />
        </a>
        {scene.source_url && (
          <a
            href={scene.source_url}
            title={scene.scene_id ?? undefined}
            target="_blank"
            rel="noreferrer"
          >
            Scène STAC
            <ArrowUpRight />
          </a>
        )}
      </div>
      <div className="csCredit">
        Contient des données Copernicus Sentinel modifiées ({scene.year}) · RPG
        IGN / ASP
      </div>
    </section>
  );
}

function Trend({
  site,
  scene,
  choose,
}: {
  site: Site;
  scene: Scene;
  choose: (y: number) => void;
}) {
  const rows = [...site.scenes].sort((a, b) => a.year - b.year);
  const values = rows
    .flatMap((r) => [r.crop_ndvi, r.ndvi])
    .filter((v) => v != null);
  const top = Math.ceil(Math.max(0.1, ...values) * 10) / 10;
  const bottom = Math.floor(Math.min(top - 0.4, ...values) * 10) / 10;
  const y = (v: number) => ((top - v) * 100) / (top - bottom);
  function line(key: "crop_ndvi" | "ndvi") {
    let path = "";
    rows.forEach((s, i) => {
      const v = s[key];
      if (v == null) return;
      const join =
        rows[i - 1]?.[key] != null && rows[i - 1].year === s.year - 1;
      path += (join ? "L" : "M") + (100 * (i + 0.5)) / rows.length + " " + y(v);
    });
    return path;
  }
  const delta =
    scene.crop_ndvi != null && scene.ndvi != null
      ? scene.crop_ndvi - scene.ndvi
      : null;
  return (
    <section className="csTrend">
      <div className="atLine">
        <h3>Indice de végétation en mai</h3>
        <small>
          {scene.parcels.length} parcelle{scene.parcels.length > 1 ? "s" : ""} ·{" "}
          {scene.year}
        </small>
      </div>
      <div className="csValues">
        <div>
          <small>NDVI culture</small>
          <b>{ndvi(scene.crop_ndvi)}</b>
        </div>
        <div>
          <small>Zone entière</small>
          <b>{ndvi(scene.ndvi)}</b>
        </div>
        <div>
          <small>Écart</small>
          <b>
            {delta != null && delta > 0 ? "+" : ""}
            {ndvi(delta)}
          </b>
        </div>
      </div>
      <div
        className="csTimeline"
        role="group"
        aria-label="Évolution du NDVI en mai"
      >
        <div className="csAxis" aria-hidden="true">
          <span>{number(top)}</span>
          <span>{number((top + bottom) / 2)}</span>
          <span>{number(bottom)}</span>
        </div>
        <div className="csTrace">
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d={line("ndvi")} />
            <path d={line("crop_ndvi")} />
          </svg>
          {rows.map((s) => {
            const label =
              stamp(s) +
              " · Culture " +
              ndvi(s.crop_ndvi) +
              " · Zone " +
              ndvi(s.ndvi);
            return (
              <button
                key={s.year}
                title={label}
                aria-label={label}
                aria-pressed={s.year === scene.year}
                onClick={() => choose(s.year)}
              >
                {s.ndvi != null && (
                  <i className="csRaw" style={{ top: y(s.ndvi) + "%" }} />
                )}
                {s.crop_ndvi != null && (
                  <i className="csCrop" style={{ top: y(s.crop_ndvi) + "%" }} />
                )}
                <span>{s.year}</span>
              </button>
            );
          })}
        </div>
      </div>
      <p>
        {number(scene.pixels)} pixels valides sur {number(scene.total)} pour la
        culture
        {scene.clear_pct != null && (
          <> · {number(scene.clear_pct)} % de la zone exploitable</>
        )}
        .
      </p>
      {!scene.eligible && (
        <p className="csExcluded">
          {scene.reason || "Scène écartée de la comparaison."}
        </p>
      )}
    </section>
  );
}

function ComparisonTable({
  result,
  department,
  year,
}: {
  result: Comparison;
  department: string;
  year: number;
}) {
  const row = result.rows.find(
    (r) => r.department === department && r.year === year,
  );
  const best = Math.min(...Object.values(result.scores).map((s) => s.brier));
  const keys = Object.keys(methods) as (keyof typeof methods)[];
  const { tp, fp } = result.scores.crop;
  return (
    <section className="csTest">
      <div className="atLine">
        <h3>Risque de baisse du rendement ≥ 10 %</h3>
        <small>Au 1er juillet</small>
      </div>
      <p>
        {result.n} observations communes · {result.years.join(", ")}.
      </p>
      <p className="csDetection">
        Au seuil de 50 %, le modèle avec masque détecte{" "}
        <b>
          {tp} baisse{tp > 1 ? "s" : ""} sur {result.positives}
        </b>
        {fp === 0
          ? ", sans fausse alerte."
          : " avec " +
            fp +
            (fp === 1 ? " fausse alerte." : " fausses alertes.")}
      </p>
      <table>
        <thead>
          <tr>
            <th>Modèle</th>
            <th>
              Risque
              <br />
              {year}
            </th>
            <th>Brier ↓</th>
            <th title="Baisses détectées">VP</th>
            <th title="Fausses alertes">FP</th>
            <th title="Baisses manquées">FN</th>
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const score = result.scores[k];
            const risk = row?.[k === "department" ? "department_ndvi" : k];
            return (
              <tr key={k}>
                <td>{methods[k]}</td>
                <td>{risk == null ? "—" : number(100 * risk, 1) + " %"}</td>
                <td data-best={score.brier === best}>{fixed(score.brier)}</td>
                <td>{score.tp}</td>
                <td>{score.fp}</td>
                <td>{score.fn}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        <b>
          {place(department)} · {year}
        </b>{" "}
        {row
          ? row.actual
            ? "Baisse observée."
            : "Pas de baisse de 10 %."
          : "Hors de l’échantillon évalué."}
      </p>
      <p>
        Le risque porte sur le rendement départemental par rapport à la moyenne
        des cinq récoltes précédentes. Le score de Brier mesure l’erreur des
        probabilités sur tout l’échantillon. Plus il est bas, mieux c’est.
      </p>
      <p>VP, baisses détectées · FP, fausses alertes · FN, baisses manquées.</p>
    </section>
  );
}

function Analysis({
  data,
  site,
  scene,
  choose,
}: {
  data: Data;
  site: Site;
  scene: Scene;
  choose: (y: number) => void;
}) {
  return (
    <div className="csAnalysis">
      <Trend site={site} scene={scene} choose={choose} />
      <div className="csCaution">
        <Info />
        <span>
          <b>Analyse rétrospective.</b> Les déclarations de culture sont connues
          après coup. Leur disponibilité au 1er juillet reste incertaine, ce qui
          peut surestimer les performances du modèle.
        </span>
      </div>
      {data.backtest ? (
        <ComparisonTable
          result={data.backtest}
          department={site.department}
          year={scene.year}
        />
      ) : (
        <section>
          <h3>Comparaison des modèles indisponible</h3>
          <p>Ce test est limité au blé tendre et à la vigne.</p>
        </section>
      )}
      <section className="csMethod">
        <h3>Périmètre et limites</h3>
        {data.note && <p>{data.note}</p>}
        <p>
          Une seule zone pilote de 2,56 km de côté par département. L’indice
          NDVI indique la vigueur de la végétation à la date de prise de vue.
          Les parcelles et les dates peuvent changer d’une année à l’autre.
        </p>
        <p>
          Le registre parcellaire graphique (RPG) identifie les cultures
          déclarées. Les contours affichés excluent les 10 m en bordure des
          parcelles pour limiter les pixels mixtes. Les identifiants sont
          propres à chaque campagne.
        </p>
        <p>
          Il faut au moins 100 pixels valides de culture (1 ha) et 70 % de
          pixels exploitables sur la culture comme sur la zone entière.
        </p>
        {data.backtest && (
          <p>
            Chaque forêt aléatoire utilise la météo, seule ou complétée par un
            seul indice de mai. La méthode départementale reprend le NDVI MODIS
            de l’onglet Backtests. Les scores sont recalculés sur l’échantillon
            commun. MODIS couvre le mois entier et Sentinel-2 une seule date.
          </p>
        )}
      </section>
    </div>
  );
}

function Study({
  data,
  token,
  changeCrop,
  code,
  select,
  picked,
  choose,
}: PilotProps & { data: Data }) {
  const [masked, mask] = useState(true);
  const site =
    data.sites.find((s) => s.department === code) ??
    data.sites.find((s) =>
      s.scenes.some((r) => r.year === picked && r.eligible),
    ) ??
    data.sites[0];
  const scene =
    site?.scenes.find((s) => s.year === picked) ?? site?.scenes.at(-1);
  if (!site || !scene)
    return <p role="status">Aucune scène disponible pour cette culture.</p>;
  return (
    <>
      <PilotControls
        view="parcelles"
        token={token}
        data={data}
        changeCrop={changeCrop}
        select={select}
        choose={choose}
        choices={data.crops}
        code={code}
        sites={data.sites}
        site={site}
        years={site.scenes.map((s) => s.year)}
        year={scene.year}
      />
      <div className="csBody">
        <Viewer
          key={site.department + "-" + scene.year}
          token={token}
          data={data}
          site={site}
          scene={scene}
          masked={masked}
          mask={mask}
        />
        <Analysis data={data} site={site} scene={scene} choose={choose} />
      </div>
    </>
  );
}

export function CropScenes(props: PilotProps) {
  const { token, crop } = props;
  const [loaded, store] = useState<Data>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    scenes(token, crop, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt]);
  return (
    <div className="csWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : loaded?.crop === crop ? (
        <Study key={loaded.version} data={loaded} {...props} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des scènes Sentinel-2…
        </div>
      )}
    </div>
  );
}
