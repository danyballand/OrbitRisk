import { useId, useState } from "react";
import { Satellite, ZoomIn, ZoomOut } from "lucide-react";
import { number, type Crop } from "./harvestData";
import { PilotImage } from "./PilotControls";
import { dateLabel } from "./worldData";
import {
  lookup,
  keyOf,
  statuses,
  sign,
  type Parcel,
  type Season,
  type Parcels,
  type Status,
  type Props,
  type Offline,
} from "./observatoryData";

const names = {
  wine: "Vigne",
  wheat: "Blé tendre",
  maize: "Maïs",
  carrot: "Carotte",
  potato: "Pomme de terre",
};
const cropName = (c: Crop | null) => (c ? names[c] : "Indéterminée");
const examples: Partial<Record<Crop, [string, string]>> = {
  wine: ["34", "3846518"],
  wheat: ["28", "2973043"],
  maize: ["89", "9800892"],
};
const ndvi = (v: number | null) => number(v, 3);
const keys = Object.keys(statuses) as Status[];
type Site = Parcels["sites"][number];

function Picture({
  token,
  site,
  parcel,
  year,
  crop,
  offline,
  zoom,
  select,
}: {
  token: string;
  site: Site;
  parcel: Parcel;
  year: number;
  crop: Crop;
  offline?: Offline;
  zoom: boolean;
  select: (id: string) => void;
}) {
  const id = useId();
  // Both the image and the linework share the 256 by 256 source grid.
  const [bounds, store] = useState<DOMRect>();
  const src = offline?.images[site.department + "-" + year];
  const side = bounds
    ? Math.min(256, Math.max(28, bounds.width * 1.6, bounds.height * 1.6))
    : 256;
  const size = zoom ? side : 256;
  const offset = (v: number) => Math.min(256 - size, Math.max(0, v - size / 2));
  const left = bounds ? offset(bounds.x + bounds.width / 2) : 0;
  const top = bounds ? offset(bounds.y + bounds.height / 2) : 0;
  const alt = "NDVI Sentinel-2 · " + site.name + " · mai " + year;
  const path =
    "atlas/parcel-image?" +
    new URLSearchParams({
      department: site.department,
      crop,
      year: String(year),
    });
  return (
    <div className="obScene">
      <div
        style={{
          width: 25600 / size + "%",
          height: 25600 / size + "%",
          left: (-100 * left) / size + "%",
          top: (-100 * top) / size + "%",
        }}
      >
        {offline ? (
          <img src={src} alt={alt} />
        ) : (
          <PilotImage key={path} token={token} path={path} alt={alt} />
        )}
        <svg viewBox="0 0 256 256" aria-hidden="true">
          <defs>
            <mask id={id}>
              <rect width="256" height="256" fill="white" />
              <path d={parcel.path} fill="black" fillRule="evenodd" />
            </mask>
          </defs>
          <rect
            width="256"
            height="256"
            fill="#122036"
            fillOpacity=".24"
            mask={"url(#" + id + ")"}
          />
          {site.parcels.map((r) => (
            <path
              key={r.id}
              d={r.path}
              data-parcel={r.id}
              className="obField"
              onClick={() => select(r.id)}
              fillRule="evenodd"
              vectorEffect="non-scaling-stroke"
            >
              <title>
                Parcelle {r.id} · {r.code}
              </title>
            </path>
          ))}
          <path
            key={parcel.id}
            ref={(el) => {
              if (el && !bounds) store(el.getBBox());
            }}
            d={parcel.path}
            className="obOutline"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      </div>
    </div>
  );
}
function Trace({ season }: { season: Season }) {
  return (
    <figcaption>
      {dateLabel(season.date)}
      <b>{cropName(season.dominant)}</b>
      <span>{number(season.pixels, 0)} pixels clairs</span>
    </figcaption>
  );
}
export function ParcelChange({
  data,
  token,
  offline,
  controls,
  download,
  query,
  update,
}: Props<Parcels> & { token: string; offline?: Offline }) {
  const [zoom, setZoom] = useState(true);
  const { crop, sites, years } = data;
  const example = examples[crop];
  const site = lookup(
    sites,
    (s) => s.department,
    query.zone || example?.[0] || "",
  );
  const parcel = lookup(
    site.parcels,
    (r) => r.id,
    query.parcel || example?.[1] || "",
    site.parcels.reduce((a, b) => (a.total >= b.total ? a : b)),
  );
  const selected = lookup(
    parcel.seasons,
    (r) => r.year,
    query.year,
    parcel.seasons.at(-1)!,
  );
  const i = years.indexOf(selected.year);
  const prev = parcel.seasons[i - 1];
  const pair = prev ? [prev, selected] : [selected];
  const period = prev
    ? prev.year + " → " + selected.year
    : String(selected.year);
  const stats = data.annual[selected.year];
  const filter = keyOf([...keys, "all" as const], query.filter, "all");
  const changes = sites
    .flatMap((s) =>
      s.parcels.map((f) => ({ site: s, parcel: f, season: f.seasons[i] })),
    )
    .filter((r) => filter === "all" || r.season.status === filter)
    .sort(
      (a, b) =>
        keys.indexOf(a.season.status) - keys.indexOf(b.season.status) ||
        Math.abs(b.season.delta ?? 0) - Math.abs(a.season.delta ?? 0) ||
        b.parcel.total - a.parcel.total,
    );
  function select(id: string, department = site.department) {
    update({ zone: department, parcel: id });
  }
  function choose(year: number) {
    update({ year: String(year), filter: "all" });
  }
  const delta = selected.delta;
  return (
    <>
      <div className="obTools">
        {controls}
        <label>
          Site pilote
          <select
            value={site.department}
            onChange={(e) => update({ zone: e.target.value, parcel: "" })}
          >
            {sites.map((s) => (
              <option key={s.department} value={s.department}>
                {s.department} · {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Parcelle de 2025
          <select value={parcel.id} onChange={(e) => select(e.target.value)}>
            {site.parcels.map((f) => (
              <option key={f.id} value={f.id}>
                {f.id} · {number(f.total / 100)} ha suivis
              </option>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            value={selected.year}
            onChange={(e) => choose(Number(e.target.value))}
          >
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid">
        <div className="obCol">
          <article>
            <header>
              <h3>
                <Satellite />
                {site.name} · {period}
              </h3>
              <button aria-pressed={zoom} onClick={() => setZoom(!zoom)}>
                {zoom ? <ZoomOut /> : <ZoomIn />}
                {zoom ? "Zone entière" : "Centrer la parcelle"}
              </button>
            </header>
            <div className="obPictures">
              {pair.map((s) => (
                <figure key={s.year}>
                  <Picture
                    key={parcel.id + site.department}
                    year={s.year}
                    {...{ site, parcel, token, offline, crop, zoom, select }}
                  />
                  <Trace season={s} />
                </figure>
              ))}
            </div>
            <div className="obScale">
              NDVI <span>−1</span>
              <i
                style={{
                  background:
                    "linear-gradient(90deg," +
                    data.legend
                      .map((d) => d.color + " " + (d.value + 1) * 50 + "%")
                      .join(",") +
                    ")",
                }}
              />{" "}
              1 <b /> Invalide
            </div>
            <p>
              Sentinel-2 · 10 m par pixel. Le trait jaune suit le contour de
              2025 sur les images de mai. Sélectionne une autre parcelle en
              cliquant sur son contour.
            </p>
          </article>
          <article>
            <header>
              <h3>Végétation sur l’emprise fixe</h3>
              <span>NDVI annuel</span>
            </header>
            <div
              className="obTimeline"
              role="group"
              aria-label="Historique de la parcelle"
            >
              {parcel.seasons.map((s) => (
                <button
                  key={s.year}
                  aria-pressed={selected.year === s.year}
                  onClick={() => choose(s.year)}
                  title={cropName(s.dominant) + " · " + statuses[s.status]}
                >
                  <b>{s.year}</b>
                  <span>
                    {s.ndvi !== null && (
                      <i
                        style={{
                          height: 100 * Math.abs(s.ndvi) + "%",
                          background: s.ndvi < 0 ? "#ae4f32" : undefined,
                        }}
                      />
                    )}
                  </span>
                  {ndvi(s.ndvi)}
                </button>
              ))}
            </div>
            <p>
              Chaque année utilise tous les pixels clairs de l’emprise
              intérieure. La comparaison entre deux dates garde seulement les
              pixels cultivés et clairs aux deux dates.
            </p>
          </article>
        </div>
        <div className="obCol">
          <article>
            <header>
              <h3>{statuses[selected.status]}</h3>
              <span>
                RPG {parcel.code} · {parcel.id}
              </span>
            </header>
            {prev && (
              <div className="obMetrics">
                <div>
                  NDVI {prev.year}
                  <strong>{ndvi(selected.before)}</strong>
                </div>
                <div>
                  NDVI {selected.year}
                  <strong>{ndvi(selected.after)}</strong>
                </div>
                <div>
                  Variation<strong>{sign(delta, 3)}</strong>
                </div>
              </div>
            )}
            {selected.reason ? (
              <p className="obNote">{selected.reason}</p>
            ) : (
              <p>
                {selected.common} pixels communs sur {parcel.total} ·{" "}
                {number(selected.common / 100)} ha comparés. Les prises de vue
                diffèrent de {selected.day_gap} jours dans le mois de mai.
              </p>
            )}
            <p>
              En {selected.year}, {number(selected.share_pct, 1)} % de l’emprise
              intérieure de 2025 ({number(parcel.total / 100)} ha) porte la
              culture de référence. Une variation du NDVI ne suffit pas à
              identifier un dommage ou une baisse de rendement.
            </p>
            <details>
              <summary>Critères de détection</summary>
              <p>
                Le registre parcellaire graphique (RPG) doit montrer une même
                culture dominante sur au moins 70 % du masque à chaque date. Il
                faut au moins 25 pixels communs, 70 % de la surface et au plus
                dix jours d’écart dans le mois. L’écart de NDVI est signalé à
                partir de ±0,15.
              </p>
              <p>
                Deux cultures dominantes différentes signalent un changement de
                culture possible. Les cinq cultures suivies ne couvrent pas tous
                les usages. La sélection des contours en 2025 rend cette analyse
                rétrospective.
              </p>
            </details>
          </article>
          <article>
            <header>
              <h3>Détections · {period}</h3>
              <span>{sites.length} sites</span>
            </header>
            <div className="obMetrics">
              <div>
                Reculs<strong>{stats.drop}</strong>
              </div>
              <div>
                Hausses<strong>{stats.rise}</strong>
              </div>
              <div>
                Changements de culture<strong>{stats.rotation}</strong>
              </div>
            </div>
            <label>
              Filtrer les {stats.total} emprises
              <select
                value={filter}
                onChange={(e) => update({ filter: e.target.value })}
              >
                <option value="all">Toutes les emprises</option>
                {keys.map((k) => (
                  <option key={k} value={k}>
                    {statuses[k]} · {stats[k]}
                  </option>
                ))}
              </select>
            </label>
            <div className="obList obHits">
              {changes.map((r) => (
                <button
                  key={r.site.department + "-" + r.parcel.id}
                  aria-pressed={site === r.site && parcel === r.parcel}
                  onClick={() => select(r.parcel.id, r.site.department)}
                >
                  <span>
                    {r.site.name} · {r.parcel.id}
                  </span>
                  <b data-status={r.season.status}>
                    {r.season.delta == null
                      ? statuses[r.season.status]
                      : sign(r.season.delta, 3)}
                  </b>
                </button>
              ))}
              {!changes.length && (
                <p>Aucun résultat pour ce filtre en {selected.year}.</p>
              )}
            </div>
          </article>
        </div>
      </div>
    </>
  );
}
