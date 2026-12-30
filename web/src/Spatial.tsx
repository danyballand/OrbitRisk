import { useEffect, useRef, useState } from "react";
import {
  Map as GLMap,
  LngLatBounds,
  NavigationControl,
  type ExpressionSpecification,
} from "maplibre-gl";
import type { FeatureCollection, MultiPolygon, Point, Polygon } from "geojson";
import { ArrowLeft, Download } from "lucide-react";
import { base } from "./Map";
import type { Dataset } from "./Catalog";
import { number, sign, type Area } from "./data";
import "./spatial.css";

type Values = {
  used: number;
  total: number;
  before: number | null;
  after: number | null;
  delta: number | null;
};
type Row = Values & {
  rank: number | null;
  name: string;
  code: string;
  status: "ok" | "empty" | "incomplete";
  unusual: boolean;
  moved?: boolean;
  valid_years?: number;
};
type Pair = { code: string; name: string; x: number; y: number };
type Report = FeatureCollection<Point | Polygon | MultiPolygon, Row> & {
  summary: Values;
  sources: Dataset[];
  start: number;
  split: number;
  end: number;
  limits: number[] | null;
  outside: number;
  ambiguous: number;
  association: { r: number | null; pairs: Pair[] } | null;
};
const labels = {
  ok: "Comparables",
  empty: "Sans site",
  incomplete: "Suivi insuffisant",
};
const n = (v: number | null) => (v == null ? "—" : number(v, 2));
const signed = (v: number | null) =>
  v == null ? "—" : sign(v) + number(Math.abs(v), 2);
const metric = (d: Dataset) =>
  d.topic === "precipitation"
    ? "Cumul annuel moyen de pluie"
    : d.topic === "temperature"
      ? "Température moyenne annuelle"
      : d.title;
const first = (d: Dataset) => Number(d.start_date.slice(0, 4));
const last = (d: Dataset) => Number(d.end_date.slice(0, 4));

function HeatMap({
  report,
  plan,
  area,
  selected,
  select,
}: {
  report: Report;
  plan: boolean;
  area?: Area;
  selected?: string;
  select: (code: string) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const alive = useRef(false);
  const [map, setMap] = useState<GLMap>();
  const limit = Math.max(
    0,
    ...report.features.map((f) => Math.abs(f.properties.delta ?? 0)),
  );
  useEffect(() => {
    const bounds = new LngLatBounds();
    for (const { geometry: g } of area ? [area] : report.features) {
      if (g.type === "Point")
        bounds.extend([g.coordinates[0], g.coordinates[1]]);
      else
        for (const ring of g.type === "Polygon"
          ? g.coordinates
          : g.coordinates.flat())
          for (const [x, y] of ring) bounds.extend([x, y]);
    }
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
      fitBoundsOptions: { padding: 40, maxZoom: 15 },
    });
    m.addControl(new NavigationControl({ showCompass: false }));
    const observer = new ResizeObserver(() => m.resize());
    observer.observe(ref.current!);
    m.on("load", () => {
      m.addSource("changes", {
        type: "geojson",
        data: report,
        promoteId: "code",
      });
      const color: ExpressionSpecification = [
        "case",
        ["==", ["get", "status"], "empty"],
        "#cbd4df",
        ["==", ["get", "status"], "incomplete"],
        "#7a8295",
        [
          "interpolate",
          ["linear"],
          ["get", "delta"],
          -(limit || 1),
          "#c44320",
          0,
          "#fff4d4",
          limit || 1,
          "#1354cd",
        ],
      ];
      m.addLayer({
        id: "zones",
        source: "changes",
        type: "fill",
        filter: ["==", "$type", "Polygon"],
        paint: {
          "fill-color": color,
          "fill-opacity": [
            "case",
            ["==", ["get", "status"], "empty"],
            0.34,
            0.84,
          ],
        },
      });
      m.addLayer({
        id: "borders",
        source: "changes",
        type: "line",
        filter: ["==", "$type", "Polygon"],
        paint: {
          "line-width": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            3,
            0.7,
          ],
          "line-color": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            "#101c36",
            "#9099ae",
          ],
        },
      });
      m.addLayer({
        id: "stations",
        source: "changes",
        type: "circle",
        filter: ["==", "$type", "Point"],
        paint: {
          "circle-color": color,
          "circle-radius": ["case", ["==", ["get", "status"], "ok"], 9, 5],
          "circle-stroke-width": 2,
          "circle-stroke-color": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            "#101c36",
            "#fff",
          ],
        },
      });
      if (area) {
        m.addSource("area", { type: "geojson", data: area });
        m.addLayer({
          id: "area",
          source: "area",
          type: "line",
          paint: {
            "line-width": 2,
            "line-color": "#101c36",
            "line-dasharray": [4, 3],
          },
        });
      }
      m.on("click", (e) => {
        const f = m.queryRenderedFeatures(e.point, {
          layers: ["stations", "zones"],
        })[0];
        if (f) select(f.properties.code);
      });
      alive.current = true;
      setMap(m);
    });
    return () => {
      observer.disconnect();
      alive.current = false;
      m.remove();
    };
  }, [report, plan, area, limit, select]);
  useEffect(() => {
    if (!map || !selected || !map.getSource("changes")) return;
    const target = { source: "changes", id: selected };
    map.setFeatureState(target, { selected: true });
    return () => {
      if (alive.current && map.getSource("changes"))
        map.setFeatureState(target, { selected: false });
    };
  }, [map, selected]);
  return (
    <div className="heatBox">
      <div ref={ref} className="heatMap" />
      <div className="heatLegend">
        {report.summary.used > 0 && (
          <div>
            −{n(limit)}
            <i />+{n(limit)} {report.sources[0].unit}
          </div>
        )}
        <small>
          Gris clair · sans site &nbsp; Gris foncé · suivi insuffisant{" "}
          {plan && " · © IGN"}
        </small>
      </div>
    </div>
  );
}

