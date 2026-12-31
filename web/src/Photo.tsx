import { useState, useEffect } from "react";
import type { Feature, Polygon } from "geojson";
import { Scan, Eye, EyeOff } from "lucide-react";
import { read } from "./Catalog";
import { number } from "./data";
export type Scene = {
  year: number;
  block: string;
  threshold: number;
  width: number;
  height: number;
  method: string;
  evaluation: { matched: number; predicted: number; reference: number };
};
export type Candidate = Feature<
  Polygon,
  {
    name: string;
    block: string;
    score: number;
    box: [number, number, number, number];
    edge: boolean;
  }
>;
export const sectors: Record<string, string> = {
  homes: "Jardins",
  east: "Est",
  south: "Centre",
  test: "Nord",
};
export const states = {
  accepted: "Probable",
  rejected: "Écarté",
  unsure: "Incertain",
};
export type Verdict = keyof typeof states;
export type Reviews = Record<string, Verdict>;
export type View = { x: number; y: number; zoom: number };
export const initial: View = { x: 0.5, y: 0.5, zoom: 1 };
export function displayName(name: string) {
  const [sector, id] = name.split("-");
  return (sectors[sector] ?? sector) + " · n° " + id;
}
function photoUrl(key: string, block: string) {
  return "/" + key + "/scenes/" + encodeURIComponent(block);
}
export function Photo({
  target,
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
  target?: Candidate;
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
            {!hidden && target && (
              <rect
                x={target.properties.box[0] - 4}
                y={target.properties.box[1] - 4}
                width={target.properties.box[2] + 8}
                height={target.properties.box[3] + 8}
                stroke="#fff"
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
                strokeDasharray="5 5"
                fill="none"
                pointerEvents="none"
              />
            )}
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
