import { useEffect, useState, useRef } from "react";
import { Download, ArrowUpDown } from "lucide-react";
import { number as n } from "./data";
import "./territories.css";

const cover = {
  built: "Bâti",
  vegetation: "Végétation",
  trees: "Arbres",
  water: "Eau",
};
const climate = {
  dry: "Mois secs cumulés",
  temp: "Température moyenne",
  rain: "Pluie annuelle",
};
const names = { ...cover, ...climate, pool: "Piscines candidates" };
type X = keyof typeof cover | "pool";
type Y = keyof typeof cover | keyof typeof climate;
type Row = {
  code: string;
  name: string;
  path: string;
  x: number | null;
  y: number | null;
  area: number;
  excluded?: number;
  cell: string | null;
  before?: number;
  after?: number;
  survey?: number;
  outlier: boolean;
};
type Data = {
  rows: Row[];
  points: { id: string; x: number; y: number; codes: string[] }[];
  r: number | null;
  grouped: boolean;
  fences: number[] | null;
  x: X;
  y: Y;
  start: number;
  end: number;
  relative: boolean;
};
type Props = {
  token: string;
  open: (code: string, x: X, start: number, end: number) => void;
};
const years = Array.from({ length: 7 }, (_, i) => 2017 + i);
const fmt = (v: number | null) => (v == null ? "—" : n(v, 2));
const unit = (key: X | Y, rel: boolean) =>
  key === "pool"
    ? "sites"
    : key === "dry"
      ? "mois"
      : key === "temp"
        ? "°C"
        : key === "rain"
          ? "mm"
          : rel
            ? "pt"
            : "ha";
