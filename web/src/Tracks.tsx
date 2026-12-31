import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import type { Feature, Polygon } from "geojson";
import { read, type Dataset } from "./Catalog";
import { Photo, sectors, initial, type Candidate, type Scene } from "./Photo";
import { number } from "./data";

const labels = {
  appeared: "Apparition possible",
  disappeared: "Disparition possible",
  persistent: "Persistante",
  uncertain: "Incertaine",
};
const reasons = {
  edge: "Bord de photo",
  weak: "Score sous le seuil",
  multiple: "Plusieurs correspondances",
  offset: "Centres distants de plus de 3 m",
};
type Status = keyof typeof labels;
type Track = Feature<
  Polygon,
  {
    block: string;
    status: Status;
    reasons: (keyof typeof reasons)[];
    before: Candidate[];
    after: Candidate[];
    distance_m: number | null;
  }
> & { id: string };
type Result = {
  scenes: { before: Scene; after: Scene }[];
  excluded: string[];
  features: Track[];
  counts: Partial<Record<Status, number>>;
};
const sides = ["before", "after"] as const;
const year = (d: Dataset) => d.start_date.slice(0, 4);
type Notes = Record<string, string>;
const name = (t: Track) =>
  (sectors[t.properties.block] ?? t.properties.block) +
  " · " +
  t.id.split("-").at(-1);
function center(t: Track, scene: Scene) {
  const [x, y, w, h] = (t.properties.before[0] ?? t.properties.after[0])
    .properties.box;
  return {
    x: (x + w / 2) / scene.width,
    y: (y + h / 2) / scene.height,
    zoom: 8,
  };
}

