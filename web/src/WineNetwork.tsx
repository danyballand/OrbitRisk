import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowDown,
  ChartNoAxesCombined,
  Download,
  MapPin,
  Orbit,
} from "lucide-react";
import { HarvestMap } from "./HarvestMap";
import { VineImagery } from "./VineImagery";
import { ComparisonStudy } from "./ComparisonStudy";
import { archive } from "./cropSceneData";
import type { Index } from "./fieldsData";
import { number, percent, place } from "./harvestData";
import type { Selection } from "./trainingData";
import { rate } from "./wineCalendarData";
import { scales } from "./wineFusionData";
import { points } from "./wineRisksData";
import {
  coverage,
  groups,
  layers,
  localGap,
  modelKeys,
  panels,
  reading,
  supports,
  type Layer,
  type Panel,
  type Report,
  type Scope,
  type Score,
  type Season,
  type Site,
} from "./wineNetworkData";
import "./wineNetwork.css";

type Props = Selection & { token: string };
const sensor = (panel: Panel) => (panel === "modis" ? "MODIS" : "Sentinel-2");
const scopeKeys = Object.keys(groups) as Scope[];
const status = {
  dated:
    "Images de mai publiées avant le 1er juillet. Le calendrier a été reconstitué et la date de publication du masque des vignes reste incertaine.",
  retrospective:
    "Reconstitution après coup. Les éditions Sentinel-2 plus récentes que le 1er juillet sont admises.",
  modis:
    "Reconstitution après coup. Les anomalies MODIS décrivent la végétation de tout le département, y compris les surfaces hors vignobles.",
};
const modelLabels = (panel: Panel) => ({
  frequency: "Fréquence historique",
  multi: "Météo",
  satellite: "Météo + " + sensor(panel),
});

function Timeline({
  site,
  year,
  panel,
  layer,
  index,
  choose,
}: {
  site: Site;
  year: number;
  panel: Panel;
  layer: Layer;
  index: Index;
  choose: Selection["choose"];
}) {
  const key =
    layer === "coverage" ? (panel === "modis" ? "ndvi" : index) : layer;
  const signal = key === "ndvi" || key === "ndmi" || key.endsWith("_anomaly");
  const values = site.seasons.map((row) =>
    reading(row, panel, key, site.group),
  );
  const max = Math.max(0.001, ...values.map((v) => Math.abs(v ?? 0)));
  const label = (v: number | null) =>
    v == null
      ? "—"
      : key === "event"
        ? v
          ? "Oui"
          : "Non"
        : key === "gap"
          ? points(v / 100)
          : signal
            ? number(v, 3)
            : rate(v / 100);
  return (
    <section className="fuHistory wnTimeline">
      <div className="wrHeading">
        <h3>
          <ChartNoAxesCombined />
          {site.name} ·{" "}
          {signal ? "mai" : key === "event" ? "récolte" : "1er juillet"}
        </h3>
        <span>{layers[key]}</span>
      </div>
      <div role="group" aria-label="Historique par campagne">
        {site.seasons.map((row, i) => {
          const v = values[i];
          return (
            <button
              key={row.year}
              onClick={() => choose(row.year)}
              aria-pressed={year === row.year}
              aria-label={
                row.year + " · " + (v == null ? "Sans donnée" : label(v))
              }
            >
              <b>{row.year}</b>
              <span className="fuBar" data-signal={signal}>
                {v != null && (
                  <i
                    style={{ height: (Math.abs(v) / max) * 50 + "%" }}
                    data-up={v > 0}
                  />
                )}
              </span>
              {label(v)}
            </button>
          );
        })}
      </div>
    </section>
  );
}

