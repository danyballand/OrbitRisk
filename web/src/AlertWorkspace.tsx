import { useEffect, useState, type ComponentType, type ReactNode } from "react";
import { Download, Info } from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { type Crop, crops } from "./harvestData";
import departments from "./harvestDepartments.json";
import { months } from "./trainingData";
import { api } from "./worldData";
import { archive } from "./cropSceneData";
import type { PilotProps } from "./PilotControls";
import { categories } from "./alertData";
import "./alerts.css";

type Calendar = {
  version: string;
  crop: Crop;
  years: number[];
  months: number[];
};
export type AlertProps<D, M> = PilotProps & {
  data: D;
  method: M;
  change: (value: M) => void;
  month: number;
  pick: (month: number) => void;
  year: number;
};
export function AlertWorkspace<D extends Calendar, M extends string>({
  view,
  methods,
  initial,
  defaultMonth,
  Results,
  ...props
}: PilotProps & {
  view: "alertes" | "fiabilite" | "signaux" | "selection" | "calendrier";
  methods: Record<M, string>;
  initial: M;
  defaultMonth: number;
  Results: ComponentType<AlertProps<D, M>>;
}) {
  const [scope, methodLabel, className] = (
    {
      alertes: ["alerts", "Règle d’alerte", ""],
      fiabilite: ["reliability", "Règle d’alerte", " rlWorkspace"],
      signaux: ["signals", "Algorithme", " sgWorkspace"],
      selection: ["selection", "Périmètre du bilan", " slWorkspace"],
      calendrier: ["phenology", "Modèle", " pnWorkspace"],
    } as const
  )[view];
  const { token, crop, picked, choose, changeCrop } = props;
  const [method, change] = useState<M>(initial);
  const [month, pick] = useState(() => {
    const requested = Number(new URLSearchParams(location.search).get("month"));
    return [5, 6, 7, 8].includes(requested) ? requested : defaultMonth;
  });
  const [busy, downloading] = useState(false);
  const [failure, message] = useState("");
  const [loaded, store] = useState<D>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    message("");
    api<D>(token, crop, ctrl.signal, {}, scope)
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, crop, attempt, scope]);

  async function save(data: D) {
    downloading(true);
    message("");
    try {
      await archive(token, data, view);
    } catch (e) {
      message((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  const data = loaded?.crop === crop ? loaded : undefined;
  const year = data?.years.includes(picked) ? picked : data?.years.at(-1);
  return (
    <div className={"alWorkspace" + className}>
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : data && year ? (
        <>
          <div className="alControls">
            <label>
              Culture
              <select
                aria-label="Culture"
                value={data.crop}
                onChange={(e) => changeCrop(e.target.value as Crop)}
              >
                {Object.entries(crops).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Campagne
              <select
                aria-label="Campagne étudiée"
                value={year}
                onChange={(e) => choose(Number(e.target.value))}
              >
                {data.years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label>
              Date simulée
              <select
                aria-label="Date simulée"
                value={month}
                onChange={(e) => pick(Number(e.target.value))}
              >
                {data.months.map((m) => (
                  <option key={m} value={m}>
                    {date(m)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {methodLabel}
              <select
                aria-label={methodLabel}
                value={method}
                onChange={(e) => change(e.target.value as M)}
              >
                {(Object.keys(methods) as M[]).map((k) => (
                  <option key={k} value={k}>
                    {methods[k]}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="atPrimary"
              onClick={() => save(data)}
              disabled={busy}
              aria-label={busy ? "Préparation…" : "Télécharger ZIP"}
            >
              <Download />
              <span>{busy ? "Préparation…" : "Télécharger ZIP"}</span>
              <span>{busy ? "…" : "ZIP"}</span>
            </button>
          </div>

          {failure && <p role="alert">{failure}</p>}
          <Results
            key={data.version}
            {...props}
            data={data}
            year={year}
            month={month}
            pick={pick}
            method={method}
            change={change}
          />
        </>
      ) : (
        <div className="trLoading" role="status">
          Chargement des résultats départementaux…
        </div>
      )}
    </div>
  );
}

const layers = { outcome: "Alertes", risk: "Risque", event: "Observation" };
type Layer = keyof typeof layers;
export const date = (month: number) => "1er " + months[month - 1];

type Location = { department: string; actual: 0 | 1 };
type Sample = {
  key: "pilot" | "country";
  periods: { year: number; month: number; rows: Location[] }[];
};

export function useSample<P extends Sample>(
  panels: P[],
  {
    code,
    select,
    year,
    month,
  }: Pick<PilotProps, "code" | "select"> & { year: number; month: number },
) {
  const [key, setKey] = useState(() =>
    new URLSearchParams(location.search).get("panel"),
  );
  const panel = panels.find((p) => p.key === key) ?? panels[0];
  function switchPanel(next: P) {
    setKey(next.key);
    const rows = next.periods.find(
      (p) => p.month === month && p.year === year,
    )?.rows;
    if (rows?.length && !rows.some((r) => r.department === code))
      select(rows[0].department);
  }
  const sampleSwitch = (
    <div role="group" aria-label="Échantillon" className="atSwitch">
      {panels.map((p) => (
        <button
          key={p.key}
          aria-pressed={p.key === panel.key}
          onClick={() => switchPanel(p)}
        >
          {p.key === "pilot" ? "Parcelles pilotes" : "Départements"}
        </button>
      ))}
    </div>
  );
  return { panel, sampleSwitch };
}

type Display = { value: number | null; category: (typeof categories)[number] };
export function AlertMap<R extends Location>({
  code,
  select,
  period,
  read,
  decisionMissing = false,
  riskLabel = "Risque calibré",
  outcomes = categories,
  outcomeLabel = "Alertes",
  abstention,
  children,
}: Pick<PilotProps, "code" | "select"> & {
  period: { year: number; month: number; rows: R[] };
  read: (row: R) => Display;
  decisionMissing?: boolean;
  riskLabel?: string;
  outcomes?: typeof categories;
  outcomeLabel?: string;
  abstention?: Display["category"];
  children: ReactNode;
}) {
  const [layer, show] = useState<Layer>("outcome");
  const { year, month, rows } = period;
  const counts = outcomes.map(() => 0);
  const label = (k: Layer) => (k === "outcome" ? outcomeLabel : layers[k]);
  const values: Record<string, number | null> = {};
  for (const row of rows) {
    const result = read(row);
    const category = outcomes.indexOf(result.category);
    counts[category]++;
    values[row.department] =
      layer === "risk"
        ? result.value == null
          ? null
          : result.value * 100
        : layer === "event"
          ? row.actual
          : category;
  }
  return (
    <section className="alMapPanel">
      <div className="alMapHeader">
        <div>
          <h3>Baisse du rendement ≥ 10 %</h3>
          <small>
            {date(month)} {year} · {rows.length} départements
          </small>
        </div>
        <div
          role="group"
          aria-label="Affichage de la carte"
          className="atSwitch"
        >
          {(Object.keys(layers) as Layer[]).map((k) => (
            <button key={k} aria-pressed={layer === k} onClick={() => show(k)}>
              {label(k)}
            </button>
          ))}
        </div>
      </div>

      {children}
      <div className="alMap">
        <HarvestMap
          values={values}
          selected={code}
          select={select}
          unit="%"
          year={year}
          delta={false}
          categories={layer === "outcome" ? outcomes : undefined}
          abstention={layer === "risk" ? abstention : undefined}
          mode={layer === "outcome" ? undefined : layer}
          riskLabel={riskLabel}
          ariaLabel={
            label(layer) + " par département · " + date(month) + " " + year
          }
        />
      </div>
      {layer === "outcome" && (
        <div className="alLegend">
          {outcomes.map((c, i) =>
            !counts[i] && (i === 4 || decisionMissing) ? null : (
              <span key={c.label}>
                <b>
                  <i style={{ background: c.color }} />
                  {counts[i]}
                </b>
                {c.legend}
              </span>
            ),
          )}
          <span>
            <b>
              <i />
              {departments.length - rows.length}
            </b>
            Sans données
          </span>
        </div>
      )}
      <div className="alNote">
        <Info />
        Simulation historique sur données révisées. La date simulée peut suivre
        la récolte.
      </div>
    </section>
  );
}
