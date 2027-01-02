import { useMemo, useState } from "react";
import { ChartLine, Globe2, Scale, CalendarDays, Gauge } from "lucide-react";
import { number } from "./harvestData";
import { keyOf, lookup, sign, type Props } from "./observatoryData";
import {
  globalCrops,
  models,
  layers,
  measure,
  outline,
  variables,
  type InternationalData,
  type Row,
  type Layer,
  type Method,
  type Variable,
} from "./internationalData";
import "./international.css";

type View = Props<InternationalData> & {
  iso: string;
  peer: string;
  year: number;
  method: Method;
};
const month = [
  "",
  "janv.",
  "févr.",
  "mars",
  "avr.",
  "mai",
  "juin",
  "juil.",
  "août",
  "sept.",
  "oct.",
  "nov.",
  "déc.",
];
const colors = ["#007a69", "#6748ba"];
const absent = "#dfe6ec";
const unit = (n: number | null, u: string, digits = 2) =>
  n == null ? "—" : number(n, digits) + " " + u;
const date = (d: string | null) => (d ? d.split("-").reverse().join("/") : "—");

function MapPanel({
  data,
  iso,
  peer,
  year,
  method,
  query,
  update,
  select,
}: View & { select: (iso: string) => void }) {
  const [hover, focus] = useState("");
  const layer = keyOf(Object.keys(layers) as Layer[], query.layer, "actual");
  const paths = useMemo(
    () => Object.entries(data.shapes).map(([k, g]) => [k, outline(g)]),
    [data.shapes],
  );
  const rows = Object.fromEntries(
    data.rows.filter((r) => r.year === year).map((r) => [r.iso, r]),
  );
  const divergent = layer === "change" || layer === "error";
  const palette = divergent
    ? ["#af3e31", "#ed9752", "#f2ddba", "#b3ddd2", "#3baf98", "#006355"]
    : ["#d7f0e2", "#9edeca", "#50bea9", "#1f948b", "#145e72", "#133853"];
  const step = data.crop === "potato" ? 6 : data.crop === "soy" ? 0.6 : 1.6;
  const cuts = divergent
    ? layer === "change"
      ? [-20, -10, 0, 10, 20]
      : [-step / 2, -step / 5, 0, step / 5, step / 2]
    : [1, 2, 3, 4, 5].map((i) => step * i);
  const fmt = (v: number | null) =>
    v == null
      ? "Indisponible"
      : (divergent ? sign(v, 2) : number(v)) +
        (layer === "change" ? " %" : " t/ha");
  const describe = (k: string) =>
    data.countries[k].name + " · " + fmt(measure(rows[k], method, layer));
  const active = hover || iso;
  return (
    <article aria-label="Carte internationale">
      <header>
        <h3>
          <Globe2 />
          {globalCrops[data.crop]} dans le monde · {year}
        </h3>
        <select
          aria-label="Carte"
          value={layer}
          onChange={(e) => update({ layer: e.target.value })}
        >
          {Object.entries(layers).map(([v, n]) => (
            <option key={v} value={v}>
              {n}
            </option>
          ))}
        </select>
      </header>
      <div className="inMap">
        <svg
          role="group"
          aria-label={layers[layer] + " par pays"}
          viewBox="-181 -87 362 148"
          onMouseLeave={() => focus("")}
        >
          {[-60, -30, 0, 30, 60].map((lat) => (
            <line
              key={lat}
              x1={-180}
              x2={180}
              y1={lat}
              y2={lat}
              stroke="#dde7f1"
              strokeWidth=".24"
              strokeDasharray="1 1"
            />
          ))}
          {paths.map(([k, d]) => {
            const row = rows[k];
            const v = measure(row, method, layer);
            const picked = k === iso || k === peer;
            const label = row ? describe(k) : k;
            const choose = () => {
              if (row) select(k);
            };
            return (
              <path
                key={k}
                d={d}
                data-iso={k}
                fillRule="evenodd"
                fill={
                  v == null
                    ? absent
                    : palette[cuts.filter((c) => v >= c).length]
                }
                stroke={k === hover ? "#b6450e" : picked ? "#101e3f" : "white"}
                strokeWidth={picked || k === hover ? 0.76 : 0.28}
                role={row ? "button" : undefined}
                aria-label={label}
                tabIndex={k === iso ? 0 : undefined}
                onMouseEnter={() => focus(row ? k : "")}
                onClick={choose}
                onKeyDown={(e) => {
                  if (e.key === "Enter") choose();
                }}
              >
                <title>{label}</title>
              </path>
            );
          })}
        </svg>
      </div>
      <div className="inKey">
        {palette.map((c, i) => (
          <div key={c}>
            <b style={{ background: c }} />
            {i === 0 ? "< " + number(cuts[0]) : "≥ " + number(cuts[i - 1])}
          </div>
        ))}
        <div>
          <b style={{ background: absent }} />
          N/D
        </div>
      </div>
      <p className="inCaption">
        <strong>{describe(active)}</strong>{" "}
        {active === iso && !data.countries[iso].mapped
          ? " · Hors fond de carte"
          : ""}
        <span>
          {layer === "change" ? "%" : "t/ha"} ·{" "}
          {
            Object.values(rows).filter((r) => measure(r, method, layer) != null)
              .length
          }{" "}
          pays et territoires
        </span>
      </p>
      <p>
        {layer === "error"
          ? "Une erreur positive indique une surestimation."
          : layer === "change"
            ? "Variation du rendement FAO par rapport aux cinq récoltes de N−6 à N−2."
            : "Sélectionnez un pays sur la carte ou dans la liste."}{" "}
        Le gris signale une donnée manquante.
      </p>
    </article>
  );
}