export function Tracks({
  runs,
  current,
  token,
  threshold,
}: {
  runs: Dataset[];
  current: Dataset;
  token: string;
  threshold: number;
}) {
  const [other, setOther] = useState(
    runs.find((r) => year(r) !== year(current))!.key,
  );
  const pair = [current, runs.find((r) => r.key === other)!].sort((a, b) =>
    a.start_date.localeCompare(b.start_date),
  );
  const [first, last] = pair;
  const path =
    "/" + first.key + "/tracks/" + last.key + "?threshold=" + threshold;
  const storage =
    "orbitrisk:tracks:v1:" + first.sha256 + ":" + last.sha256 + ":" + threshold;
  const [data, setData] = useState<Result>();
  const [error, setError] = useState("");
  const [sector, setSector] = useState("");
  const [filter, setFilter] = useState<Status>();
  const [selected, setSelected] = useState("");
  const [view, setView] = useState(initial);
  const [notes, setNotes] = useState<Notes>({});
  const [warning, setWarning] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(undefined);
    setSector("");
    setError("");
    setFilter(undefined);
    setWarning(false);
    try {
      setNotes(JSON.parse(localStorage.getItem(storage) || "{}") ?? {});
    } catch {
      setNotes({});
      setWarning(true);
    }
    read(path, token, controller.signal)
      .then((r) => r.json())
      .then((r: Result) => {
        if (controller.signal.aborted) return;
        setData(r);
        const t =
          r.features.find((f) => f.properties.status === "appeared") ??
          r.features[0];
        if (t) choose(t, r);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [path, token, storage]);
  function choose(t: Track, result: Result) {
    setSelected(t.id);
    setView(
      center(
        t,
        result.scenes.find((s) => s.before.block === t.properties.block)!
          .before,
      ),
    );
  }
  function review(label: string) {
    const next = { ...notes };
    if (next[selected] === label) delete next[selected];
    else next[selected] = label;
    setNotes(next);
    try {
      localStorage.setItem(storage, JSON.stringify(next));
      setWarning(false);
    } catch {
      setWarning(true);
    }
  }
  function save(result: Result) {
    const out = {
      ...result,
      sources: pair,
      features: result.features.map((f) => ({
        ...f,
        properties: { ...f.properties, review: notes[f.id] ?? "pending" },
      })),
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(out)], { type: "application/geo+json" }),
    );
    a.download = "suivi-" + year(first) + "-" + year(last) + ".geojson";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const scoped =
    data?.features.filter((t) => !sector || t.properties.block === sector) ??
    [];
  const counts = sector
    ? scoped.reduce<Partial<Record<Status, number>>>((acc, t) => {
        const k = t.properties.status;
        acc[k] = (acc[k] ?? 0) + 1;
        return acc;
      }, {})
    : (data?.counts ?? {});
  const list = scoped.filter((t) => !filter || t.properties.status === filter);
  const track = list.find((t) => t.id === selected);
  const p = track?.properties;
  const scene = data?.scenes.find((s) => s.before.block === p?.block);
  return (
    <>
      <div className="trackPeriod">
        <b>
          Mérignac · {year(first)} → {year(last)}
        </b>
        {runs.length > 2 && (
          <select
            aria-label="Comparer avec"
            value={other}
            onChange={(e) => setOther(e.target.value)}
          >
            {runs
              .filter((r) => year(r) !== year(current))
              .map((r) => (
                <option key={r.key} value={r.key}>
                  {year(r)} · {r.key}
                </option>
              ))}
          </select>
        )}
        <span>
          Seuil {number(threshold, 2)} · {data?.scenes.length ?? 0} secteurs
          comparés
        </span>
      </div>
      {!data ? (
        <p role="status">{error || "Rapprochement des détections…"}</p>
      ) : (
        <div className="visionBody tracking">
          <div className="trackImages">
            {scene && p && track ? (
              sides.map((side, i) => {
                const items = p[side];
                return (
                  <section key={pair[i].key + scene[side].block}>
                    <strong>
                      {scene[side].year} ·{" "}
                      {items.length
                        ? items
                            .map((f) => number(f.properties.score, 2))
                            .join(" / ")
                        : "Aucun candidat"}
                    </strong>
                    <Photo
                      runKey={pair[i].key}
                      token={token}
                      scene={scene[side]}
                      features={items}
                      selected={items[0]?.properties.name ?? ""}
                      target={
                        !items.length ? (p.before[0] ?? p.after[0]) : undefined
                      }
                      reviews={{}}
                      choose={() => choose(track, data)}
                      view={view}
                      setView={setView}
                    />
                  </section>
                );
              })
            ) : (
              <p>Aucun candidat à ce seuil.</p>
            )}
          </div>
          <div className="reviewPanel">
            <select
              className="trackSector"
              aria-label="Secteur du suivi"
              value={sector}
              onChange={(e) => {
                const block = e.target.value;
                setSector(block);
                setFilter(undefined);
                const row = data.features.find(
                  (t) => !block || t.properties.block === block,
                );
                if (row) choose(row, data);
              }}
            >
              <option value="">Tous les secteurs</option>
              {data.scenes.map(({ before: { block } }) => (
                <option value={block} key={block}>
                  {sectors[block] ?? block}
                </option>
              ))}
            </select>
            <div className="trackCounts">
              {(Object.keys(labels) as Status[]).map((k) => (
                <button
                  key={k}
                  aria-pressed={filter === k}
                  disabled={!counts[k]}
                  onClick={() => {
                    const next = filter === k ? undefined : k;
                    setFilter(next);
                    choose(
                      scoped.find(
                        (t) => !next || t.properties.status === next,
                      )!,
                      data,
                    );
                  }}
                >
                  <b>{counts[k] ?? 0}</b>
                  {labels[k]}
                </button>
              ))}
            </div>
            {data.excluded.length > 0 && (
              <p>Secteurs exclus · {data.excluded.join(", ")}</p>
            )}
            {track && p && (
              <div className="verdict">
                <b>
                  {name(track)} · {labels[p.status]}
                </b>
                <small>
                  {p.distance_m !== null
                    ? "Écart de " + number(p.distance_m, 2) + " m"
                    : "Cadre pointillé = position à vérifier"}
                </small>
                {p.reasons.map((r) => (
                  <small key={r}>{reasons[r]}</small>
                ))}
                <div>
                  {["Plausible", "Écarté", "À revoir"].map((label) => (
                    <button
                      key={label}
                      aria-pressed={notes[selected] === label}
                      onClick={() => review(label)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <small>
                  {warning
                    ? "Stockage indisponible. Exportez vos avis."
                    : "Avis sur ce rapprochement conservé dans ce navigateur."}
                </small>
              </div>
            )}
            <div className="candidateList">
              {list.map((t) => (
                <button
                  key={t.id}
                  aria-pressed={selected === t.id}
                  onClick={() => choose(t, data)}
                >
                  <b>{name(t)}</b>
                  <span>{labels[t.properties.status]}</span>
                  {notes[t.id] && <span>{notes[t.id]}</span>}
                </button>
              ))}
            </div>
            <button className="visionSave" onClick={() => save(data)}>
              <Download />
              Exporter les {data.features.length} cas · GeoJSON
            </button>
            <small>
              Tous les secteurs, catégories et avis sont inclus. Une piscine
              masquée ou manquée peut simuler un changement. Les avis sur une
              seule photo restent séparés.
            </small>
          </div>
        </div>
      )}
    </>
  );
}
