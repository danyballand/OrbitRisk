import { useEffect, useRef, useState } from "react";
import {
  Download,
  FileUp,
  RotateCcw,
  Satellite,
  Save,
  SlidersHorizontal,
} from "lucide-react";
import { AnalogMap } from "./AnalogMap";
import { World } from "./World";
import {
  dateLabel,
  fields,
  months,
  url,
  type Field,
  type Report,
} from "./worldData";
import worldCsv from "../../examples/analogues/world.csv?raw";
import {
  exportScores,
  readFile,
  run,
  save,
  type Model,
  type Period,
  type RequestData,
  type Result,
  type Row,
  type Rule,
} from "./analogueData";
import { number as format } from "./data";
import "./analogues.css";

type Props = { token: string };
const n = (value: number, precision = 0) =>
  format(Number(value.toPrecision(14)), precision);
const years = (p: Period) =>
  p.start === p.end ? String(p.start) : p.start + "–" + p.end;
const signed = (v: number) =>
  (v > 0 ? "+" : "") + n(v, Math.abs(v) < 0.01 ? 4 : 2);
const target = ([a, b]: [number, number]) =>
  a === b ? n(a, 2) : n(a, 2) + " à " + n(b, 2);
const err = (e: unknown) =>
  e instanceof Error ? e.message : "Analyse indisponible.";

const world: RequestData = {
  csv_data: worldCsv,
  model: {
    reference: "FR",
    baseline: { start: 2001, end: 2010 },
    period: { start: 2011, end: 2020 },
    criteria: [
      { key: "temp", weight: 25, tolerance: 9.84, low: null, high: null },
      { key: "pluie", weight: 25, tolerance: 1746, low: null, high: null },
    ],
  },
};

function Dates({
  label,
  p,
  span,
  change,
}: {
  label: string;
  p: Period;
  span: Period;
  change: (p: Period) => void;
}) {
  return (
    <div className="anDates">
      <span>{label}</span>
      <div>
        {(["start", "end"] as const).map((key) => (
          <select
            key={key}
            aria-label={label + (key === "start" ? " début" : " fin")}
            value={p[key]}
            onChange={(e) => {
              const value = Number(e.target.value);
              change(
                key === "start"
                  ? { start: value, end: Math.max(p.end, value) }
                  : { start: Math.min(p.start, value), end: value },
              );
            }}
          >
            {Array.from({ length: span.end - span.start + 1 }, (_, i) => (
              <option key={i}>{span.start + i}</option>
            ))}
          </select>
        ))}
      </div>
    </div>
  );
}

