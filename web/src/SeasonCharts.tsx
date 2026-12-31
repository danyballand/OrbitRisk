import { number } from "./harvestData";
import {
  delta,
  fields,
  formatted,
  reading,
  reference,
  shortMonth,
  titleMonth,
  type Campaign,
  type Month,
  type Field,
} from "./seasonData";

type ChartProps = {
  field: Field;
  current: Campaign;
  month: number;
  pick: (month: number) => void;
};

function trace(values: (number | null)[], scale: (value: number) => number) {
  return values
    .map((v, i) =>
      v == null
        ? ""
        : (values[i - 1] == null ? "M" : "L") +
          (100 * (i + 0.5)) / values.length +
          " " +
          scale(v),
    )
    .join(" ");
}

export function Profile({
  field,
  current,
  month,
  pick,
  change,
}: ChartProps & { change: (field: Field) => void }) {
  const values = current.months.map((m) => m[field]);
  const prior = current.months.map((m) => reference(m, field));
  const indices = field !== "deficit_mm";
  const all = [...values, ...prior].filter((v) => v != null);
  const ceiling = indices
    ? Math.ceil(Math.max(0.1, ...all) * 10) / 10
    : Math.ceil(Math.max(20, ...all) / 20) * 20;
  const floor = indices
    ? Math.floor(Math.min(ceiling - 0.45, ...all) * 10) / 10
    : 0;
  const scale = (value: number) =>
    (100 * (ceiling - value)) / (ceiling - floor);
  const hasPrior = prior.some((v) => v != null);
  return (
    <section className="ssProfile">
      <div className="atLine">
        <h3>Saison {current.year}</h3>
        <div
          className="atSwitch"
          role="group"
          aria-label="Indicateur saisonnier"
        >
          {(Object.keys(fields) as Field[]).map((k) => (
            <button
              key={k}
              aria-pressed={k === field}
              onClick={() => change(k)}
            >
              {fields[k]}
            </button>
          ))}
        </div>
      </div>
      <div className="ssKey">
        <span>
          {field === "ndvi"
            ? "Végétation · NDVI"
            : field === "ndmi"
              ? "Humidité · NDMI"
              : "Déficit hydrique · mm"}
        </span>
        {hasPrior ? (
          <span>Moyenne antérieure</span>
        ) : (
          <small>Historique insuffisant</small>
        )}
      </div>
      <div className="ssGraph">
        <div className="ssAxis" aria-hidden="true">
          {[ceiling, (ceiling + floor) / 2, floor].map((v) => (
            <span key={v}>{number(v)}</span>
          ))}
        </div>
        <div className="ssPlot">
          {(indices || hasPrior) && (
            <svg
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path d={trace(prior, scale)} className="ssPrior" />
              {indices && <path d={trace(values, scale)} />}
            </svg>
          )}
          {current.months.map((m, i) => {
            const v = values[i],
              p = prior[i];
            const label =
              titleMonth(m.month) +
              " " +
              current.year +
              " · " +
              fields[field] +
              " " +
              (v == null
                ? "indisponible"
                : indices
                  ? formatted(v)
                  : number(v, 1) + " mm") +
              (p == null
                ? ""
                : " · Moyenne antérieure " +
                  (indices ? formatted(p) : number(p, 1) + " mm"));
            return (
              <button
                key={m.month}
                title={label}
                aria-label={label}
                aria-pressed={m.month === month}
                onClick={() => pick(m.month)}
              >
                {p != null && (
                  <i
                    className="ssDot ssPrior"
                    style={{ top: scale(p) + "%" }}
                  />
                )}
                {v != null &&
                  (indices ? (
                    <i className="ssDot" style={{ top: scale(v) + "%" }} />
                  ) : (
                    <i
                      className="ssBar"
                      style={{ height: 100 - scale(v) + "%" }}
                    />
                  ))}
                <span>
                  {shortMonth(m.month)}
                  <b>{reading(m, field, false)}</b>
                </span>
              </button>
            );
          })}
        </div>
      </div>
      {!all.length && (
        <p role="status">Aucune mesure exploitable pour cette campagne.</p>
      )}
    </section>
  );
}

function shade(value: number | null, field: Field, diff: boolean) {
  if (value == null) return;
  // Fixed limits allow direct comparisons between sites and years.
  const limit =
    field === "deficit_mm"
      ? diff
        ? 50
        : 150
      : diff
        ? 0.2
        : field === "ndmi"
          ? 0.5
          : 1;
  const intensity = Math.min(1, Math.abs(value) / limit);
  const color = value < 0 ? "var(--ssNeg)" : "var(--ssColor)";
  return {
    background:
      "color-mix(in srgb, " +
      color +
      " " +
      Math.round(100 * intensity) +
      "%, #f5f7fb)",
    color: intensity > 0.65 ? "white" : "#162d49",
  };
}
function label(m: Month, year: number, field: Field, diff: boolean) {
  const value = diff ? delta(m, field) : m[field];
  const text =
    value == null
      ? m[field] == null
        ? "mesure absente"
        : "historique insuffisant"
      : field === "deficit_mm"
        ? number(value, 1) + " mm"
        : formatted(value, diff);
  return (
    titleMonth(m.month) +
    " " +
    year +
    " · " +
    (diff ? "Écart " : "") +
    fields[field] +
    " · " +
    text
  );
}

export function Matrix({
  current,
  field,
  month,
  pick,
  seasons,
  choose,
  anomaly,
  toggle,
}: ChartProps & {
  seasons: Campaign[];
  choose: (year: number) => void;
  anomaly: boolean;
  toggle: (v: boolean) => void;
}) {
  const indices = field !== "deficit_mm";
  const diff = anomaly;
  return (
    <section className="ssMatrix">
      <div className="atLine">
        <h3>Historique {indices ? fields[field] : "du déficit"}</h3>
        <div className="atSwitch" role="group" aria-label="Mesure historique">
          <button aria-pressed={!diff} onClick={() => toggle(false)}>
            Valeurs
          </button>
          <button aria-pressed={diff} onClick={() => toggle(true)}>
            Écarts
          </button>
        </div>
      </div>
      <div className="ssCells" role="group" aria-label="Campagnes par mois">
        <div aria-hidden="true">
          <span />
          {current.months.map((m) => (
            <span key={m.month}>{shortMonth(m.month)}</span>
          ))}
        </div>
        {seasons.map((season) => (
          <div key={season.year} data-current={season.year === current.year}>
            <b>{season.year}</b>
            {season.months.map((m) => {
              const desc = label(m, season.year, field, diff);
              return (
                <button
                  key={m.month}
                  title={desc}
                  aria-label={desc}
                  aria-pressed={
                    season.year === current.year && m.month === month
                  }
                  style={shade(diff ? delta(m, field) : m[field], field, diff)}
                  onClick={() => {
                    choose(season.year);
                    pick(m.month);
                  }}
                >
                  {reading(m, field, diff)}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <div className="ssScale">
        <span>
          {diff
            ? indices
              ? "≤ −0,20"
              : "≤ −50 mm"
            : field === "ndmi"
              ? "≤ −0,5"
              : indices
                ? "−1"
                : "0"}
        </span>
        <i data-split={diff || indices} />
        <span>
          {diff
            ? indices
              ? "≥ +0,20"
              : "≥ +50 mm"
            : field === "ndmi"
              ? "≥ 0,5"
              : indices
                ? "1"
                : "≥ 150 mm"}
        </span>
        <span>— Indisponible</span>
      </div>
      {diff && (
        <p>
          Écart à la moyenne du même mois sur au moins deux années antérieures
          disponibles.
        </p>
      )}
    </section>
  );
}
