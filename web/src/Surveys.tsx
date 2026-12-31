import { PoolReviews, type Check } from "./PoolReviews";
import { useEffect, useRef, useState } from "react";
import type { Polygon, MultiPolygon, Feature, Position } from "geojson";
import { ArrowLeft, Download } from "lucide-react";
import { read } from "./Catalog";
import { number } from "./data";
import "./surveys.css";

const legend = {
  appeared: ["Apparitions possibles", "#00846e"],
  disappeared: ["Disparitions possibles", "#cd4854"],
  persistent: ["Persistances", "#335dcc"],
  uncertain: ["Cas incertains", "#a3660d"],
};
type Status = keyof typeof legend;
const statuses = Object.keys(legend) as Status[];
type Pair = { start: number; end: number; counts: Record<Status, number> };
type Summary = {
  code: string;
  name: string;
  area_m2: number;
  covered_m2: number;
  cores: number;
  common: number;
  threshold: number;
  editions: { year: number; count: number }[];
  comparisons: Pair[];
};
type Entry = { id: number; summary: Summary; sha256: string };
type Catalog = {
  towns: { code: string; name: string }[];
  results: Entry[];
  local: boolean;
};
type Surface = Polygon | MultiPolygon;
type SourceBox = { properties: { score: number } };
type Track = Feature<
  Polygon,
  { status: Status; before: SourceBox[]; after: SourceBox[] }
