import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Download } from "lucide-react";
import type { Dataset } from "./Catalog";
import { number, type Area } from "./data";
import "./series.css";

type Sample = {
  date: string;
  value: number | null;
  count: number;
  anomaly: number | null;
};
type Trace = {
  cadence: "day" | "month" | "year" | "frame";
  points: Sample[];
  slope: number | null;
  missing: number;
};
type Report = { sites: Record<string, string>; site: string; series: Trace[] };
const names = { year: "Années", month: "Mois", day: "Jours", frame: "Images" };
const show = (n: number | null) => (n == null ? "—" : number(n, 2));
const signed = (n: number | null) =>
  n == null ? "—" : (n > 0 ? "+" : "") + show(n);

function Comparison({ points, unit }: { points: Sample[]; unit: string }) {
  const split = Math.floor(points.length / 2);
  const [limits, setLimits] = useState([
    0,
    split - 1,
    split,
    points.length - 1,
  ]);
  const windows = [
    points.slice(limits[0], limits[1] + 1),
    points.slice(limits[2], limits[3] + 1),
  ];
  const means = windows.map((w) =>
    w.every((p) => p.value != null)
      ? w.reduce((s, p) => s + p.value!, 0) / w.length
      : null,
  );
  return (
    <div className="seriesCompare">
      {windows.map((w, i) => (
        <div key={i}>
          <small>
            Période {i + 1} · {w.filter((p) => p.value != null).length}/
            {w.length} années complètes
          </small>
          <div>
            {[2 * i, 2 * i + 1].map((k) => (
              <select
                key={k}
                aria-label={(k % 2 ? "Fin" : "Début") + " période " + (i + 1)}
                value={limits[k]}
                onChange={(e) =>
                  setLimits(
                    limits.map((v, j) =>
                      j === k ? Number(e.target.value) : v,
                    ),
                  )
                }
              >
                {points.map((p, j) => (
                  <option
                    key={p.date}
                    value={j}
                    disabled={
                      (k > 0 && j < limits[k - 1] + (k === 2 ? 1 : 0)) ||
                      (k < 3 && j > limits[k + 1] - (k === 1 ? 1 : 0))
                    }
                  >
                    {p.date.slice(0, 4)}
                  </option>
                ))}
              </select>
            ))}
          </div>
          <b>{means[i] == null ? "Incomplète" : show(means[i]) + " " + unit}</b>
        </div>
      ))}
      <div>
        <small>Écart des moyennes</small>
        <b>
          {means[0] != null && means[1] != null
            ? signed(means[1] - means[0]) + " " + unit
            : "Non calculé"}
        </b>
      </div>
    </div>
  );
}

function Chart({ trace, d, site }: { trace: Trace; d: Dataset; site: string }) {
  const [delta, setDelta] = useState(false);
  const [index, setIndex] = useState(trace.points.length - 1);
  const { points, cadence } = trace;
  const unit = d.unit!;
  const current = points[index];
  const values = points.map((p) => (delta ? p.anomaly : p.value));
  const valid = values.filter((v): v is number => v != null);
  const lo = Math.min(...valid, 0),
    hi = Math.max(...valid, 0) || (lo === 0 ? 1 : 0);
  const positions = points.map((p, i) =>
    cadence === "frame" ? Date.parse(p.date) : i,
  );
  const x = (i: number) =>
    64 +
    (698 * (positions[i] - positions[0])) /
      Math.max(1, positions[positions.length - 1] - positions[0]);
  const y = (v: number) => 24 + (176 * (hi - v)) / (hi - lo);
  const label = (p: Sample) =>
    p.date.slice(0, cadence === "year" ? 4 : cadence === "month" ? 7 : 10);
  const path = values
    .map((v, i) =>
      v == null
        ? ""
        : (i === 0 || values[i - 1] == null ? "M" : "L") + x(i) + " " + y(v),
    )
    .join(" ");
  const ticks: number[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    if (
      x(i) < 680 &&
      (!ticks.length || x(i) - x(ticks[ticks.length - 1]) >= 96)
    )
      ticks.push(i);
  }
  function download() {
    const lines = [
      "date,value,anomaly,count,unit,site,dataset,sha256",
      ...points.map((p) =>
        [p.date, p.value, p.anomaly, p.count, unit, site, d.key, d.sha256]
          .map((v) => '"' + String(v ?? "").replaceAll('"', '""') + '"')
          .join(","),
      ),
    ];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([lines.join("\n")], { type: "text/csv" }),
    );
    a.download = d.key + "-" + cadence + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <>
      <div className="seriesLine">
        <b>
          {points.length - trace.missing}/{points.length} valeurs · {unit}
        </b>
        {trace.slope != null && (
          <span>
            Tendance linéaire {signed(trace.slope)} {unit}/an
          </span>
        )}
        <button aria-pressed={delta} onClick={() => setDelta(!delta)}>
          {delta ? "Voir les valeurs" : "Voir les écarts"}
        </button>
      </div>
      {!valid.length && (
        <p role="status">
          {delta
            ? "Référence insuffisante pour calculer les écarts."
            : "Aucune valeur complète pour cette fréquence."}
        </p>
      )}
      <svg
        className="seriesPlot"
        viewBox="0 0 800 238"
        role="img"
        aria-label="Évolution au fil du temps"
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const cursor = ((e.clientX - r.left) * 800) / r.width;
          setIndex(
            positions.reduce(
              (best, _, i) =>
                Math.abs(x(i) - cursor) < Math.abs(x(best) - cursor) ? i : best,
              0,
            ),
          );
        }}
      >
        {[0, 1, 2, 3, 4].map((t) => {
          const v = lo + (t * (hi - lo)) / 4;
          return (
            <g key={t}>
              <line x1="64" x2="762" y1={y(v)} y2={y(v)} stroke="#e1e6f0" />
              <text x="54" y={y(v) + 4} textAnchor="end">
                {number(v, 1)}
              </text>
            </g>
          );
        })}
        {[...ticks, points.length - 1].map((i) => (
          <text key={i} x={x(i)} y="226" textAnchor="middle">
            {label(points[i])}
          </text>
        ))}
        <line x1="64" x2="762" y1={y(0)} y2={y(0)} stroke="#8c9bbb" />
        <path d={path} fill="none" stroke="#315ce8" strokeWidth="2.6" />
        {values.map(
          (v, i) =>
            v != null &&
            (points.length <= 150 ||
              (values[i - 1] == null && values[i + 1] == null)) && (
              <circle
                key={i}
                cx={x(i)}
                cy={y(v)}
                r={points.length > 30 ? 2 : 4}
                fill="#315ce8"
              />
            ),
        )}
        <line
          x1={x(index)}
          x2={x(index)}
          y1="15"
          y2="202"
          stroke="#667797"
          strokeDasharray="4 4"
        />
        {values[index] != null && (
          <circle
            cx={x(index)}
            cy={y(values[index]!)}
            r="6"
            stroke="white"
            strokeWidth="2"
            fill="#143795"
          />
        )}
      </svg>
      <input
        type="range"
        aria-label="Parcourir les observations"
        min="0"
        max={points.length - 1}
        value={index}
        onChange={(e) => setIndex(+e.target.value)}
      />
      <div className="seriesLine">
        <b>
          {label(current)} ·{" "}
          {current.value == null
            ? "Donnée absente"
            : show(current.value) + " " + unit}
        </b>
        <span>
          Écart {signed(current.anomaly)} {unit}
        </span>
        {d.kind === "raster" ? (
          <span>{current.count} cellules</span>
        ) : (
          cadence === "year" && <span>{current.count}/12 mois</span>
        )}
        <button onClick={download}>
          <Download />
          CSV
        </button>
      </div>
      {cadence === "year" && points.length >= 2 && (
        <Comparison points={points} unit={unit} />
      )}
      <p>
        Les écarts sont calculés sur au moins trois valeurs disponibles{" "}
        {cadence === "month" ? "du même mois" : "de la série"}.{" "}
        {cadence === "year"
          ? "La pente utilise les années complètes disponibles. Les comparaisons exigent deux périodes complètes."
          : ""}{" "}
        {d.kind === "raster"
          ? "Moyenne non pondérée des cellules renseignées. Les cellules vides sont exclues."
          : ""}
      </p>
    </>
  );
}

