import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, MapPinOff } from "lucide-react";
import {
  AlertMap,
  AlertWorkspace,
  date,
  type AlertProps,
} from "./AlertWorkspace";
import { pct } from "./alertData";
import { number, percent } from "./harvestData";
import departments from "./harvestDepartments.json";
import type { PilotProps } from "./PilotControls";
import { dateLabel } from "./worldData";
import {
  algorithms,
  brier,
  changeLabel,
  compare,
  impacts,
  variants,
  type Panel,
  type Report,
  type Algorithm,
  type Row,
  type Summary,
  type Variant,
} from "./signalData";
import "./signals.css";

type Props = AlertProps<Report, Algorithm>;
type Selection = {
  panel: Panel;
  variant: Variant;
  selectVariant: (v: Variant) => void;
};

function Gain({ value }: { value?: number | null }) {
  return (
    <b className="sgGain" data-direction={Math.sign(value ?? 0)}>
      {changeLabel(value)}
    </b>
  );
}

function Local({
  data,
  method,
  panel,
  variant,
  row,
  code,
  select,
  year,
  month,
}: Pick<Props, "data" | "method" | "code" | "select" | "year" | "month"> &
  Pick<Selection, "panel" | "variant"> & { row?: Row }) {
  const pilot = panel.key === "pilot";
  const result = row && compare(row, method, panel.methods[0], variant);
  const target = new URLSearchParams({
    view: pilot ? "saison" : "fiabilite",
    crop: data.crop,
    zone: code,
    year: String(year),
    month: String(month),
  });
  return (
    <section className="alLocal sgLocal">
      <div className="atLine">
        <select
          aria-label="Département étudié"
          value={code}
          onChange={(e) => select(e.target.value)}
        >
          {departments.map((d) => (
            <option key={d.code} value={d.code}>
              {d.code} · {d.name}
            </option>
          ))}
        </select>
        {(!pilot || row?.site) && (
          <a href={"?" + target} target="_blank" rel="noreferrer">
            {pilot ? "Voir la saison" : "Fiabilité"} <ArrowUpRight />
          </a>
        )}
      </div>
      {row && result ? (
        <>
          <div className="alStatus">
            <b
              data-status={
                result.gain > 0 ? "tp" : result.gain < 0 ? "fn" : "abstain"
              }
            >
              {result.category.label}
            </b>
            <span>
              Écart à la moyenne sur 5 ans{" "}
              <strong>{percent(row.change_pct)}</strong>
            </span>
          </div>
          <div className="alValues">
            <div>
              <small>Risque initial</small>
              <b>{pct(result.base)}</b>
            </div>
            <div data-active>
              <small>Avec ajouts</small>
              <b>{pct(result.value)}</b>
            </div>
            <div>
              <small>Gain local</small>
              <Gain value={result.gain} />
            </div>
          </div>
          <p>
            <MapPinOff size={14} /> Région exclue de l’apprentissage ·{" "}
            {data.regions[row.region]}
          </p>
        </>
      ) : (
        <p role="status">
          Aucune comparaison pour ce département au {date(month)} {year}.
          {pilot &&
            " Choisis un site coloré sur la carte ou repasse à l’analyse nationale."}
        </p>
      )}
    </section>
  );
}

