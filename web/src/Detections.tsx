import { useEffect, useRef, useState } from "react";

import { ArrowLeft, Download } from "lucide-react";
import { read, type Dataset } from "./Catalog";
import { number } from "./data";
import { Tracks } from "./Tracks";
import "./detections.css";

import {
  Photo,
  displayName,
  initial,
  sectors,
  states,
  type Candidate,
  type Scene,
  type Reviews,
  type Verdict,
} from "./Photo";
type Run = {
  type: "FeatureCollection";
  scenes: Scene[];
  features: Candidate[];
};
export function Detections({
  runs,
  token,
  close,
}: {
  runs: Dataset[];
  token: string;
  close: () => void;
}) {
  const [tracking, setTracking] = useState(false);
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
        <h2>{tracking ? "Évolution des piscines" : "Piscines candidates"}</h2>
        {runs.some((d) => d.start_date !== dataset.start_date) && (
          <button
            aria-pressed={tracking}
            onClick={() => setTracking(!tracking)}
          >
            {tracking ? "Une seule photo" : "Comparer les années"}
          </button>
        )}
        {!tracking && (
          <>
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
          </>
        )}
      </div>
      {tracking ? (
        <Tracks
          runs={runs}
          token={token}
          threshold={threshold}
          current={dataset}
        />
      ) : !scene ? (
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
