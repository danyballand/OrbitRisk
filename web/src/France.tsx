import { useCallback, useEffect, useRef, useState } from "react";
import { Download, Pause, Play, Pentagon, Search, X } from "lucide-react";
import type { Position, FeatureCollection } from "geojson";
import { type Area, number as n, polygon } from "./data";
import { FranceMap } from "./FranceMap";
import "./france.css";

const land = {
  built: "Bâti",
  vegetation: "Végétation",
  trees: "Arbres",
  water: "Eau",
};
const climate = {
  dry: "Mois secs",
  temp: "Température moyenne",
  rain: "Pluie annuelle",
};
const labels = { ...land, ...climate };
export type Metric = keyof typeof labels;
type Family = "land" | "climate";
type Match = { name: string; code: string; department: string };
type Summary = {
  id: string;
  code: string | null;
  name: string;
  family: Family;
  start: number;
  end: number;
  annual: ({ year: number } & Record<Metric, number>)[];
};
export type FranceReport = Summary & {
  zone: Area;
  source: string;
  grid?: FeatureCollection;
  cell_m?: number;
  compared_ha?: number;
  excluded_ha?: number;
  lat?: number;
  lon?: number;
};
type Job = {
  state?: "running" | "cancelled" | "finished";
  index: number;
  total: number;
  current: string;
  detail: string;
  results: Summary[];
  errors: { name: string; reason: string }[];
  stopping?: boolean;
};
const units = (metric: Metric) =>
  metric === "temp"
    ? "°C"
    : metric === "rain"
      ? "mm"
      : metric === "dry"
        ? "mois"
        : "ha";
const signed = (v: number) => (v > 0 ? "+" : "") + n(v, 2);
const familyOf = (key: Metric) => (key in land ? "land" : "climate");
const textError = (e: unknown) =>
  e instanceof Error ? e.message : "Erreur de chargement.";