function Comparison({
  method,
  panel,
  variant,
  selectVariant,
  summary,
  year,
  region,
  data,
}: Selection &
  Pick<Props, "method" | "year" | "data"> & {
    summary: Summary;
    region: string;
  }) {
  const [scope, setScope] = useState("all");
  const scores = {
    all: summary.scores,
    year: summary.annual[year],
    region: summary.regional[region],
    without: summary.without_year[year],
  }[scope];
  const active = scores?.[method]?.[variant];
  const baseline = panel.methods[0];
  const reference = scores?.[method]?.[baseline];
  return (
    <section className="alComparison sgComparison">
      <div className="atLine">
        <h3>Score de Brier au {date(summary.month)}</h3>
        <select
          value={scope}
          onChange={(e) => setScope(e.target.value)}
          aria-label="Périmètre du bilan"
        >
          <option value="all">Toutes les campagnes</option>
          <option value="year">Campagne {year}</option>
          <option value="region">
            {data.regions[region]} · toutes campagnes
          </option>
          <option value="without">Sans la campagne {year}</option>
        </select>
      </div>
      {active?.n && scores ? (
        <>
          <p>
            {number(active.n)} cas communs dont {active.positives}{" "}
            {active.positives === 1 ? "baisse" : "baisses"}. Plus le score de
            Brier est bas, plus les prévisions sont proches des observations.
          </p>
          <table className="alScores sgScores">
            <thead>
              <tr>
                <th>Variables</th>
                <th data-active={method === "forest"}>Forêt</th>
                <th data-active={method === "logit"}>Logistique</th>
                <th>Gain · {method === "forest" ? "forêt" : "logistique"}</th>
              </tr>
            </thead>
            <tbody>
              {panel.methods.map((k) => (
                <tr key={k} data-selected={k === variant}>
                  <td>
                    {k === baseline ? (
                      <strong>
                        {panel.key === "pilot"
                          ? "Météo, eau et MODIS"
                          : variants[k]}
                      </strong>
                    ) : (
                      <button
                        onClick={() => selectVariant(k)}
                        aria-pressed={variant === k}
                      >
                        <i />+ {variants[k]}
                      </button>
                    )}
                  </td>
                  <td data-active={method === "forest"}>
                    {brier(scores.forest?.[k]?.brier)}
                  </td>
                  <td data-active={method === "logit"}>
                    {brier(scores.logit?.[k]?.brier)}
                  </td>
                  <td>
                    {k === baseline ? (
                      "Base"
                    ) : (
                      <Gain value={scores[method]?.[k]?.gain} />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            Le gain compare chaque ligne à la base du même algorithme. Il est
            positif si l’ajout réduit l’erreur quadratique moyenne.
            {scores[method]?.frequency && (
              <>
                {" "}
                La fréquence historique seule obtient un score de{" "}
                {brier(scores[method]?.frequency?.brier)}.
              </>
            )}
          </p>
          {reference && (
            <div className="alMetrics sgMetrics">
              <span>
                Seuil de 50 %<small>Base → avec ajouts</small>
              </span>
              <span>
                Détections{" "}
                <b>
                  {reference.tp} → {active.tp}
                </b>
              </span>
              <span>
                Fausses alertes{" "}
                <b>
                  {reference.fp} → {active.fp}
                </b>
              </span>
            </div>
          )}
          {scope === "without" && (
            <p>Le retrait de {year} modifie uniquement le bilan.</p>
          )}
        </>
      ) : (
        <p>Aucun cas comparable pour cette sélection.</p>
      )}
    </section>
  );
}

function Campaigns({
  data,
  year,
  choose,
  method,
  summary,
  variant,
}: Pick<Props, "data" | "year" | "choose" | "method"> & {
  summary: Summary;
  variant: Variant;
}) {
  const points = data.years.map((y) => ({
    year: y,
    score: summary.annual[y]?.[method]?.[variant],
  }));
  const max = Math.max(...points.map((p) => Math.abs(p.score?.gain ?? 0))) || 1;
  return (
    <section className="sgAnnual">
      <div className="atLine">
        <h3>Gain par campagne</h3>
        <small>Tous les départements retenus</small>
      </div>
      {points.map(({ year: y, score }) => (
        <button key={y} aria-pressed={y === year} onClick={() => choose(y)}>
          <b>{y}</b>
          <span>{score?.n ?? 0} cas</span>
          <span className="sgTrack" aria-hidden="true">
            <i
              data-negative={(score?.gain ?? 0) < 0}
              style={{ width: (50 * Math.abs(score?.gain ?? 0)) / max + "%" }}
            />
          </span>
          <Gain value={score?.gain} />
        </button>
      ))}
    </section>
  );
}

function Features({
  data,
  row,
  variant,
  panel,
  through,
}: Pick<Props, "data"> &
  Pick<Selection, "variant" | "panel"> & { row: Row; through: string }) {
  const fields = panel.fields[variant].filter(
    (k) => !panel.fields[panel.methods[0]].includes(k),
  );
  const features = data.features.filter((f) => fields.includes(f.key));
  const groups = new Set(features.map((f) => f.group));
  return (
    <section className="sgFeatures">
      <div className="atLine">
        <h3>{variants[variant]}</h3>
        <small>Jusqu’au {dateLabel(through)}</small>
      </div>
      {row.site && (
        <p>
          {row.site} · Indices Sentinel-2 sur les parcelles de la culture
          étudiée.
        </p>
      )}
      <dl>
        {features.map((f) => (
          <div key={f.key} data-feature={f.key}>
            <dt>{f.label}</dt>
            <dd>
              {number(row.x[f.key], f.unit ? 2 : 3)} {f.unit}
            </dd>
          </div>
        ))}
      </dl>
      {(groups.has("water") || groups.has("anomaly")) && (
        <p>
          Les écarts comparent la mesure à la moyenne du même mois sur les cinq
          années précédentes.
          {groups.has("anomaly") && row.ndvi_years && (
            <>
              {" "}
              Années retenues pour le NDVI ·{" "}
              {row.ndvi_years.split(" ").join(", ")}.
            </>
          )}
        </p>
      )}
      {(groups.has("water") || groups.has("events")) && (
        <p>
          NASA POWER ·{" "}
          {groups.has("water")
            ? groups.has("events")
              ? "Saturation racinaire et météo quotidienne"
              : "Saturation racinaire"
            : "Météo quotidienne"}{" "}
          à un point du département ({number(row.lat, 3)}°, {number(row.lon, 3)}
          °).
        </p>
      )}
      {groups.has("water") && (
        <p>
          TerraClimate · Réserve d’eau modélisée à l’échelle du département.
        </p>
      )}
      {groups.has("events") && (
        <p>
          Jours de gel depuis mars sous 0 °C. Depuis janvier, chaleur à partir
          de 30 °C et fortes pluies à partir de 20 mm par jour.
        </p>
      )}
    </section>
  );
}

function Results({ data, method, code, select, year, month, choose }: Props) {
  const [panelKey, setPanel] = useState(
    new URLSearchParams(location.search).get("panel"),
  );
  const [family, selectVariant] = useState<Variant>(() => {
    const requested = new URLSearchParams(location.search).get("variant");
    return (
      data.panels
        .find((p) => p.key === "country")
        ?.methods.slice(1)
        .find((k) => k === requested) ?? "full"
    );
  });
  const panel = data.panels.find((p) => p.key === panelKey) ?? data.panels[0];
  const pilot = panel.key === "pilot";
  const variant = pilot ? "parcel" : family;
  const detail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (detail.current) detail.current.scrollTop = 0;
  }, [code, year, month, panel.key]);
  const period = panel.periods.find(
    (p) => p.month === month && p.year === year,
  );
  const summary = panel.summary.find((s) => s.month === month);
  const row = period?.rows.find((r) => r.department === code);
  const region =
    row?.region ?? departments.find((d) => d.code === code)!.region;
  const switchPanel = (next: Panel) => {
    setPanel(next.key);
    const rows = next.periods.find(
      (p) => p.month === month && p.year === year,
    )?.rows;
    if (rows?.length && !rows.some((r) => r.department === code))
      select(rows[0].department);
  };
  return (
    <div className="alBody">
      <AlertMap
        period={{ month, year, rows: period?.rows ?? [] }}
        code={code}
        select={select}
        outcomeLabel="Apport"
        outcomes={impacts}
        read={(r) => compare(r, method, panel.methods[0], variant)}
        riskLabel="Score brut avec ajouts"
      >
        <div className="sgOptions">
          <div role="group" aria-label="Échantillon" className="atSwitch">
            {data.panels.map((p) => (
              <button
                key={p.key}
                aria-pressed={p.key === panel.key}
                onClick={() => switchPanel(p)}
              >
                {p.key === "pilot" ? "Parcelles pilotes" : "Départements"}
              </button>
            ))}
          </div>
          <select
            value={variant}
            aria-label="Signaux ajoutés"
            onChange={(e) => selectVariant(e.target.value as Variant)}
            disabled={pilot}
          >
            {panel.methods.slice(1).map((k) => (
              <option key={k} value={k}>
                {variants[k]}
              </option>
            ))}
          </select>
        </div>
        {!period?.rows.length && (
          <div role="status" className="alMissing">
            Aucun cas comparable à cette date dans cet échantillon.
          </div>
        )}
      </AlertMap>
      <div className="alDetail" ref={detail}>
        <Local
          {...{ data, method, panel, variant, row, code, select, year, month }}
        />
        {summary && (
          <>
            <Comparison
              key={panel.key}
              {...{
                data,
                method,
                panel,
                variant,
                selectVariant,
                summary,
                year,
                region,
              }}
            />
            <Campaigns {...{ data, year, choose, method, variant, summary }} />
          </>
        )}
        {row && period && (
          <Features
            {...{ data, row, variant, panel }}
            through={period.observed_through}
          />
        )}
        <section className="alAudit">
          <h3>Méthode et limites</h3>
          <p>
            Une baisse correspond à un rendement par hectare inférieur d’au
            moins 10 % à la moyenne des cinq campagnes précédentes. La carte
            compare l’erreur de chaque prévision avant et après ajout des
            signaux.
          </p>
          {row && (
            <p>
              Les deux algorithmes utilisent un même historique de{" "}
              {number(row.train_n)} observations hors région jusqu’en{" "}
              {row.last_year}. Fréquence des baisses · {pct(row.frequency)}.
            </p>
          )}
          <p>
            Les probabilités sont brutes. Les dates de publication inconnues et
            les données révisées limitent la portée de ces tests exploratoires.
          </p>
          {pilot ? (
            <p>
              La cible reste le rendement départemental. Les sites exigent un
              NDVI et un NDMI valides le dernier mois. Les masques de culture du
              RPG sont connus rétrospectivement. Cet échantillon distinct ne
              représente pas la France.
            </p>
          ) : (
            <p>
              La base comporte huit variables de météo et de végétation MODIS à
              l’échelle du département.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

export function Signals(props: PilotProps) {
  return (
    <AlertWorkspace<Report, Algorithm>
      {...props}
      view="signaux"
      methods={algorithms}
      initial="forest"
      defaultMonth={6}
      Results={Results}
    />
  );
}