function Scatter({ report: r }: { report: Report }) {
  const { pairs, r: coef } = r.association!;
  const range = (key: "x" | "y") =>
    Math.max(0.01, ...pairs.map((p) => Math.abs(p[key])));
  const x = range("x"),
    y = range("y");
  return (
    <div className="scatter">
      <b>Écarts par site · {pairs.length} paires</b>
      <p>
        Corrélation de Pearson{" "}
        {coef == null ? "non calculable" : "r = " + number(coef, 3)}
      </p>
      {pairs.length > 0 && (
        <>
          <small>
            Y · {metric(r.sources[1])} ({r.sources[1].unit})
          </small>
          <svg
            viewBox="0 0 430 280"
            role="img"
            aria-label="Nuage de points des écarts"
          >
            <path d="M50 132H410 M230 14V250" stroke="#92a1bb" />
            <text x="4" y="23">
              {n(y)}
            </text>
            <text x="4" y="250">
              −{n(y)}
            </text>
            <text x="50" y="272">
              −{n(x)}
            </text>
            <text textAnchor="end" x="410" y="272">
              {n(x)}
            </text>
            {pairs.map((p) => (
              <circle
                key={p.code}
                cx={230 + (p.x / x) * 174}
                cy={132 - (p.y / y) * 112}
                r="5.5"
                fill="#325bdc"
                stroke="white"
              >
                <title>
                  {p.name} · {signed(p.x)} / {signed(p.y)}
                </title>
              </circle>
            ))}
          </svg>
          <small>
            X · {metric(r.sources[0])} ({r.sources[0].unit})
          </small>
        </>
      )}
      <p>
        Un point par site fixe complet pour les deux indicateurs. Le coefficient
        compare leurs évolutions entre périodes. Il faut trois paires et deux
        indicateurs variables. Une corrélation ne prouve pas une causalité.
      </p>
    </div>
  );
}

