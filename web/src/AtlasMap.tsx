import { useEffect, useRef, useState } from "react";
import {
  LngLatBounds,
  type GeoJSONSource,
  type Map as GLMap,
  type MapLayerMouseEvent,
  type MapMouseEvent,
} from "maplibre-gl";
import type { FeatureCollection, Position } from "geojson";
import { type Area, empty, polygon } from "./data";
import { MapBackdrop } from "./WorldPicker";
import "./atlasMap.css";

type Props = {
  zone?: Area;
  drawing?: Position[];
  add: (pos: Position) => void;
  grid?: FeatureCollection;
  selected?: number;
  select: (id: number) => void;
};

function frame(map: GLMap, zone: Area) {
  const bounds = new LngLatBounds();
  const geom = zone.geometry;
  const rings =
    geom.type === "Polygon" ? geom.coordinates : geom.coordinates.flat();
  for (const ring of rings) for (const [x, y] of ring) bounds.extend([x, y]);
  if (!bounds.isEmpty())
    map.fitBounds(bounds, {
      duration: 0,
      maxZoom: 18,
      padding: { left: 32, right: 48, top: 58, bottom: 32 },
    });
}

function setup(map: GLMap) {
  if (map.getSource("cells")) return;
  for (const id of ["region", "cells", "focus", "sketch"]) {
    map.addSource(id, {
      type: "geojson",
      data: empty,
      tolerance: 0.1,
      maxzoom: 19,
      ...(id === "cells" ? { promoteId: "id" } : {}),
    });
  }
  map.addLayer({
    id: "region-fill",
    type: "fill",
    source: "region",
    paint: { "fill-color": "#3654cc", "fill-opacity": 0.08 },
  });
  map.addLayer({
    id: "values",
    type: "fill",
    source: "cells",
    paint: {
      "fill-color": [
        "coalesce",
        ["feature-state", "color"],
        ["get", "color"],
        "#aebbd0",
      ],
      "fill-opacity": 0.84,
      "fill-antialias": false,
    },
  });
  map.addLayer({
    id: "border",
    type: "line",
    source: "region",
    paint: { "line-color": "#233f89", "line-width": 2 },
  });
  for (const id of ["halo", "outline"]) {
    map.addLayer({
      id,
      type: "line",
      source: "focus",
      paint: {
        "line-color": id === "halo" ? "#fff" : "#11233c",
        "line-width": id === "halo" ? 5 : 2.5,
      },
    });
  }
  map.addLayer({
    id: "sketch-fill",
    type: "fill",
    source: "sketch",
    filter: ["==", "$type", "Polygon"],
    paint: { "fill-color": "#3654cc", "fill-opacity": 0.16 },
  });
  map.addLayer({
    id: "sketch-line",
    type: "line",
    source: "sketch",
    filter: ["!=", "$type", "Point"],
    paint: { "line-color": "#294bbf", "line-width": 2.5 },
  });
  map.addLayer({
    id: "sketch-vertices",
    type: "circle",
    source: "sketch",
    filter: ["==", "$type", "Point"],
    paint: {
      "circle-color": "#3654cc",
      "circle-radius": 5,
      "circle-stroke-width": 2,
      "circle-stroke-color": "#fff",
    },
  });
}

function sketch(points: Position[]): FeatureCollection {
  const data: FeatureCollection = {
    type: "FeatureCollection",
    features: points.map((coordinates) => ({
      type: "Feature",
      properties: {},
      geometry: { type: "Point", coordinates },
    })),
  };
  if (points.length >= 3) data.features.push(polygon(points));
  else if (points.length === 2)
    data.features.push({
      type: "Feature",
      properties: {},
      geometry: { type: "LineString", coordinates: points },
    });
  return data;
}

function Layers({
  map,
  zone,
  drawing,
  add,
  grid,
  selected,
  select,
}: Props & { map: GLMap }) {
  const previous = useRef<FeatureCollection>(empty);
  const framed = useRef(zone);
  const [hover, inspect] = useState<{ id: number; x: number; y: number }>();
  const tracing = drawing !== undefined;
  const cells = tracing ? empty : (grid ?? empty);
  const focus =
    selected === undefined ? undefined : cells.features[selected]?.geometry;

  useEffect(() => setup(map), [map]);
  useEffect(() => {
    map
      .getSource<GeoJSONSource>("region")!
      .setData(tracing ? empty : (zone ?? empty));
    if (!tracing && zone && zone !== framed.current) frame(map, zone);
    if (!tracing) framed.current = zone;
  }, [map, zone, tracing]);
  useEffect(() => {
    map
      .getSource<GeoJSONSource>("sketch")!
      .setData(drawing ? sketch(drawing) : empty);
  }, [map, drawing]);
  useEffect(() => {
    const before = previous.current.features;
    const after = cells.features;
    // Keep the worker's tiled geometry during playback. Only the colours change.
    if (
      before.length !== after.length ||
      after.some((f, i) => f.geometry !== before[i].geometry)
    ) {
      inspect(undefined);
      map.removeFeatureState({ source: "cells" });
      map.getSource<GeoJSONSource>("cells")!.setData(cells);
    } else {
      after.forEach((f, i) => {
        const color = f.properties?.color;
        if (color !== before[i].properties?.color)
          map.setFeatureState({ source: "cells", id: i }, { color });
      });
    }
    previous.current = cells;
  }, [map, cells]);
  useEffect(() => {
    map.getSource<GeoJSONSource>("focus")!.setData(focus ?? empty);
  }, [map, focus]);
  useEffect(() => {
    const canvas = map.getCanvas();
    if (tracing) {
      canvas.style.cursor = "crosshair";
      const place = ({ lngLat }: MapMouseEvent) =>
        add([lngLat.wrap().lng, lngLat.lat]);
      map.on("click", place);
      return () => {
        map.off("click", place);
        canvas.style.cursor = "";
      };
    }
    const pick = ({ features }: MapLayerMouseEvent) => {
      const id = features?.[0]?.properties?.id;
      if (typeof id === "number") select(id);
    };
    const move = ({ features, point }: MapLayerMouseEvent) => {
      const id = features?.[0]?.properties?.id;
      if (typeof id !== "number") return;
      canvas.style.cursor = "pointer";
      inspect({ id, x: point.x, y: point.y });
    };
    const leave = () => {
      canvas.style.cursor = "";
      inspect(undefined);
    };
    map.on("click", "values", pick);
    map.on("mousemove", "values", move);
    map.on("mouseleave", "values", leave);
    map.on("movestart", leave);
    return () => {
      map.off("click", "values", pick);
      map.off("mousemove", "values", move);
      map.off("mouseleave", "values", leave);
      map.off("movestart", leave);
      canvas.style.cursor = "";
    };
  }, [map, tracing, add, select]);
  if (!hover || !cells.features[hover.id]) return null;
  const width = map.getContainer().clientWidth;
  return (
    <div
      className="atlasTooltip"
      role="tooltip"
      style={{
        left: Math.max(108, Math.min(width - 108, hover.x)),
        top: hover.y < 75 ? hover.y + 23 : hover.y - 23,
      }}
    >
      {cells.features[hover.id].properties?.label}
    </div>
  );
}

export function AtlasMap(props: Props) {
  const { zone, drawing } = props;
  return (
    <div className="atlasMap">
      <MapBackdrop
        title="Explorer les cellules ou tracer une zone"
        fitLabel="Cadrer la zone"
        fit={
          zone && drawing === undefined ? (map) => frame(map, zone) : undefined
        }
      >
        {(map) => <Layers {...props} map={map} />}
      </MapBackdrop>
    </div>
  );
}
