import { useMemo } from "react";
import { ChevronRight, Layers3, Mountain } from "lucide-react";
import { number as n } from "./data";
import {
  format,
  metrics,
  suitability,
  type Metric,
  type Profile,
  type Report,
  type Site,
} from "./atlasData";
import {
  affinity,
  criteria,
  labels,
  provider,
  rules,
  soilKeys,
  terrainKeys,
  weightSum,
  type Fixed,
} from "./siteData";
import "./atlasSite.css";

const bounds = {
  ph: [0, 14],
  clay: [0, 100],
  slope: [0, 90],
  solar: [0, 24],
  elevation: [-500, 9000],
  exposure: [0, 100],
};
export function SiteSettings({ profile }: { profile: Profile }) {
  const values = rules(profile);
  return (
    <div className="atCriteria">
      <b>Critères du score multicritère</b>
      <p>
        Les poids sont relatifs. Mets un poids à 0 pour ignorer un critère.
        Garde le climat ou le soleil actif.
      </p>
      <div className="atInputs">
        <span>Critère</span>
        <span>Min.</span>
        <span>Max.</span>
        <span>Poids</span>
      </div>
      {criteria.map((k) => (
        <div key={k} className="atInputs">
          <span>
            {labels[k]}
            {k !== "score" && k !== "ph" && <small>{metrics[k].unit}</small>}
          </span>
          {k === "score" ? (
            <small>Réglé ci-dessus</small>
          ) : (
            (["min", "max"] as const).map((field) => (
              <input
                key={field}
                type="number"
                step={k === "elevation" ? 1 : 0.1}
                min={bounds[k][0]}
                max={bounds[k][1]}
                required
                aria-label={
                  (field === "min" ? "Minimum " : "Maximum ") + labels[k]
                }
                defaultValue={values[k][field]}
                name={k + "_" + field}
              />
            ))
          )}
          <input
            type="number"
            name={k + "_weight"}
            aria-label={"Poids " + labels[k]}
            step="1"
            defaultValue={values[k].weight}
            min="0"
            max="100"
            required
          />
        </div>
      ))}
      <small>
        « Versants » mesure la part orientée vers l’équateur. Les plages et les
        poids proposés sont exploratoires.
      </small>
    </div>
  );
}

type FocusProps = {
  report: Report;
  cell?: number;
  choose: (k: Metric) => void;
};
type ScoreProps = FocusProps & {
  profile: Profile;
  ids: number[];
  to: number;
  span: number;
  period: string;
  delta: boolean;
  from: number;
};

// Reuse the mask of the combined index even for factors with broader coverage.
// Average points separately from observations because the response is nonlinear.
function contributions({
  report: r,
  cell,
  profile: p,
  ids,
  to,
  span,
}: ScoreProps) {
  const settings = rules(p),
    total = weightSum(settings);
  const first = cell ?? 0,
    last = cell == null ? ids.length : cell + 1;
  const temp = r.layers["temp_" + p.season],
    solar = r.layers["solar_" + p.season];
  return criteria
    .filter((k) => settings[k].weight > 0)
    .map((k) => {
      let weighted = 0,
        area = 0,
        points = 0;
      const temporal = k === "score" || k === "solar";
      for (let i = first; i < last; i++) {
        const weight = cell === undefined ? ids[i] : 1;
        if (!weight) continue;
        for (let j = to; j < to + (temporal ? span : 1); j++) {
          const raw =
            k === "score"
              ? suitability(temp[j][i], r.layers.rain[j][i], p)
              : k === "solar"
                ? solar[j][i]
                : r.site!.values[k][i];
          if (raw == null) continue;
          area += weight;
          weighted += weight * raw;
          points += weight * affinity(k, raw, settings)!;
        }
      }
      const max = (settings[k].weight * 100) / total;
      const valid =
        area > 0 && (cell == null || area === (temporal ? span : 1));
      return {
        k,
        max,
        value: valid ? weighted / area : null,
        gain: valid ? ((points / area) * max) / 100 : null,
      };
    });
}
export function Factors(props: ScoreProps) {
  const { report, cell, profile, ids, from, to, span, choose, delta } = props;
  const items = useMemo(
    () => contributions(props),
    [report, cell, profile, ids, to, span],
  );
  const previous = useMemo(
    () => (delta ? contributions({ ...props, to: from }) : null),
    [report, cell, profile, ids, from, span, delta],
  );
  return (
    <section className="atFactors">
      <div className="atLine">
        <b>{delta ? "Contribution à l’écart" : "Points par critère"}</b>
        <small>{props.period}</small>
      </div>
      {items.map(({ k, value, gain, max }, index) => {
        const before = previous?.[index].gain;
        const change = before != null && gain != null ? gain - before : null;
        return (
          <button
            key={k}
            onClick={() => choose(k)}
            title={"Voir la carte · " + metrics[k].name}
          >
            <span>{labels[k]}</span>
            <span>{format(value, k)}</span>
            {delta ? (
              <b data-change={(change ?? 0) < 0 ? "minus" : "plus"}>
                {k !== "solar" && k !== "score" ? (
                  <small>Fixe</small>
                ) : (
                  format(change, "combined", true)
                )}
              </b>
            ) : (
              <b>
                {gain == null ? "—" : n(gain, 1)}
                <small> / {n(max, 1)}</small>
              </b>
            )}
            <ChevronRight />
            {!delta && <i style={{ width: (100 * (gain ?? 0)) / max + "%" }} />}
          </button>
        );
      })}
      <small>
        {delta ? "Les écarts en points sont calculés à poids constants. " : ""}
        Clique sur un critère pour ouvrir sa carte.
      </small>
      {cell != null && !ids[cell] && (
        <small>
          Au moins une observation manque sur la série. Cette maille est exclue
          du score régional.
        </small>
      )}
    </section>
  );
}