function NetworkMap({
  data,
  site,
  year,
  panel,
  layer,
  index,
  select,
  choose,
}: {
  data: Report;
  site: Site;
  year: number;
  panel: Panel;
  layer: Layer;
  index: Index;
  select: Selection["select"];
  choose: Selection["choose"];
}) {
  const members = data.sites.filter((s) => s.group != null);
  const roster = layer === "coverage" ? data.sites : members;
  const values = Object.fromEntries(
    roster.map((s) => [
      s.code,
      reading(
        s.seasons.find((r) => r.year === year)!,
        panel,
        layer,
        s.group,
      ),
    ]),
  );
  const isCoverage = layer === "coverage";
  const available = isCoverage
    ? data.annual[panel][year].all.observed
    : Object.values(values).filter((v) => v != null).length;
  const scale =
    layer === "ndvi" || layer === "ndmi"
      ? scales[("s2_" + layer) as "s2_ndvi" | "s2_ndmi"]
      : layer === "ndvi_anomaly" || layer === "growth_anomaly"
        ? scales[layer]
        : null;
  const mode =
    layer === "event" || layer === "gap"
      ? layer
      : layer === "multi" || layer === "satellite"
        ? "risk"
        : layer.endsWith("_anomaly")
          ? "anomaly"
          : undefined;
  return (
    <div className="wrLeft">
      <div className="wrHeading wrMapHead">
        <h3>
          <MapPin />
          {layers[layer]} · {year}
        </h3>
        <span>
          {available} / {members.length} sites{" "}
          {isCoverage ? "observés" : "renseignés"}
        </span>
      </div>
      <div className="wrMap">
        <HarvestMap
          selected={site.code}
          select={select}
          year={year}
          values={values}
          mode={mode}
          delta={false}
          unit={scale?.unit ?? "pt"}
          fixedCuts={scale?.cuts}
          categories={isCoverage ? coverage : undefined}
          abstention={
            isCoverage
              ? undefined
              : {
                  label: scale
                    ? "Sans mesure"
                    : layer === "event"
                      ? "Sans récolte connue"
                      : "Sans estimation",
                  color: "#9d90be",
                }
          }
          ariaLabel={layers[layer] + " · " + year}
        />
      </div>
      {isCoverage && (
        <div className="wnKey">
          {coverage.map(({ label, color }, i) => {
            const matches = roster.filter((s) => values[s.code] === i);
            const first = matches[0];
            return (
              <button
                key={label}
                disabled={!first}
                title={first ? "Voir " + first.name : undefined}
                onClick={() => select(first.code)}
              >
                <i style={{ background: color }} />
                {label} <b>{matches.length}</b>
              </button>
            );
          })}
        </div>
      )}
      <Timeline {...{ site, year, panel, layer, index, choose }} />
    </div>
  );
}