function History({ data, iso, peer, year, update }: View) {
  const [hover, focus] = useState<number | null>(null);
  const series = [iso, peer].map((k) => data.countries[k]);
  const years = data.history;
  const ceiling =
    Math.max(
      1,
      Math.ceil(
        Math.max(...series.flatMap((c) => c.values.map((v) => v ?? 0))) / 4,
      ),
    ) * 4;
  const x = (i: number) => 34 + (i * 508) / (years.length - 1);
  const y = (v: number) => 156 - (140 * v) / ceiling;
  const index = years.indexOf(hover ?? year);
  return (
    <article aria-label="Historique des rendements">
      <header>
        <h3>
          <ChartLine />
          Rendements nationaux
        </h3>
        <span>FAOSTAT · 1981–2025 · t/ha</span>
      </header>
      <div className="inTrack">
        <svg
          viewBox="0 0 566 184"
          role="img"
          aria-label={
            "Évolution annuelle des rendements de " +
            series.map((c) => c.name).join(" et ")
          }
          onMouseLeave={() => focus(null)}
        >
          {[0, 1, 2, 3, 4].map((t) => (
            <g key={t}>
              <line
                x1="34"
                x2="542"
                y1={y((ceiling * t) / 4)}
                y2={y((ceiling * t) / 4)}
                stroke="#e0e7ef"
              />
              <text x="26" textAnchor="end" y={y((ceiling * t) / 4) + 4}>
                {(ceiling * t) / 4}
              </text>
            </g>
          ))}
          {[0, 9, 19, 29, 39, 44].map((i) => (
            <text key={i} x={x(i)} y="176" textAnchor="middle">
              {years[i]}
            </text>
          ))}
          <line
            x1={x(index)}
            x2={x(index)}
            y1="8"
            y2="157"
            stroke="#748599"
            strokeDasharray="3 3"
          />
          {series.map((c, i) => (
            <g key={i} fill={colors[i]}>
              <path
                d={c.values
                  .map((v, j) =>
                    v == null
                      ? ""
                      : (c.values[j - 1] == null ? "M" : "L") +
                        x(j) +
                        "," +
                        y(v),
                  )
                  .join("")}
                fill="none"
                stroke={colors[i]}
                strokeWidth="2.2"
                strokeLinejoin="round"
              />
              {c.values.map((v, j) =>
                v != null ? (
                  <circle
                    key={j}
                    cx={x(j)}
                    cy={y(v)}
                    r={j === index ? 4.7 : 1.8}
                  />
                ) : null,
              )}
            </g>
          ))}
          {years.map((t, i) => (
            <rect
              key={t}
              x={x(i) - 6}
              width={12}
              height={180}
              fill="transparent"
              style={{ cursor: data.years.includes(t) ? "pointer" : "default" }}
              onMouseEnter={() => focus(t)}
              onClick={() =>
                data.years.includes(t) && update({ year: String(t) })
              }
            />
          ))}
        </svg>
      </div>
      <div className="inSeries">
        <strong>{years[index]}</strong>
        {series.map((c, i) => (
          <span key={i} style={{ color: colors[i] }}>
            {c.name} · {unit(c.values[index], "t/ha")}
          </span>
        ))}
      </div>
      <p>
        Les interruptions indiquent des années sans rendement publié. Cliquez
        sur une année à partir de 2005 pour revoir la simulation.
      </p>
    </article>
  );
}