function Results({
  report: r,
  plan,
  area,
}: {
  report: Report;
  plan: boolean;
  area?: Area;
}) {
  const [selected, select] = useState("");
  const [filter, setFilter] = useState("ok");
  const [reverse, setReverse] = useState(false);
  const [plot, setPlot] = useState(false);
  const [search, setSearch] = useState("");
  const rows = r.features.map((f) => f.properties);
  const unit = r.sources[0].unit;
  const current = rows.find((p) => p.code === selected);
  const ordered = rows
    .filter(
      (p) =>
        (filter === "unusual" ? p.unusual : p.status === filter) &&
        p.name.toLowerCase().includes(search.toLowerCase()),
    )
    .sort((a, b) =>
      a.rank != null && b.rank != null
        ? (reverse ? -1 : 1) * (a.rank - b.rank)
        : a.name.localeCompare(b.name),
    );
  function save() {
    const a = document.createElement("a");
    a.download =
      "comparaison-" +
      r.sources[0].topic +
      "-" +
      r.start +
      "-" +
      r.end +
      ".geojson";
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify({ ...r, area })], {
        type: "application/geo+json",
      }),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <>
      <div className="statSummary">
        <div>
          <small>
            {area
              ? "Sélection"
              : r.sources[0].territory === "33"
                ? "Gironde"
                : r.sources[0].territory}{" "}
            · sites complets
          </small>
          <b>
            {r.summary.used} / {r.summary.total}
          </b>
        </div>
        <div>
          <small>
            {r.start} – {r.split}
          </small>
          <b>
            {n(r.summary.before)} {unit}
          </b>
        </div>
        <div>
          <small>
            {r.split + 1} – {r.end}
          </small>
          <b>
            {n(r.summary.after)} {unit}
          </b>
        </div>
        <div>
          <small>Écart des moyennes</small>
          <b>
            {signed(r.summary.delta)} {unit}
          </b>
        </div>
        <button onClick={save}>
          <Download />
          GeoJSON
        </button>
      </div>
      <div className="statBody">
        <div className="statVisual">
          <div className="statTabs">
            <button aria-pressed={!plot} onClick={() => setPlot(false)}>
              Carte des écarts
            </button>
            {r.association && (
              <button aria-pressed={plot} onClick={() => setPlot(true)}>
                Corrélation · {r.association.pairs.length} paires
              </button>
            )}
          </div>
          {plot ? (
            <Scatter report={r} />
          ) : r.features.length ? (
            <HeatMap
              report={r}
              area={area}
              plan={plan}
              selected={selected}
              select={select}
            />
          ) : (
            <p>Aucun site dans la sélection.</p>
          )}
        </div>
        <div className="rankings">
          <div className="statControls">
            <select
              aria-label="État des territoires"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              {Object.entries(labels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v} ({rows.filter((p) => p.status === k).length})
                </option>
              ))}
              <option value="unusual">
                Atypiques ({rows.filter((p) => p.unusual).length})
              </option>
            </select>
            <button
              title="Inverser le classement"
              onClick={() => setReverse(!reverse)}
            >
              {reverse ? "Baisses ↑" : "Hausses ↓"}
            </button>
          </div>
          <input
            aria-label="Rechercher un territoire"
            placeholder="Rechercher un lieu…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {current && (
            <div className="statDetail">
              <b>{current.name}</b> · {current.code}{" "}
              {current.delta != null && (
                <strong>
                  {" "}
                  · {signed(current.delta)} {unit}
                </strong>
              )}
              <br />
              {current.used
                ? n(current.before) + " → " + n(current.after) + " " + unit
                : current.moved
                  ? "Site déplacé"
                  : labels[current.status]}{" "}
              · {current.used}/{current.total} sites complets
              {current.valid_years != null &&
                " · " + current.valid_years + " années complètes"}
            </div>
          )}
          <div className="rankList">
            {ordered.map((p) => (
              <button
                key={p.code}
                aria-pressed={selected === p.code}
                onClick={() => {
                  select(p.code);
                  setPlot(false);
                }}
              >
                <small>{p.rank ?? "–"}</small>
                <span>
                  {p.name}
                  {p.unusual ? " · atypique" : ""}
                </span>
                <b>{p.delta == null ? "—" : signed(p.delta) + " " + unit}</b>
              </button>
            ))}
            {!ordered.length && (
              <p>
                {filter === "unusual" && !r.limits
                  ? "Détection indisponible pour ce groupe."
                  : "Aucun résultat pour ce filtre."}
              </p>
            )}
          </div>
        </div>
      </div>
      <details className="statNotes">
        <summary>Couverture et méthode</summary>
        <p>
          Moyenne des sites fixes disposant de toutes les années, à poids égal.
          Écart = deuxième période moins première période. Les cellules
          utilisent leur centre. Une commune colorée résume ses sites mesurés.
          Les valeurs ne sont pas interpolées. Les zones vides ne comptent pas
          comme zéro.
        </p>
        {r.sources.some((d) => d.topic === "contours_communaux") && (
          <p>
            Contours fixes du {r.sources.at(-1)?.start_date}. Sites non
            attribués aux communes · {r.outside} hors limites, {r.ambiguous}{" "}
            ambigus. Le bilan global inclut tous les sites complets de la
            sélection.
          </p>
        )}
        <p>
          Un écart est signalé au-delà de 1,5 intervalle interquartile sous le
          premier quartile ou au-dessus du troisième, avec au moins huit
          résultats et une dispersion positive.{" "}
          {r.limits &&
            "Bornes · " + n(r.limits[0]) + " à " + n(r.limits[1]) + " " + unit}
        </p>
        {r.sources.map((d) => (
          <div key={d.key}>
            {d.title} · {d.source} · {d.key}
          </div>
        ))}
      </details>
    </>
  );
}