function ScoreTable({ stats, panel }: { stats: Score; panel: Panel }) {
  const { brier } = stats;
  const labels = modelLabels(panel);
  const satellite = brier.satellite;
  const references = [brier.multi, brier.frequency];
  const comparison = references.filter(
    (n) => n != null && satellite != null && satellite < n,
  ).length;
  const max = Math.max(0.001, ...modelKeys.map((k) => brier[k] ?? 0));
  return (
    <>
      <p>
        {stats.observed} mesures pour {stats.total} couples département et
        campagne · {stats.issued} estimations.
      </p>
      <p>
        <b>{stats.n} récoltes vérifiables</b> dans {stats.departments}{" "}
        départements · {stats.positives} baisses.
      </p>
      <table aria-label="Erreur de probabilité">
        <thead>
          <tr>
            <th>Modèle</th>
            <th>Brier</th>
            <th>Gain du satellite</th>
          </tr>
        </thead>
        <tbody>
          {modelKeys.map((k) => {
            const error = brier[k];
            const gain =
              k === "satellite" || satellite == null || error == null
                ? null
                : error - satellite;
            return (
              <tr key={k} data-multi={k === "satellite"}>
                <th scope="row">{labels[k]}</th>
                <td>
                  <span className="wnScoreBar">
                    {error != null && (
                      <i style={{ width: (100 * error) / max + "%" }} />
                    )}
                  </span>
                  {number(error, 5)}
                </td>
                <td>
                  {gain != null && gain >= 0.000005 ? "+" : ""}
                  {number(gain, 5)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="fuReference">
        {satellite == null
          ? "Sans récolte vérifiable, le score de Brier est inconnu."
          : comparison === 2
            ? "L’ajout du satellite réduit l’erreur face aux deux références."
            : comparison === 0
              ? "L’ajout du satellite ne réduit l’erreur face à aucune des deux références."
              : satellite < brier.multi!
                ? "Le satellite améliore le modèle météo. La fréquence historique fait au moins aussi bien."
                : "Le modèle avec satellite fait mieux que la fréquence historique. La météo seule fait au moins aussi bien."}
        {satellite != null && (
          <>
            {" "}
            Un risque fixe de 50 % donne toujours un Brier de <b>0,25</b>.
          </>
        )}
      </p>
    </>
  );
}

function Performance({
  data,
  panel,
  year,
  scope,
  annual,
  setScope,
  setAnnual,
}: {
  data: Report;
  panel: Panel;
  year: number;
  scope: Scope;
  annual: boolean;
  setScope: (scope: Scope) => void;
  setAnnual: (annual: boolean) => void;
}) {
  const summary = data.summary[panel];
  const stats = (annual ? data.annual[panel][year] : summary)[scope];
  const checks = data.stability.filter(
    (s) => s.panel === panel && s.n > 0 && s.n < summary.all.n,
  );
  const years = data.years.filter((y) => data.annual[panel][y][scope].n > 0);
  const paired = data.paired;
  const balanced = data.balanced[panel];
  return (
    <section className="wrScores wnScores" id="wnScores" tabIndex={-1}>
      <div className="wrHeading">
        <h3>Bilan au 1er juillet</h3>
        <select
          aria-label="Sites du bilan"
          value={scope}
          onChange={(e) => setScope(e.target.value as Scope)}
        >
          {scopeKeys.map((k) => (
            <option key={k} value={k}>
              {groups[k]}
            </option>
          ))}
        </select>
        <select
          aria-label="Période du bilan"
          value={annual ? "annual" : "all"}
          onChange={(e) => setAnnual(e.target.value === "annual")}
        >
          <option value="all">
            {data.years[0]} à {data.years.at(-1)}
          </option>
          <option value="annual">{year} uniquement</option>
        </select>
      </div>
      <ScoreTable {...{ stats, panel }} />
      <p>
        Plus le Brier est bas, mieux c’est. Un gain positif indique que le
        modèle avec satellite réduit l’erreur par rapport à la ligne concernée.
      </p>
      {!annual && years.length > 0 && (
        <p>Campagnes vérifiées · {years.join(", ")}.</p>
      )}
      {!annual && scope === "all" && checks.length > 0 && (
        <p className="fuStability">
          En retirant une campagne à tour de rôle, le modèle enrichi devance la
          météo dans{" "}
          <b>
            {
              checks.filter(
                (s) => s.gain_vs_multi != null && s.gain_vs_multi > 0,
              ).length
            }{" "}
            cas sur {checks.length}
          </b>{" "}
          et la fréquence dans{" "}
          {
            checks.filter(
              (s) => s.gain_vs_frequency != null && s.gain_vs_frequency > 0,
            ).length
          }{" "}
          cas sur {checks.length}, sans réentraînement.
        </p>
      )}
      <details>
        <summary>Comment lire le bilan ?</summary>
        <p>
          Les trois méthodes utilisent les mêmes récoltes pour l’apprentissage
          et la vérification. La fréquence historique est la proportion de
          baisses dans l’apprentissage. Les filtres du bilan ne changent ni les
          prévisions ni la carte.
        </p>
        <p>
          Changer de source modifie l’échantillon. Les petits effectifs et les
          stations partagées limitent la portée des comparaisons. Une mesure
          disponible n’implique pas que la météo et l’historique suffisent pour
          estimer un risque.
        </p>
      </details>
      {scope === "all" && !annual && balanced.station_years > 0 && (
        <details className="wnBalanced">
          <summary>Donner le même poids à chaque station par an</summary>
          <p>
            Une station peut desservir plusieurs départements. En pondérant
            également les {balanced.station_years} couples station et campagne,
            le Brier vaut {number(balanced.brier.satellite, 5)} avec satellite,{" "}
            {number(balanced.brier.multi, 5)} pour la météo et{" "}
            {number(balanced.brier.frequency, 5)} pour la fréquence historique.
          </p>
        </details>
      )}
      {panel === "dated" && (
        <details className="wnPaired">
          <summary>Effet de l’élargissement sur les mêmes récoltes</summary>
          <p>
            Toutes campagnes et tous sites confondus, le bilan daté passe de{" "}
            {data.original.n} à {summary.all.n} récoltes vérifiables. Les
            nouveaux sites en apportent {summary.new.n}.
          </p>
          <p>
            Seules les {paired.n} récoltes communes permettent de comparer les
            scores avant et après l’élargissement de l’apprentissage.
          </p>
          <table aria-label="Réseaux comparés à récoltes constantes">
            <thead>
              <tr>
                <th>Modèle</th>
                <th>Initial</th>
                <th>Élargi</th>
              </tr>
            </thead>
            <tbody>
              {modelKeys.map((k) => (
                <tr key={k}>
                  <th scope="row">{modelLabels(panel)[k]}</th>
                  <td>{number(paired.previous.brier[k], 5)}</td>
                  <td>{number(paired.expanded.brier[k], 5)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}

function Signals({
  row,
  panel,
  token,
  site,
  index,
  setIndex,
  legends,
}: {
  row: Season;
  panel: Panel;
  token: string;
  site: Site;
  index: Index;
  setIndex: (i: Index) => void;
  legends: Report["legends"];
}) {
  if (panel === "modis") {
    if (!row.modis) return null;
    const { x, years } = row.modis;
    return (
      <section className="wnModis">
        <div className="wrHeading">
          <h3>
            <Orbit />
            MODIS Aqua · mai {row.year}
          </h3>
          <span>Département</span>
        </div>
        <div className="fuMetrics">
          <div>
            <span>NDVI</span>
            <strong>{number(x.ndvi ?? null, 3)}</strong>
          </div>
          <div>
            <span>Écart du NDVI</span>
            <strong>{number(x.ndvi_anomaly ?? null, 3)}</strong>
          </div>
          <div>
            <span>Écart de croissance</span>
            <strong>{number(x.growth_anomaly ?? null, 3)}</strong>
          </div>
        </div>
        <p>
          Les écarts comparent le NDVI de mai et sa variation depuis avril aux
          mêmes périodes des années valides parmi les cinq précédentes ·{" "}
          {years.join(", ")}.
        </p>
      </section>
    );
  }
  const sentinel = row.panels[panel].sentinel;
  return sentinel ? (
    <VineImagery
      {...{ token, index, setIndex, legends, sentinel }}
      name={site.name}
      year={row.year}
      month={5}
      path={`wine-network/wine/image/${site.code}/${row.year}/${panel}/${index}.png`}
    />
  ) : null;
}

function Network({
  data,
  token,
  code,
  picked,
  choose,
  select,
}: Props & { data: Report }) {
  const params = new URLSearchParams(location.search);
  const [panel, setPanel] = useState<Panel>(() =>
    Object.hasOwn(panels, params.get("panel") ?? "")
      ? (params.get("panel") as Panel)
      : "dated",
  );
  const [layer, setLayer] = useState<Layer>(() => {
    const k = params.get("layer") as Layer;
    return Object.hasOwn(layers, k) && supports(k, panel) ? k : "coverage";
  });
  const [scope, setScope] = useState<Scope>(() =>
    Object.hasOwn(groups, params.get("scope") ?? "")
      ? (params.get("scope") as Scope)
      : "all",
  );
  const [annual, setAnnual] = useState(params.get("period") === "annual");
  const [index, setIndex] = useState<Index>(() =>
    layer === "ndmi" || (layer !== "ndvi" && params.get("index") === "ndmi")
      ? "ndmi"
      : "ndvi",
  );
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const row =
    site.seasons.find((s) => s.year === picked) ?? site.seasons.at(-1)!;
  const { year } = row;
  const result = row.panels[panel];
  const p = result.probabilities;
  const totals = data.summary[panel];
  const members = data.sites.filter((s) => s.group);
  const added = members.filter((s) => s.group === "new");
  const path =
    "?" +
    new URLSearchParams({
      view: "reseau-vigne",
      crop: "wine",
      zone: site.code,
      year: String(year),
      panel,
      layer,
      scope,
      period: annual ? "annual" : "all",
      ...(panel === "modis" ? {} : { index }),
    });
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  function changeIndex(i: Index) {
    setIndex(i);
    if (layer === "ndvi" || layer === "ndmi") setLayer(i);
  }
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "reseau-vigne");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  const sample = p
    ? undefined
    : [site, ...added, ...members]
        .map((s) => ({
          site: s,
          season:
            s.seasons.find(
              (r) => r.year === year && r.panels[panel].probabilities,
            ) ?? s.seasons.find((r) => r.panels[panel].probabilities),
        }))
        .find((s) => s.season);
  const source =
    panel === "dated"
      ? "dated"
      : panel === "retrospective"
        ? "combined"
        : "regional";
  const returnYear = Math.max(year, 2021);
  return (
    <>
      <div className="fuNav">
        <a
          href={`?view=fusion&crop=wine&zone=${site.code}&year=${returnYear}&month=7&panel=${source}&index=${index}`}
        >
          <ArrowLeft /> Fusion{returnYear !== year ? " · " + returnYear : ""}
        </a>
        <div className="atSwitch" role="group" aria-label="Source satellite">
          {(Object.keys(panels) as Panel[]).map((k) => (
            <button
              key={k}
              aria-pressed={k === panel}
              onClick={() => {
                setPanel(k);
                if (!supports(layer, k)) setLayer("coverage");
                if (k === "modis") setIndex("ndvi");
              }}
            >
              {panels[k]}
            </button>
          ))}
        </div>
        <a
          href={`?view=comparateur&crop=wine&zone=${site.code}&year=${Math.max(2019, year)}`}
        >
          Comparer les modèles <ChartNoAxesCombined />
        </a>
      </div>
      <div className="csControls">
        <label>
          Département
          <select
            aria-label="Département étudié"
            value={site.code}
            onChange={(e) => select(e.target.value)}
          >
            {data.sites.map((s) => (
              <option key={s.code} value={s.code}>
                {s.code} · {s.name}
                {s.group === "initial"
                  ? " · initial"
                  : s.group === "new"
                    ? " · nouveau"
                    : " · hors réseau"}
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
          Carte
          <select
            aria-label="Indicateur cartographié"
            value={layer}
            onChange={(e) => {
              const k = e.target.value as Layer;
              setLayer(k);
              if (k === "ndvi" || k === "ndmi") setIndex(k);
            }}
          >
            {(Object.keys(layers) as Layer[])
              .filter((k) => supports(k, panel))
              .map((k) => (
                <option key={k} value={k}>
                  {layers[k]}
                </option>
              ))}
          </select>
        </label>
        <button className="atPrimary" onClick={save} disabled={busy}>
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {error && (
        <p role="alert" className="csNotice">
          {error}
        </p>
      )}
      {year !== picked && (
        <p className="csNotice">
          La campagne {picked} est hors période. Affichage de {year}.
        </p>
      )}
      <div className="wrBody">
        <NetworkMap
          {...{ data, site, year, panel, layer, index, select, choose }}
        />
        <div className="wrRight">
          <section className="wnGrowth">
            <div className="wrHeading">
              <h3>
                {members.length} sites · {members.length - added.length}{" "}
                initiaux et {added.length} nouveaux
              </h3>
              <button
                onClick={() => {
                  const target = document.getElementById("wnScores");
                  target?.focus({ preventScroll: true });
                  target?.scrollIntoView({ block: "start" });
                }}
              >
                Voir le bilan <ArrowDown />
              </button>
            </div>
            <div className="wnTrack" aria-hidden="true">
              {(["initial", "new"] as const).map((g, i) => (
                <i
                  key={g}
                  style={{
                    width:
                      (100 * totals[g].n) / Math.max(1, totals.all.n) + "%",
                    background: coverage[i].color,
                  }}
                />
              ))}
            </div>
            <p>
              {data.years[0]}–{data.years.at(-1)} ·{" "}
              <b>{totals.all.n} récoltes vérifiables</b> dont {totals.new.n} sur
              les nouveaux sites.
              {panel === "dated" &&
                " Le bilan initial en comptait " + data.original.n + "."}
            </p>
          </section>
          <section className="fuLocal">
            <div className="wrHeading">
              <h3>
                {site.code} · {site.name}
              </h3>
              <span className="wnTag" data-group={site.group}>
                {site.group === "new"
                  ? "Nouveau site"
                  : site.group === "initial"
                    ? "Site initial"
                    : "Hors réseau"}
              </span>
            </div>
            {site.location && (
              <p className="wnLocation">
                {panel === "modis" ? "Département" : site.location} · 1er
                juillet {year}
              </p>
            )}
            <p>
              Risque d’une baisse du rendement viticole par hectare d’au moins
              10 % par rapport aux cinq récoltes précédentes.
            </p>
            <div className="fuMetrics">
              <div>
                <span>Météo</span>
                <strong>{rate(p?.multi)}</strong>
              </div>
              <div>
                <span>+ {sensor(panel)}</span>
                <strong>{rate(p?.satellite)}</strong>
              </div>
              <div>
                <span>Écart de risque</span>
                <strong>{points(localGap(result))}</strong>
              </div>
            </div>
            {result.reason && (
              <p className="wrReason" role="status">
                {result.reason}
                {sample?.season && (
                  <button
                    onClick={() => {
                      select(sample.site.code);
                      choose(sample.season!.year);
                    }}
                  >
                    Voir {sample.site.name} en {sample.season.year}
                  </button>
                )}
              </p>
            )}
            <p>
              {row.actual == null ? (
                "Récolte non vérifiable."
              ) : (
                <>
                  Rendement observé · <b>{percent(row.change_pct)}</b>{" "}
                  {row.actual === 1 ? " · baisse d’au moins 10 %" : ""}
                </>
              )}
            </p>
            <p className="fuNote">{status[panel]}</p>
            <details>
              <summary>Météo et apprentissage</summary>
              <p>
                Le poste {site.station_name}, à {number(site.distance_km, 1)} km
                du point de référence, sert à suivre le gel, la chaleur, les
                épisodes secs et les fortes pluies de mars à mai.
              </p>
              {year < 2021 && (
                <p>
                  Le choix des postes météo antérieurs à 2021 est rétrospectif.
                </p>
              )}
              {p && (
                <p>
                  {result.train_n} récoltes jusqu’en {result.last_year}, hors
                  région {place("r" + site.region)} et stations partagées.
                  Fréquence historique des baisses · {rate(p.frequency)}.
                </p>
              )}
              {panel !== "modis" && (
                <p>
                  Les sites initiaux couvrent jusqu’à trois carrés de vigne par
                  département. Les nouveaux sites en couvrent un.
                </p>
              )}
            </details>
          </section>
          <Signals
            {...{ token, site, row, panel, index }}
            setIndex={changeIndex}
            legends={data.legends}
          />
          <Performance
            {...{ data, panel, year, scope, annual, setScope, setAnnual }}
          />
        </div>
      </div>
    </>
  );
}

export function WineNetwork(props: Props) {
  return (
    <ComparisonStudy<Report>
      scope="wine-network"
      token={props.token}
      className="wnWorkspace"
    >
      {(data) => <Network {...props} data={data} />}
    </ComparisonStudy>
  );
}