function Outcome({
  data,
  iso,
  method,
  year,
  update,
  rows,
}: View & { rows: Row[] }) {
  return (
    <article aria-label="Comparaison des récoltes">
      <header>
        <h3>
          <Gauge />
          Récolte {year}
        </h3>
        <span className="obNote">Simulation rétrospective</span>
      </header>
      <label>
        Modèle
        <select
          aria-label="Modèle"
          value={method}
          onChange={(e) => update({ method: e.target.value })}
        >
          {data.methods.map((m) => (
            <option key={m} value={m}>
              {models[m]}
            </option>
          ))}
        </select>
      </label>
      <table aria-label="Rendement comparé">
        <thead>
          <tr>
            <th>Pays · t/ha</th>
            <th>Moyenne locale</th>
            <th>Simulation</th>
            <th>FAO</th>
            <th>Erreur</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.iso}>
              <th style={{ color: colors[i] }}>{data.countries[r.iso].name}</th>
              <td>{number(r.base)}</td>
              <td>{number(measure(r, method, "estimate"))}</td>
              <td>
                <strong>{number(r.actual)}</strong>
              </td>
              <td>{sign(measure(r, method, "error"), 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.map(
        (r) =>
          r.reason && (
            <p key={r.iso} className="obNote">
              <strong>{data.countries[r.iso].name}</strong> · {r.reason}
            </p>
          ),
      )}
      <p>
        Erreur = simulation − rendement FAO. La moyenne locale couvre {year - 6}{" "}
        à {year - 2}. Les données révisées ne reproduisent pas les informations
        disponibles à l’époque.
      </p>
      <details>
        <summary>Sources et apprentissage · {data.countries[iso].name}</summary>
        {rows.map((r) => (
          <p key={r.iso}>
            {data.countries[r.iso].name} · {data.flags[r.flag]} (FAOSTAT).{" "}
            {r.predictions &&
              number(r.n ?? null, 0) +
                " récoltes issues de " +
                r.countries +
                " pays étrangers pour le transfert. Le modèle avec le pays cible ajoute " +
                r.local_n +
                " récoltes locales."}
          </p>
        ))}
        <p>
          Les méthodes étrangères excluent chaque pays testé de l’ajustement,
          mais ont besoin de sa moyenne locale. Le modèle par culture associe
          quatre anomalies et deux interactions,{" "}
          {data.interactions
            .map(([a, b]) => variables[a] + " × " + variables[b])
            .join(" et ")}
          .
        </p>
      </details>
    </article>
  );
}

function Stability({
  data,
  year,
  update,
}: Pick<View, "data" | "year" | "update">) {
  const values = data.years.map((y) => {
    const m = data.annual[y].metrics;
    const gain =
      m.specific && m.drift?.mae
        ? 100 * (1 - m.specific.mae / m.drift.mae)
        : null;
    return { y, gain };
  });
  const max = Math.max(1, ...values.map((v) => Math.abs(v.gain ?? 0)));
  const wins = values.filter((v) => v.gain !== null && v.gain > 0).length;
  const countries = Object.values(data.countries).filter(
    ({ scores: s }) => s.n && s.metrics.specific!.mae < s.metrics.drift!.mae,
  ).length;
  const current = values.find((v) => v.y === year)!;
  return (
    <section className="inStability" aria-label="Stabilité du gain météo">
      <h4>Le gain se retrouve-t-il chaque année ?</h4>
      <p>
        La météo par culture fait mieux que la tendance étrangère dans {wins}{" "}
        campagnes sur {data.scores.years} et {countries} pays sur{" "}
        {data.scores.countries}.
      </p>
      <div className="inBars">
        {values.map(({ y, gain }) => {
          const label =
            String(y) +
            " · " +
            (gain === null ? "indisponible" : sign(gain, 2) + " %");
          return (
            <button
              key={y}
              type="button"
              aria-label={label}
              title={label}
              aria-pressed={year === y}
              onClick={() => update({ year: String(y) })}
            >
              {gain !== null && (
                <span
                  style={{
                    height: Math.max(1, (45 * Math.abs(gain)) / max) + "%",
                    [gain > 0 ? "bottom" : "top"]: "50%",
                    background: gain > 0 ? "#0b8775" : "#c75d37",
                  }}
                />
              )}
            </button>
          );
        })}
      </div>
      <div className="inCaption">
        <span>{data.years[0]}</span>
        <strong aria-live="polite">
          {year} ·{" "}
          {current.gain == null ? "Indisponible" : sign(current.gain, 2) + " %"}
        </strong>
        <span>{data.years.at(-1)}</span>
      </div>
      <p>
        Au-dessus de zéro, l’erreur diminue. Sélectionnez une barre pour
        retrouver la campagne sur la carte.
      </p>
    </section>
  );
}

