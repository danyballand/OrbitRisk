import { useEffect, useRef, useState } from "react";
import {
  Map as GLMap,
  LngLatBounds,
  type GeoJSONSource,
  NavigationControl,
} from "maplibre-gl";
import { ArrowLeft, Download, GitFork } from "lucide-react";
import { base } from "./Map";
import {
  api,
  cities,
  dates,
  labels,
  number,
  type Area,
  type Layer,
} from "./data";
import "./history.css";

export type Anchor = {
  commune: string;
  edition: string;
  layer: Layer;
  ordinal: number;
};
export const example: Anchor = {
  commune: "33281",
  edition: dates[0],
  layer: "batiments",
  ordinal: 599,
};
const cases = new Map([
  [599, "Division"],
  [21888, "Division parcellaire"],
  [4561, "Fusion"],
  [1979, "Extension candidate"],
  [2, "Contour stable"],
  [2028, "À vérifier"],
]);
type Version = Area & {
  properties: Anchor & {
    linked: boolean;
    anchor: boolean;
    previous_event: number | null;
    next_event: number | null;
    source_url: string;
    source_id: string | null;
    area_m2: number;
    release: number;
  };
};
type Transition = {
  event_id: number;
  kind: string;
  iou: number | null;
  gain_m2: number;
  loss_m2: number;
  candidates: {
    distance_m: number;
    before_fraction: number;
    after_fraction: number;
    before: number[];
    after: number[];
  }[];
};
type Family = { features: Version[]; events: Transition[] };
const names: Record<string, string> = {
  stable: "Contour stable",
  expanded: "Extension candidate",
  reduced: "Réduction candidate",
  reshaped: "Contour modifié",
  merged: "Fusion",
  split: "Division",
  review: "À vérifier",
  unknown: "Couverture inconnue",
  absent_after: "Absent de la source suivante",
  absent_before: "Absent de la source précédente",
};
function branch(features: Version[], focus: Version | null) {
  const selected = new Set(features.filter((f) => f.properties.linked));
  if (!focus) return selected;
  const path = new Set([focus]);
  for (const forward of [true, false]) {
    let current = [focus];
    while (current.length) {
      const ids = current.map((f) =>
        forward ? f.properties.next_event : f.properties.previous_event,
      );
      current = [...selected].filter((f) => {
        const id = forward
          ? f.properties.previous_event
          : f.properties.next_event;
        return id !== null && ids.includes(id) && !path.has(f);
      });
      current.forEach((f) => path.add(f));
    }
  }
  return path;
}
function Footprints({
  plan,
  data,
  index,
  path,
}: {
  plan: boolean;
  data: Family;
  index: number;
  path: Set<Version>;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<GLMap>();
  useEffect(() => {
    const bounds = new LngLatBounds();
    for (const { geometry: g } of data.features)
      for (const ring of g.type === "Polygon"
        ? g.coordinates
        : g.coordinates.flat())
        for (const [x, y] of ring) bounds.extend([x, y]);
    const m = new GLMap({
      container: ref.current!,
      style: plan
        ? base
        : {
            ...base,
            sources: {},
            layers: base.layers.filter((l) => l.id === "background"),
          },
      bounds,
      fitBoundsOptions: { padding: 55, maxZoom: 21 },
    });
    m.addControl(new NavigationControl({ showCompass: false }));
    const observer = new ResizeObserver(() => m.resize());
    observer.observe(ref.current!);
    m.on("load", () => {
      m.addSource("family", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
        maxzoom: 22,
        tolerance: 0,
      });
      for (const [id, color] of [
        ["candidate", "#966315"],
        ["current", "#204cd8"],
        ["previous", "#152237"],
      ]) {
        const filter = ["==", "display", id] as ["==", string, string];
        if (id !== "previous")
          m.addLayer({
            id: id + "Fill",
            source: "family",
            type: "fill",
            filter,
            paint: { "fill-color": color, "fill-opacity": 0.32 },
          });
        m.addLayer({
          id,
          source: "family",
          type: "line",
          filter,
          paint: {
            "line-color": color,
            "line-width": 2.5,
            ...(id === "previous" ? { "line-dasharray": [3, 2] } : {}),
          },
        });
      }
      setMap(m);
    });
    return () => {
      observer.disconnect();
      m.remove();
    };
  }, [data, plan]);
  useEffect(() => {
    const features = data.features
      .filter(
        (f) =>
          [index, index - 1].includes(dates.indexOf(f.properties.edition)) &&
          (path.has(f) || !f.properties.linked),
      )
      .map((f) => ({
        ...f,
        properties: {
          display: !f.properties.linked
            ? "candidate"
            : f.properties.edition === dates[index]
              ? "current"
              : "previous",
        },
      }));
    map
      ?.getSource<GeoJSONSource>("family")
      ?.setData({ type: "FeatureCollection", features });
  }, [map, data, index, path]);
  return <div className="historyMap" ref={ref} />;
}