export function Series({
  dataset: d,
  token,
  close,
  area,
}: {
  dataset: Dataset;
  token: string;
  close: () => void;
  area?: Area;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [site, setSite] = useState("");
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState("");
  const [zone, setZone] = useState(false);
  const [mode, setMode] = useState(0);
  useEffect(() => {
    ref.current!.showModal();
  }, []);
  useEffect(() => {
    const c = new AbortController();
    setError("");
    setReport(undefined);
    fetch(
      "/v2/catalog/" +
        d.key +
        "/series" +
        (site ? "?site=" + encodeURIComponent(site) : ""),
      {
        method: "POST",
        headers: { "X-API-Key": token, "Content-Type": "application/json" },
        body: JSON.stringify(zone ? area : null),
        signal: c.signal,
      },
    )
      .then(async (r) => {
        if (!r.ok)
          throw new Error(
            r.status === 404
              ? "Aucune station ou cellule centrée dans cette zone."
              : r.status === 429
                ? "Limite atteinte. Réessayez dans une minute."
                : "Série indisponible pour cette sélection.",
          );
        const result = await r.json();
        if (!c.signal.aborted) setReport(result);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [site, zone, token, d, area]);
  return (
    <dialog
      className="seriesDialog"
      aria-label="Série temporelle"
      ref={ref}
      onCancel={(event) => {
        event.stopPropagation();
        close();
      }}
    >
      <button onClick={close}>
        <ArrowLeft />
        Catalogue
      </button>
      <h2>{d.title}</h2>
      {d.topic === "rain_grid" && (
        <p>
          Chaque maille de 10 km représente le cumul des stations suivies sur
          dix ans, sans interpolation entre les stations.
        </p>
      )}
      <small>
        {d.source} · {d.start_date} → {d.end_date}
      </small>
      {area && (
        <label>
          <input
            type="checkbox"
            checked={zone}
            onChange={() => {
              setSite("");
              setZone(!zone);
            }}
          />{" "}
          Limiter aux centres dans la sélection de la carte
        </label>
      )}
      {!report ? (
        <p role="status">{error || "Calcul de la série…"}</p>
      ) : (
        <>
          <div className="seriesLine">
            <select
              aria-label="Site étudié"
              value={report.site}
              onChange={(e) => setSite(e.target.value)}
            >
              {Object.entries(report.sites)
                .sort((a, b) =>
                  a[0] === "all"
                    ? -1
                    : b[0] === "all"
                      ? 1
                      : a[1].localeCompare(b[1]),
                )
                .map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                    {v !== k && k !== "all" ? " · " + k : ""}
                  </option>
                ))}
            </select>
            <div>
              {report.series.map((s, i) => (
                <button
                  key={i}
                  aria-pressed={i === mode}
                  onClick={() => setMode(i)}
                >
                  {names[s.cadence]}
                </button>
              ))}
            </div>
          </div>
          <Chart
            key={mode}
            trace={report.series[mode]}
            d={d}
            site={report.site}
          />
        </>
      )}
    </dialog>
  );
}
