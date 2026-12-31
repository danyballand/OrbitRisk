import { useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  FileUp,
  MapPin,
  Pentagon,
  Undo2,
  X,
} from "lucide-react";
import type { Position } from "geojson";
import { AtlasMap } from "./AtlasMap";
import { type Area, number as n, polygon } from "./data";
import type { Study } from "./atlasData";
import presets from "./atlasAreas.json";
import "./atlasSetup.css";

type Props = {
  initial?: Area;
  previous?: Study;
  launch: (study: Study) => void;
  disabled: boolean;
};
const examples = presets as Area[];
const years = Array.from({ length: 45 }, (_, i) => 1981 + i);
const maxCoordinates = 10000;
const maxName = 80;
const extentLimit =
  "Limite de 6° par axe et de 23 000 mailles avant découpage.";

function measure(zone: Area) {
  const { type, coordinates } = zone.geometry;
  const polygons = type === "Polygon" ? [coordinates] : coordinates;
  let west = 180,
    east = -180,
    south = 90,
    north = -90,
    count = 0;
  if (!Array.isArray(polygons) || !polygons.length)
    throw Error("Contour vide.");
  for (const shape of polygons) {
    if (!Array.isArray(shape) || !shape.length) throw Error("Polygone vide.");
    for (const ring of shape) {
      if (!Array.isArray(ring) || ring.length < 4)
        throw Error(
          "Chaque anneau doit comporter au moins trois sommets et être fermé.",
        );
      count += ring.length;
      if (count > maxCoordinates)
        throw Error("Simplifie le contour à 10 000 coordonnées maximum.");
      for (const pt of ring) {
        if (
          !Array.isArray(pt) ||
          pt.length !== 2 ||
          !pt.every(Number.isFinite) ||
          Math.abs(pt[0]) > 180 ||
          Math.abs(pt[1]) > 90
        )
          throw Error(
            "Coordonnées WGS84 attendues en longitude et latitude, sans altitude.",
          );
        west = Math.min(west, pt[0]);
        east = Math.max(east, pt[0]);
        south = Math.min(south, pt[1]);
        north = Math.max(north, pt[1]);
      }
      const last = ring[ring.length - 1];
      if (ring[0][0] !== last[0] || ring[0][1] !== last[1])
        throw Error("Chaque anneau doit être fermé.");
    }
  }
  if (west === east || south === north)
    throw Error("La zone doit couvrir une surface.");
  if (south < -56.56 || north > 81.53)
    throw Error("Choisis une zone entre −56,56° et 81,53° de latitude.");
  const index = (v: number) => Number((v * 30).toFixed(10));
  const width = Math.ceil(index(east)) - Math.floor(index(west));
  const height = Math.ceil(index(north)) - Math.floor(index(south));
  if (!width || !height) throw Error("Surface trop petite pour être analysée.");
  if (
    east - west > 6 + 1e-10 ||
    north - south > 6 + 1e-10 ||
    width * height > 23000
  )
    throw Error("Zone trop étendue. " + extentLimit);
  return { width, height };
}

function record(obj: unknown): obj is Record<string, unknown> {
  return obj !== null && typeof obj === "object" && !Array.isArray(obj);
}
function parseZone(text: string) {
  const value: unknown = JSON.parse(text);
  const message =
    "Utilise un GeoJSON Polygon ou MultiPolygon, seul ou dans une Feature.";
  if (!record(value)) throw Error(message);
  const geom = value.type === "Feature" ? value.geometry : value;
  if (
    !record(geom) ||
    (geom.type !== "Polygon" && geom.type !== "MultiPolygon")
  )
    throw Error(message);
  for (const crs of [value.crs, geom.crs]) {
    if (crs == null) continue;
    if (
      !record(crs) ||
      !record(crs.properties) ||
      typeof crs.properties.name !== "string" ||
      !/(EPSG:(?:[^:]*:)?4326|:CRS84)$/i.test(crs.properties.name)
    )
      throw Error("Reprojette le fichier en WGS84 (EPSG 4326).");
  }
  const props = record(value.properties) ? value.properties : {};
  const zone: Area = {
    type: "Feature",
    properties: {},
    geometry: {
      type: geom.type,
      coordinates: geom.coordinates,
    } as Area["geometry"],
  };
  // Never send unchecked rings to the map, or copy unrelated attributes into an analysis.
  measure(zone);
  return {
    zone,
    name: typeof props.name === "string" ? props.name.trim() : "",
  };
}