function Results({ data, year, iso, method, query, update }: View) {
  const scopes = {
    all: "Tous les pays · 2005–2025",
    annual: "Tous les pays · " + year,
    local: data.countries[iso].name + " · 2005–2025",
    official: "Chiffres officiels · 2005–2025",
  };
  const scope = keyOf(
    Object.keys(scopes) as (keyof typeof scopes)[],
    query.scope,
    "all",
  );
  const s = {
    all: data.scores,
    annual: data.annual[year],
    local: data.countries[iso].scores,
    official: data.official,
  }[scope];
  const gap = s.n
    ? 100 * (1 - s.metrics.specific!.mae / s.metrics.drift!.mae)
    : 0;
  return (
    <article aria-label="Bilan des modèles">
      <header>
        <h3>
          <Scale />
          Quel modèle se trompe le moins ?
        </h3>
        <select
          aria-label="Périmètre du bilan"
          value={scope}
          onChange={(e) => update({ scope: e.target.value })}
        >
          {Object.entries(scopes).map(([k, n]) => (
            <option key={k} value={k}>
              {n}
            </option>
          ))}
        </select>
      </header>
      <div className="obMetrics">
        <div>
          Simulations<strong>{number(s.issued, 0)}</strong>
        </div>
        <div>
          Vérifiées<strong>{number(s.n, 0)}</strong>
        </div>
        <div>
          Pays évalués<strong>{s.countries}</strong>
        </div>
      </div>
      {s.n ? (
        <>
          <table className="obMethods" aria-label="Erreurs des cinq modèles">
            <thead>
              <tr>
                <th>Modèle</th>
                <th>
                  Erreur abs.
                  <br />
                  t/ha
                </th>
                <th>
                  Biais
                  <br />
                  t/ha
                </th>
                <th>
                  Erreur
                  <br />
                  relative
                </th>
              </tr>
            </thead>
            <tbody>
              {data.methods.map((m) => {
                const v = s.metrics[m]!;
                return (
                  <tr key={m} data-active={m === method}>
                    <th>
                      <button
                        aria-pressed={m === method}
                        onClick={() => update({ method: m })}
                      >
                        {models[m]}
                      </button>
                    </th>
                    <td>{number(v.mae, 3)}</td>
                    <td>{sign(v.bias, 3)}</td>
                    <td>{unit(v.normalized, "%", 1)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className={gap > 0 ? "obBadge" : "obNote"}>
            Par rapport à la tendance étrangère seule, le modèle météo par
            culture{" "}
            {Math.abs(gap) < 0.05
              ? "donne une erreur absolue moyenne similaire"
              : (gap > 0 ? "réduit" : "augmente") +
                " l’erreur absolue moyenne de " +
                number(Math.abs(gap), 1) +
                " %"}{" "}
            sur cet échantillon.
          </p>
          <p>
            Chaque récolte vérifiée compte une fois. L’erreur relative rapporte
            chaque erreur absolue à la moyenne locale. Le biais indique le sens
            de l’écart moyen.
          </p>
          {scope === "all" && <Stability {...{ data, year, update }} />}
        </>
      ) : (
        <p className="obNote">Aucune simulation vérifiable sur ce périmètre.</p>
      )}
    </article>
  );
}

function Season({ data, rows }: { data: InternationalData; rows: Row[] }) {
  const cycle = (r: Row) => {
    const cal = data.countries[r.iso].calendar;
    return cal?.sow ? month[cal.sow] + " → " + month[cal.harvest] : "—";
  };
  return (
    <article aria-label="Calendrier et météo">
      <header>
        <h3>
          <CalendarDays />
          Du semis à la récolte
        </h3>
        <span>SAGE · CRU-TS 4.10</span>
      </header>
      <table aria-label="Saisons par pays">
        <thead>
          <tr>
            <th>Cycle dominant</th>
            {rows.map((r) => (
              <th key={r.iso}>{data.countries[r.iso].name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries({
            "Semis → récolte": cycle,
            "Météo jusqu’au": (r: Row) => date(r.through),
            "Surface du cycle couverte": (r: Row) => unit(r.coverage, "%", 1),
            "Pixels communs": (r: Row) => number(r.cells, 0),
          }).map(([name, value]) => (
            <tr key={name}>
              <th>{name}</th>
              {rows.map((r) => (
                <td key={r.iso}>{value(r)}</td>
              ))}
            </tr>
          ))}
          {(Object.keys(variables) as Variable[]).map((k) => (
            <tr key={k}>
              <th>Δ {variables[k]}</th>
              {rows.map((r) => (
                <td key={r.iso}>
                  {r.x
                    ? sign(r.x[k]) + (k.endsWith("_c") ? " °C" : " mm")
                    : "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        Les écarts comparent la saison aux dix précédentes sur les mêmes pixels.
        Les dates de semis varient selon les régions. La météo s’arrête avant le
        mois qui précède la récolte dominante.
      </p>
      <details>
        <summary>Comment lire la couverture ?</summary>
        {rows.map((r) => {
          const c = data.countries[r.iso];
          return (
            c.calendar && (
              <p key={r.iso}>
                {c.name} · le cycle sélectionné représente{" "}
                {number(c.calendar.share, 1)} % des hectares disposant d’un
                calendrier utilisable.
              </p>
            )
          );
        })}
        <p>
          Le seuil de 40 % et trois pixels porte sur cette sélection. Les
          calendriers et surfaces historiques peuvent mal représenter certaines
          cultures, particulièrement la pomme de terre. Le déficit additionne
          les excédents mensuels de demande évaporative sur la pluie.
        </p>
      </details>
    </article>
  );
}

export function International(props: Props<InternationalData>) {
  const { data, query, update, download } = props;
  const countries = useMemo(
    () =>
      Object.keys(data.countries).sort((a, b) =>
        data.countries[a].name.localeCompare(data.countries[b].name, "fr"),
      ),
    [data],
  );
  const iso = keyOf(countries, query.iso, "BRA");
  const peer = keyOf(
    countries.filter((k) => k !== iso),
    query.peer,
    iso === "FRA" ? "BRA" : "FRA",
  );
  const year = lookup(data.years, (y) => y, query.year, 2025);
  const method = keyOf(data.methods, query.method, "specific");
  const view = { ...props, iso, peer, year, method };
  const rows = [iso, peer].map((code) =>
    data.rows.find((r) => r.year === year && r.iso === code)!,
  );
  const select = (k: string) =>
    update({ iso: k, peer: k === peer ? iso : peer });
  const options = (exclude?: string) =>
    countries
      .filter((c) => c !== exclude)
      .map((c) => (
        <option key={c} value={c}>
          {data.countries[c].name}
        </option>
      ));
  return (
    <>
      <div className="obTools">
        <label>
          Culture
          <select
            aria-label="Culture"
            value={data.crop}
            onChange={(e) => update({ crop: e.target.value })}
          >
            {Object.entries(globalCrops).map(([k, n]) => (
              <option key={k} value={k}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <label>
          Pays étudié
          <select
            aria-label="Pays étudié"
            value={iso}
            onChange={(e) => select(e.target.value)}
          >
            {options()}
          </select>
        </label>
        <label>
          Comparer avec
          <select
            aria-label="Comparer avec"
            value={peer}
            onChange={(e) => update({ peer: e.target.value })}
          >
            {options(iso)}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne"
            value={year}
            onChange={(e) => update({ year: e.target.value })}
          >
            {data.years
              .slice()
              .reverse()
              .map((y) => (
                <option key={y}>{y}</option>
              ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid inGrid">
        <div className="obCol">
          <MapPanel {...view} select={select} />
          <History {...view} />
          <Season data={data} rows={rows} />
        </div>
        <div className="obCol">
          <Outcome {...view} rows={rows} />
          <Results {...view} />
        </div>
      </div>
    </>
  );
}
