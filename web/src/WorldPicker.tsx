import { useEffect, useRef, useState, type ReactNode } from "react";
import { Globe2, Layers, Scan } from "lucide-react";
import {
  Map as GLMap,
  NavigationControl,
  type MapMouseEvent,
} from "maplibre-gl";
import type { MultiPolygon } from "geojson";
import countries from "./analogCountries.txt?raw";
import "maplibre-gl/dist/maplibre-gl.css";
import "./worldPicker.css";

type Site = { name: string; lat: number; lon: number };
type Props = {
  points: Site[];
  marker?: Site;
  onPick: (lat: number, lon: number) => void;
};
const limit = 85.05112878;

// The same Natural Earth 1:50m rings as AnalogMap. Each row starts with
// an absolute point followed by relative segments, in hundredths of degrees.
function land(): MultiPolygon {
  const coordinates = countries
    .trim()
    .split("\n")
    .map((row) => {
      const values = row.match(/-?\d+/g)!.map(Number);
      let lon = 0,
        lat = 0;
      const ring = [];
      for (let i = 0; i < values.length; i += 2) {
        lon += values[i];
        lat += values[i + 1];
        ring.push([lon / 100, Math.max(-limit, lat / 100)]);
      }
      return [[...ring, ring[0]]];
    });
  return { type: "MultiPolygon", coordinates };
}

function frame(map: GLMap, points: Site[]) {
  if (!points.length) {
    map.jumpTo({
      center: [0, 18],
      zoom: Math.log2(map.getContainer().clientWidth / 512),
    });
    return;
  }
  // Cut at the largest gap, so points in Fiji and Samoa stay close together.
  const lon = points.map((p) => p.lon).sort((a, b) => a - b);
  let west = lon[0],
    span = lon[lon.length - 1] - west;
  for (let i = 1; i < lon.length; i++) {
    const width = 360 - lon[i] + lon[i - 1];
    if (width < span) {
      span = width;
      west = lon[i];
    }
  }
  const lat = points.map((p) => p.lat);
  map.fitBounds(
    [
      [west, Math.min(...lat)],
      [west + span, Math.max(...lat)],
    ],
    {
      duration: 0,
      maxZoom: map.getSource("osm") ? 12 : 5,
      padding: { left: 44, right: 56, top: 60, bottom: 32 },
    },
  );
}

function Pins({
  map,
  points,
  choice,
  onPick,
}: {
  map: GLMap;
  points: Site[];
  choice?: Site;
  onPick: Props["onPick"];
}) {
  useEffect(() => {
    const click = ({ lngLat }: MapMouseEvent) => {
      const lat = +lngLat.lat.toFixed(4),
        lon = +lngLat.wrap().lng.toFixed(4);
      onPick(lat, lon);
    };
    map.on("click", click);
    return () => {
      map.off("click", click);
    };
  }, [map, onPick]);
  const [, refresh] = useState(0);
  useEffect(() => {
    const redraw = () => refresh((n) => n + 1);
    map.on("move", redraw);
    return () => {
      map.off("move", redraw);
    };
  }, [map]);
  const width = map.getContainer().clientWidth;
  const height = map.getContainer().clientHeight;
  const center = map.getCenter().lng;
  const labels: { x: number; y: number; half: number }[] = [];
  return (choice ? [choice, ...points] : points).map((p, i) => {
    const longitude = p.lon + 360 * Math.round((center - p.lon) / 360);
    const { x, y } = map.project([longitude, p.lat]);
    if (x < 0 || x > width || y < 0 || y > height) return null;
    const half = Math.min(65, p.name.length * 3.6 + 10);
    const labelX = Math.max(half + 4, Math.min(width - half - 4, x));
    const labelY = [y - 21, y + 21].find(
      (top) =>
        top > 12 &&
        top < height - 22 &&
        !(top < 53 && labelX - half < 202) &&
        !(top < 80 && labelX + half > width - 43) &&
        !labels.some(
          (r) =>
            Math.abs(labelX - r.x) < r.half + half && Math.abs(top - r.y) < 22,
        ),
    );
    if (labelY !== undefined) labels.push({ x: labelX, y: labelY, half });
    return (
      <div
        key={i}
        className={p === choice ? "wpPin wpChoice" : "wpPin"}
        style={{ left: x, top: y }}
        title={p.name}
      >
        {labelY !== undefined && (
          <span style={{ left: labelX - x, top: labelY - y }}>{p.name}</span>
        )}
      </div>
    );
  });
}

export function WorldPicker({ points, marker, onPick }: Props) {
  const pins = points.filter((p) => Math.abs(p.lat) <= limit);
  return (
    <MapBackdrop
      title="Choisir un lieu sur la carte"
      fitLabel="Cadrer les lieux"
      fit={pins.length ? (map) => frame(map, pins) : undefined}
      polar={pins.length < points.length}
      fallback="Utilisez les champs de coordonnées."
    >
      {(map) => (
        <Pins
          map={map}
          points={pins}
          onPick={onPick}
          choice={
            marker &&
            Math.abs(marker.lat) <= limit &&
            Math.abs(marker.lon) <= 180
              ? marker
              : undefined
          }
        />
      )}
    </MapBackdrop>
  );
}