function save(d: Data, rows: Row[]) {
  const csv = [
    "code,name,start,end,x,x_unit,x_value,y,y_unit,y_value,area_ha,excluded_ha,cell,outlier,survey,before,after",
    ...rows.map((r) =>
      [
        r.code,
        '"' + r.name.replaceAll('"', '""') + '"',
        d.start,
        d.end,
        d.x,
        unit(d.x, d.relative),
        r.x,
        d.y,
        unit(d.y, d.relative),
        r.y,
        r.area,
        r.excluded,
        r.cell,
        r.outlier,
        r.survey,
        r.before,
        r.after,
      ].join(","),
    ),
  ];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([csv.join("\r\n")], { type: "text/csv;charset=utf-8" }),
  );
  a.download = [d.x, d.y, d.start, d.end].join("-") + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function Territories({ token, open }: Props) {
  const [x, setX] = useState<X>("built");
  const [y, setY] = useState<Y>("vegetation");
  const [start, from] = useState(2017),
    [end, to] = useState(2023);
  const [relative, rel] = useState(true);
  const [data, set] = useState<Data>();
  const [error, fail] = useState("");
  const pool = x === "pool";
  const query = new URLSearchParams({
    x,
    y,
    start: String(pool ? 2021 : start),
    end: String(pool ? 2024 : end),
    relative: String(!pool && relative),
  }).toString();
  useEffect(() => {
    const c = new AbortController();
    set(undefined);
    fail("");
    fetch("/v2/phenomena/territories?" + query, {
      headers: { "X-API-Key": token },
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok)
          throw Error(
            [409, 503].includes(r.status)
              ? "Synthèse à préparer avec python -m orbitrisk.catalog.territories"
              : "Comparaison indisponible.",
          );
        return r.json();
      })
      .then((r) => {
        if (!c.signal.aborted) set(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(e.message);
      });
    return () => c.abort();
  }, [query, token]);
  return (
    <>
      <div className="phControls trControls">
        <label>
          Classer par
          <select
            value={x}
            onChange={(e) => {
              const key = e.target.value as X;
              setX(key);
              if (key === "pool") setY("dry");
              else if (key === y)
                setY(key === "built" ? "vegetation" : "built");
            }}
          >
            {Object.entries({ ...cover, pool: names.pool }).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label>
          Croiser avec
          <select value={y} onChange={(e) => setY(e.target.value as Y)}>
            {Object.entries(pool ? climate : { ...cover, ...climate })
              .filter(([k]) => k !== x)
              .map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
          </select>
        </label>
        <label>
          Mesure
          <select
            disabled={pool}
            value={pool ? "sites" : relative ? "pt" : "ha"}
            onChange={(e) => rel(e.target.value === "pt")}
          >
            {pool ? (
              <option>sites</option>
            ) : (
              <>
                <option value="pt">Part en points</option>
                <option value="ha">Hectares</option>
              </>
            )}
          </select>
        </label>
        <label>
          Début
          <select
            disabled={pool}
            value={pool ? 2021 : start}
            onChange={(e) => {
              from(+e.target.value);
              if (+e.target.value >= end) to(2023);
            }}
          >
            {years.slice(0, -1).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        <label>
          Fin
          <select
            disabled={pool}
            value={pool ? 2024 : end}
            onChange={(e) => to(+e.target.value)}
          >
            {(pool ? [2024] : years.filter((k) => k > start)).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
      </div>
      {data ? (
        <Dashboard key={query} d={data} open={open} />
      ) : (
        <p role="status">{error || "Comparaison en cours…"}</p>
      )}
    </>
  );
}
function Dashboard({ d, open }: { d: Data; open: Props["open"] }) {
  const [code, pick] = useState("");
  const [search, find] = useState("");
  const [odd, toggle] = useState(false);
  const [asc, sort] = useState(d.x === "vegetation" || d.x === "trees");
  const [axis, show] = useState<"x" | "y">("x");
  const pool = d.x === "pool";
  const all = d.rows.filter((r) => r.x != null);
  const rows = all
    .filter(
      (r) =>
        (!odd || r.outlier) &&
        (r.name + " " + r.code)
          .toLowerCase()
          .includes(search.trim().toLowerCase()),
    )
    .sort((a, b) => (a.x! - b.x!) * (asc ? 1 : -1));
  const active = rows.find((r) => r.code === code) ?? rows[0];
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = list.current,
      button = box?.querySelector<HTMLButtonElement>("[aria-pressed=true]");
    if (!box || !button) return;
    const dy =
      button.getBoundingClientRect().top - box.getBoundingClientRect().top;
    if (dy < 0 || dy + button.offsetHeight > box.clientHeight)
      box.scrollTop += dy;
  }, [active, asc, search, odd]);
  const index = new Set(rows.map((r) => r.code));
  const key = d[axis];
  const ux = unit(d.x, d.relative),
    uy = unit(d.y, d.relative);
  const max = Math.max(0, ...all.map((r) => Math.abs(r[axis] ?? 0)));
  const colors = [
    "#9c3923",
    "#df7852",
    "#f8ceb1",
    "#f3f0e9",
    "#b1dfdc",
    "#3baca6",
    "#006764",
  ];
  const color = (r: Row) => {
    const v = r[axis];
    if (v == null || !index.has(r.code)) return "#dce3ed";
    return colors[3 + Math.sign(v) * Math.ceil((3 * Math.abs(v)) / (max || 1))];
  };
  const pts = d.points;
  const xs = pts.map((p) => p.x),
    ys = pts.map((p) => p.y);
  const scale = (v: number, a: number[]) =>
    Math.max(...a) === Math.min(...a)
      ? 0.5
      : (v - Math.min(...a)) / (Math.max(...a) - Math.min(...a));
  const label = (k: X | Y) => (k === "dry" ? "" : "Δ ") + names[k];
  return (
    <div className="trGrid">
      <section className="trMap">
        <div className="trBar">
          {(["x", "y"] as const).map((a) => (
            <button key={a} aria-pressed={axis === a} onClick={() => show(a)}>
              {label(d[a])}
            </button>
          ))}
        </div>
        <svg
          viewBox="359000 -6510000 132000 164000"
          aria-label="Communes de Gironde"
          fillRule="evenodd"
        >
          {d.rows.map((r) => (
            <path
              key={r.code}
              d={r.path}
              fill={color(r)}
              stroke="white"
              strokeWidth="170"
              onClick={() => {
                if (index.has(r.code)) pick(r.code);
              }}
            >
              <title>
                {r.name} · {fmt(r[axis])}
              </title>
            </path>
          ))}
          {active && (
            <path
              d={active.path}
              fill="none"
              stroke="#14234d"
              strokeWidth="800"
              pointerEvents="none"
            />
          )}
        </svg>
        <div className="trScale">
          <span>−{fmt(max)}</span>
          {colors.map((c) => (
            <i key={c} style={{ background: c }} />
          ))}
          <span>
            +{fmt(max)} {unit(key, d.relative)}
          </span>
        </div>
        <small>Gris · hors sélection ou sans données</small>
      </section>
      <section className="trRank">
        <div className="trBar">
          <b>Classement · {rows.length}</b>
          <button
            aria-label="Inverser le classement"
            onClick={() => {
              sort(!asc);
              pick("");
            }}
          >
            <ArrowUpDown size={15} />
            {asc ? "Croissant" : "Décroissant"}
          </button>
          <button disabled={!rows.length} onClick={() => save(d, rows)}>
            <Download size={15} />
            CSV
          </button>
        </div>
        <div className="trBar">
          <input
            type="search"
            placeholder="Nom ou code INSEE"
            aria-label="Rechercher une commune"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
          {d.fences && (
            <button aria-pressed={odd} onClick={() => toggle(!odd)}>
              Atypiques · {all.filter((r) => r.outlier).length}
            </button>
          )}
        </div>
        <div className="trLine">
          <b>Commune</b>
          <span>
            {label(d.x)} ({ux})
          </span>
          <span>
            {label(d.y)} ({uy})
          </span>
        </div>
        <div ref={list} className="trList">
          {rows.map((r, i) => (
            <button
              key={r.code}
              className="trLine"
              aria-pressed={r === active}
              onClick={() => pick(r.code)}
            >
              <span>
                {i + 1}. {r.name}
              </span>
              <b>{fmt(r.x)}</b>
              <span>{fmt(r.y)}</span>
            </button>
          ))}
        </div>
      </section>
      <section className="trInfo">
        {active ? (
          <div className="trFocus">
            <b>{active.name}</b> · {active.code}
            <p>
              {label(d.x)} · {fmt(active.x)} {ux}
              <br />
              {label(d.y)} · {fmt(active.y)} {active.y != null ? uy : ""}
            </p>
            {pool ? (
              <p>
                {active.before} → {active.after} candidats. Détections brutes à
                vérifier sur photo.
              </p>
            ) : (
              <p>
                {fmt(active.area)} ha comparables · {fmt(active.excluded ?? 0)}{" "}
                ha exclus
              </p>
            )}
            <button onClick={() => open(active.code, d.x, d.start, d.end)}>
              Explorer la commune →
            </button>
          </div>
        ) : (
          <p>Aucune commune correspondante.</p>
        )}
        <h3>Relation entre indicateurs</h3>
        <small>
          Ensemble des données · {pts.length}{" "}
          {d.grouped ? "mailles" : "communes"}
        </small>
        {pts.length > 0 && (
          <>
            <p>
              ↕ {label(d.y)} ({uy})
            </p>
            <svg
              viewBox="0 0 300 174"
              className="trPlot"
              aria-label="Nuage de points"
            >
              {[12, 76, 140].map((v) => (
                <path key={v} stroke="#d7e1ee" d={`M54 ${v}H294`} />
              ))}
              <text x="0" y="16">
                {fmt(Math.max(...ys))}
              </text>
              <text x="0" y="143">
                {fmt(Math.min(...ys))}
              </text>
              <text x="54" y="163">
                {fmt(Math.min(...xs))}
              </text>
              <text x="294" y="163" textAnchor="end">
                {fmt(Math.max(...xs))}
              </text>
              {pts.map((p) => {
                const focus = active && p.codes.includes(active.code);
                return (
                  <circle
                    key={p.id}
                    cx={58 + 230 * scale(p.x, xs)}
                    cy={136 - 120 * scale(p.y, ys)}
                    r={focus ? 6 : pts.length > 50 ? 3 : 5}
                    fill={focus ? "#ee6d35" : "#345dcc"}
                    opacity={focus ? 1 : 0.64}
                    onClick={() => {
                      find("");
                      toggle(false);
                      pick(p.codes[0]);
                    }}
                  >
                    <title>
                      {d.grouped
                        ? p.id + " · " + p.codes.length + " commune(s)"
                        : all.find((r) => r.code === p.id)?.name}{" "}
                      · {fmt(p.x)} / {fmt(p.y)}
                    </title>
                  </circle>
                );
              })}
            </svg>
            <small>
              → {label(d.x)} ({ux})
            </small>
          </>
        )}
        <p>
          <b>
            {d.r == null
              ? "Corrélation non calculée"
              : "Pearson r = " + n(d.r, 3)}
          </b>
        </p>
        {d.grouped && (
          <p>
            Une moyenne communale par maille ERA5 de 0,25°. Cliquer un point
            sélectionne sa première commune. Seules les séries appariées sont
            incluses.
          </p>
        )}
        <p>
          {pool
            ? "Relevés IGN de 2021 et 2024. Échantillon exploratoire."
            : "Écarts entre les deux années sur les pixels valides de 2017 à 2023. Les classes de surface se partagent le même territoire."}{" "}
          {d.y === "dry" &&
            "Mois secs cumulés sur la période inclusive, sous le 20ᵉ percentile mensuel de 1991–2020."}{" "}
          Aucune causalité établie.
        </p>
        {d.fences && (
          <p>
            Valeurs atypiques hors des bornes de Tukey [{fmt(d.fences[0])} à{" "}
            {fmt(d.fences[1])} {ux}].
          </p>
        )}
        <small>
          IGN · Impact Observatory · ERA5 via Open-Meteo · CC BY 4.0 pour les
          données climatiques et d’occupation du sol
        </small>
      </section>
    </div>
  );
}
