import { useState } from "react";
import { months } from "./trainingData";
import "./backtestCharts.css";

type Horizon = { month: number; baseline: number; model: number };
type Bin = {
  lower: number;
  upper: number;
  n: number;
  mean_prediction: number | null;
  observed_rate: number | null;
  positives: number;
};

const date = (m: number) => "1er " + months[m - 1];

export function HorizonChart({
  points,
  month,
  select,
  unit,
}: {
  points: Horizon[];
  month: number;
  select: (m: number) => void;
  unit: string;
}) {
  const [preview, show] = useState<number>();
  const current =
    points.find((p) => p.month === (preview ?? month)) ?? points[0];
  if (!current) return null;
  const digits = unit === "Brier" ? 3 : 2;
  const format = new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format;
  // Four equal intervals from zero, with grid labels exact at display precision.
  const peak = Math.max(...points.flatMap((p) => [p.baseline, p.model]));
  const step = Math.max(
    10 ** -digits,
    10 ** Math.floor(Math.log10(peak / 4)) / 2,
  );
  const ceiling = Math.max(1, Math.ceil(peak / (4 * step))) * 4 * step;
  return (
    <div
      className="btChart btHorizon"
      role="group"
      aria-label="Pertes par date simulée"
    >
      <div className="btSeries">
        <b>{date(current.month)}</b>
        <span className="btHint">{unit} · Plus bas = mieux</span>
        <span>
          <i />
          Référence <b>{format(current.baseline)}</b>
        </span>
        <span>
          <i />
          Modèle <b>{format(current.model)}</b>
        </span>
      </div>
      <div className="btPlot">
        <div className="btAxis" aria-hidden="true">
          {[1, 0.75, 0.5, 0.25, 0].map((fraction) => (
            <span key={fraction}>{format(ceiling * fraction)}</span>
          ))}
        </div>
        {points.map((p) => (
          <button
            type="button"
            className="btDate"
            key={p.month}
            aria-pressed={p.month === month}
            aria-label={
              date(p.month) +
              " · Référence " +
              format(p.baseline) +
              " · Modèle " +
              format(p.model) +
              " · " +
              unit
            }
            onMouseEnter={() => show(p.month)}
            onMouseLeave={() => show(undefined)}
            onFocus={() => show(p.month)}
            onBlur={() => show(undefined)}
            onClick={() => select(p.month)}
          >
            <span className="btPair">
              <i style={{ height: (100 * p.baseline) / ceiling + "%" }} />
              <i style={{ height: (100 * p.model) / ceiling + "%" }} />
            </span>
            <span className="btMonth">
              <span>1er </span>
              {months[p.month - 1]}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

const percentage = new Intl.NumberFormat("fr-FR", {
  style: "percent",
  maximumFractionDigits: 1,
}).format;
const interval = (b: Bin) =>
  Math.round(b.lower * 100) + "–" + Math.round(b.upper * 100) + " %";
const count = (n: number, positives: number) =>
  n
    ? positives + (positives > 1 ? " baisses" : " baisse") + " sur " + n
    : "Classe vide";

export function ReliabilityChart({ bins }: { bins: Bin[] }) {
  const [chosen, choose] = useState<number>();
  const [preview, show] = useState<number>();
  const current = bins.find((b) => b.lower === (preview ?? chosen));
  const total = bins.reduce((s, b) => s + b.n, 0);
  const positives = bins.reduce((s, b) => s + b.positives, 0);
  return (
    <div
      className="btChart btReliability"
      role="group"
      aria-label="Fiabilité par classe de probabilité"
    >
      <div className="btBin btKey" aria-hidden="true">
        <span>Classe</span>
        <span className="btScale">
          <span>0</span>
          <span>50</span>
          <span>100 %</span>
        </span>
        <span>Estimé</span>
        <span>Observé</span>
        <span title="Nombre de cas">n</span>
      </div>
      {bins.map((b) => {
        const { mean_prediction: estimate, observed_rate: observed } = b;
        const valid = b.n > 0 && estimate != null && observed != null;
        const predicted = valid ? percentage(estimate) : "—";
        const actual = valid ? percentage(observed) : "—";
        const label =
          interval(b) +
          " · " +
          count(b.n, b.positives) +
          (valid
            ? " · Risque estimé " + predicted + " · Taux observé " + actual
            : "");
        return (
          <button
            type="button"
            key={b.lower}
            className="btBin"
            aria-pressed={b.lower === chosen}
            aria-label={label}
            title={label}
            onMouseEnter={() => show(b.lower)}
            onMouseLeave={() => show(undefined)}
            onFocus={() => show(b.lower)}
            onBlur={() => show(undefined)}
            onClick={() => choose(chosen === b.lower ? undefined : b.lower)}
          >
            <span>{interval(b)}</span>
            {valid ? (
              <span className="btRange">
                <i
                  style={{
                    left: Math.min(estimate, observed) * 100 + "%",
                    width: Math.abs(estimate - observed) * 100 + "%",
                  }}
                />
                <i style={{ left: estimate * 100 + "%" }} />
                <i style={{ left: observed * 100 + "%" }} />
              </span>
            ) : (
              <span className="btEmpty">Vide</span>
            )}
            <span>{predicted}</span>
            <span>{actual}</span>
            <span>{b.n}</span>
          </button>
        );
      })}
      <div className="btTotal">
        {current
          ? interval(current) + " · " + count(current.n, current.positives)
          : total
            ? "Toutes classes · " + count(total, positives)
            : "Aucune observation"}
      </div>
    </div>
  );
}
