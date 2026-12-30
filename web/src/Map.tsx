import { Overlays } from "./Overlays";
import type { Dataset } from "./Catalog";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { setWorkerUrl } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import {
  Map as GLMap,
  ScaleControl,
  type GeoJSONSource,
  type FilterSpecification,
  type MapMouseEvent,
  type StyleSpecification,
} from "maplibre-gl";
import type { FeatureCollection, Position } from "geojson";
import {
  Plus,
  Minus,
  LocateFixed,
  Layers,
  Check,
  Undo2,
  X,
  Scan,
  Pentagon,
} from "lucide-react";
import {
  api,
  centerOf,
  dates,
  empty,
  number,
  polygon,
  type Area,
  type Change,
  type City,
  type Layer,
  type Mode,
  type Report,
  type Selection,
} from "./data";
import "maplibre-gl/dist/maplibre-gl.css";

setWorkerUrl(workerUrl);
const tiles = (layer: string, format: string) =>
  "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=" +
  layer +
  "&STYLE=normal&TILEMATRIXSET=PM&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&FORMAT=image/" +
  format;
export const base: StyleSpecification = {
  version: 8,
  sources: {
    plan: {
      type: "raster",
      tiles: [tiles("GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "png")],
      tileSize: 256,
      maxzoom: 19,
    },
    photo: {
      type: "raster",
      tiles: [tiles("ORTHOIMAGERY.ORTHOPHOTOS", "jpeg")],
      tileSize: 256,
      maxzoom: 19,
    },
  },
  layers: [
    {
      id: "background",
      type: "background",
      paint: { "background-color": "#edf0e9" },
    },
    {
      id: "plan",
      type: "raster",
      source: "plan",
      paint: { "raster-saturation": -0.53, "raster-opacity": 0.82 },
    },
    {
      id: "photo",
      type: "raster",
      source: "photo",
      layout: { visibility: "none" },
    },
  ],
};
const colors = { gain: "#00a77b", loss: "#f0574b", excluded: "#777d91" };
function hatch(m: GLMap, id: string, color: string, reverse: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 10;
  const c = canvas.getContext("2d")!;
  c.fillStyle = color;
  c.globalAlpha = 0.68;
  c.fillRect(0, 0, 10, 10);
  c.globalAlpha = 1;
  c.strokeStyle = color;
  c.lineWidth = 3;
  if (reverse) {
    c.translate(10, 0);
    c.scale(-1, 1);
  }
  for (let i = -1; i < 2; i++) {
    c.beginPath();
    c.moveTo(i * 10, 10);
    c.lineTo(i * 10 + 10, 0);
    c.stroke();
  }
  m.addImage(id, c.getImageData(0, 0, 10, 10));
}
function init(m: GLMap) {
  for (const id of ["features", "changes", "selection", "draw", "focus"]) {
    m.addSource(id, {
      type: "geojson",
      data: empty,
      tolerance: 0.1,
      maxzoom: 20,
    });
  }
  m.addLayer({
    id: "objects",
    type: "fill",
    source: "features",
    paint: { "fill-color": "#6d8190", "fill-opacity": 0.37 },
  });
  m.addLayer({
    id: "outlines",
    type: "line",
    source: "features",
    paint: {
      "line-color": "#687783",
      "line-opacity": 0.65,
      "line-width": 0.85,
    },
  });
  for (const kind of ["gain", "loss", "excluded"] as const) {
    hatch(m, kind, colors[kind], kind === "loss");
    const filter: FilterSpecification = ["==", ["get", "kind"], kind];
    m.addLayer({
      id: kind,
      type: "fill",
      source: "changes",
      filter,
      paint: { "fill-pattern": kind },
    });
    m.addLayer({
      id: kind + "-edge",
      type: "line",
      source: "changes",
      filter,
      paint: { "line-color": colors[kind], "line-width": 1.7 },
    });
  }
  for (const source of ["selection", "draw", "focus"]) {
    m.addLayer({
      id: source + "-fill",
      source,
      type: "fill",
      filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": "#2856ff", "fill-opacity": 0.09 },
    });
    m.addLayer({
      id: source + "-line",
      source,
      type: "line",
      filter: ["!=", ["geometry-type"], "Point"],
      paint: {
        "line-color": source === "focus" ? "#10295a" : "#305bf5",
        "line-width": 3,
        ...(source === "draw" ? { "line-dasharray": [2, 1] } : {}),
      },
    });
  }
  m.addLayer({
    id: "points",
    type: "circle",
    source: "draw",
    filter: ["==", ["geometry-type"], "Point"],
    paint: {
      "circle-radius": 5,
      "circle-color": "white",
      "circle-stroke-width": 2,
      "circle-stroke-color": "#305bf5",
    },
  });
  m.addControl(new ScaleControl({ maxWidth: 85 }), "bottom-left");
}
type Props = {
  overlays: Dataset[];
  toggle: (d: Dataset) => void;
  basemap: "plan" | "photo" | "none";
  setBase: (b: "plan" | "photo" | "none") => void;
  city: City;
  layer: Layer;
  mode: Mode;
  setMode: (m: Mode) => void;
  range: number[];
  token: string;
  selection: Selection | null;
  select: (s: Selection | null) => void;
  data?: Report;
  focus: Change | null;
  inspect: (f: Change | null) => void;
  show: { gain: boolean; loss: boolean };
  drawing: boolean;
  setDrawing: (v: boolean) => void;
};
export function MapView(props: Props) {
  const {
    city,
    layer,
    mode,
    range,
    token,
    selection,
    select,
    data,
    focus,
    inspect,
    show,
    drawing,
    setDrawing,
  } = props;
  const host = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<GLMap>();
  const [move, setMove] = useState(0);
  const [points, setPoints] = useState<Position[]>([]);
  const { basemap, setBase } = props;
  const [layers, setLayers] = useState(false);
  const [message, setMessage] = useState("");
  const [fatal, setFatal] = useState(false);
  const [offline, setOffline] = useState(false);
  const [start, end] = range;
  const edition = dates[mode === "before" ? start : end];
  useEffect(() => {
    let m: GLMap;
    try {
      m = new GLMap({
        container: host.current!,
        style: base,
        center: city.center,
        zoom: city.zoom,
        minZoom: 3,
        maxZoom: 20,
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        fadeDuration: 0,
      });
    } catch {
      setFatal(true);
      return;
    }
    m.touchZoomRotate.disableRotation();
    m.on("load", () => {
      init(m);
      setMap(m);
    });
    m.on("error", (e) => {
      if ("sourceId" in e && ["plan", "photo"].includes(String(e.sourceId)))
        setOffline(true);
    });
    m.on("moveend", () => setMove((i) => i + 1));
    const resize = new ResizeObserver(() => m.resize());
    resize.observe(host.current!);
    return () => {
      resize.disconnect();
      m.remove();
    };
  }, []);
  useEffect(() => {
    if (map) {
      map.jumpTo({ center: city.center, zoom: city.zoom });
      setMove((i) => i + 1);
    }
  }, [city, map]);
  useEffect(() => {
    if (!map) return;
    for (const name of ["plan", "photo"])
      map.setLayoutProperty(
        name,
        "visibility",
        name === basemap ? "visible" : "none",
      );
    setOffline(false);
  }, [map, basemap]);
  useEffect(() => {
    if (!map) return;
    const src = map.getSource<GeoJSONSource>("features")!;
    src.setData(empty);
    setMessage("");
    map.setPaintProperty(
      "objects",
      "fill-opacity",
      layer === "parcelles" ? 0.03 : basemap === "photo" ? 0.12 : 0.35,
    );
    map.setPaintProperty(
      "outlines",
      "line-color",
      basemap === "photo"
        ? "#ffffff"
        : layer === "parcelles"
          ? "#856846"
          : "#687783",
    );
    if (map.getZoom() < 13.8) {
      if (!props.overlays.length)
        setMessage("Zoomez pour sélectionner un objet.");
      return;
    }
    const controller = new AbortController();
    const b = map.getBounds();
    const params = new URLSearchParams({
      commune: city.code,
      edition,
      layer,
      west: String(b.getWest()),
      east: String(b.getEast()),
      north: String(b.getNorth()),
      south: String(b.getSouth()),
    });
    const timer = setTimeout(
      () =>
        api("features?" + params, token, controller.signal)
          .then((r) => r.json())
          .then((fc) => {
            if (!controller.signal.aborted) src.setData(fc);
          })
          .catch((e) => {
            if (!controller.signal.aborted) setMessage(e.message);
          }),
      130,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [map, move, city, layer, edition, token, basemap, props.overlays.length]);
  useEffect(() => {
    if (!map) return;
    map.getSource<GeoJSONSource>("changes")!.setData(
      data
        ? {
            type: "FeatureCollection",
            features: data.features.map((f, id) => ({ ...f, id })),
          }
        : empty,
    );
  }, [map, data]);
  useEffect(() => {
    if (!map) return;
    for (const kind of ["gain", "loss", "excluded"] as const)
      for (const id of [kind, kind + "-edge"])
        map.setLayoutProperty(
          id,
          "visibility",
          mode === "changes" && (kind === "excluded" || show[kind])
            ? "visible"
            : "none",
        );
  }, [map, mode, show]);
  useEffect(() => {
    map
      ?.getSource<GeoJSONSource>("selection")
      ?.setData(selection?.area || empty);
  }, [map, selection]);
  useEffect(() => {
    if (!map) return;
    map.getSource<GeoJSONSource>("focus")!.setData(focus || empty);
    if (focus)
      map.easeTo({
        center: centerOf(focus),
        zoom: Math.max(map.getZoom(), 16),
        duration: 450,
      });
  }, [focus, map]);
  useEffect(() => {
    if (!drawing) setPoints([]);
    if (!map) return;
    map.getCanvas().style.cursor = drawing ? "crosshair" : "";
    if (drawing) map.doubleClickZoom.disable();
    else map.doubleClickZoom.enable();
  }, [map, drawing]);
  useEffect(() => {
    if (!map) return;
    const draw: FeatureCollection = {
      type: "FeatureCollection",
      features: points.map((coordinates) => ({
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates },
      })),
    };
    if (points.length >= 3) draw.features.push(polygon(points));
    else if (points.length === 2)
      draw.features.push({
        type: "Feature",
        properties: {},
        geometry: { type: "LineString", coordinates: points },
      });
    map.getSource<GeoJSONSource>("draw")!.setData(draw);
  }, [map, points]);
  const finish = () => {
    if (points.length >= 3) {
      select({
        area: polygon(points),
        label: "Zone dessinée",
        detail: "Périmètre fixe",
      });
      setDrawing(false);
    }
  };
  useEffect(() => {
    if (!map) return;
    const click = (e: MapMouseEvent) => {
      if (drawing) {
        if (
          points.length >= 3 &&
          map.project(points[0] as [number, number]).dist(e.point) < 12
        ) {
          finish();
          return;
        }
        const last = points.at(-1);
        if (!last || map.project(last as [number, number]).dist(e.point) > 3)
          setPoints([...points, [e.lngLat.lng, e.lngLat.lat]]);
        return;
      }
      if (
        map
          .queryRenderedFeatures(e.point)
          .some((f) => f.layer.id.startsWith("catalog-"))
      )
        return;
      const fs = map.queryRenderedFeatures(e.point, {
        layers: ["gain", "loss", "objects", "excluded"],
      });
      const change = fs.find((f) => f.layer.id !== "objects");
      if (change && data) {
        const found = data.features[Number(change.id)];
        if (found) {
          inspect(found);
          return;
        }
      }
      const object = fs.find((f) => f.layer.id === "objects");
      if (object) {
        const source = map.getSource<GeoJSONSource>("features")!;
        source.getData().then((fc) => {
          if (fc.type !== "FeatureCollection") return;
          const item = fc.features.find((f) => f.id === object.id) as
            Area | undefined;
          if (!item) return;
          const p = item.properties!;
          select({
            area: item,
            label:
              layer === "batiments"
                ? "Bâtiment n° " + p.ordinal
                : "Parcelle " + (p.source_id || p.ordinal),
            detail:
              edition.slice(0, 4) +
              " · " +
              number(p.area_m2, 1) +
              " m²" +
              (p.quality === "repaired" ? " · géométrie réparée" : ""),
          });
        });
      } else inspect(null);
    };
    const hover = (e: MapMouseEvent) => {
      if (!drawing)
        map.getCanvas().style.cursor = map.queryRenderedFeatures(e.point, {
          layers: ["objects", "gain", "loss"],
        }).length
          ? "pointer"
          : "";
    };
    const key = (e: KeyboardEvent) => {
      if (drawing && !(e.target instanceof HTMLButtonElement)) {
        if (e.key === "Escape") setDrawing(false);
        if (e.key === "Enter") finish();
      }
    };
    map.on("click", click);
    map.on("mousemove", hover);
    window.addEventListener("keydown", key);
    return () => {
      map.off("click", click);
      map.off("mousemove", hover);
      window.removeEventListener("keydown", key);
    };
  });
  return (
    <>
      <div
        className="map"
        ref={host}
        aria-label="Carte cadastrale interactive"
      />
      {map && props.overlays.length > 0 && (
        <Overlays
          map={map}
          move={move}
          layers={props.overlays}
          toggle={props.toggle}
          token={token}
          drawing={drawing}
        />
      )}
      {fatal && (
        <div className="notice">
          WebGL indisponible. Activez l’accélération graphique.
        </div>
      )}
      <div className="maphead">
        <div className="floating modes">
          {(["before", "changes", "after"] as const).map((m, i) => (
            <button
              key={m}
              className={m === mode ? "active" : ""}
              onClick={() => props.setMode(m)}
            >
              {
                [
                  dates[start].slice(0, 4),
                  "Changements",
                  dates[end].slice(0, 4),
                ][i]
              }
            </button>
          ))}
        </div>
        {!drawing ? (
          <button
            className="floating action"
            onClick={() => {
              inspect(null);
              setDrawing(true);
            }}
          >
            <Pentagon />
            Dessiner une zone
          </button>
        ) : (
          <div className="floating edit">
            <button
              title="Annuler le point"
              disabled={!points.length}
              onClick={() => setPoints(points.slice(0, -1))}
            >
              <Undo2 />
            </button>
            <button disabled={points.length < 3} onClick={finish}>
              <Check />
              Terminer
            </button>
            <button title="Quitter le dessin" onClick={() => setDrawing(false)}>
              <X />
            </button>
          </div>
        )}
      </div>
      {focus && (
        <div className="floating proof">
          <div>
            <i className={focus.properties.kind} />
            <b>
              {focus.properties.kind === "excluded"
                ? "Zone exclue"
                : focus.properties.kind === "gain"
                  ? "Surface apparue"
                  : "Surface disparue"}
            </b>
            <button title="Masquer le détail" onClick={() => inspect(null)}>
              <X />
            </button>
          </div>
          <strong>{number(focus.properties.area_m2, 2)} m²</strong>
          <small>
            {dates[start].slice(0, 4)} → {dates[end].slice(0, 4)} · Cadastre
            Etalab
          </small>
        </div>
      )}
      <div className="tools">
        <div className="floating">
          <button title="Zoom avant" onClick={() => map?.zoomIn()}>
            <Plus />
          </button>
          <button title="Zoom arrière" onClick={() => map?.zoomOut()}>
            <Minus />
          </button>
        </div>
        <button
          className="floating"
          title="Recentrer"
          onClick={() => map?.jumpTo({ center: city.center, zoom: city.zoom })}
        >
          <LocateFixed />
        </button>
        <button
          className="floating"
          title="Voir la commune"
          onClick={() =>
            map?.flyTo({
              center: city.code === "33281" ? [-0.672, 44.837] : [-0.77, 45.16],
              zoom: city.code === "33281" ? 11.55 : 12.15,
            })
          }
        >
          <Scan />
        </button>
        <button
          className="floating"
          title="Fond de carte"
          onClick={() => setLayers(!layers)}
        >
          <Layers />
        </button>
        {layers && (
          <div className="floating choices">
            {(["plan", "photo", "none"] as const).map((b, i) => (
              <button
                key={b}
                onClick={() => {
                  setBase(b);
                  setLayers(false);
                }}
              >
                {["Plan IGN", "Photo IGN actuelle", "Cadastre seul"][i]}
                {basemap === b && <Check />}
              </button>
            ))}
          </div>
        )}
      </div>
      {(drawing || message || offline) && (
        <div className="notice">
          {drawing
            ? "Placez au moins trois sommets sur la carte."
            : message || "Fond IGN indisponible · données cadastrales locales"}
        </div>
      )}
      <span className="credit">
        DGFiP · Cadastre Etalab {basemap !== "none" && " / © IGN · fond actuel"}
      </span>
    </>
  );
}