function download(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function csv(rows: Summary[], metric: Metric) {
  const lines = [
    "code,territoire,indicateur,annee,valeur,unite,id",
    ...rows.flatMap((r) =>
      r.annual.map((y) => {
        const name = r.name.replace(/^\s*[=+@-]/, "'$&").replaceAll('"', '""');
        return [
          r.code,
          '"' + name + '"',
          metric,
          y.year,
          y[metric],
          units(metric),
          r.id,
        ].join(",");
      }),
    ),
  ];
  download(
    new Blob([lines.join("\r\n")], { type: "text/csv;charset=utf-8" }),
    "france-" + metric + ".csv",
  );
}

export function France({ token, initial }: { token: string; initial?: Area }) {
  const [zones, setZones] = useState<Area[]>([]);
  const [points, draw] = useState<Position[]>();
  const [name, rename] = useState("Zone dessinée");
  const [q, query] = useState("");
  const [matches, suggest] = useState<Match[]>([]);
  const [count, total] = useState(0);
  const [history, archive] = useState<Summary[]>([]);
  const [metric, choose] = useState<Metric>("built");
  const [start, from] = useState(2017),
    [end, to] = useState(2023);
  const [job, update] = useState<Job>();
  const [batch, group] = useState<Summary[]>([]);
  const [report, display] = useState<FranceReport>();
  const [index, seek] = useState(0);
  const [playing, play] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [resume, track] = useState(0);
  const family = familyOf(metric);
  const weather = family === "climate";
  const years = Array.from(
    { length: weather ? 35 : 7 },
    (_, i) => (weather ? 1991 : 2017) + i,
  );
  const free = zones.length === 1 && !zones[0].properties?.code;
  const running = job?.state === "running";
  const locked = busy || running;
  const active = useRef(false);
  const api = useCallback(
    async <T,>(path: string, init: RequestInit = {}): Promise<T> => {
      const r = await fetch("/v2/france/" + path, {
        ...init,
        headers: { "X-API-Key": token, "Content-Type": "application/json" },
      });
      if (!r.ok) {
        if (r.status === 422)
          throw Error(
            "Vérifiez la période et le tracé du polygone. Les côtés ne doivent pas se croiser.",
          );
        if (r.status === 403)
          throw Error(
            "Accès local requis. Ouvrez OrbitRisk avec le lanceur local.",
          );
        const msg = await r.json().catch(() => ({}));
        throw Error(
          typeof msg.detail === "string" ? msg.detail : "Service indisponible.",
        );
      }
      return r.json();
    },
    [token],
  );
  function reset() {
    display(undefined);
    group([]);
    play(false);
    seek(0);
    fail("");
    update(undefined);
  }
  function changeMetric(k: Metric) {
    const next = familyOf(k);
    if (next !== family) {
      reset();
      from(next === "land" ? 2017 : 2016);
      to(next === "land" ? 2023 : 2025);
    }
    choose(k);
  }
  const show = useCallback(
    async (row: Summary, all: Summary[], signal?: AbortSignal) => {
      wait(true);
      play(false);
      fail("");
      try {
        const r = await api<FranceReport>("reports/" + row.id, { signal });
        if (signal?.aborted) return;
        group(all);
        display(r);
        seek(r.annual.length - 1);
        choose((k) =>
          familyOf(k) === r.family ? k : r.family === "land" ? "built" : "dry",
        );
        from(r.start);
        to(r.end);
        setZones((prev) =>
          all.length > 1 &&
          all.every((t) => prev.some((z) => z.properties?.code === t.code))
            ? prev
            : [r.zone],
        );
        rename(r.name);
        draw(undefined);
        query("");
      } catch (e) {
        if (!signal?.aborted) fail(textError(e));
      } finally {
        if (!signal?.aborted) wait(false);
      }
    },
    [api],
  );
  useEffect(() => {
    const c = new AbortController();
    let timeout: number;
    async function poll() {
      try {
        const j = await api<Job>("job", { signal: c.signal });
        if (c.signal.aborted) return;
        if (j.state === "running") {
          active.current = true;
          update(j);
          timeout = window.setTimeout(poll, 2300);
          return;
        }
        const rows = await api<Summary[]>("reports", { signal: c.signal });
        if (c.signal.aborted) return;
        archive(rows);
        if (active.current) {
          active.current = false;
          update(j);
          if (j.results?.length) await show(j.results[0], j.results, c.signal);
        }
      } catch (e) {
        if (!c.signal.aborted) {
          fail(textError(e));
          update(undefined);
        }
      }
    }
    poll();
    return () => {
      c.abort();
      clearTimeout(timeout);
    };
  }, [api, resume, show]);
  useEffect(() => {
    suggest([]);
    if (q.trim().length < 2) return;
    const c = new AbortController();
    const t = setTimeout(() => {
      api<{ matches: Match[]; size: number }>(
        "communes?q=" + encodeURIComponent(q.trim()),
        { signal: c.signal },
      )
        .then((d) => {
          if (!c.signal.aborted) {
            suggest(d.matches);
            total(d.size);
          }
        })
        .catch((e) => {
          if (!c.signal.aborted) fail(textError(e));
        });
    }, 300);
    return () => {
      clearTimeout(t);
      c.abort();
    };
  }, [q, api]);
  useEffect(() => {
    if (!playing || !report) return;
    if (index >= report.annual.length - 1) {
      play(false);
      return;
    }
    const t = setTimeout(() => seek((i) => i + 1), 900);
    return () => clearTimeout(t);
  }, [playing, report, index]);
  async function pick(t: Match) {
    wait(true);
    reset();
    query("");
    try {
      const feature = await api<Area>("communes/" + t.code);
      setZones([...(free ? [] : zones), feature]);
    } catch (e) {
      fail(textError(e));
    } finally {
      wait(false);
    }
  }
  async function run() {
    wait(true);
    reset();
    try {
      const geo = free
        ? { name, area: zones[0] }
        : { codes: zones.map((t) => t.properties?.code) };
      const j = await api<Job>("job", {
        method: "POST",
        body: JSON.stringify({ ...geo, family, start, end }),
      });
      active.current = true;
      update(j);
      track((i) => i + 1);
    } catch (e) {
      fail(textError(e));
    } finally {
      wait(false);
    }
  }
  function setArea(area: Area) {
    reset();
    setZones([{ ...area, properties: {} }]);
    draw(undefined);
    rename("Zone dessinée");
    query("");
  }
  const add = useCallback(
    (p: Position) => draw((pts) => (pts ? [...pts, p] : undefined)),
    [],
  );
  const first = report?.annual[0][metric],
    current = report?.annual[index];
  const max = Math.max(1, ...(report?.annual.map((a) => a[metric]) ?? []));
  return (
    <div className="frWorkspace">
      <section className="frPanel">
        <h3>Explorer la France</h3>
        <small>
          {count ? n(count) + " entrées · " : ""}Recherche par nom ou code INSEE
        </small>
        <fieldset disabled={locked || !!points}>
          <div className="frSearch">
            <Search />
            <input
              aria-label="Rechercher en France"
              type="search"
              value={q}
              placeholder="Paris, Ajaccio, 97411…"
              onChange={(e) => query(e.target.value)}
            />
          </div>
          {matches.length > 0 && (
            <div className="frMatches">
              {matches.map((t) => (
                <button
                  key={t.code}
                  disabled={
                    zones.length >= 10 ||
                    zones.some((z) => z.properties?.code === t.code)
                  }
                  onClick={() => pick(t)}
                >
                  <b>{t.name}</b>
                  <span>{t.code} ＋</span>
                </button>
              ))}
            </div>
          )}
          {!free && zones.length > 0 && (
            <div className="frTags">
              {zones.map((z) => (
                <button
                  key={z.properties?.code}
                  onClick={() => {
                    reset();
                    setZones(zones.filter((f) => f !== z));
                  }}
                >
                  {z.properties?.name} <X size={12} />
                </button>
              ))}
            </div>
          )}
          {free && (
            <label>
              Nom du tracé
              <input
                type="text"
                value={name}
                maxLength={80}
                onChange={(e) => rename(e.target.value)}
              />
            </label>
          )}
        </fieldset>
        {!points ? (
          <div className="frActions">
            <button
              disabled={locked}
              onClick={() => {
                if (report) setZones([report.zone]);
                reset();
                draw([]);
                query("");
              }}
            >
              <Pentagon />
              Tracer une zone
            </button>
            {initial && (
              <button disabled={locked} onClick={() => setArea(initial)}>
                Zone sélectionnée
              </button>
            )}
            {zones.length > 0 && (
              <button
                disabled={locked}
                onClick={() => {
                  reset();
                  setZones([]);
                }}
              >
                Effacer
              </button>
            )}
          </div>
        ) : (
          <div className="frActions">
            <button
              disabled={points.length < 3}
              onClick={() => setArea(polygon(points))}
            >
              Valider le tracé
            </button>
            <button
              disabled={!points.length}
              onClick={() => draw(points.slice(0, -1))}
            >
              Défaire
            </button>
            <button onClick={() => draw(undefined)}>Annuler</button>
          </div>
        )}
        <fieldset disabled={locked || !!points}>
          <label>
            Indicateur
            <select
              aria-label="Indicateur"
              value={metric}
              onChange={(e) => changeMetric(e.target.value as Metric)}
            >
              <optgroup label="Occupation du sol">
                {Object.entries(land).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Climat">
                {Object.entries(climate).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </optgroup>
            </select>
          </label>
          <div className="frDates">
            <label>
              Début
              <select
                value={start}
                onChange={(e) => {
                  reset();
                  from(+e.target.value);
                  if (+e.target.value >= end) to(years.at(-1)!);
                }}
              >
                {years.slice(0, -1).map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label>
              Fin
              <select
                value={end}
                onChange={(e) => {
                  reset();
                  to(+e.target.value);
                }}
              >
                {years
                  .filter((y) => y > start)
                  .map((y) => (
                    <option key={y}>{y}</option>
                  ))}
              </select>
            </label>
          </div>
          {!running && (
            <button
              disabled={!zones.length || (free && !name.trim())}
              className="frRun"
              onClick={run}
            >
              Analyser
              {zones.length > 1 ? " les " + zones.length + " communes" : ""}
            </button>
          )}
        </fieldset>
        {running && (
          <div role="status" className="frProgress">
            <b>
              {job.current} · {job.index}/{job.total}
            </b>
            <br />
            {job.detail}
            <button
              disabled={job.stopping}
              onClick={() =>
                api<Job>("job", { method: "DELETE" })
                  .then(update)
                  .catch((e) => fail(textError(e)))
              }
            >
              {job.stopping ? "Arrêt demandé" : "Arrêter"}
            </button>
          </div>
        )}
        {busy && !running && <p role="status">Chargement…</p>}
        {error && <p role="alert">{error}</p>}
        {job?.state === "cancelled" && <p>Traitement arrêté.</p>}
        {job?.errors?.map((e) => (
          <p role="alert" key={e.name}>
            {e.name} · {e.reason}
          </p>
        ))}
        <p className="frNote">
          {weather
            ? "Une maille ERA5 de 0,25° au point intérieur de la zone. Téléchargement via Open-Meteo pour un usage non commercial."
            : "10 communes par lot au maximum. La classe « bâti » à 10 m peut inclure des routes et masquer de petits espaces verts."}
        </p>
        <div className="frArchive">
          <b>Historique local · {history.length}</b>
          <select
            aria-label="Ouvrir une analyse"
            disabled={locked}
            value={report?.id ?? ""}
            onChange={(e) => {
              update(undefined);
              const r = history.find((x) => x.id === e.target.value);
              if (r) show(r, [r]);
            }}
          >
            <option value="" disabled>
              Ouvrir une analyse…
            </option>
            {history.map((r) => (
              <option value={r.id} key={r.id}>
                {r.name} {r.code ?? ""} ·{" "}
                {r.family === "land" ? "Sol" : "Climat"} · {r.start}–{r.end}
              </option>
            ))}
          </select>
          {batch.length > 1 && (
            <div className="frBatch">
              {batch.map((r) => (
                <button
                  key={r.id}
                  disabled={busy}
                  aria-pressed={report?.id === r.id}
                  onClick={() => show(r, batch)}
                >
                  {r.name}
                  <b>
                    {signed(r.annual.at(-1)![metric] - r.annual[0][metric])}{" "}
                    {units(metric)}
                  </b>
                </button>
              ))}
            </div>
          )}
        </div>
      </section>
      <div className="frWork">
        <FranceMap
          zones={zones}
          result={report}
          points={points}
          add={add}
          metric={metric}
          index={index}
        />
        {report && current && first != null ? (
          <section className="frResults">
            <div className="frSummary">
              <div>
                <b>
                  {report.name} {report.code && "· " + report.code}
                </b>
                <h3>
                  {labels[metric]} · {current.year}
                </h3>
              </div>
              <div>
                <strong>
                  {n(current[metric], 2)} {units(metric)}
                </strong>
                <small>
                  {signed(current[metric] - first)} {units(metric)} depuis{" "}
                  {report.start}
                </small>
              </div>
              <div className="frActions">
                <button onClick={() => csv(batch, metric)}>
                  <Download />
                  CSV{batch.length > 1 ? " du lot" : ""}
                </button>
                <button
                  onClick={() =>
                    download(
                      new Blob(
                        [
                          JSON.stringify({
                            type: "FeatureCollection",
                            features: [
                              report.zone,
                              ...(report.grid?.features ?? []),
                            ],
                            metadata: {
                              ...report,
                              zone: undefined,
                              grid: undefined,
                            },
                          }),
                        ],
                        { type: "application/geo+json" },
                      ),
                      "analyse-" + (report.code ?? "zone") + ".geojson",
                    )
                  }
                >
                  <Download />
                  GeoJSON
                </button>
              </div>
            </div>
            <div className="frChart">
              <button
                aria-label={playing ? "Pause" : "Lire les années"}
                onClick={() => {
                  if (index === report.annual.length - 1) seek(0);
                  play(!playing);
                }}
              >
                {playing ? <Pause /> : <Play />}
              </button>
              {report.annual.map((a, i) => (
                <button
                  key={a.year}
                  aria-label={"Année " + a.year}
                  aria-pressed={i === index}
                  title={a.year + " · " + n(a[metric], 2) + " " + units(metric)}
                  onClick={() => {
                    play(false);
                    seek(i);
                  }}
                >
                  <i
                    style={{
                      height: Math.max(3, (100 * a[metric]) / max) + "%",
                    }}
                  />
                  {(report.annual.length <= 10 ||
                    !i ||
                    i === report.annual.length - 1) && <span>{a.year}</span>}
                </button>
              ))}
            </div>
            <small>
              {weather
                ? "ERA5 · " +
                  report.lat +
                  "°, " +
                  report.lon +
                  "° · Open-Meteo · CC BY 4.0. Mois secs sous le 20ᵉ percentile mensuel de 1991–2020."
                : "Impact Observatory · CC BY 4.0 · " +
                  n(report.compared_ha!, 2) +
                  " ha comparables · " +
                  n(report.excluded_ha!, 2) +
                  " ha exclus · Carte agrégée par carrés de " +
                  report.cell_m +
                  " m."}
            </small>
          </section>
        ) : (
          <div className="frEmpty">
            {points
              ? "Placez au moins trois sommets sur la carte, puis validez le tracé."
              : zones.length
                ? "Contour sélectionné · Lancez l’analyse pour obtenir la série annuelle."
                : "Ajoutez une ou plusieurs communes ou tracez un polygone sur la carte."}
          </div>
        )}
      </div>
    </div>
  );
}