function Sheet({
  anchor,
  token,
  plan,
}: {
  anchor: Anchor;
  token: string;
  plan: boolean;
}) {
  const [data, setData] = useState<Family>();
  const [error, setError] = useState("");
  const [index, setIndex] = useState(
    Math.max(1, dates.indexOf(anchor.edition)),
  );
  const [focus, setFocus] = useState<Version | null>(null);
  useEffect(() => {
    const c = new AbortController();
    const params = new URLSearchParams({
      ...anchor,
      ordinal: String(anchor.ordinal),
    });
    api("history?" + params, token, c.signal)
      .then((r) => r.json())
      .then((d: Family) => {
        if (c.signal.aborted) return;
        setData(d);
        const changed = d.events
          .filter((e) => e.kind !== "stable")
          .map((e) => e.event_id);
        const first = d.features.find(
          (f) =>
            f.properties.next_event &&
            changed.includes(f.properties.next_event),
        );
        if (first) setIndex(dates.indexOf(first.properties.edition) + 1);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [anchor, token]);
  if (!data) return <p role="status">{error || "Lecture des éditions…"}</p>;
  const path = branch(data.features, focus);
  const at = (i: number) =>
    [...path].filter((f) => f.properties.edition === dates[i]);
  const events = data.events.filter(
    (e) =>
      at(index).some((f) => f.properties.previous_event === e.event_id) ||
      at(index - 1).some((f) => f.properties.next_event === e.event_id),
  );
  function download() {
    const el = document.createElement("a");
    el.href = URL.createObjectURL(
      new Blob([JSON.stringify(data)], { type: "application/geo+json" }),
    );
    el.download =
      "historique-" + anchor.commune + "-" + anchor.ordinal + ".geojson";
    el.click();
    setTimeout(() => URL.revokeObjectURL(el.href), 1000);
  }
  return (
    <div className="historyBody">
      <div className="historyVisual">
        <Footprints plan={plan} data={data} index={index} path={path} />
        <div className="historyLegend">
          <b>━ {labels[index]}</b>
          {index > 0 && <span>┄ {labels[index - 1]}</span>}
          {data.features.some((f) => !f.properties.linked) && (
            <strong>■ Non confirmé</strong>
          )}
        </div>
        <div className="historyDates">
          {dates.map((d, i) => (
            <button
              key={d}
              aria-pressed={i === index}
              onClick={() => setIndex(i)}
            >
              {labels[i]}
              <small>
                {at(i).length === 1
                  ? number(at(i)[0].properties.area_m2, 1) + " m²"
                  : at(i).length
                    ? at(i).length + " objets"
                    : "Sans lien établi"}
              </small>
            </button>
          ))}
        </div>
        <small>{plan && "Fond actuel © IGN · "}Contours cadastraux DGFiP</small>
      </div>
      <div className="historyPanel">
        <small>
          {cities.find((c) => c.code === anchor.commune)?.name} ·{" "}
          {anchor.edition.slice(0, 4)}
        </small>
        <h2>
          {anchor.layer === "batiments" ? "Bâtiment" : "Parcelle"} n°{" "}
          {anchor.ordinal}
        </h2>
        {focus && (
          <button className="historyAction" onClick={() => setFocus(null)}>
            Toutes les branches
          </button>
        )}
        {index > 0 && (
          <h3>
            {labels[index - 1]} → {labels[index]}
          </h3>
        )}
        {events.map((e) => (
          <div className="historyEvent" key={e.event_id}>
            <b>{names[e.kind]}</b>
            {e.kind === "review" && (
              <p>
                Le suivi s’arrête ici. Aucun lien retenu pour cette
                correspondance.
              </p>
            )}
            {e.kind === "unknown" && (
              <p>Une partie du contour sort du périmètre commun.</p>
            )}
            {e.iou !== null && (
              <>
                <p>Recouvrement des unions · {number(100 * e.iou, 1)} %</p>
                <div>
                  Ajout {number(e.gain_m2, 2)} m² · Retrait{" "}
                  {number(e.loss_m2, 2)} m²
                </div>
                <details>
                  <summary>
                    Voir les correspondances ({e.candidates.length})
                  </summary>
                  {e.candidates.map((c, i) => (
                    <p key={i}>
                      N° {c.before[1]} → {c.after[1]}
                      <br />
                      Parts communes avant / après ·{" "}
                      {number(100 * c.before_fraction, 1)} % /{" "}
                      {number(100 * c.after_fraction, 1)} %<br />
                      Distance entre centres · {number(c.distance_m, 2)} m
                    </p>
                  ))}
                </details>
              </>
            )}
          </div>
        ))}
        {!at(index).length && <p>Aucun objet relié pour cette édition.</p>}
        {[index, index - 1]
          .filter((i) => i >= 0)
          .map((i) => (
            <div key={i}>
              <h3>{labels[i]}</h3>
              {data.features
                .filter(
                  (f) =>
                    f.properties.edition === dates[i] &&
                    (path.has(f) || !f.properties.linked),
                )
                .map((f) => {
                  const p = f.properties;
                  return (
                    <div
                      className="historyVersion"
                      key={p.release + "-" + p.ordinal}
                    >
                      <a href={p.source_url}>N° {p.ordinal}</a> {p.source_id} ·{" "}
                      {number(p.area_m2, 2)} m²
                      {!p.linked ? (
                        <strong> · Non confirmé</strong>
                      ) : (
                        at(i).length > 1 && (
                          <button onClick={() => setFocus(f)}>
                            <GitFork />
                            Suivre cette branche
                          </button>
                        )
                      )}
                    </div>
                  );
                })}
            </div>
          ))}
        <p>
          Les mesures portent sur les contours de chaque groupe entier. Un
          changement cadastral ne prouve pas la réalisation de travaux.
        </p>
        <button className="historyAction" onClick={download}>
          <Download />
          Famille complète · GeoJSON
        </button>
      </div>
    </div>
  );
}
export function ObjectHistory({
  plan,
  initial,
  token,
  close,
}: {
  plan: boolean;
  initial: Anchor;
  token: string;
  close: () => void;
}) {
  const [item, setItem] = useState(initial);
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current!.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="historyDialog"
      aria-label="Historique de l’objet"
      onCancel={close}
    >
      <div className="historyTop">
        <button onClick={close}>
          <ArrowLeft />
          Retour à la carte
        </button>
        <select
          aria-label="Exemples de Mérignac"
          value={item === initial && initial !== example ? "" : item.ordinal}
          onChange={(e) =>
            setItem(
              e.target.value
                ? {
                    ...example,
                    layer:
                      e.target.value === "21888" ? "parcelles" : "batiments",
                    ordinal: Number(e.target.value),
                  }
                : initial,
            )
          }
        >
          {initial !== example && <option value="">Ma sélection</option>}
          <optgroup label="Exemples de Mérignac">
            {[...cases].map(([id, title]) => (
              <option key={id} value={id}>
                {title}
              </option>
            ))}
          </optgroup>
        </select>
      </div>
      <Sheet
        plan={plan}
        key={JSON.stringify(item)}
        anchor={item}
        token={token}
      />
    </dialog>
  );
}
