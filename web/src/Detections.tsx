import { useEffect, useRef, useState } from "react";
import type { Feature, Polygon } from "geojson";
import { ArrowLeft, Download, Scan, Eye, EyeOff } from "lucide-react";
import { read, type Dataset } from "./Catalog";
import { number } from "./data";
import "./detections.css";

type Scene = {
  year: number;
  block: string;
  threshold: number;
  width: number;
  height: number;
  method: string;
  evaluation: { matched: number; predicted: number; reference: number };
};
type Candidate = Feature<
  Polygon,
  {
    name: string;
    block: string;
    score: number;
    box: [number, number, number, number];
    edge: boolean;
  }
>;
type Run = {
  type: "FeatureCollection";
  scenes: Scene[];
  features: Candidate[];
};
const sectors: Record<string, string> = {
  homes: "Jardins",
  east: "Est",
  south: "Centre",
  test: "Nord",
};
const states = {
  accepted: "Probable",
  rejected: "Écarté",
  unsure: "Incertain",
};
type Verdict = keyof typeof states;
type Reviews = Record<string, Verdict>;
type View = { x: number; y: number; zoom: number };
const initial: View = { x: 0.5, y: 0.5, zoom: 1 };
function displayName(name: string) {
  const [sector, id] = name.split("-");
  return (sectors[sector] ?? sector) + " · n° " + id;
}
function photoUrl(key: string, block: string) {
  return "/" + key + "/scenes/" + encodeURIComponent(block);
}
function Photo({
  scene,
  token,
  runKey,
  features,
  selected,
  choose,
  reviews,
  view,
  setView,
}: {
  scene: Scene;
  token: string;
  runKey: string;
  features: Candidate[];
  selected: string;
  choose: (item: Candidate) => void;
  reviews: Reviews;
  view: View;
  setView: (v: View) => void;
}) {
  const [url, setUrl] = useState("");
  const [hidden, setHidden] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let src = "";
    read(photoUrl(runKey, scene.block), token, controller.signal)
      .then((r) => r.blob())
      .then((blob) => {
        if (controller.signal.aborted) return;
        src = URL.createObjectURL(blob);
        setUrl(src);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      controller.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [runKey, scene.block, token]);
  const size = scene.width / view.zoom;
  const origin = (v: number) =>
    Math.max(0, Math.min(scene.width - size, v * scene.width - size / 2));
  const left = origin(view.x),
    top = origin(view.y);
  return (
    <div className="photoView">
      <div className="photoTools">
        <button aria-label="Vue entière" onClick={() => setView(initial)}>
          <Scan />
        </button>
        {[1, 2, 4, 8].map((z) => (
          <button
            key={z}
            aria-pressed={view.zoom === z}
            onClick={() => setView({ ...view, zoom: z })}
          >
            ×{z}
          </button>
        ))}
        <button
          aria-label={
            hidden ? "Afficher les détections" : "Masquer les détections"
          }
          onClick={() => setHidden(!hidden)}
        >
          {hidden ? <EyeOff /> : <Eye />}
        </button>
      </div>
      {url ? (
        <svg
          className="photo"
          viewBox={[left, top, size, size].join(" ")}
          preserveAspectRatio="xMidYMid meet"
          onClick={(e) => {
            const svg = e.currentTarget,
              pt = svg.createSVGPoint();
            pt.x = e.clientX;
            pt.y = e.clientY;
            const p = pt.matrixTransform(svg.getScreenCTM()!.inverse());
            if (
              p.x < left ||
              p.y < top ||
              p.x > left + size ||
              p.y > top + size
            )
              return;
            setView({
              x: p.x / scene.width,
              y: p.y / scene.height,
              zoom: Math.min(8, view.zoom * 2),
            });
          }}
        >
          <svg
            x={left}
            y={top}
            width={size}
            height={size}
            viewBox={[left, top, size, size].join(" ")}
            overflow="hidden"
          >
            <image
              href={url}
              x="0"
              y="0"
              width={scene.width}
              height={scene.height}
            />
            {!hidden &&
              features.map((f) => {
                const {
                  name,
                  box: [x, y, w, h],
                  score,
                } = f.properties;
                return (
                  <rect
                    key={name}
                    x={x - 4}
                    y={y - 4}
                    width={w + 8}
                    height={h + 8}
                    fill="transparent"
                    stroke={
                      name === selected
                        ? "#fff"
                        : reviews[name] === "rejected"
                          ? "#ff6572"
                          : reviews[name] === "accepted"
                            ? "#46ffb7"
                            : "#ffdc42"
                    }
                    strokeWidth={name === selected ? 4 : 2.5}
                    vectorEffect="non-scaling-stroke"
                    onClick={(e) => {
                      e.stopPropagation();
                      choose(f);
                    }}
                  >
                    <title>
                      {displayName(name)} · {number(score, 2)}
                    </title>
                  </rect>
                );
              })}
          </svg>
        </svg>
      ) : (
        <p role="status">{error || "Chargement de la photographie…"}</p>
      )}
      <small>© IGN · BD ORTHO {scene.year} · Cliquer pour agrandir</small>
    </div>
  );
}

export function Detections({
  runs,
  token,
  close,
}: {
  runs: Dataset[];
  token: string;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [key, setKey] = useState(runs[0].key);
  const dataset = runs.find((d) => d.key === key)!;
  const [data, setData] = useState<Run>();
  const [error, setError] = useState("");
  const [block, setBlock] = useState("homes");
  const [threshold, setThreshold] = useState(0.75);
  const [selected, setSelected] = useState("");
  const [view, setView] = useState(initial);
  const [reviews, setReviews] = useState<Reviews>({});
  const [warning, setWarning] = useState(false);
  const storage = "orbitrisk:review:" + dataset.sha256;
  useEffect(() => {
    ref.current!.showModal();
  }, []);
  useEffect(() => {
    const c = new AbortController();
    setError("");
    setData(undefined);
    setSelected("");
    try {
      setReviews(JSON.parse(localStorage.getItem(storage) || "{}"));
    } catch {
      setReviews({});
      setWarning(true);
    }
    read("/" + key + "/scenes", token, c.signal)
      .then((r) => r.json())
      .then((r) => {
        if (!c.signal.aborted) setData(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [key, token, storage]);
  const scene = data?.scenes.find((s) => s.block === block);
  const shown =
    data?.features.filter((f) => f.properties.score >= threshold) ?? [];
  const current = shown.filter((f) => f.properties.block === block);
  const focus = current.find((f) => f.properties.name === selected);
  const total = (field: keyof Scene["evaluation"]) =>
    data?.scenes.reduce((sum, s) => sum + s.evaluation[field], 0) ?? 0;
  function choose(f: Candidate) {
    const {
      name,
      box: [x, y, w, h],
    } = f.properties;
    setSelected(name);
    setView({
      x: (x + w / 2) / scene!.width,
      y: (y + h / 2) / scene!.height,
      zoom: 4,
    });
  }
  function review(v: Verdict) {
    const next = { ...reviews };
    if (next[selected] === v) delete next[selected];
    else next[selected] = v;
    setReviews(next);
    try {
      localStorage.setItem(storage, JSON.stringify(next));
      setWarning(false);
    } catch {
      setWarning(true);
    }
  }
  function save() {
    const collection = {
      ...data,
      dataset,
      threshold,
      features: shown.map((f) => ({
        ...f,
        properties: {
          ...f.properties,
          review: reviews[f.properties.name] ?? "pending",
        },
      })),
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(collection)], { type: "application/geo+json" }),
    );
    a.download = "candidats-" + dataset.start_date.slice(0, 4) + ".geojson";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <dialog
      ref={ref}
      className="vision"
      aria-label="Détection de piscines"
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
        <h2>Piscines candidates</h2>
        <select
          aria-label="Millésime de la photo"
          value={key}
          onChange={(e) => setKey(e.target.value)}
        >
          {runs.map((d) => (
            <option key={d.key} value={d.key}>
              Mérignac · {d.start_date.slice(0, 4)}
              {runs.filter((o) => o.start_date === d.start_date).length > 1
                ? " · " + d.key
                : ""}
            </option>
          ))}
        </select>
        {scene && (
          <select
            aria-label="Secteur de la photo"
            value={block}
            onChange={(e) => {
              setBlock(e.target.value);
              setSelected("");
              setView(initial);
            }}
          >
            {data?.scenes.map((s) => (
              <option key={s.block} value={s.block}>
                {sectors[s.block] ?? s.block}
              </option>
            ))}
          </select>
        )}
      </div>
      {!scene ? (
        <p role="status">{error || "Lecture des détections…"}</p>
      ) : (
        <div className="visionBody">
          <Photo
            key={key + block}
            scene={scene}
            token={token}
            runKey={key}
            features={current}
            selected={selected}
            choose={choose}
            reviews={reviews}
            view={view}
            setView={setView}
          />
          <div className="reviewPanel">
            <div className="reviewTotal">
              <b>{current.length} dans ce secteur</b>
              <span>{shown.length} sur les 4 secteurs</span>
            </div>
            <label>
              Score minimal · {threshold.toFixed(2).replace(".", ",")}
              <input
                aria-label="Score minimal"
                type="range"
                min="0.4"
                max="1"
                step=".01"
                value={threshold}
                onChange={(e) => setThreshold(+e.target.value)}
              />
            </label>
            <small>
              Le score du modèle sert au tri. Il ne garantit pas la présence
              d’une piscine.
            </small>
            {focus ? (
              <div className="verdict">
                <b>
                  {displayName(focus.properties.name)} ·{" "}
                  {number(focus.properties.score, 2)}
                </b>
                {focus.properties.edge && (
                  <small>Objet proche du bord de l’image</small>
                )}
                <div>
                  {(Object.keys(states) as Verdict[]).map((v) => (
                    <button
                      key={v}
                      aria-pressed={reviews[selected] === v}
                      onClick={() => review(v)}
                    >
                      {states[v]}
                    </button>
                  ))}
                </div>
                <small>
                  {warning
                    ? "Stockage indisponible. Exportez vos avis."
                    : "Avis conservés dans ce navigateur."}
                </small>
              </div>
            ) : (
              <p>Sélectionne un cadre ou un candidat pour l’examiner.</p>
            )}
            <div className="candidateList">
              {current.map((f) => {
                const { name, score } = f.properties;
                return (
                  <button
                    key={name}
                    aria-pressed={selected === name}
                    onClick={() => choose(f)}
                  >
                    <b>{displayName(name)}</b>
                    <span>{states[reviews[name]] ?? "À vérifier"}</span>
                    <b>{number(score, 2)}</b>
                  </button>
                );
              })}
            </div>
            <button className="visionSave" onClick={save}>
              <Download />
              Exporter les {shown.length} candidats · GeoJSON
            </button>
            <small>
              Les quatre secteurs et les avis sont inclus. Un écart entre les
              années ne prouve pas une construction.
            </small>
            <details>
              <summary>
                Évaluation au seuil {number(scene.threshold, 2)}
              </summary>
              <p>
                {total("matched")} correspondances pour {total("predicted")}{" "}
                détections et {total("reference")} annotations visuelles sur les
                quatre secteurs. Tolérance de 3 m entre centres. Ces annotations
                ne sont pas vérifiées sur le terrain.
              </p>
              <small>{scene.method}</small>
            </details>
          </div>
        </div>
      )}
    </dialog>
  );
}
