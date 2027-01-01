import { useState } from "react";
import departments from "./harvestDepartments.json";
import "./harvestMap.css";

type Props = {
  values: Record<string, number | null>;
  selected: string;
  select: (code: string) => void;
  unit: string;
  year: number;
  delta: boolean;
  mode?: "risk" | "event" | "error" | "gap" | "anomaly";
  fixedCuts?: readonly [number, number, number, number];
  categories?: readonly { label: string; color: string; dark: boolean }[];
  abstention?: { label: string; color: string };
  riskLabel?: string;
  gap?: { label: string; cuts: readonly [number, number, number] };
  ariaLabel?: string;
};
type Department = (typeof departments)[number];
const paris = departments.filter((d) =>
  ["75", "92", "93", "94"].includes(d.code),
);
const sequential = ["#d9f3e7", "#99dcc6", "#4fb7ac", "#108980", "#005951"];
const diverging = [
  "#a63e2a",
  "#dd7047",
  "#f8b77c",
  "#fcf1da",
  "#9bd5c5",
  "#258d80",
  "#00665f",
];
const anomalies = ["#a63e2a", "#f8b77c", "#fcf1da", "#9bd5c5", "#00665f"];
const missing = "#c0cad8";
const risk = ["#fff0cc", "#ffc270", "#f78942", "#bd4020", "#861538"];
const events = ["#a9dece", "#a82640"];
const eventLabels = ["Non", "Oui"];
const residual = [
  "#24498e",
  "#366da9",
  "#a3c8e8",
  "#eee7d2",
  "#f8c38b",
  "#ba5029",
  "#91273e",
];
const number = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
const indexNumber = new Intl.NumberFormat("fr-FR", {
  maximumFractionDigits: 3,
});
const short = new Intl.NumberFormat("fr-FR", {
  maximumSignificantDigits: 3,
  notation: "compact",
});

function scale(
  values: Props["values"],
  delta: boolean,
  mode: Props["mode"],
  unit: string,
  gap?: Props["gap"],
): {
  cuts: number[];
  colors: string[];
  single?: number;
} {
  if (mode === "risk") return { cuts: [10, 25, 50, 75], colors: risk };
  if (mode === "event") return { cuts: [1], colors: events };
  if (mode === "gap") {
    const [a, b, c] = gap?.cuts ?? [1, 5, 10];
    return { cuts: [-c, -b, -a, a, b, c], colors: residual };
  }
  if (mode === "error") {
    // Keep the same error bands when comparing years or models.
    const [a, b, c] =
      unit === "hl/ha"
        ? [2, 5, 10]
        : unit === "t/ha"
          ? [0.5, 1.5, 3]
          : [10, 25, 50];
    return { cuts: [-c, -b, -a, a, b, c], colors: residual };
  }
  if (delta)
    return {
      cuts: [-40, -20, -5, 5, 20, 40],
      colors: diverging,
    };
  // Quantiles keep smaller producing areas legible. Never split equal values.
  const sorted = departments
    .map((d) => values[d.code])
    .filter((v): v is number => Number.isFinite(v))
    .sort((a, b) => a - b);
  const cuts = [
    ...new Set(
      [1, 2, 3, 4].map((i) => sorted[Math.floor((i * sorted.length) / 5)]),
    ),
  ].filter((v) => v > sorted[0]);
  const colors = cuts.length
    ? Array.from(
        { length: cuts.length + 1 },
        (_, i) => sequential[Math.round((i * 4) / cuts.length)],
      )
    : [sorted.length ? sequential[2] : missing];
  return { cuts, colors, single: sorted[0] };
}

