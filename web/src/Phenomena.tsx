import { Observatory } from "./Observatory";
import { Analogues } from "./Analogues";
import { Harvest } from "./Harvest";
import { Training } from "./Training";
import { Atlas } from "./Atlas";
import { France } from "./France";
import { Playback } from "./Playback";
import { Territories } from "./Territories";
import { Climate } from "./Climate";
import { useEffect, useRef, useState } from "react";
import {
  Map as GLMap,
  LngLatBounds,
  NavigationControl,
  type ExpressionSpecification,
} from "maplibre-gl";
import type { FeatureCollection, MultiPolygon, Polygon } from "geojson";
import {
  ArrowLeft,
  Download,
  Layers,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { base } from "./Map";
import { read } from "./Catalog";
import { number, type Area } from "./data";
import "./phenomena.css";

const topics = {
  vegetation: [
    "Végétation",
    "Arbres, cultures, végétation inondée et milieux herbacés. Une variation de classe peut aussi venir des conditions de prise de vue.",
  ],
  climate: ["Climat et sécheresse", ""],
  trees: [
    "Couvert arboré",
    "Surface classée en arbres. Les changements de classe ne prouvent pas un déboisement.",
  ],
  water: [
    "Surfaces en eau",
    "Eau libre, cours d’eau compris. Les petites mares peuvent échapper à la résolution de 10 m.",
  ],
  built: [
    "Zones bâties",
    "Indicateur d’artificialisation fondé sur la classe bâtie. Il ne mesure pas directement l’imperméabilisation du sol.",
  ],
  buildings: [
    "Bâtiments",
    "Différence d’emprise au cadastre. Un gain peut correspondre à une construction, une extension ou une correction du plan.",
  ],
  solar_panel: [
    "Panneaux solaires",
    "Repérage expérimental de groupes de panneaux en toiture. Des sites peuvent manquer. Le nombre de modules et la puissance restent inconnus.",
  ],
  pool: [
    "Piscines",
    "Candidats du détecteur initial. Une bâche ou une ombre peut masquer un bassin.",
  ],
};
type Topic = keyof typeof topics;
type Pair = { start: number; end: number };
type Options = {
  climate: string[];
  climateYears: number[];
  towns: { code: string; name: string }[];
  years: number[];
  buildings: { code: string; dates: string[] }[];
  surveys: { code: string; topic: Topic; pairs: Pair[] }[];
};
const colors = {
  gain: "#008e70",
  loss: "#e34f42",
  stable: "#395cd5",
  uncertain: "#ad6b03",
  rejected: "#778397",
  excluded: "#788391",
};
const labels = {
  gain: "Gain",
  loss: "Perte",
  stable: "Stable",
  uncertain: "Incertain",
  rejected: "Écarté",
  excluded: "Exclu",
};
type Kind = keyof typeof colors;
type Surface = Polygon | MultiPolygon;
type Report = FeatureCollection<
  Surface,
  { kind: Kind; visual_labels?: string[] }
> & {
  metadata: {
    topic: Topic;
    code: string;
    name: string;
    boundary: Surface;
    unit: string;
    series: { year: number; value: number }[];
    gain: number;
    loss: number;
    survey_id?: number;
    reviewed?: boolean;
    compared_m2: number;
    excluded_m2: number;
    before?: string;
    after?: string;
  };
};
const objects = (t: Topic) => t === "solar_panel" || t === "pool";
function pairs(available: Options, topic: Topic, code: string) {
  if (objects(topic))
    return available.surveys
      .filter((s) => s.topic === topic && s.code === code)
      .flatMap((s) => s.pairs);
  if (topic === "climate" && !available.climate.includes(code)) return [];
  const years =
    topic === "climate"
      ? available.climateYears
      : topic === "buildings"
        ? (available.buildings
            .find((b) => b.code === code)
            ?.dates.map((d) => +d.slice(0, 4)) ?? [])
        : available.years;
  return years.flatMap((start) =>
    years.filter((end) => start < end).map((end) => ({ start, end })),
  );
}
function years(values: number[]) {
  return [...new Set(values)].sort((a, b) => a - b);
}
function download(data: Report, csv: boolean) {
  const m = data.metadata;
  const rows = [
    "code,topic,year,value,unit,compared_m2,excluded_m2",
    ...m.series.map((v) =>
      [
        m.code,
        m.topic,
        v.year,
        v.value,
        m.unit,
        m.compared_m2,
        m.excluded_m2,
      ].join(","),
    ),
  ];
  const file = new Blob([csv ? rows.join("\r\n") : JSON.stringify(data)], {
    type: csv ? "text/csv;charset=utf-8" : "application/geo+json",
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(file);
  a.download =
    [m.topic, m.code, m.series[0].year, m.series.at(-1)!.year].join("-") +
    (csv ? ".csv" : ".geojson");
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function View({
  data,
  plan,
  token,
}: {
  data: Report;
  plan: boolean;
  token: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [filter, setFilter] = useState<Kind>();
  const [focus, setFocus] = useState<number>();
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  const m = data.metadata;
  const isObject = !!m.survey_id;
  const track = focus === undefined ? undefined : data.features[focus];
  const path = track ? "/" + m.survey_id + "/photos/" + track.id : "";
  useEffect(() => {
    if (!path) return;
    const c = new AbortController();
    let url = "";
    setSrc("");
    setFailed(false);
    read("/surveys" + path, token, c.signal)
      .then((r) => r.blob())
      .then((blob) => {
        if (c.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setSrc(url);
      })
      .catch(() => {
        if (!c.signal.aborted) setFailed(true);
      });
    return () => {
      c.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path, token]);
  const active = data.features
    .map((f, i) => ({ f, i }))
    .filter(({ f }) =>
      filter ? f.properties.kind === filter : f.properties.kind !== "rejected",
    );
  useEffect(() => {
    const bounds = new LngLatBounds();
    const g = m.boundary;
    for (const ring of g.type === "Polygon"
      ? g.coordinates
      : g.coordinates.flat())
      for (const [x, y] of ring) bounds.extend([x, y]);
    const map = new GLMap({
      container: ref.current!,
      style: plan
        ? base
        : {
            ...base,
            sources: {},
            layers: base.layers.filter((l) => l.id === "background"),
          },
      bounds,
      fitBoundsOptions: { padding: 35, maxZoom: 18 },
    });
    const observer = new ResizeObserver(() => map.resize());
    observer.observe(ref.current!);
    map.addControl(new NavigationControl({ showCompass: false }));
    map.once("style.load", () => {
      map.addSource("boundary", {
        type: "geojson",
        data: { type: "Feature", geometry: m.boundary, properties: {} },
      });
      map.addLayer({
        id: "outline",
        type: "line",
        source: "boundary",
        paint: {
          "line-color": "#273c68",
          "line-width": 2,
          "line-dasharray": [3, 2],
        },
      });
      const features = active.map(({ f, i }) => {
        const ring =
          f.geometry.type === "Polygon"
            ? f.geometry.coordinates[0]
            : f.geometry.coordinates[0][0];
        const center = [
          (ring[0][0] + ring[2][0]) / 2,
          (ring[0][1] + ring[2][1]) / 2,
        ];
        return {
          type: "Feature" as const,
          geometry: isObject
            ? { type: "Point" as const, coordinates: center }
            : f.geometry,
          properties: { kind: f.properties.kind, index: i },
        };
      });
      map.addSource("changes", {
        type: "geojson",
        data: { type: "FeatureCollection", features },
      });
      const color: ExpressionSpecification = [
        "match",
        ["get", "kind"],
        "gain",
        colors.gain,
        "loss",
        colors.loss,
        "stable",
        colors.stable,
        "uncertain",
        colors.uncertain,
        colors.excluded,
      ];
      if (isObject) {
        map.addLayer({
          id: "results",
          source: "changes",
          type: "circle",
          paint: {
            "circle-color": color,
            "circle-radius": 7,
            "circle-stroke-width": 2,
            "circle-stroke-color": "white",
          },
        });
        map.on("click", "results", (e) =>
          setFocus(e.features?.[0]?.properties.index),
        );
        map.on(
          "mouseenter",
          "results",
          () => (map.getCanvas().style.cursor = "pointer"),
        );
        map.on(
          "mouseleave",
          "results",
          () => (map.getCanvas().style.cursor = ""),
        );
      } else
        map.addLayer({
          id: "results",
          source: "changes",
          type: "fill",
          paint: {
            "fill-color": color,
            "fill-opacity": 0.78,
            "fill-outline-color": color,
          },
        });
    });
    return () => {
      observer.disconnect();
      map.remove();
    };
  }, [data, plan, filter]);
  const unit = isObject ? m.unit : m.compared_m2 >= 100000 ? "ha" : "m²";
  const val = (v: number) =>
    number(v / (unit === "ha" ? 10000 : 1), isObject ? 0 : 2);
  const first = m.series[0],
    last = m.series.at(-1)!;
  const diff = last.value - first.value;
  const max = Math.max(1, ...m.series.map((d) => d.value));
  const present = active.findIndex((x) => x.i === focus);
  const source = isObject
    ? "IGN · BD ORTHO"
    : m.topic === "buildings"
      ? "DGFiP · Cadastre Etalab"
      : "Impact Observatory · Sentinel-2 · 10 m";
  return (
    <div className="phGrid">
      <div className="phStage">
        <div ref={ref} className="phMap" />
        <div className="phLegend">
          {(Object.keys(colors) as Kind[])
            .filter((k) => data.features.some((f) => f.properties.kind === k))
            .map((k) => (
              <button
                key={k}
                aria-pressed={filter === k}
                onClick={() => {
                  setFilter(k === filter ? undefined : k);
                  setFocus(undefined);
                }}
              >
                <i style={{ background: colors[k] }} />
                {labels[k]}
                {isObject
                  ? " · " +
                    data.features.filter((f) => f.properties.kind === k).length
                  : ""}
              </button>
            ))}
        </div>
        {track && (
          <div className="phPhotos">
            <div>
              <button onClick={() => setFocus(undefined)}>← Carte</button>
              <b>
                {labels[track.properties.kind]} · {present + 1}/{active.length}
              </b>
              <button
                aria-label="Précédent"
                disabled={present <= 0}
                onClick={() => setFocus(active[present - 1].i)}
              >
                <ChevronLeft />
              </button>
              <button
                aria-label="Suivant"
                disabled={present === active.length - 1}
                onClick={() => setFocus(active[present + 1].i)}
              >
                <ChevronRight />
              </button>
            </div>
            <div>
              <strong>{first.year}</strong>
              <strong>{last.year}</strong>
            </div>
            {src ? (
              <img src={src} alt="Photos IGN du même site" />
            ) : (
              <p>{failed ? "Photos indisponibles" : "Lecture des images…"}</p>
            )}
          </div>
        )}
      </div>
      <div className="phPanel">
        <small>
          {m.name} · {first.year} → {last.year}
        </small>
        <h3>{topics[m.topic][0]}</h3>
        <small>Variation nette</small>
        <div className="phNet">
          {diff > 0 ? "+" : ""}
          {val(diff)} <span>{unit}</span>
        </div>
        <small>
          {val(first.value)} → {val(last.value)} {unit}
        </small>
        <div className="phChart">
          {m.series.map((d) => (
            <div
              key={d.year}
              title={d.year + " · " + val(d.value) + " " + unit}
            >
              <b>
                {d.value >= 1000000 && unit === "ha"
                  ? number(d.value / 10000)
                  : val(d.value)}
              </b>
              <i style={{ height: Math.max(1, (d.value / max) * 74) + "px" }} />
              <span>{d.year}</span>
            </div>
          ))}
        </div>
        <div className="phSplit">
          <div>
            {isObject ? "Apparitions possibles" : "Gains"}
            <b>
              {val(m.gain)} {isObject ? "" : unit}
            </b>
          </div>
          <div>
            {isObject ? "Disparitions possibles" : "Pertes"}
            <b>
              {val(m.loss)} {isObject ? "" : unit}
            </b>
          </div>
        </div>
        {isObject && active.length > 0 && (
          <button className="phInspect" onClick={() => setFocus(active[0].i)}>
            Voir les photos · {active.length} cas
          </button>
        )}
        {m.topic === "solar_panel" && (
          <p>
            {m.reviewed
              ? "Comptage après examen visuel. Les signaux écartés restent consultables."
              : "Détections brutes sans validation visuelle."}
          </p>
        )}
        <p>{topics[m.topic][1]}</p>
        <small>
          {source}
          {m.before ? " · " + m.before + " → " + m.after : ""}
          <br />
          Surface commune · {number(m.compared_m2 / 10000, 2)} ha
          <br />
          Surface exclue · {number(m.excluded_m2, 1)} m²
        </small>
        <div className="phExports">
          <button onClick={() => download(data, false)}>
            <Download /> GeoJSON
          </button>
          <button onClick={() => download(data, true)}>
            <Download /> Série CSV
          </button>
        </div>
      </div>
    </div>
  );
}

export function Phenomena({
  initialView,
  token,
  close,
  area,
  plan,
  initial,
}: {
  initialView:
    | "local"
    | "analogues"
    | "atlas"
    | "recoltes"
    | "entrainement"
    | "observatoire";
  token: string;
  close: () => void;
  area?: Area;
  plan: boolean;
  initial: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [view, setView] = useState<
    | "local"
    | "compare"
    | "play"
    | "france"
    | "analogues"
    | "atlas"
    | "recoltes"
    | "entrainement"
    | "observatoire"
  >(initialView);
  const [options, setOptions] = useState<Options>();
  const [topic, setTopic] = useState<Topic>("vegetation");
  const [town, setTown] = useState(initial);
  const [period, setPeriod] = useState([2017, 2023]);
  const [custom, setCustom] = useState(false);
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const eligible =
    options?.towns.filter((t) => pairs(options, topic, t.code).length) ?? [];
  const code =
    eligible.find((t) => t.code === town)?.code ??
    (topic === "climate" ? undefined : eligible[0]?.code);
  const valid = options && code ? pairs(options, topic, code) : [];
  const starts = years(valid.map((p) => p.start));
  const start = starts.includes(period[0]) ? period[0] : starts[0];
  const ends = years(valid.filter((p) => p.start === start).map((p) => p.end));
  const end = ends.includes(period[1]) ? period[1] : ends.at(-1);
  const selected =
    custom && code === initial && !objects(topic) ? area : undefined;
  useEffect(() => {
    ref.current!.showModal();
    const c = new AbortController();
    fetch("/v2/phenomena", {
      headers: { "X-API-Key": token },
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(setOptions)
      .catch(() => {
        if (!c.signal.aborted) setError("Sources indisponibles.");
      });
    return () => c.abort();
  }, [token]);
  useEffect(() => {
    if (view !== "local" || !options || topic === "climate") return;
    setReport(undefined);
    setError("");
    if (!code || !end) return;
    const c = new AbortController();
    fetch("/v2/phenomena", {
      method: "POST",
      headers: { "X-API-Key": token, "Content-Type": "application/json" },
      signal: c.signal,
      body: JSON.stringify({ topic, code, start, end, area: selected }),
    })
      .then((r) => {
        if (!r.ok)
          throw Error(
            r.status === 422
              ? "Pas de surface comparable. Vérifiez la période ou agrandissez la zone."
              : r.status === 429
                ? "Trop de requêtes. Réessayez dans une minute."
                : "Données indisponibles pour cette comparaison.",
          );
        return r.json();
      })
      .then((r) => {
        if (!c.signal.aborted) setReport(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [topic, code, start, end, selected, token, options, view]);
  return (
    <dialog
      ref={ref}
      className="phDialog"
      aria-label="Évolutions du territoire"
      onCancel={(e) => {
        e.stopPropagation();
        close();
      }}
    >
      <div className="phHead">
        <button onClick={close}>
          <ArrowLeft /> Retour
        </button>
        <h2>
          <Layers />
          Évolutions du territoire
        </h2>
        <nav className="phViews" aria-label="Vue des évolutions">
          <button
            aria-pressed={view === "local"}
            onClick={() => setView("local")}
          >
            Par commune
          </button>
          <button
            aria-pressed={view === "compare"}
            onClick={() => setView("compare")}
          >
            Comparer
          </button>
          <button
            aria-pressed={view === "play"}
            onClick={() => setView("play")}
          >
            Animer
          </button>
          <button
            aria-pressed={view === "france"}
            onClick={() => setView("france")}
          >
            France
          </button>
          <button
            aria-pressed={view === "analogues"}
            onClick={() => setView("analogues")}
          >
            Analogues
          </button>
          <button
            aria-pressed={view === "atlas"}
            onClick={() => setView("atlas")}
          >
            Atlas
          </button>
          <button
            aria-pressed={view === "recoltes"}
            onClick={() => setView("recoltes")}
          >
            Récoltes
          </button>
          <button
            aria-pressed={view === "entrainement"}
            onClick={() => setView("entrainement")}
          >
            Entraînement
          </button>
          <button
            aria-pressed={view === "observatoire"}
            onClick={() => setView("observatoire")}
          >
            Observatoire
          </button>
        </nav>
      </div>
      {view === "observatoire" ? (
        <Observatory token={token} />
      ) : view === "entrainement" ? (
        <Training token={token} />
      ) : view === "recoltes" ? (
        <Harvest token={token} />
      ) : view === "atlas" ? (
        <Atlas token={token} initial={area} />
      ) : view === "analogues" ? (
        <Analogues token={token} />
      ) : view === "france" ? (
        <France token={token} initial={area} />
      ) : view === "play" ? (
        <Playback token={token} initial={town} />
      ) : view === "compare" ? (
        <Territories
          token={token}
          open={(code, t, a, b) => {
            setReport(undefined);
            setTown(code);
            setTopic(t);
            setPeriod([a, b]);
            setCustom(false);
            setView("local");
          }}
        />
      ) : (
        <>
          <div className="phControls">
            <label>
              Phénomène
              <select
                value={topic}
                onChange={(e) => {
                  const t = e.target.value as Topic;
                  if (t === "climate" || topic === "climate") {
                    setPeriod(t === "climate" ? [2016, 2025] : [2017, 2023]);
                    setReport(undefined);
                    setError("");
                    setCustom(false);
                  }
                  setTopic(t);
                }}
              >
                {(Object.keys(topics) as Topic[]).map((t) => (
                  <option key={t} value={t}>
                    {topics[t][0]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Commune
              <select
                value={code ?? ""}
                onChange={(e) => {
                  setTown(e.target.value);
                  setCustom(false);
                }}
              >
                {!code && (
                  <option value="" disabled>
                    Choisir une commune
                  </option>
                )}
                {eligible.map((t) => (
                  <option value={t.code} key={t.code}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Début
              <select
                value={start ?? ""}
                onChange={(e) => setPeriod([+e.target.value, end ?? 0])}
              >
                {starts.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label>
              Fin
              <select
                value={end ?? ""}
                onChange={(e) => setPeriod([start, +e.target.value])}
              >
                {ends.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            {topic !== "climate" &&
              area &&
              code === initial &&
              !objects(topic) && (
                <button
                  aria-pressed={custom}
                  onClick={() => setCustom(!custom)}
                >
                  Zone sélectionnée
                </button>
              )}
          </div>
          {topic === "climate" && code && end ? (
            <Climate
              key={[code, start, end].join("-")}
              code={code}
              start={start}
              end={end}
              token={token}
            />
          ) : report ? (
            <View
              key={[topic, code, start, end, !!selected].join("-")}
              data={report}
              token={token}
              plan={plan}
            />
          ) : (
            <p role="status">
              {error ||
                (!code && options
                  ? topic === "climate"
                    ? "Maille indisponible pour cette commune. Choisissez une commune couverte."
                    : "Aucune édition disponible pour ce phénomène."
                  : "Calcul des évolutions…")}
            </p>
          )}
        </>
      )}{" "}
    </dialog>
  );
}