export function FixedInfo({ metric }: { metric: Fixed }) {
  const soil = provider(metric) === "soil",
    Icon = soil ? Layers3 : Mountain;
  return (
    <div className="atFixedInfo">
      <Icon />
      <div>
        <b>Référence fixe</b>
        <small>
          {soil
            ? "SoilGrids · 250 m · profondeur 0–5 cm"
            : "Copernicus DEM · 90 m · modèle de surface"}
        </small>
      </div>
    </div>
  );
}

export function Ground({
  report,
  cell,
  choose,
  metric,
}: FocusProps & { metric: Fixed }) {
  const site = report.site!;
  return (
    <div className="atGround">
      {(["soil", "terrain"] as const).map((src) => {
        const values = site.values,
          coverage = cell == null ? null : values[src + "_coverage"][cell];
        if (!site[src]) return null;
        return (
          <section key={src}>
            <div className="atLine">
              <b>{src === "soil" ? "Sol · 0–5 cm" : "Relief"}</b>
              <small>
                {cell == null
                  ? src === "soil"
                    ? "SoilGrids"
                    : "Copernicus DEM"
                  : n(values[src + "_samples"][cell] ?? 0) +
                    " points · " +
                    (coverage == null ? "—" : n(coverage, 1) + " %")}
              </small>
            </div>
            {(src === "soil" ? soilKeys : terrainKeys).map((k) => {
              let sum = 0,
                area = 0;
              if (cell == null)
                values[k].forEach((v, i) => {
                  if (v == null) return;
                  const weight = report.cells[i].properties.km2;
                  sum += weight * v;
                  area += weight;
                });
              return (
                <button
                  key={k}
                  aria-pressed={metric === k}
                  onClick={() => choose(k)}
                >
                  <span>{metrics[k].name}</span>
                  <b>
                    {format(
                      cell == null
                        ? area
                          ? sum / area
                          : null
                        : values[k][cell],
                      k,
                    )}
                  </b>
                  <ChevronRight />
                </button>
              );
            })}
          </section>
        );
      })}
      <small>
        {cell == null
          ? "Chaque moyenne porte sur la surface renseignée pour cette source."
          : "La couverture indique la part des points valides dans la maille découpée."}
      </small>
    </div>
  );
}
export function SiteMethod({ site }: { site: Site }) {
  const { soil, terrain, solar } = site;
  return (
    <>
      {solar && (
        <p>
          <a target="_blank" rel="noreferrer" href={solar.url}>
            TerraClimate · srad
          </a>{" "}
          · énergie reçue par jour sur une surface horizontale. Moyenne de
          saison pondérée par la durée des mois, sans correction de pente ni
          d’ombrage.
        </p>
      )}
      {soil && (
        <p>
          <a target="_blank" rel="noreferrer" href={soil.url}>
            {soil.source}
          </a>{" "}
          · estimations à 250 m sur les 5 premiers centimètres. pH dans l’eau,
          fractions massiques et carbone organique.
        </p>
      )}
      {terrain && (
        <p>
          <a target="_blank" rel="noreferrer" href={terrain.url}>
            {terrain.source}
          </a>{" "}
          · modèle de surface à 90 m incluant végétation et bâtiments. La part
          tournée vers l’équateur comprend les pentes ≥ 2° orientées à ±60° du
          sud au Nord, du nord au Sud. Les terrains plats comptent dans le
          total. {terrain.attribution}
        </p>
      )}
      {(soil || terrain) && (
        <p>
          Le sol et le relief sont fixes pour toute la période. Par source, il
          faut au moins {site.min_samples ?? 10} centres valides et{" "}
          {site.min_coverage ?? 70} % de couverture dans la maille découpée.
        </p>
      )}
      {soil && terrain && solar && (
        <p>
          Le score multicritère est la moyenne pondérée des notes annuelles sur
          100. Toute donnée active manquante exclut la maille. Hors des plages,
          les notes diminuent linéairement jusqu’à zéro à 1,5 unité de pH, 20
          points d’argile, 15° de pente, 2 kWh/m²/j, 1 000 m d’altitude ou 30
          points de versants. Les plages de pH initiales viennent d’EcoCrop. Les
          autres paramètres du site sont des hypothèses modifiables.
        </p>
      )}
    </>
  );
}