export function HarvestMap({
  values,
  selected,
  select,
  unit,
  year,
  delta,
  mode,
  fixedCuts,
  categories,
  abstention,
  riskLabel = "Probabilité",
  gap,
  ariaLabel,
}: Props) {
  const [hover, inspect] = useState<{
    d: Department;
    left: number;
    top: number;
  }>();
  const { cuts, colors, single } = categories
    ? { cuts: [], colors: categories.map((c) => c.color), single: undefined }
    : fixedCuts
      ? {
          cuts: fixedCuts,
          colors: mode === "anomaly" ? anomalies : sequential,
          single: undefined,
        }
      : scale(values, delta, mode, unit, gap);
  const centered = mode === "error" || mode === "gap" || mode === "anomaly";
  const signed = centered || (!mode && delta);
  const suffix = mode === "risk" || (!mode && delta) ? "%" : unit;
  const description =
    mode === "anomaly"
      ? "Écart à la moyenne"
      : mode === "gap"
        ? (gap?.label ?? "Risque − multirisque")
        : mode === "error"
          ? "Estimation − observation"
          : "Baisse d’au moins 10 %";
  const active = departments.find((d) => d.code === selected);
  const region = departments.find((d) => "r" + d.region === selected);
  const entry = active ?? region ?? departments[0];
  function observation(d: Department) {
    const n = values[d.code];
    if (n == null || !Number.isFinite(n)) return null;
    if (categories && !categories[n]) return null;
    if (mode === "event" && n !== 0 && n !== 1) return null;
    if (mode === "risk" && (n < 0 || n > 100)) return null;
    return n;
  }
  function value(d: Department) {
    if (abstention && values[d.code] === null) return abstention.label;
    const n = observation(d);
    if (n == null) return "Sans données";
    if (categories) return categories[n].label;
    if (mode === "event") return eventLabels[n];
    const index = suffix === "NDVI" || suffix === "NDMI";
    if (centered && Math.abs(n) < (index ? 0.0005 : 0.005))
      return "0 " + suffix;
    return (
      (signed && n > 0 ? "+" : "") +
      (index ? indexNumber : number).format(n) +
      " " +
      suffix
    );
  }
  function preview(d: Department, node: SVGPathElement) {
    const box = node.getBoundingClientRect();
    const frame = node.ownerSVGElement!.getBoundingClientRect();
    const x = box.left - frame.left + box.width / 2;
    const y = box.top - frame.top;
    inspect({
      d,
      left: Math.min(frame.width - 108, Math.max(108, x)),
      top: y < 69 ? y + box.height + 5 : y - 65,
    });
  }
  function area(d: Department, inset = false) {
    const v = observation(d);
    const bin =
      v == null
        ? -1
        : categories
          ? v
          : cuts.filter((c) => (centered && c < 0 ? v > c : v >= c)).length;
    const dark = categories
      ? categories[bin]?.dark
      : mode === "anomaly"
        ? bin === 0 || bin === colors.length - 1
        : bin >= 0 &&
          colors.length > 1 &&
          (bin / (colors.length - 1) >= 0.75 ||
            (centered ? bin < 2 : !mode && delta && bin === 0));
    const control = inset || !paris.includes(d);
    return (
      <g key={d.code}>
        <path
          d={d.path}
          fill={
            colors[bin] ??
            (values[d.code] === null && abstention ? abstention.color : missing)
          }
          role={control ? "button" : undefined}
          aria-hidden={!control}
          data-code={control ? d.code : undefined}
          aria-label={d.name + " (" + d.code + ") · " + year + " · " + value(d)}
          aria-pressed={selected === d.code}
          tabIndex={control ? (d === entry ? 0 : -1) : undefined}
          onMouseEnter={(e) => preview(d, e.currentTarget)}
          onMouseLeave={() => inspect(undefined)}
          onFocus={(e) => preview(d, e.currentTarget)}
          onBlur={() => inspect(undefined)}
          onClick={() => select(d.code)}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              inspect(undefined);
            } else if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              select(d.code);
            } else if (
              ["ArrowLeft", "ArrowUp", "ArrowRight", "ArrowDown"].includes(
                e.key,
              )
            ) {
              e.preventDefault();
              const step =
                e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1;
              const next =
                departments[
                  (departments.indexOf(d) + step + departments.length) %
                    departments.length
                ];
              e.currentTarget.ownerSVGElement
                ?.querySelector<SVGPathElement>(
                  '[data-code="' + next.code + '"]',
                )
                ?.focus();
            }
          }}
        />
        {(inset || d.radius > 25) && (
          <text
            x={d.x}
            y={d.y}
            fill={dark ? "#fff" : "#142f45"}
            fontSize={inset ? 10 : 48}
          >
            {d.code}
          </text>
        )}
      </g>
    );
  }
  function outline(path?: string) {
    return (
      path && (
        <g className="hmOutline">
          <path d={path} />
          <path d={path} />
        </g>
      )
    );
  }
  return (
    <div className="harvestMap" data-mode={categories ? "categories" : mode}>
      <div className="hmFrame">
        <svg
          viewBox="0 0 2360 2200"
          role="group"
          aria-label={
            ariaLabel ?? "Départements de France métropolitaine · " + year
          }
        >
          {departments.map((d) => area(d))}
          {outline(active?.path ?? region?.regionPath)}
          {outline(hover?.d.path)}
          <rect
            x="50"
            y="12"
            width="410"
            height="434"
            rx="38"
            fill="#ffffffbb"
            stroke={selected === "r11" ? "#203455" : "#bfcede"}
            strokeWidth={selected === "r11" ? 9 : 4}
          />
          <text x="255" y="408" fill="#526780" fontSize="39">
            Paris et environs
          </text>
          <g transform="translate(76 36) scale(4.5) translate(-1110 -500)">
            {paris.map((d) => area(d, true))}
            {active && paris.includes(active) && outline(active.path)}
            {hover && paris.includes(hover.d) && outline(hover.d.path)}
          </g>
        </svg>
        {hover && (
          <div
            className="hmTooltip"
            role="tooltip"
            style={{ left: hover.left, top: hover.top }}
          >
            <strong>
              {hover.d.name} ({hover.d.code})
            </strong>
            <span>
              {year} · {value(hover.d)}
            </span>
          </div>
        )}
        <a
          className="hmSource"
          href="https://www.data.gouv.fr/datasets/contours-administratifs"
          target="_blank"
          rel="noreferrer"
        >
          Etalab 2025 · ODbL
        </a>
      </div>
      {!categories && (
        <div className="hmLegend">
          <span className={mode ? "hmCaption" : undefined}>
            {year}
            {mode !== "event" && " · " + (mode === "risk" ? riskLabel : suffix)}
            {mode && <b>{description}</b>}
          </span>
          <div
            className="hmKey"
            title={
              mode
                ? description
                : fixedCuts
                  ? "Échelle fixe pour toutes les campagnes"
                  : delta
                    ? "Variation en pourcentage"
                    : "Seuils par quintiles de l’année choisie"
            }
          >
            <div className="hmColors">
              {colors.map((color) => (
                <i key={color} style={{ background: color }} />
              ))}
            </div>
            <div className="hmTicks">
              {mode === "event"
                ? eventLabels.map((label, i) => (
                    <span key={label} style={{ left: i === 0 ? "25%" : "75%" }}>
                      {label}
                    </span>
                  ))
                : cuts.map((c, i) => (
                    <span
                      key={c}
                      style={{ left: ((i + 1) * 100) / colors.length + "%" }}
                    >
                      {signed && c > 0 ? "+" : ""}
                      {short.format(c)}
                      {mode === "risk" && " %"}
                    </span>
                  ))}
              {!cuts.length && (
                <span style={{ left: "50%" }}>
                  {single == null ? "Aucune valeur" : number.format(single)}
                </span>
              )}
            </div>
          </div>
          {abstention && (
            <span>
              <i style={{ background: abstention.color }} />
              {abstention.label}
            </span>
          )}
          <span>
            <i style={{ background: missing }} />
            Sans données
          </span>
        </div>
      )}
    </div>
  );
}
