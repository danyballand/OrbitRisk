import { useEffect, useId, useState } from "react";
import { ArrowUpRight, Download, Info, Satellite } from "lucide-react";
import { type Crop, crops, number, place } from "./harvestData";
import type { Selection } from "./trainingData";
import { dateLabel } from "./worldData";
import {
  archive,
  methods,
  parcelImage,
  scenes,
  type Comparison,
  type Data,
  type Scene,
  type Site,
} from "./cropSceneData";
import "./cropScenes.css";

const parcelCrops: Record<Crop, string> = {
  ...crops,
  wine: "Vigne",
  maize: "Maïs (grain et ensilage)",
  potato: "Pomme de terre",
};
const fixed = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
}).format;
const ndvi = (v: number | null) => (v == null ? "—" : fixed(v));
const stamp = (s: Scene) => (s.date ? dateLabel(s.date) : "Mai " + s.year);

function Raster({
  token,
  crop,
  site,
  scene,
}: {
  token: string;
  crop: Crop;
  site: Site;
  scene: Scene;
}) {
  const [url, setUrl] = useState("");
  const [error, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (!scene.date) return;
    const controller = new AbortController();
    let src = "";
    setUrl("");
    fail(false);
    parcelImage(token, crop, site.department, scene.year, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        src = URL.createObjectURL(blob);
        setUrl(src);
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      });
    return () => {
      controller.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [token, crop, site.department, scene, attempt]);
  if (!scene.date) return <span>Aucune image en mai {scene.year}.</span>;
  if (error)
    return (
      <div role="alert">
        Image indisponible.{" "}
        <button onClick={() => retry(attempt + 1)}>Réessayer</button>
      </div>
    );
  if (!url) return <span role="status">Chargement de l’image…</span>;
  return (
    <img
      alt={"NDVI Sentinel-2 · " + site.name + " · " + stamp(scene)}
      src={url}
      onError={() => fail(true)}
    />
  );
}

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
  const colors = data.legend;
  const low = colors[0]?.value;
  const high = colors.at(-1)?.value;
  const stops = colors.map(
    (s) =>
      s.color +
      " " +
      (100 * (s.value - low)) / ((high ?? low) - low || 1) +
      "%",
  );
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
          <Raster token={token} crop={data.crop} site={site} scene={scene} />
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
      <div className="csLegend">
        <b>NDVI</b>
        {colors.length > 1 && (
          <>
            <span>{number(low)}</span>
            <i
              style={{
                background: "linear-gradient(90deg, " + stops.join(",") + ")",
              }}
            />
            <span>{number(high ?? null)}</span>
          </>
        )}
        <span className="csInvalid">Invalide</span>
      </div>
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

type Props = Selection & {
  token: string;
  crop: Crop;
  changeCrop: (crop: Crop) => void;
};

function Study({
  data,
  token,
  changeCrop,
  code,
  select,
  picked,
  choose,
}: Props & { data: Data }) {
  const [masked, mask] = useState(true);
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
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
  async function save() {
    warn("");
    downloading(true);
    try {
      await archive(token, data);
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
          Culture
          <select
            aria-label="Culture"
            value={data.crop}
            onChange={(e) => changeCrop(e.target.value as Crop)}
          >
            {data.crops.map((c) => (
              <option key={c} value={c}>
                {parcelCrops[c]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Département · zone pilote
          <select
            aria-label="Département étudié"
            value={site.department}
            onChange={(e) => select(e.target.value)}
          >
            {data.sites.map((s) => (
              <option key={s.department} value={s.department}>
                {s.department} · {place(s.department)}
                {s.name !== place(s.department) && " · " + s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={scene.year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {site.scenes.map((s) => (
              <option key={s.year} value={s.year}>
                {s.year}
              </option>
            ))}
          </select>
        </label>
        <button
          className="atPrimary"
          onClick={save}
          disabled={busy}
          title="Toutes les zones de cette culture · GeoTIFF, CSV et sources"
        >
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {site.department !== code && (
        <p className="csNotice">
          Aucun site pilote pour cette culture dans le département {code}. La
          zone affichée est {site.name} ({site.department}).
        </p>
      )}
      {error && (
        <p className="csNotice" role="alert">
          {error}
        </p>
      )}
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

export function CropScenes(props: Props) {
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
