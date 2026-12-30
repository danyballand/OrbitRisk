import { useEffect, useState } from "react";
import {
  Popup,
  type Map as GLMap,
  type GeoJSONSource,
  type MapMouseEvent,
} from "maplibre-gl";
import { LocateFixed, X, Layers } from "lucide-react";
import { type Dataset, read } from "./Catalog";
import { empty, number } from "./data";
import type { FeatureCollection } from "geojson";

type Coverage = {
  minimum: number;
  maximum: number;
  bbox: [number, number, number, number];
  dates: string[];
};
type Props = {
  map: GLMap;
  move: number;
  token: string;
  toggle: (d: Dataset) => void;
};
const colors = ["#7133ca", "#da541e", "#037c82", "#b01a73", "#2255bb"];
function fit(map: GLMap, c: Coverage) {
  const { clientWidth: w, clientHeight: h } = map.getContainer();
  map.fitBounds(c.bbox, {
    duration: 0,
    maxZoom: 16,
    padding: {
      left: w > 700 ? 290 : 32,
      right: Math.min(85, w / 4),
      top: Math.min(94, h / 5),
      bottom: Math.min(160, h / 3),
    },
  });
}
function Layer({
  map,
  move,
  token,
  d,
  toggle,
  color,
  slot,
}: Props & { d: Dataset; color: string; slot: number }) {
  const [coverage, setCoverage] = useState<Coverage>();
  const [day, setDay] = useState("");
  const [status, setStatus] = useState("Chargement…");
  const id = "catalog-" + d.key;
  const local = d.kind === "measurement" ? d.records <= 5000 : d.records <= 600;
  const viewport = local ? 0 : move;

  useEffect(() => {
    const controller = new AbortController();
    read("/" + d.key + "/coverage", token, controller.signal)
      .then((r) => r.json())
      .then((c: Coverage) => {
        if (controller.signal.aborted) return;
        if (!c.bbox) throw new Error("Aucune géométrie");
        setDay(c.dates.at(-1) ?? "");
        setCoverage(c);
        fit(map, c);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setStatus(e.message);
      });
    return () => controller.abort();
  }, [map, d, token]);
  useEffect(() => {
    map.addSource(id, { type: "geojson", data: empty });
    map.addLayer({
      id: id + "-fill",
      type: "fill",
      source: id,
      filter: ["==", "$type", "Polygon"],
      paint: {
        "fill-color":
          d.kind === "raster"
            ? [
                "interpolate",
                ["linear"],
                ["get", "ratio"],
                0,
                "#ffeeab",
                0.5,
                "#29adac",
                1,
                "#213a93",
              ]
            : color,
        "fill-opacity": d.kind === "raster" ? 0.81 : 0.23,
      },
    });
    map.addLayer({
      id: id + "-stroke",
      type: "line",
      source: id,
      filter: ["!=", "$type", "Point"],
      paint: {
        "line-color": color,
        "line-width": d.kind === "raster" ? 0.6 : 2,
      },
    });
    map.addLayer({
      id: id + "-point",
      type: "circle",
      filter: ["==", "$type", "Point"],
      source: id,
      paint: {
        "circle-color": color,
        "circle-radius":
          d.kind === "measurement" ? Math.max(4, 10 - slot * 4) : 5,
        "circle-stroke-width": 2,
        "circle-stroke-color": "#fff",
      },
    });
    return () => {
      for (const suffix of ["-fill", "-stroke", "-point"])
        if (map.getLayer(id + suffix)) map.removeLayer(id + suffix);
      if (map.getSource(id)) map.removeSource(id);
    };
  }, [map, id, color, slot, d.kind]);
  useEffect(() => {
    if (!coverage) return;
    const controller = new AbortController();
    const b = map.getBounds();
    const bbox = [
      Math.max(-180, b.getWest()),
      b.getSouth(),
      Math.min(180, b.getEast()),
      b.getNorth(),
    ].join(",");
    const params = new URLSearchParams({ limit: "5000" });
    if (!local) params.set("bbox", bbox);
    if (day) {
      params.set("start", day);
      params.set("end", day);
    }
    const src = map.getSource<GeoJSONSource>(id)!;
    src.setData(empty);
    setStatus("Chargement…");
    const timer = setTimeout(
      () =>
        read("/" + d.key + "/features?" + params, token, controller.signal)
          .then((r) => r.json())
          .then((fc: FeatureCollection & { next_after: number | null }) => {
            if (controller.signal.aborted) return;
            if (fc.next_after) {
              setStatus("Plus de 5 000 objets · zoomez");
              return;
            }
            const values: number[] = [];
            for (const f of fc.features) {
              const p = f.properties!;
              const orig = p.source;
              const name =
                orig?.name ??
                orig?.nom ??
                orig?.asset_id ??
                orig?.id ??
                "N° " + p.ordinal;
              if (p.value != null) values.push(p.value);
              const date =
                orig?.period === "month"
                  ? day.slice(0, 7)
                  : d.topic === "rain_grid"
                    ? day.slice(0, 4)
                    : day || d.start_date;
              f.properties = {
                ratio:
                  d.kind === "raster"
                    ? coverage.maximum === coverage.minimum
                      ? 0.5
                      : (p.value - coverage.minimum) /
                        (coverage.maximum - coverage.minimum)
                    : 0,
                label:
                  name +
                  " · " +
                  date +
                  " · " +
                  d.title +
                  (orig?.class === "pool"
                    ? " · score " + number(orig.score, 2) + " · à vérifier"
                    : "") +
                  (p.value == null
                    ? ""
                    : " · " + number(p.value, 2) + " " + d.unit),
              };
            }
            src.setData(fc);
            setStatus(
              values.length
                ? values.length +
                    (d.kind === "raster" ? " cellules · " : " points · ") +
                    number(Math.min(...values), 2) +
                    " à " +
                    number(Math.max(...values), 2) +
                    " " +
                    d.unit
                : fc.features.length
                  ? fc.features.length +
                    (local ? " dans la couche" : " dans la vue")
                  : "Aucun élément dans la vue",
            );
          })
          .catch((e) => {
            if (!controller.signal.aborted) setStatus(e.message);
          }),
      130,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [map, viewport, local, token, d, id, day, coverage, color, slot]);
  return (
    <div className="overlayRow" style={{ borderLeftColor: color }}>
      <div>
        <b>{d.title}</b>
        <button
          title="Cadrer la couche"
          disabled={!coverage}
          onClick={() => coverage && fit(map, coverage)}
        >
          <LocateFixed />
        </button>
        <button aria-label={"Retirer " + d.title} onClick={() => toggle(d)}>
          <X />
        </button>
      </div>
      {coverage?.dates.length ? (
        <select
          aria-label={"Date · " + d.title}
          value={day}
          onChange={(e) => setDay(e.target.value)}
        >
          {coverage.dates.map((date) => (
            <option key={date} value={date}>
              {d.source.includes("MENSQ")
                ? date.slice(0, 7)
                : d.topic === "rain_grid"
                  ? date.slice(0, 4)
                  : date}
            </option>
          ))}
        </select>
      ) : (
        <small>
          {d.start_date}
          {d.start_date !== d.end_date ? " → " + d.end_date : ""}
        </small>
      )}
      {d.kind === "raster" && coverage && day && (
        <>
          <div className="gridScale">
            {number(coverage.minimum, 1)}
            <i />
            {number(coverage.maximum, 1)} {d.unit}
          </div>
          <button
            onClick={async () => {
              try {
                const r = await read(
                  "/" + d.key + "/raster/" + day,
                  token,
                  new AbortController().signal,
                );
                const a = document.createElement("a");
                a.href = URL.createObjectURL(await r.blob());
                a.download = day + ".tif";
                a.click();
                setTimeout(() => URL.revokeObjectURL(a.href), 1000);
              } catch (e) {
                setStatus((e as Error).message);
              }
            }}
          >
            GeoTIFF
          </button>
        </>
      )}
      <small>{status}</small>
      {d.topic === "rain_grid" && (
        <small>
          Seules les mailles avec station suivie sur dix ans sont colorées.
        </small>
      )}
    </div>
  );
}

export function Overlays({
  layers,
  drawing,
  ...props
}: Props & { layers: Dataset[]; drawing: boolean }) {
  const [collapsed, setCollapsed] = useState(
    props.map.getContainer().clientWidth < 520,
  );
  const { map, move } = props;
  useEffect(() => {
    if (drawing) return;
    const popup = new Popup({ maxWidth: "290px", closeOnClick: false });
    function inspect(e: MapMouseEvent) {
      const labels = map
        .queryRenderedFeatures(e.point)
        .filter((f) => f.layer.id.startsWith("catalog-"))
        .map((f) => String(f.properties.label));
      popup.remove();
      if (labels.length)
        popup
          .setLngLat(e.lngLat)
          .setText([...new Set(labels)].join("\n"))
          .addTo(map);
    }
    const clear = (e: { sourceId?: string }) => {
      if (e.sourceId?.startsWith("catalog-")) popup.remove();
    };
    map.on("click", inspect);
    map.on("sourcedata", clear);
    return () => {
      map.off("click", inspect);
      map.off("sourcedata", clear);
      popup.remove();
    };
  }, [map, move, layers, drawing]);
  return (
    <div className="overlayPanel floating">
      <button
        aria-expanded={!collapsed}
        onClick={() => setCollapsed(!collapsed)}
      >
        <Layers />
        Couches ({layers.length})
      </button>
      <div hidden={collapsed}>
        {layers.map((d, i) => (
          <Layer
            slot={
              layers.slice(0, i).filter((x) => x.kind === "measurement").length
            }
            key={d.key}
            {...props}
            d={d}
            color={colors[i % colors.length]}
          />
        ))}
        <small>
          Cliquer sur un élément pour le détail. Les totaux restent cadastraux.
        </small>
      </div>
    </div>
  );
}
