import { Surveys } from "./Surveys";
import { Detections } from "./Detections";
import { Spatial } from "./Spatial";
import { Series } from "./Series";
import type { Area } from "./data";
import { useEffect, useRef, useState } from "react";
import { Download, X } from "lucide-react";
import { cities, number } from "./data";
import "./catalog.css";

export type Dataset = {
  key: string;
  title: string;
  topic: string;
  kind: "measurement" | "vector" | "raster";
  territory: string;
  unit: string | null;
  source: string;
  source_url: string;
  license: string;
  start_date: string;
  end_date: string;
  records: number;
  sha256: string;
};
const place = (code: string) =>
  code === "33"
    ? "Gironde"
    : (cities.find((c) => c.code === code)?.name ?? code);
export async function read(path: string, token: string, signal: AbortSignal) {
  const r = await fetch("/v2/catalog" + path, {
    headers: { "X-API-Key": token },
    signal,
  });
  if (!r.ok)
    throw new Error(
      r.status === 422 && path.includes("/tracks/")
        ? "Ces millésimes ne sont pas comparables."
        : r.status === 503
          ? "Catalogue indisponible. Vérifiez la base et son initialisation."
          : r.status === 429
            ? "Limite atteinte. Réessayez dans une minute."
            : "Accès impossible. Vérifiez la clé API.",
    );
  return r;
}

export function Catalog({
  plan,
  area,
  layers,
  toggle,
  token,
  close,
}: {
  plan: boolean;
  area?: Area;
  layers: Dataset[];
  toggle: (d: Dataset) => void;
  token: string;
  close: () => void;
}) {
  const [survey, setSurvey] = useState(false);
  const [vision, setVision] = useState(false);
  const [compare, setCompare] = useState(false);
  const [analysis, setAnalysis] = useState<Dataset>();
  const dialog = useRef<HTMLDialogElement>(null);
  const [items, setItems] = useState<Dataset[]>();
  const [error, setError] = useState("");
  const [topic, setTopic] = useState("");
  const [territory, setTerritory] = useState("");
  const [year, setYear] = useState("");
  const [busy, setBusy] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => {
    dialog.current!.showModal();
    const controller = new AbortController();
    read("", token, controller.signal)
      .then((r) => r.json())
      .then((data) => setItems(data.datasets))
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      controller.abort();
      request.current?.abort();
    };
  }, [token]);
  async function download(d: Dataset) {
    const controller = new AbortController();
    request.current = controller;
    setBusy(d.key);
    setError("");
    try {
      const r = await read(
        "/" + d.key + "/features?limit=500",
        token,
        controller.signal,
      );
      const file = await r.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download = d.key + (d.records > 500 ? "-extrait" : "") + ".geojson";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      if (!controller.signal.aborted) setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  const runs =
    items?.filter((d) => d.topic === "pool_candidates").reverse() ?? [];
  const filtered = items?.filter(
    (d) =>
      (!topic || d.topic === topic) &&
      (!territory || territory === d.territory) &&
      (!year ||
        (d.start_date.slice(0, 4) <= year && d.end_date.slice(0, 4) >= year)),
  );
  return (
    <dialog
      ref={dialog}
      className="catalog"
      onCancel={(event) => {
        if (event.target === event.currentTarget) close();
      }}
      aria-label="Catalogue des données"
    >
      {survey && <Surveys token={token} close={() => setSurvey(false)} />}
      {vision && runs.length > 0 && (
        <Detections runs={runs} token={token} close={() => setVision(false)} />
      )}
      {compare && items && (
        <Spatial
          items={items}
          plan={plan}
          token={token}
          area={area}
          close={() => setCompare(false)}
        />
      )}
      {analysis && (
        <Series
          dataset={analysis}
          token={token}
          area={area}
          close={() => setAnalysis(undefined)}
        />
      )}
      <div className="catalogHead">
        <h2>Catalogue des données</h2>
        {items?.some((d) => d.topic === "contours_communaux") && (
          <button className="openVision" onClick={() => setSurvey(true)}>
            Piscines par commune
          </button>
        )}
        {runs.length > 0 && (
          <button className="openVision" onClick={() => setVision(true)}>
            Détections IA
          </button>
        )}
        <button
          className="openSpatial"
          disabled={
            !items?.some(
              (d) =>
                d.kind !== "vector" &&
                d.start_date.slice(0, 4) !== d.end_date.slice(0, 4),
            )
          }
          onClick={() => setCompare(true)}
        >
          Comparer les territoires
        </button>
        <button aria-label="Fermer le catalogue" onClick={close}>
          <X />
        </button>
      </div>
      <div className="catalogFilters">
        <select
          aria-label="Thème"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        >
          <option value="">Tous les thèmes</option>
          {[...new Map(items?.map((d) => [d.topic, d.title]))].map(
            ([key, title]) => (
              <option key={key} value={key}>
                {title}
              </option>
            ),
          )}
        </select>
        <select
          aria-label="Territoire"
          value={territory}
          onChange={(e) => setTerritory(e.target.value)}
        >
          <option value="">Tous les territoires</option>
          {[...new Set(items?.map((d) => d.territory))].map((t) => (
            <option key={t} value={t}>
              {place(t)}
            </option>
          ))}
        </select>
        <input
          aria-label="Année"
          inputMode="numeric"
          placeholder="Année"
          value={year}
          onChange={(e) =>
            setYear(e.target.value.replace(/\D/g, "").slice(0, 4))
          }
        />
      </div>
      {error && <p role="alert">{error}</p>}
      <p aria-live="polite">
        {filtered
          ? filtered.length + " résultat" + (filtered.length === 1 ? "" : "s")
          : ""}{" "}
        · Les filtres sélectionnent des jeux entiers. Exports limités aux 500
        premiers éléments.
      </p>
      <div className="catalogList">
        {filtered?.map((d) => (
          <div className="catalogItem" key={d.key}>
            <div>
              <small>
                {place(d.territory)} · {d.start_date}
                {d.start_date !== d.end_date ? " → " + d.end_date : ""}
              </small>
              <h3>{d.title}</h3>
              <span>
                {number(d.records)}{" "}
                {d.kind === "measurement"
                  ? "mesures (" + d.unit + ")"
                  : d.kind === "raster"
                    ? "cellules datées"
                    : d.topic === "pool_candidates"
                      ? "candidats avant filtrage"
                      : "objets"}{" "}
                ·{" "}
                <a href={d.source_url} target="_blank" rel="noreferrer">
                  {d.source}
                </a>
              </span>
              <details>
                <summary>Provenance</summary>
                {d.license}
                <br />
                {d.key} · SHA-256 {d.sha256}
              </details>
            </div>
            <div className="catalogActions">
              {d.kind !== "vector" && (
                <button onClick={() => setAnalysis(d)}>Analyser</button>
              )}
              <button
                onClick={() => {
                  toggle(d);
                  close();
                }}
              >
                {layers.some((l) => l.key === d.key) ? "Retirer" : "Superposer"}
              </button>
              <button disabled={!!busy} onClick={() => download(d)}>
                <Download />
                {busy === d.key
                  ? "Préparation…"
                  : d.records > 500
                    ? "Extrait GeoJSON"
                    : "GeoJSON"}
              </button>
            </div>
          </div>
        ))}
      </div>
    </dialog>
  );
}