>;
type Result = Omit<Summary, "comparisons"> & {
  boundary: Surface;
  coverage: Surface;
  comparisons: (Pair & { features: Track[] })[];
};
type Plan = { tiles: number; blocks: number };
type Job = Plan & {
  stopping?: boolean;
  state?: string;
  code?: string;
  done: number;
  id?: number;
};
function save(content: string, name: string, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function csv(results: Entry[]) {
  const lines = [
    "survey,insee,commune,threshold,area_m2,covered_m2,start,end,count_before,count_after,appeared,disappeared,persistent,uncertain",
  ];
  for (const { id, summary: s } of results) {
    for (const p of s.comparisons) {
      lines.push(
        [
          id,
          s.code,
          '"' + s.name.replaceAll('"', '""') + '"',
          s.threshold,
          s.area_m2,
          s.covered_m2,
          p.start,
          p.end,
          ...[p.start, p.end].map(
            (y) => s.editions.find((e) => e.year === y)?.count,
          ),
          ...statuses.map((k) => p.counts[k]),
        ].join(","),
      );
    }
  }
  save(lines.join("\r\n"), "piscines-communes.csv", "text/csv;charset=utf-8");
}
function rings(g: Surface) {
  return g.type === "Polygon" ? g.coordinates : g.coordinates.flat();
}
function Overview({
  data,
  features,
  token,
  surveyId,
  period,
  survey,
  model,
}: {
  data: Result;
  features: Track[];
  token: string;
  surveyId: number;
  period: Pair;
  survey: string;
  model?: Check;
}) {
  const [index, setIndex] = useState(-1);
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  const track = features[index];
  const imagePath = track ? "/surveys/" + surveyId + "/photos/" + track.id : "";
  useEffect(() => {
    if (!imagePath) return;
    const c = new AbortController();
    let url = "";
    setFailed(false);
    read(imagePath, token, c.signal)
      .then((r) => r.blob())
      .then((blob) => {
        if (!c.signal.aborted) {
          url = URL.createObjectURL(blob);
          setSrc(url);
        }
      })
      .catch(() => {
        if (!c.signal.aborted) setFailed(true);
      });
    return () => {
      c.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [imagePath, token]);
  function show(n: number) {
    setSrc("");
    setIndex(n);
  }
  if (track)
    return (
      <div className="surveyEvidence">
        <div className="surveyBar">
          <button onClick={() => show(-1)}>← Carte</button>
          <b>
            {legend[track.properties.status][0]} · {index + 1}/{features.length}
          </b>
          <div>
            <button
              aria-label="Cas précédent"
              disabled={!index}
              onClick={() => show(index - 1)}
            >
              ←
            </button>
            <button
              aria-label="Cas suivant"
              disabled={index === features.length - 1}
              onClick={() => show(index + 1)}
            >
              →
            </button>
          </div>
        </div>
        <div className="surveyDates">
          <b>{period.start}</b>
          <b>{period.end}</b>
        </div>
        {src ? (
          <img
            src={src}
            alt="Photos aériennes centrées sur le même emplacement"
          />
        ) : (
          <p role="status">
            {failed
              ? "Photos indisponibles. Vérifiez le cache local."
              : "Chargement des deux photos…"}
          </p>
        )}
        {src && (
          <PoolReviews
            survey={survey}
            code={data.code}
            track={String(track.id)}
            years={[period.start, period.end]}
            model={model}
          />
        )}
        <small>
          Le centre de chaque photo correspond au même point. Une bâche ou une
          ombre peut masquer le bassin.
        </small>
      </div>
    );

  const pts = rings(data.boundary).flat();
  const x = pts.map((p) => p[0]),
    y = pts.map((p) => p[1]);
  const west = Math.min(...x),
    north = Math.max(...y),
    cos = Math.cos((north * Math.PI) / 180);
  const w = (Math.max(...x) - west) * cos,
    h = north - Math.min(...y);
  const scale = Math.min(560 / w, 320 / h);
  const project = ([lon, lat]: Position) => [
    300 + ((lon - west) * cos - w / 2) * scale,
    180 + (north - lat - h / 2) * scale,
  ];
  const path = (g: Surface) =>
    rings(g)
      .map((r) => "M" + r.map((p) => project(p).join(",")).join("L") + "Z")
      .join(" ");
  return (
    <svg
      viewBox="0 0 600 360"
      role="group"
      aria-label="Localisation des rapprochements"
    >
      <path
        d={path(data.boundary)}
        fill="#f3d9b4"
        stroke="#936538"
        fillRule="evenodd"
      />
      <path
        d={path(data.coverage)}
        fill="#dbe6f5"
        stroke="#8195b7"
        fillRule="evenodd"
      />
      {features.map((f, index) => {
        const [a, , b] = f.geometry.coordinates[0];
        const [cx, cy] = project([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
        const k = f.properties.status;
        return (
          <circle
            key={f.id}
            role="button"
            aria-label={"Voir les photos du cas " + (index + 1)}
            tabIndex={0}
            onClick={() => show(index)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                show(index);
              }
            }}
            cx={cx}
            cy={cy}
            r={features.length > 200 ? 3 : 6}
            stroke="white"
            strokeWidth="1.5"
            fill={legend[k][1]}
          >
            <title>
              {legend[k][0]} · {f.id}
            </title>
          </circle>
        );
      })}
    </svg>
  );
}

export function Surveys({
  token,
  close,
}: {
  token: string;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [catalog, setCatalog] = useState<Catalog>();
  const [code, setCode] = useState("");
  const [id, setId] = useState(0);
  const [pair, setPair] = useState(0);
  const [filter, setFilter] = useState<Status | "review">();
  const [model, setModel] = useState<Check>();
  const [detail, setDetail] = useState<Result>();
  const [plan, setPlan] = useState<Plan>();
  const [job, setJob] = useState<Job>();
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const entries = catalog?.results.filter((r) => r.summary.code === code) ?? [];
  const current = entries.find((r) => r.id === id) ?? entries[0];
  const key = current?.id;
  const running = job?.state === "running";
  useEffect(() => {
    ref.current!.showModal();
  }, []);
  useEffect(() => {
    const c = new AbortController();
    read("/surveys", token, c.signal)
      .then((r) => r.json())
      .then((data: Catalog) => {
        if (c.signal.aborted) return;
        setCatalog(data);
        setCode(
          (old) =>
            old || data.results[0]?.summary.code || data.towns[0]?.code || "",
        );
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [token, refresh]);
  useEffect(() => {
    const c = new AbortController();
    let timer: number;
    async function poll() {
      try {
        const result: Job = await (
          await read("/surveys/job", token, c.signal)
        ).json();
        if (c.signal.aborted) return;
        setJob(result);
        if (result.state === "running") timer = window.setTimeout(poll, 5000);
        else if (running && result.state === "done") {
          setRefresh((n) => n + 1);
        }
      } catch (e) {
        if (!c.signal.aborted) setError((e as Error).message);
      }
    }
    if (catalog?.local) void poll();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [token, catalog?.local, running]);
  useEffect(() => {
    if (!code) return;
    const c = new AbortController();
    setDetail(undefined);
    setModel(undefined);
    setPlan(undefined);
    setFilter(undefined);
    setError("");
    const url = key ? "/surveys/" + key : "/surveys/plan/" + code;
    read(url, token, c.signal)
      .then((r) => r.json())
      .then((r) => {
        if (c.signal.aborted) return;
        if (key) {
          setDetail(r.result);
          setModel(r.review_model);
        } else setPlan(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [code, key, token]);
  async function launch(cancel = false) {
    setError("");
    try {
      const r = await fetch(
        "/v2/catalog/surveys/job/" + (cancel ? job?.code : code),
        {
          method: cancel ? "DELETE" : "POST",
          headers: { "X-API-Key": token },
        },
      );
      if (!r.ok)
        throw new Error(
          r.status === 409
            ? "Un traitement est déjà en cours."
            : "Lancement impossible.",
        );
      setJob(await r.json());
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const p = detail?.comparisons[pair];
  const conflicts =
    model && p && detail
      ? p.features.filter((f) => {
          const scores = model.scores[String(f.id)];
          return scores?.some((score, i) => {
            const detected = (
              i === 0 ? f.properties.before : f.properties.after
            ).some((box) => box.properties.score >= detail.threshold);
            return detected !== score >= model.threshold;
          });
        })
      : [];
  const done = new Set(catalog?.results.map((r) => r.summary.code));
  function select(value: string) {
    setPair(0);
    setId(0);
    setCode(value);
  }
  return (
    <dialog
      className="vision surveys"
      ref={ref}
      aria-label="Piscines par commune"
      onCancel={(e) => {
        e.stopPropagation();
        close();
      }}
    >
      <div className="visionHead">
        <button onClick={close}>
          <ArrowLeft />
          Catalogue
        </button>
        <h2>Piscines par commune</h2>
        {catalog && (
          <select
            aria-label="Commune du suivi"
            value={code}
            onChange={(e) => select(e.target.value)}
          >
            {catalog.towns.map((t) => (
              <option key={t.code} value={t.code}>
                {t.name} · {t.code}
                {done.has(t.code) ? " ✓" : ""}
              </option>
            ))}
          </select>
        )}
        {entries.length > 1 && (
          <select
            aria-label="Version du traitement"
            value={key}
            onChange={(e) => {
              setPair(0);
              setId(+e.target.value);
            }}
          >
            {entries.map((r) => (
              <option key={r.id} value={r.id}>
                Analyse n° {r.id}
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="surveyScroll">
        {error && <p role="alert">{error}</p>}
        {running && job && (
          <p role="status">
            Traitement de la commune {job.code} · {job.done} / {job.blocks}{" "}
            blocs <progress value={job.done} max={job.blocks} />
            <button disabled={job.stopping} onClick={() => launch(true)}>
              {job.stopping ? "Arrêt demandé" : "Arrêter après ce bloc"}
            </button>
          </p>
        )}
        {job?.state === "cancelled" && job.code === code && (
          <p>Traitement arrêté. Les blocs terminés sont conservés.</p>
        )}
        {job?.state === "failed" && job.code === code && (
          <p role="alert">
            Traitement interrompu. Consultez le journal local. Les blocs
            terminés sont réutilisables.
          </p>
        )}
        {plan ? (
          <div className="surveyPlan">
            <h3>Commune à traiter · 2021 et 2024</h3>
            <p>
              {number(plan.blocks)} blocs · jusqu’à {number(plan.tiles)} tuiles
              IGN à télécharger pour les deux années. Le calcul utilise le
              processeur et le stockage local. Gardez le serveur ouvert.
            </p>
            {catalog?.local ? (
              <button disabled={running || !job} onClick={() => launch()}>
                Lancer le traitement local
              </button>
            ) : (
              <code>python -m orbitrisk.detection.survey {code}</code>
            )}
          </div>
        ) : detail && p ? (
          <div className="surveyGrid">
            <div className="surveyMap">
              <div className="surveyBar">
                <b>{detail.name}</b>
                <select
                  aria-label="Période comparée"
                  value={pair}
                  onChange={(e) => {
                    setPair(+e.target.value);
                    setFilter(undefined);
                  }}
                >
                  {detail.comparisons.map((v, i) => (
                    <option key={i} value={i}>
                      {v.start} → {v.end}
                    </option>
                  ))}
                </select>
              </div>
              <Overview
                key={key + "-" + pair + "-" + filter}
                surveyId={current.id}
                survey={current.sha256}
                model={model}
                token={token}
                period={p}
                data={detail}
                features={
                  filter === "review"
                    ? conflicts
                    : p.features.filter(
                        (f) => !filter || f.properties.status === filter,
                      )
                }
              />
              <small>
                © IGN · BD ORTHO · Contours administratifs · Nord en haut
                {detail.common < detail.cores
                  ? " · Orange hors couverture"
                  : ""}
              </small>
            </div>
            <div className="surveyStats">
              <b>
                {detail.common === detail.cores
                  ? "Couverture complète"
                  : "Couverture partielle"}{" "}
                · {number(detail.covered_m2 / 10000, 2)} ha
              </b>
              <p>
                {detail.common} blocs communs sur {detail.cores} · Seuil{" "}
                {number(detail.threshold, 2)}
              </p>
              <div className="surveyYears">
                {detail.editions.map((e) => (
                  <div key={e.year}>
                    <span>{e.year}</span>
                    <strong>{e.count}</strong> candidats
                  </div>
                ))}
              </div>
              <div className="surveyLegend">
                {statuses.map((k) => (
                  <button
                    key={k}
                    aria-pressed={filter === k}
                    onClick={() => setFilter(filter === k ? undefined : k)}
                  >
                    <i style={{ background: legend[k][1] }} />
                    {legend[k][0]} <b>{p.counts[k]}</b>
                  </button>
                ))}
              </div>
              {model && (
                <button
                  className="conflicts"
                  aria-pressed={filter === "review"}
                  disabled={!conflicts.length}
                  onClick={() =>
                    setFilter(filter === "review" ? undefined : "review")
                  }
                >
                  Désaccords entre modèles · {conflicts.length}
                </button>
              )}
              <small>
                Les changements peuvent venir de la visibilité ou du modèle.
                Sélectionnez un point pour voir les deux photos du rapprochement
                à vérifier.
              </small>
              <button
                className="visionSave"
                onClick={() => {
                  const { comparisons, ...meta } = detail;
                  save(
                    JSON.stringify({
                      type: "FeatureCollection",
                      ...meta,
                      ...comparisons[pair],
                      review_model: model && {
                        ...model,
                        scores: Object.fromEntries(
                          p.features.map((f) => [
                            f.id,
                            model.scores[String(f.id)],
                          ]),
                        ),
                      },
                      sha256: current.sha256,
                    }),
                    detail.code + "-" + p.start + "-" + p.end + ".geojson",
                    "application/geo+json",
                  );
                }}
              >
                <Download />
                Exporter la période · GeoJSON
              </button>
            </div>
          </div>
        ) : (
          !error && <p role="status">Lecture du territoire…</p>
        )}
        {catalog && catalog.results.length > 0 && (
          <>
            <div className="surveyBar">
              <h3>Analyses communales</h3>
              <button onClick={() => csv(catalog.results)}>
                <Download />
                Tableau CSV
              </button>
            </div>
            <div className="surveyTable">
              <table>
                <thead>
                  <tr>
                    <th>Commune</th>
                    <th>Période</th>
                    <th>Candidats</th>
                    <th>Apparitions possibles</th>
                    <th>Disparitions possibles</th>
                    <th>Couverture</th>
                  </tr>
                </thead>
                <tbody>
                  {catalog.results.map((r) =>
                    r.summary.comparisons.map((v, i) => {
                      const s = r.summary;
                      return (
                        <tr
                          key={r.id + "-" + i}
                          className={r.id === key && i === pair ? "active" : ""}
                        >
                          <td>
                            <button
                              onClick={() => {
                                setCode(s.code);
                                setId(r.id);
                                setPair(i);
                                setFilter(undefined);
                              }}
                            >
                              {s.name} · n° {r.id}
                            </button>
                          </td>
                          <td>
                            {v.start} → {v.end}
                          </td>
                          <td>
                            {s.editions.find((e) => e.year === v.start)?.count}{" "}
                            → {s.editions.find((e) => e.year === v.end)?.count}
                          </td>
                          <td>{v.counts.appeared}</td>
                          <td>{v.counts.disappeared}</td>
                          <td>
                            {s.common === s.cores ? "Complète" : "Partielle"}
                          </td>
                        </tr>
                      );
                    }),
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