function Settings({
  result,
  model,
  international,
  observation,
  edit,
}: {
  result: Result;
  model: Model;
  international: boolean;
  observation?: string;
  edit: (model: Model) => void;
}) {
  const { catalog: c } = result;
  const custom = model.reference === null;
  function update(rule: Rule, patch: Partial<Rule>) {
    edit({
      ...model,
      criteria: model.criteria.map((r) =>
        r.key === rule.key ? { ...r, ...patch } : r,
      ),
    });
  }
  const sum = model.criteria.reduce((v, r) => v + r.weight, 0);
  return (
    <div className="anSettings">
      <h3>
        <SlidersHorizontal /> Profil de référence
      </h3>
      <select
        aria-label="Profil de référence"
        value={model.reference ?? ""}
        onChange={(e) => {
          const id = e.target.value;
          const criteria = model.criteria.map((r) => {
            const [a, b] = result.targets[r.key] ?? [0, 0];
            return {
              ...r,
              low: id ? null : Number(a.toPrecision(8)),
              high: id ? null : Number(b.toPrecision(8)),
            };
          });
          edit({ ...model, reference: id || null, criteria });
        }}
      >
        <option value="">Plages personnalisées</option>
        {c.sites.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name} · {years(s)}
          </option>
        ))}
      </select>
      {!custom && (
        <Dates
          label="Période de référence"
          p={model.baseline}
          span={c}
          change={(p) => edit({ ...model, baseline: p })}
        />
      )}
      <Dates
        label="Période à comparer"
        p={model.period}
        span={c}
        change={(p) => edit({ ...model, period: p })}
      />
      <div className="anRuleHead">
        <h3>Critères</h3>
        <span>Poids · Tolérance</span>
      </div>
      {model.criteria.map((r) => {
        const { label, unit } = c.metrics[r.key];
        return (
          <div className="anRule" key={r.key}>
            <div>
              <label htmlFor={"aw-" + r.key}>
                {label}
                {unit && " (" + unit + ")"}
              </label>
              <b>{sum ? n((r.weight * 100) / sum, 1) : 0} %</b>
            </div>
            <div>
              <input
                id={"aw-" + r.key}
                type="range"
                min="0"
                max="100"
                step="1"
                value={r.weight}
                aria-label={"Poids · " + label}
                onChange={(e) => update(r, { weight: Number(e.target.value) })}
              />
              <input
                type="number"
                step="any"
                min="0"
                disabled={!r.weight}
                aria-label={"Tolérance · " + label}
                value={Number.isNaN(r.tolerance) ? "" : r.tolerance}
                onChange={(e) =>
                  update(r, { tolerance: e.target.valueAsNumber })
                }
              />
            </div>
            {custom && (
              <div>
                {(["low", "high"] as const).map((k) => (
                  <label key={k}>
                    {k === "low" ? "Min" : "Max"}
                    <input
                      type="number"
                      step="any"
                      aria-label={
                        (k === "low" ? "Minimum · " : "Maximum · ") + label
                      }
                      disabled={!r.weight}
                      value={r[k] ?? ""}
                      onChange={(e) =>
                        update(r, {
                          [k]:
                            e.target.value === ""
                              ? null
                              : Number(e.target.value),
                        })
                      }
                    />
                  </label>
                ))}
              </div>
            )}
          </div>
        );
      })}
      <small>
        Poids à zéro pour ignorer un critère. Quand l’écart atteint la
        tolérance, le critère ne rapporte plus de points.
      </small>
      <details>
        <summary>Méthode et données</summary>
        <p>
          Les moyennes portent sur toutes les années demandées. Chaque écart
          réduit les points du critère proportionnellement à sa tolérance. Dans
          la plage cible, tous ses points sont acquis.
        </p>
        <p>
          Le rang sans un critère conserve les mêmes sites et redistribue les
          poids. Le score exprime une ressemblance, sans prédire un rendement.
        </p>
        {c.url ? (
          <>
            <p>
              Du 1ᵉʳ avril au 31 octobre. Winkler cumule les degrés-jours
              au-dessus de 10 °C. Gel si la minimale passe sous 0 °C en avril ou
              mai. Stations ponctuelles, séries non homogénéisées. Poids et
              tolérances illustratifs.
            </p>
            <a href={c.url} target="_blank" rel="noreferrer">
              {c.source}
            </a>
          </>
        ) : international ? (
          <p>
            Années civiles UTC. Les tolérances initiales correspondent à
            l’étendue des mesures du fichier. Les moyennes annuelles peuvent
            masquer des saisons opposées.{" "}
            <a
              href="https://power.larc.nasa.gov/docs/services/api/temporal/daily/"
              target="_blank"
              rel="noreferrer"
            >
              NASA POWER · MERRA-2
            </a>
          </p>
        ) : observation ? (
          <p>
            {observation}. Météo NASA POWER sur une maille de 0,5° × 0,625°. Les
            indices satellite, lorsqu’ils sont présents, décrivent un seul
            passage par mois choisi. Les tolérances de départ sont indicatives.
            Vérifie la saison locale de chaque site.
          </p>
        ) : (
          <p>
            CSV utilisateur. La tolérance initiale correspond à l’étendue des
            valeurs importées, ou à 1 si elles sont constantes.
          </p>
        )}
      </details>
    </div>
  );
}

