import { useEffect, useRef, useState } from "react";
import {
  Map as GLMap,
  NavigationControl,
  LngLatBounds,
  type GeoJSONSource,
} from "maplibre-gl";
import type { Position, FeatureCollection } from "geojson";
import { base } from "./Map";
import { type Area, empty, polygon, number as n } from "./data";
import type { FranceReport, Metric } from "./France";

type Props = {
  zones: Area[];
  result?: FranceReport;
  points?: Position[];
  add: (pt: Position) => void;
  metric: Metric;
  index: number;
};
export function FranceMap({
  zones,
  result,
  points,
  add,
  metric,
  index,
}: Props) {
  const node = useRef<HTMLDivElement>(null);
  const [map, ready] = useState<GLMap>();
  const [photo, showPhoto] = useState(false);
  const [hover, inspect] = useState("");
  const drawing = !!points;
  useEffect(() => {
    const m = new GLMap({
      container: node.current!,
      center: [2.4, 46.6],
      zoom: 4.7,
      style: base,
      attributionControl: false,
    });
    const observer = new ResizeObserver(() => m.resize());
    observer.observe(node.current!);
    m.addControl(new NavigationControl({ showCompass: false }), "top-right");
    m.on("load", () => {
      for (const id of ["areas", "cells", "drawing", "weather"])
        m.addSource(id, {
          type: "geojson",
          data: empty,
          tolerance: 0.1,
          maxzoom: 19,
        });
      m.addLayer({
        id: "surface",
        type: "fill",
        source: "areas",
        paint: { "fill-color": "#305be8", "fill-opacity": 0.11 },
      });
      m.addLayer({
        id: "values",
        type: "fill",
        source: "cells",
        paint: {
          "fill-opacity": 0.78,
          "fill-color": [
            "step",
            ["get", "delta"],
            "#9f332b",
            -5,
            "#f07349",
            -1,
            "#fec795",
            -0.1,
            "#faf5dc",
            0.1,
            "#ade5d1",
            1,
            "#25a18e",
            5,
            "#006453",
          ],
        },
      });
      m.addLayer({
        id: "weather-fill",
        type: "fill",
        source: "weather",
        paint: { "fill-color": "#3859ad", "fill-opacity": 0.18 },
      });
      m.addLayer({
        id: "weather-edge",
        type: "line",
        source: "weather",
        paint: {
          "line-color": "#36486d",
          "line-width": 2,
          "line-dasharray": [3, 2],
        },
      });
      m.addLayer({
        id: "outline",
        type: "line",
        source: "areas",
        paint: { "line-width": 2, "line-color": "#183a8b" },
      });
      m.addLayer({
        id: "poly",
        type: "fill",
        source: "drawing",
        filter: ["==", "$type", "Polygon"],
        paint: { "fill-color": "#305be8", "fill-opacity": 0.18 },
      });
      m.addLayer({
        id: "lines",
        type: "line",
        source: "drawing",
        filter: ["!=", "$type", "Point"],
        paint: { "line-width": 2.5, "line-color": "#214ec7" },
      });
      m.addLayer({
        id: "vertices",
        type: "circle",
        source: "drawing",
        filter: ["==", "$type", "Point"],
        paint: {
          "circle-radius": 5,
          "circle-color": "#214ec7",
          "circle-stroke-width": 2,
          "circle-stroke-color": "#fff",
        },
      });
      m.on("mousemove", "values", (e) => {
        const f = e.features?.[0]?.properties;
        if (f)
          inspect(n(f.delta, 2) + " pt · " + n(f.ha, 2) + " ha comparables");
      });
      m.on("mouseleave", "values", () => inspect(""));
      ready(m);
    });
    return () => {
      observer.disconnect();
      m.remove();
    };
  }, []);
  useEffect(() => {
    if (!map) return;
    map.setLayoutProperty("photo", "visibility", photo ? "visible" : "none");
    map.setLayoutProperty("plan", "visibility", photo ? "none" : "visible");
  }, [map, photo]);
  useEffect(() => {
    if (!map) return;
    const areas = result ? [result.zone] : zones;
    map
      .getSource<GeoJSONSource>("areas")!
      .setData({ type: "FeatureCollection", features: areas });
    const weather = map.getSource<GeoJSONSource>("weather")!;
    if (result?.lat != null && result.lon != null) {
      const x = result.lon,
        y = result.lat,
        r = 0.125;
      weather.setData(
        polygon([
          [x - r, y - r],
          [x + r, y - r],
          [x + r, y + r],
          [x - r, y + r],
        ]),
      );
    } else weather.setData(empty);
    if (!areas.length) return;
    const b = new LngLatBounds();
    for (const a of areas) {
      const rings =
        a.geometry.type === "Polygon"
          ? a.geometry.coordinates
          : a.geometry.coordinates.flat();
      for (const ring of rings) for (const p of ring) b.extend([p[0], p[1]]);
    }
    if (result?.lat != null && result.lon != null) {
      b.extend([result.lon - 0.125, result.lat - 0.125]);
      b.extend([result.lon + 0.125, result.lat + 0.125]);
    }
    map.resize();
    map.fitBounds(b, { padding: 50, maxZoom: 18, duration: 0 });
  }, [map, zones, result]);
  useEffect(() => {
    if (!map) return;
    inspect("");
    const source = map.getSource<GeoJSONSource>("cells")!;
    if (result?.family === "climate") {
      const v = result.annual[index][metric];
      const thresholds =
        metric === "dry"
          ? [1, 3, 5, 7]
          : metric === "temp"
            ? [10, 14, 18, 22]
            : [500, 750, 1000, 1500];
      const colors =
        metric === "rain"
          ? ["#def2ff", "#96c8f7", "#4a9ad8", "#1f63bb", "#133882"]
          : ["#fff3bb", "#ffd17f", "#f88d49", "#dc4834", "#921737"];
      map.setPaintProperty(
        "weather-fill",
        "fill-color",
        colors[thresholds.filter((t) => v >= t).length],
      );
      map.setPaintProperty("weather-fill", "fill-opacity", 0.48);
    }
    if (!result?.grid) {
      source.setData(empty);
      return;
    }
    const features = result.grid.features.map((f) => {
      const years = f.properties![metric] as number[];
      const pixels = f.properties!.pixels as number;
      return {
        ...f,
        properties: {
          delta: ((years[index] - years[0]) * 100) / pixels,
          ha: pixels / 100,
        },
      };
    });
    source.setData({ type: "FeatureCollection", features });
  }, [map, result, metric, index]);
  useEffect(() => {
    if (!map) return;
    map.getCanvas().style.cursor = drawing ? "crosshair" : "";
    if (!drawing) return;
    map.doubleClickZoom.disable();
    function click(e: { lngLat: { lng: number; lat: number } }) {
      add([e.lngLat.lng, e.lngLat.lat]);
    }
    map.on("click", click);
    return () => {
      map.off("click", click);
      map.doubleClickZoom.enable();
    };
  }, [map, drawing, add]);
  useEffect(() => {
    if (!map) return;
    const data: FeatureCollection = { type: "FeatureCollection", features: [] };
    for (const coordinates of points ?? [])
      data.features.push({
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates },
      });
    if (points?.length === 2)
      data.features.push({
        type: "Feature",
        properties: {},
        geometry: { type: "LineString", coordinates: points },
      });
    if (points && points.length >= 3) data.features.push(polygon(points));
    map.getSource<GeoJSONSource>("drawing")!.setData(data);
  }, [map, points]);
  return (
    <div className="frStage">
      <div className="frMap" ref={node} />
      <button className="frBase" onClick={() => showPhoto(!photo)}>
        {photo ? "Plan IGN" : "Photo IGN"}
      </button>
      {drawing && (
        <div className="frHint">
          Cliquez pour ajouter des sommets · {points.length}
        </div>
      )}
      {result?.family === "climate" && (
        <div className="frLegend">
          Maille ERA5 · {result.annual[index].year} ·{" "}
          {n(result.annual[index][metric], 2)}{" "}
          {metric === "dry" ? "mois secs" : metric === "rain" ? "mm" : "°C"}
        </div>
      )}
      {result?.grid && (
        <div className="frLegend">
          {hover || "Écart de part depuis " + result.start + " · points de %"}
          <div>
            {[
              "#9f332b",
              "#f07349",
              "#fec795",
              "#faf5dc",
              "#ade5d1",
              "#25a18e",
              "#006453",
            ].map((c) => (
              <i key={c} style={{ background: c }} />
            ))}
          </div>
          <div>
            {["−5", "−1", "−0,1", "+0,1", "+1", "+5"].map((k) => (
              <span key={k}>{k}</span>
            ))}
          </div>
        </div>
      )}
      <small>© IGN · fond actuel</small>
    </div>
  );
}