export function Spatial({
  items,
  area,
  plan,
  token,
  close,
}: {
  items: Dataset[];
  area?: Area;
  plan: boolean;
  token: string;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const datasets = items.filter(
    (d) => d.kind !== "vector" && first(d) < last(d),
  );
  const initial =
    datasets
      .slice()
      .reverse()
      .find((d) => d.topic === "precipitation") ?? datasets[0];
  const [d, setDataset] = useState(initial);
  const [range, setRange] = useState([
    first(d),
    Math.floor((first(d) + last(d) - 1) / 2),
    last(d),
  ]);
  const [zone, setZone] = useState(false);
  const [town, setTown] = useState(false);
  const borders = items
    .filter(
      (b) => b.topic === "contours_communaux" && b.territory === d.territory,
    )
    .at(-1);
  const options = datasets.filter(
    (o) =>
      o.topic !== d.topic &&
      o.kind === d.kind &&
      o.territory === d.territory &&
      first(o) <= range[0] &&
      last(o) >= range[2],
  );
  const [other, setOther] = useState(
    options.find((o) => o.topic === "temperature")?.key ?? "",
  );
  const secondary = options.some((o) => o.key === other) ? other : "";
  const [error, setError] = useState("");
  const [report, setReport] = useState<Report>();
  const [start, split, end] = range;
  const params = new URLSearchParams({
    start: String(start),
    split: String(split),
    end: String(end),
  });
  if (town && borders) params.set("boundaries", borders.key);
  if (secondary) params.set("secondary", secondary);
  const url = "/v2/catalog/" + d.key + "/spatial?" + params;
  useEffect(() => {
    dialog.current!.showModal();
  }, []);
  useEffect(() => {
    const c = new AbortController();
    setReport(undefined);
    setError("");
    const timer = setTimeout(
      () =>
        fetch(url, {
          method: "POST",
          headers: { "X-API-Key": token, "Content-Type": "application/json" },
          body: JSON.stringify(zone ? area : null),
          signal: c.signal,
        })
          .then(async (res) => {
            if (!res.ok)
              throw new Error(
                res.status === 429
                  ? "Limite atteinte. Réessayez dans une minute."
                  : res.status === 422
                    ? "Vérifiez les périodes et la fréquence annuelle des grilles."
                    : "Comparaison indisponible.",
              );
            const data = await res.json();
            if (!c.signal.aborted) setReport(data);
          })
          .catch((e) => {
            if (!c.signal.aborted) setError(e.message);
          }),
      200,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [url, zone, token, area]);
  return (
    <dialog
      className="spatial"
      aria-label="Comparaison territoriale"
      ref={dialog}
      onCancel={(e) => {
        e.stopPropagation();
        close();
      }}
    >
      <div className="statTitle">
        <button onClick={close}>
          <ArrowLeft />
          Catalogue
        </button>
        <h2>Comparaison territoriale</h2>
      </div>
      <div className="statControls">
        <label>
          Indicateur
          <select
            value={d.key}
            onChange={(e) => {
              const next = datasets.find((x) => x.key === e.target.value)!;
              setDataset(next);
              setOther("");
              setTown(false);
              setRange([
                first(next),
                Math.floor((first(next) + last(next) - 1) / 2),
                last(next),
              ]);
            }}
          >
            {datasets.map((o) => (
              <option key={o.key} value={o.key}>
                {metric(o)} · {o.territory} · {o.key}
              </option>
            ))}
          </select>
        </label>
        <label>
          Découpage
          <select
            value={town ? "town" : "site"}
            onChange={(e) => setTown(e.target.value === "town")}
          >
            <option value="site">
              {d.kind === "raster" ? "Cellules" : "Stations"}
            </option>
            {borders && <option value="town">Communes</option>}
          </select>
        </label>
        {["Début", "Année charnière", "Fin"].map((title, i) => (
          <label key={title}>
            {title}
            <select
              value={range[i]}
              onChange={(e) =>
                setRange(
                  range.map((v, j) => (i === j ? Number(e.target.value) : v)),
                )
              }
            >
              {Array.from(
                { length: last(d) - first(d) + 1 },
                (_, j) => first(d) + j,
              ).map((y) => (
                <option
                  key={y}
                  value={y}
                  disabled={
                    i === 0
                      ? y > split
                      : i === 1
                        ? y < start || y >= end
                        : y <= split
                  }
                >
                  {y}
                </option>
              ))}
            </select>
          </label>
        ))}
        <label>
          Corréler avec
          <select value={secondary} onChange={(e) => setOther(e.target.value)}>
            <option value="">Aucun</option>
            {options.map((o) => (
              <option key={o.key} value={o.key}>
                {metric(o)} · {o.key}
              </option>
            ))}
          </select>
        </label>
        {area && (
          <label>
            <input
              type="checkbox"
              checked={zone}
              onChange={(e) => setZone(e.target.checked)}
            />{" "}
            Zone sélectionnée
          </label>
        )}
      </div>
      {report ? (
        <Results report={report} plan={plan} area={zone ? area : undefined} />
      ) : (
        <p role="status">{error || "Calcul des écarts…"}</p>
      )}
    </dialog>
  );
}