function Series({
  result,
  row,
  metric,
  current,
  set,
}: {
  result: Result;
  row: Row;
  metric: string;
  current: number;
  set: (index: number) => void;
}) {
  const { label, unit } = result.catalog.metrics[metric];
  const [lo, hi] = result.targets[metric];
  const d = row.details[metric];
  const values = row.series.map((y) => y.values[metric]);
  const min = Math.min(lo, ...values);
  const max = Math.max(hi, ...values);
  const x = (i: number) =>
    values.length === 1 ? 150 : 6 + (288 * i) / (values.length - 1);
  const y = (v: number) =>
    min === max ? 46 : 84 - (76 * (v - min)) / (max - min);
  const custom = result.model.reference === null;
  return (
    <div className="anSeries">
      <strong>{label}</strong>
      <div className="anSub">
        <b>
          {row.series[current].year} · {n(values[current], 2)} {unit}
        </b>
        <span>
          Cible {target([lo, hi])} {unit}
        </span>
      </div>
      <svg
        role="img"
        aria-label={label + " par année"}
        viewBox="0 0 300 92"
        preserveAspectRatio="none"
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const ratio = (((e.clientX - box.left) * 300) / box.width - 6) / 288;
          set(
            Math.max(
              0,
              Math.min(
                values.length - 1,
                Math.round(ratio * (values.length - 1)),
              ),
            ),
          );
        }}
      >
        <rect
          x={0}
          width={300}
          y={y(hi)}
          height={y(lo) - y(hi)}
          fill="#e1e9ff"
        />
        {[...new Set([lo, hi])].map((v) => (
          <line
            key={v}
            x1={0}
            x2={300}
            y1={y(v)}
            y2={y(v)}
            stroke="#4965d6"
            strokeDasharray="4 3"
          />
        ))}
        <polyline
          fill="none"
          stroke="#008676"
          points={values.map((v, i) => x(i) + "," + y(v)).join(" ")}
        />
        <circle cx={x(current)} cy={y(values[current])} r={4} fill="#00685b" />
      </svg>
      {values.length > 1 && (
        <div className="anRange">
          {row.series[0].year}
          <input
            aria-label="Année inspectée"
            value={current}
            type="range"
            min={0}
            max={values.length - 1}
            aria-valuetext={String(row.series[current].year)}
            onChange={(e) => set(Number(e.target.value))}
          />
          {row.series.at(-1)!.year}
        </div>
      )}
      <small>
        {custom ? d.within : d.at_least} sur {values.length} ·{" "}
        {custom
          ? "dans la plage cible"
          : "au niveau de la référence ou au-dessus"}
      </small>
    </div>
  );
}

function ScenePair({
  report,
  model,
  candidate,
  year,
}: {
  report: Report;
  model: Model;
  candidate: string;
  year: number;
}) {
  const { reference, baseline } = model;
  const refYear =
    year >= baseline.start && year <= baseline.end ? year : baseline.end;
  return (
    <div className="woPair">
      {[reference, candidate].map((id) => {
        if (!id) return null;
        const site = report.sites.find((s) => s.id === id);
        const observed = id === reference ? refYear : year;
        const scene = site?.years.find((y) => y.year === observed)?.scene;
        return (
          <figure key={id}>
            <figcaption>{site?.name}</figcaption>
            {scene ? (
              <>
                <a href={scene.url} target="_blank" rel="noreferrer">
                  <img
                    src={url(scene)}
                    alt={
                      "Sentinel-2 · " +
                      site?.name +
                      " · " +
                      dateLabel(scene.date)
                    }
                  />
                </a>
                <small>{dateLabel(scene.date)}</small>
              </>
            ) : (
              <small>Image absente en {observed}</small>
            )}
          </figure>
        );
      })}
      <small>Copernicus Sentinel-2 · images modifiées</small>
    </div>
  );
}