export function AtlasSetup({ initial, previous, launch, disabled }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [study, set] = useState<Study>({
    zone: examples[0],
    name: examples[0].properties!.name,
    start: 1981,
    end: 2025,
    land: true,
    ...previous,
    site: previous?.site ?? true,
  });
  const [drawing, trace] = useState<Position[]>();
  const [error, warn] = useState("");
  const [reading, read] = useState(false);
  const { zone, name, start, end } = study;
  const busy = disabled || reading;
  const landStart = Math.max(start, 2017);
  const landEnd = Math.min(end, 2023);
  const overlap = landStart <= landEnd;
  const draft = drawing
    ? drawing.length >= 3
      ? polygon(drawing)
      : undefined
    : zone;
  let size,
    problem = "";
  if (draft) {
    try {
      size = measure(draft);
    } catch (e) {
      problem = e instanceof Error ? e.message : "Contour non valide.";
    }
  }
  function choose(area: Area, label: string) {
    set((s) => ({
      ...s,
      zone: area,
      name:
        label.replace(/\s+/g, " ").trim().slice(0, maxName) || "Zone importée",
    }));
    trace(undefined);
    warn("");
  }
  async function load(file: File) {
    read(true);
    warn("");
    try {
      if (file.size > 8_000_000)
        throw Error("Fichier trop volumineux. Exporte uniquement le contour.");
      const area = parseZone(await file.text());
      choose(area.zone, area.name || file.name.replace(/\.(geo)?json$/i, ""));
    } catch (e) {
      warn(
        e instanceof Error && !(e instanceof SyntaxError)
          ? e.message
          : "Le fichier ne contient pas de JSON lisible.",
      );
    } finally {
      read(false);
    }
  }
  return (
    <div className="atSetup">
      <div className="asTerritory">
        <h3>Territoire à étudier</h3>
        <div className="asTools" role="group" aria-label="Territoires exemples">
          {examples.map((area) => (
            <button
              type="button"
              key={area.properties!.code}
              disabled={busy || !!drawing}
              aria-pressed={
                !drawing && zone.properties?.code === area.properties!.code
              }
              onClick={() => choose(area, area.properties!.name)}
            >
              {area.properties!.name}
            </button>
          ))}
        </div>
        <div className="asMap">
          <AtlasMap
            zone={zone}
            drawing={drawing}
            add={(p) =>
              trace((current) =>
                current && current.length < maxCoordinates - 1
                  ? [...current, p]
                  : current,
              )
            }
            select={() => {}}
          />
        </div>
        {drawing ? (
          <div className="asTools">
            <button
              type="button"
              disabled={!drawing.length}
              onClick={() => trace(drawing.slice(0, -1))}
            >
              <Undo2 />
              Retirer un sommet
            </button>
            <button
              type="button"
              disabled={busy || !size}
              onClick={() => draft && choose(draft, "Zone dessinée")}
            >
              <Check />
              Valider le tracé
            </button>
            <button type="button" onClick={() => trace(undefined)}>
              <X />
              Annuler
            </button>
          </div>
        ) : (
          <div className="asTools">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                trace([]);
                warn("");
              }}
            >
              <Pentagon />
              Tracer une zone
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => input.current?.click()}
            >
              <FileUp />
              Importer un GeoJSON
            </button>
            <input
              ref={input}
              hidden
              type="file"
              aria-label="Contour GeoJSON"
              accept=".json,.geojson,application/geo+json,application/json"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void load(file);
              }}
            />
            {initial && (
              <button
                type="button"
                disabled={busy}
                onClick={() => choose(initial, "Zone sélectionnée")}
              >
                <MapPin />
                Zone sélectionnée
              </button>
            )}
          </div>
        )}
        {error && (
          <div role="alert" className="asError">
            {error}
            <button type="button" onClick={() => warn("")}>
              Garder la zone
            </button>
          </div>
        )}
        {problem && (
          <div role="alert" className="asError">
            {problem}
          </div>
        )}
        {drawing ? (
          <p aria-live="polite">
            {n(drawing.length)} / 9 999 sommets · Place au moins trois sommets
            sans croiser les côtés. Le contour se ferme automatiquement.
          </p>
        ) : (
          <p>
            Contours des exemples · Etalab 2025, simplifiés à 1 km. Pour un
            autre territoire, zoome sur la carte ou importe un polygone GeoJSON
            en WGS84.
          </p>
        )}
      </div>
      <div className="asParams">
        <h3>Observations</h3>
        <label>
          Nom de l’étude
          <input
            value={name}
            onChange={(event) => set({ ...study, name: event.target.value })}
            maxLength={maxName}
          />
        </label>
        <div className="asYears">
          <label>
            Première année
            <select
              value={start}
              onChange={(event) => {
                const y = Number(event.target.value);
                set({ ...study, start: y, end: Math.max(end, y + 1) });
              }}
            >
              {years.slice(0, -1).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label>
            Dernière année
            <select
              value={end}
              onChange={(event) => {
                const y = Number(event.target.value);
                set({ ...study, end: y, start: Math.min(start, y - 1) });
              }}
            >
              {years.slice(1).map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="asNotes">
          <strong>TerraClimate v1.1 · {end - start + 1} ans</strong>
          <p>Une maille de 1/30° mesure environ 3,7 km du nord au sud.</p>
          <div className="asSize" aria-live="polite">
            {size ? (
              <>
                <b>
                  {size.width} × {size.height}
                </b>
                <span>
                  {n(size.width * size.height)} mailles avant découpage
                </span>
              </>
            ) : (
              "Contour à préciser"
            )}
          </div>
          <small>{extentLimit}</small>
        </div>
        <div>
          <label className="asOption">
            <input
              type="checkbox"
              checked={overlap && study.land}
              disabled={!overlap}
              onChange={(e) => set({ ...study, land: e.target.checked })}
            />
            Occupation du sol
          </label>
          <p>
            {overlap ? (
              <>
                Sentinel-2 · {landStart}
                {landStart !== landEnd && `–${landEnd}`} · Surfaces cultivées,
                bâti et eau.
              </>
            ) : (
              "Disponible uniquement de 2017 à 2023."
            )}
          </p>
        </div>
        <div>
          <label className="asOption">
            <input
              type="checkbox"
              checked={study.site}
              aria-describedby="asSiteInfo"
              onChange={(e) => set({ ...study, site: e.target.checked })}
            />
            Sol, relief et soleil
          </label>
          <p id="asSiteInfo">
            <strong>Cartes fixes</strong> du pH et de la texture (SoilGrids), de
            l’altitude, de la pente et de l’exposition (Copernicus DEM GLO-90).
            <br />
            <strong>Rayonnement solaire mensuel</strong> (TerraClimate).
            Téléchargements supplémentaires.
          </p>
        </div>
        <button
          type="button"
          className="atPrimary"
          disabled={busy || !!drawing || !!error || !size || !name.trim()}
          onClick={() =>
            launch({ ...study, name: name.trim(), land: overlap && study.land })
          }
        >
          Lancer l’analyse <ArrowRight />
        </button>
        <small>
          Les fournisseurs reçoivent des requêtes couvrant l’emprise choisie.
          Les résultats restent sur cet ordinateur.
        </small>
      </div>
    </div>
  );
}