// Each mounted view owns its map and its own explicit opt-in to online tiles.
export function MapBackdrop({
  title,
  fitLabel,
  fit,
  polar,
  fallback,
  children,
}: {
  title: string;
  fitLabel: string;
  fit?: (map: GLMap) => void;
  polar?: boolean;
  fallback?: string;
  children: (map: GLMap) => ReactNode;
}) {
  const node = useRef<HTMLDivElement>(null);
  const initial = useRef(fit);
  const [map, setMap] = useState<GLMap>();
  const [online, toggle] = useState(false);
  const [failed, fail] = useState(false);
  const [noGL, unsupported] = useState(false);
  useEffect(() => {
    // The local archive may finish loading before the map's first frame.
    initial.current = fit;
  }, [fit]);
  useEffect(() => {
    let m: GLMap;
    try {
      m = new GLMap({
        container: node.current!,
        minZoom: -2,
        maxZoom: 19,
        attributionControl: false,
        dragRotate: false,
        touchPitch: false,
        doubleClickZoom: false,
        locale: {
          "Map.Title": title,
          "NavigationControl.ZoomIn": "Zoom avant",
          "NavigationControl.ZoomOut": "Zoom arrière",
        },
        style: {
          version: 8,
          sources: { earth: { type: "geojson", data: land() } },
          layers: [
            {
              id: "water",
              type: "background",
              paint: { "background-color": "#dcebf6" },
            },
            {
              id: "land",
              type: "fill",
              source: "earth",
              paint: {
                "fill-color": "#f8f9f4",
                "fill-outline-color": "#a8bdce",
              },
            },
          ],
        },
      });
    } catch {
      unsupported(true);
      return;
    }
    m.touchZoomRotate.disableRotation();
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    let previousWidth = node.current!.clientWidth;
    const observer = new ResizeObserver(([entry]) => {
      m.resize();
      const width = entry.contentRect.width;
      if (
        width > 0 &&
        Math.abs(width - previousWidth) > previousWidth * 0.3 &&
        m.isStyleLoaded()
      ) {
        initial.current?.(m);
      }
      previousWidth = width;
    });
    observer.observe(node.current!);
    m.on("load", () => {
      if (initial.current) initial.current(m);
      else frame(m, []);
      setMap(m);
    });
    return () => {
      observer.disconnect();
      m.remove();
    };
  }, []);
  useEffect(() => {
    if (!map || !online) return;
    // Interactive, browser-cached tiles only. No geocoding or pin data.
    // https://operations.osmfoundation.org/policies/tiles/
    const fallback = () => {
      fail(true);
      toggle(false);
    };
    map.on("error", fallback);
    map.addSource("osm", {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
    });
    const overlay = map
      .getStyle()
      .layers.find((layer) => layer.id !== "land" && layer.id !== "water");
    map.addLayer({ id: "streets", type: "raster", source: "osm" }, overlay?.id);
    return () => {
      map.off("error", fallback);
      if (map.getLayer("streets")) map.removeLayer("streets");
      if (map.getSource("osm")) map.removeSource("osm");
    };
  }, [map, online]);
  useEffect(() => {
    if (!failed) return;
    const timer = window.setTimeout(() => fail(false), 4500);
    return () => window.clearTimeout(timer);
  }, [failed]);
  return (
    <div className="wpPicker">
      <div ref={node} className="wpSurface" />
      {map && (
        <>
          {children(map)}
          <div className="wpToolbar">
            <button
              type="button"
              aria-pressed={online}
              title="OpenStreetMap reçoit les demandes de tuiles de la zone visible, sans les noms ni les coordonnées exactes des repères."
              onClick={() => {
                fail(false);
                toggle(!online);
              }}
            >
              <Layers />
              Plan en ligne
            </button>
            <button
              type="button"
              title={fitLabel}
              aria-label={fitLabel}
              disabled={!fit}
              onClick={() => fit?.(map)}
            >
              <Scan />
            </button>
            <button
              type="button"
              title="Monde entier"
              aria-label="Monde entier"
              onClick={() => frame(map, [])}
            >
              <Globe2 />
            </button>
          </div>
        </>
      )}
      {noGL && <div className="wpNotice">Carte indisponible. {fallback}</div>}
      {failed && (
        <div className="wpNotice" role="status">
          Plan indisponible · Retour au fond local
        </div>
      )}
      <div className="wpCredit">
        {polar && "Au-delà de 85° hors carte · "}
        {online ? (
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noopener noreferrer"
          >
            © OpenStreetMap contributors
          </a>
        ) : (
          "Natural Earth · fond simplifié"
        )}
      </div>
    </div>
  );
}