function Results({ result, report }: { result: Result; report?: Report }) {
  const [selected, select] = useState("");
  const [metric, inspect] = useState("");
  const { model: m, catalog: c, rows, excluded } = result;
  const ref = c.sites.find((s) => s.id === m.reference);
  const row = rows.find((s) => s.id === selected) ?? rows[0];
  const [year, focus] = useState<number>();
  const index = row?.series.findIndex((p) => p.year === year) ?? -1;
  const current = index < 0 ? (row?.series.length ?? 0) - 1 : index;
  const rules = m.criteria.filter((r) => r.weight);
  const active = rules.find((r) => r.key === metric)?.key ?? rules[0].key;
  const points = [
    ...rows,
    ...[...excluded, ...(ref ? [ref] : [])].map((s) => ({ ...s, score: null })),
  ];
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  return (
    <div className="anResults">
      <div className="anHeading">
        <div>
          <h3>
            {ref
              ? ref.name + " · " + years(m.baseline)
              : "Plages personnalisées"}
          </h3>
          <small>
            {years(m.period)} · {rows.length}{" "}
            {rows.length === 1 ? "site classé" : "sites classés"} ·{" "}
            {excluded.length} hors classement
          </small>
        </div>
        <button onClick={() => exportScores(result)}>
          <Download /> CSV
        </button>
      </div>
      <div className="anExplore">
        <div className="anMapFrame">
          <AnalogMap
            points={points}
            reference={m.reference ?? ""}
            selected={row?.id ?? ""}
            onSelect={(id) => {
              select(id);
              buttons.current.get(id)?.scrollIntoView({ block: "nearest" });
            }}
          />
        </div>
        <div className="anList" role="group" aria-label="Classement">
          <div className="anListHead">
            <span>Rang et site</span>
            <span>Similarité / 100</span>
          </div>
          {rows.map((r) => (
            <button
              key={r.id}
              ref={(el) => {
                if (el) buttons.current.set(r.id, el);
                else buttons.current.delete(r.id);
              }}
              aria-pressed={r.id === row.id}
              onClick={() => select(r.id)}
            >
              <span>{r.rank}</span>
              <b>{r.name}</b>
              <i>
                <i style={{ width: r.score + "%" }} />
              </i>
              <strong>{n(r.score, 2)}</strong>
            </button>
          ))}
          {excluded.map((s) => (
            <details key={s.id}>
              <summary>
                {s.name} · {s.missing.length}{" "}
                {s.missing.length === 1
                  ? "année incomplète"
                  : "années incomplètes"}
              </summary>
              <small>
                Années manquantes ou incomplètes · {s.missing.join(", ")}
              </small>
            </details>
          ))}
          {report && row && (
            <ScenePair
              report={report}
              model={m}
              candidate={row.id}
              year={row.series[current].year}
            />
          )}
        </div>
      </div>
      {!row ? (
        <p>Aucun site ne couvre toute la période avec les critères demandés.</p>
      ) : (
        <>
          <div className="anFocus">
            <h3>{row.name}</h3>
            <b>{n(row.score, 2)} / 100</b>
            <small>
              {row.series.length}{" "}
              {row.series.length === 1 ? "année complète" : "années complètes"}
            </small>
          </div>
          <div className="anExplain">
            <div className="anTable">
              <div>
                <span>Critère</span>
                <span>Cible</span>
                <span>Écart</span>
                <span>Points</span>
                <span>Rang sans</span>
              </div>
              {rules.map(({ key: k }) => {
                const d = row.details[k];
                return (
                  <button
                    key={k}
                    aria-pressed={k === active}
                    onClick={() => inspect(k)}
                  >
                    <span>
                      {c.metrics[k].label}
                      <small>
                        {n(d.mean, 2)} {c.metrics[k].unit}
                      </small>
                    </span>
                    <span>{target(result.targets[k])}</span>
                    <span>{signed(d.delta)}</span>
                    <span>{n(d.points, 2)}</span>
                    <span>{d.rank_without ? "#" + d.rank_without : "—"}</span>
                  </button>
                );
              })}
              <small>
                « Rang sans » indique la position de ce site si l’on retire ce
                critère.
              </small>
            </div>
            <Series
              key={row.id + "-" + years(m.period)}
              result={result}
              row={row}
              metric={active}
              current={current}
              set={(i) => focus(row.series[i].year)}
            />
          </div>
        </>
      )}
    </div>
  );
}

export function Analogues({ token }: Props) {
  const [showWorld, setWorld] = useState(
    () => new URLSearchParams(location.search).get("view") === "monde",
  );
  const [lastReport, setLastReport] = useState<Report>();
  const [observation, describe] = useState<Report>();
  const [job, start] = useState<{
    body: RequestData;
    edit?: boolean;
    study?: Report;
  }>({
    body: {},
  });
  const [result, display] = useState<Result>();
  const [model, configure] = useState<Model>();
  const [csv, source] = useState<string>();
  const [error, fail] = useState("");
  const [busy, wait] = useState(true);
  const input = useRef<HTMLInputElement>(null);
  function submit(body: RequestData, edit = false, study?: Report) {
    fail("");
    wait(true);
    start({ body, edit, study: edit ? observation : study });
    if (edit) configure(body.model);
  }
  useEffect(() => {
    const c = new AbortController();
    const t = setTimeout(
      () => {
        run(token, job.body, c.signal)
          .then((data) => {
            if (c.signal.aborted) return;
            if (job.body.csv_data === worldCsv) {
              data.catalog.metrics.temp.label = "Température moyenne";
              data.catalog.metrics.pluie.label = "Précipitations";
            } else if (job.study) {
              for (const [k, v] of Object.entries(data.catalog.metrics)) {
                v.label = fields[k.split("_")[0] as Field]?.[0] ?? v.label;
              }
            }
            describe(job.study);
            display(data);
            configure(data.model);
            source(job.body.csv_data);
          })
          .catch((e) => {
            if (!c.signal.aborted) fail(err(e));
          })
          .finally(() => {
            if (!c.signal.aborted) wait(false);
          });
      },
      job.edit ? 350 : 0,
    );
    return () => {
      clearTimeout(t);
      c.abort();
    };
  }, [token, job]);
  const valid = result && model === result.model;
  const international = csv === worldCsv;
  const custom = csv && !international;
  const mixed = observation?.mixed && csv === observation.mixed.csv_data;
  const origin = observation
    ? mixed
      ? "Sentinel-2 + météo · " + months[observation.query.month!]
      : "Météo annuelle"
    : undefined;
  if (showWorld)
    return (
      <World
        token={token}
        current={lastReport}
        remember={setLastReport}
        close={() => setWorld(false)}
        compare={(r, d) => {
          submit({ csv_data: d.csv_data, model: d.model }, false, r);
          setWorld(false);
        }}
      />
    );
  return (
    <div className="anWorkspace">
      <div className="anBar">
        <select
          aria-label="Jeu de données"
          value={international ? "world" : custom ? "csv" : "france"}
          onChange={(e) => submit(e.target.value === "world" ? world : {})}
        >
          <option value="france">France · 17 stations Météo-France</option>
          <option value="world">Monde · 8 mailles NASA POWER</option>
          {custom && (
            <option value="csv">
              {origin ?? "CSV importé"} · {result?.catalog.sites.length} sites
            </option>
          )}
        </select>
        <button className="woPrimary" onClick={() => setWorld(true)}>
          <Satellite />
          Satellite + météo
        </button>
        <input
          hidden
          ref={input}
          type="file"
          accept=".csv,.json"
          aria-label="Fichier de comparaison"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            try {
              submit(await readFile(file));
            } catch {
              fail(
                "Fichier illisible. Choisissez un CSV UTF-8 ou un modèle JSON OrbitRisk.",
              );
            }
          }}
        />
        <button onClick={() => input.current?.click()}>
          <FileUp />
          Importer
        </button>
        <button
          onClick={() =>
            result &&
            save(
              JSON.stringify(
                {
                  version: result.version,
                  model,
                  csv_data: csv,
                  sha256: result.catalog.sha256,
                },
                null,
                2,
              ),
              "orbitrisk-modele.json",
            )
          }
          disabled={busy || !valid}
        >
          <Save />
          Modèle JSON
        </button>
        <button
          onClick={() => submit({})}
          aria-label="Réinitialiser les analogues"
          title="Revenir aux stations Météo-France"
        >
          <RotateCcw />
        </button>
      </div>
      {error && (
        <div className="anError" role="alert">
          {error}
        </div>
      )}
      <div className="anBody">
        <div className="anSide">
          {result && model && (
            <Settings
              result={result}
              model={model}
              international={international}
              observation={origin}
              edit={(next) =>
                submit(
                  { csv_data: csv, model: next, sha256: result.catalog.sha256 },
                  true,
                )
              }
            />
          )}
          <details>
            <summary>Importer mes séries</summary>
            <p>
              CSV UTF-8 avec une ligne par site et par année, coordonnées en
              degrés, jusqu’à 12 indicateurs numériques. L’API traite les
              données en mémoire. Le modèle JSON inclut le CSV importé.
            </p>
            <button
              onClick={() =>
                save(
                  "id,name,lat,lon,year,mesure_a,mesure_b\r\nA,Site A,48,-1,2020,10,40\r\nB,Site B,-23,-46,2024,12,42\r\nC,Site C,35,139,2024,18,49",
                  "exemple-fictif.csv",
                )
              }
            >
              Exemple fictif CSV
            </button>
          </details>
        </div>
        {result && (valid || busy) ? (
          <div className="anPanel" aria-busy={busy} inert={busy}>
            <Results
              key={result.catalog.sha256}
              result={result}
              report={mixed ? observation : undefined}
            />
          </div>
        ) : (
          <p role="status">
            {busy
              ? "Calcul des similarités…"
              : "Modifiez le profil pour relancer le calcul."}
          </p>
        )}
      </div>
    </div>
  );
}
