import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Database, Download, Search } from "lucide-react";
import { api } from "./worldData";
import { crops, number, percent, place } from "./harvestData";
import departments from "./harvestDepartments.json";
import {
  defaults,
  displayTarget,
  download,
  groups,
  months,
  packs,
  splits,
  targets,
  type Dataset,
  type Group,
  type Options,
  type Row,
  type Selection,
} from "./trainingData";
import "./training.css";
import { Forecast, type Report } from "./Forecast";
import { CropComparison } from "./CropComparison";
import { Backtests } from "./Backtests";
import { CropScenes } from "./CropScenes";
import { Season } from "./Season";
import { Alerts } from "./Alerts";
import { Reliability } from "./Reliability";
import { Signals } from "./Signals";
import { ModelSelection } from "./ModelSelection";
import { Phenology } from "./Phenology";
import { Fields } from "./Fields";
import { Dated } from "./Dated";
import { Spring } from "./Spring";
import { Coverage } from "./Coverage";
import { Vineyards } from "./Vineyards";
import { WineCalendar } from "./WineCalendar";
import { WineModels } from "./WineModels";
import { WineCalibration } from "./WineCalibration";
import { WineLocal } from "./WineLocal";
import { WineFrost } from "./WineFrost";
import { WineStations } from "./WineStations";
import { WineRisks } from "./WineRisks";
import { WineFusion } from "./WineFusion";
import { WineNetwork } from "./WineNetwork";

const modes = [
  ["entrainement", "Données", "Jeu de données"],
  ["modeles", "Modèles", "Prévisions rétrospectives"],
  ["backtests", "Backtests", "Évaluation année par année"],
  ["comparateur", "Comparatif", "Risque de baisse du rendement au 1er juillet"],
  ["parcelles", "Parcelles", "Sentinel-2 et parcelles agricoles"],
  ["saison", "Saison", "Suivi de la végétation de mars à août"],
  ["alertes", "Alertes", "Alertes rétrospectives de baisse du rendement"],
  ["fiabilite", "Fiabilité", "Test sur des régions exclues de l’apprentissage"],
  ["signaux", "Signaux", "Apport des données aux prévisions de rendement"],
  ["selection", "Sélection", "Sélection rétrospective des modèles"],
  ["calendrier", "Calendrier", "Végétation et alertes"],
  ["cultures", "Cultures", "Sentinel-2 par culture"],
  ["adate", "À date", "Vigilance au 1er juillet"],
  ["printemps", "Printemps", "Prévision au 1er juillet"],
  ["reseau", "Réseau", "Rendement viticole"],
  ["vignes", "Vignes", "Parcelles et météo"],
  ["echeances", "Échéances", "Prévisions viticoles"],
  ["seuils", "Seuils", "Alertes viticoles"],
  ["calibration", "Calibration", "Risque viticole"],
  ["voisins", "Voisins", "Risque local"],
  ["gel", "Gel", "Gel et vignes"],
  ["multirisque", "Multirisque", "Aléas viticoles"],
] as const;

const wineView = (mode: string) =>
  mode === "reseau" ||
  mode === "vignes" ||
  mode === "echeances" ||
  mode === "seuils" ||
  mode === "calibration" ||
  mode === "voisins" ||
  mode === "gel" ||
  mode === "multirisque";

function Choice<T extends string>({
  label,
  value,
  choices,
  onChange,
}: {
  label: string;
  value: T;
  choices: Record<T, string>;
  onChange: (value: T) => void;
}) {
  return (
    <label>
      {label}
      <select
        value={value}
        aria-label={label}
        onChange={(e) => onChange(e.target.value as T)}
      >
        {Object.entries<string>(choices).map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function Years({
  data,
  year,
  choose,
}: {
  data: Dataset;
  year: number;
  choose: (year: number) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const parent = ref.current,
      current = parent?.querySelector<HTMLElement>("[aria-pressed=true]");
    if (!parent || !current) return;
    const observer = new ResizeObserver(() => {
      parent.scrollLeft =
        current.offsetLeft - (parent.clientWidth - current.clientWidth) / 2;
    });
    observer.observe(parent);
    return () => observer.disconnect();
  }, [year, data]);
  return (
    <div
      ref={ref}
      className="trYears"
      role="group"
      aria-label="Observations par année"
    >
      {data.years.map((y) => {
        const rows = data.rows.filter((r) => r.year === y);
        const n = rows.filter((r) => r.eligible).length;
        const label =
          y +
          " · " +
          n +
          " retenues sur " +
          rows.length +
          " · " +
          splits[rows[0].split];
        return (
          <button
            key={y}
            title={label}
            aria-label={label}
            aria-pressed={year === y}
            data-part={rows[0].split}
            onClick={() => choose(y)}
          >
            <b>{n}</b>
            <span>
              <i style={{ height: ((rows.length - n) / 96) * 100 + "%" }} />
              <i style={{ height: (n / 96) * 100 + "%" }} />
            </span>
            <small>{y}</small>
          </button>
        );
      })}
    </div>
  );
}

function Method({ data }: { data: Dataset }) {
  return (
    <details className="trMethod">
      <summary>Sources, exclusions et méthode</summary>
      <p>{data.limitations}</p>
      <p>
        Un mois complet sépare la fin des données mensuelles et la date simulée.
        La météo est cumulée ou moyennée depuis janvier. Le NDVI est estimé à
        partir des couleurs des images MODIS. Sa variation compare les mêmes
        centres de pixels sur deux mois consécutifs.
      </p>
      <p>
        Chaque source doit couvrir au moins 70 % du département sur la période
        requise, avec au moins 10 points hors météo. La part exposée au sud
        inclut les pentes d’au moins 2° orientées au sud à 60° près.
      </p>
      <p>
        Les motifs peuvent se cumuler. L’écart compare le rendement à la moyenne
        des cinq années précédentes dans le même département.
      </p>
      {Object.entries(data.reasons).map(([key, n]) => (
        <div className="atLine" key={key}>
          <span>{data.reason_labels[key]}</span>
          <b>{n}</b>
        </div>
      ))}
      <p>
        Parmi les lignes retenues, {data.diagnostics.small_areas} portent sur
        moins de 10 ha. Les petits volumes peuvent donner des rendements
        atypiques.
      </p>
      <p>
        Le ZIP contient les variables, la cible et les identifiants dans le même
        ordre pour chaque période, ainsi que l’audit des lignes et les sources.
        Version {data.version.slice(0, 10)}.
      </p>
      {(["boundaries", ...(Object.keys(groups) as Group[])] as const).map(
        (g) => {
          const src = data.sources[g];
          return (
            src && (
              <p key={g}>
                <a href={src.url} target="_blank" rel="noreferrer">
                  {src.source}
                </a>
                <br />
                {src.method} {src.attribution}
              </p>
            )
          );
        },
      )}
    </details>
  );
}

function Detail({
  data,
  code,
  year,
  row,
}: {
  data: Dataset;
  code: string;
  year: number;
  row?: Row;
}) {
  const { crop, target, as_of } = data.options;
  const late = data.diagnostics.late_notices_before_test_split;
  const side = useRef<HTMLElement>(null);
  useEffect(() => {
    if (side.current) side.current.scrollTop = 0;
  }, [code, year, data]);
  return (
    <aside ref={side} className="trDetail" aria-label="Détail de l’observation">
      <div className="atLine">
        <h3>
          {place(code)} · {year}
        </h3>
        <a
          href={
            "?view=recoltes&crop=" + crop + "&zone=" + code + "&year=" + year
          }
        >
          Récoltes <ArrowUpRight size={14} />
        </a>
      </div>
      {!row ? (
        <p className="trWarn">
          Aucune ligne publiée pour ce département et cette campagne.
        </p>
      ) : (
        <>
          <div className="trTarget">
            <div className="atLine">
              <b>
                {targets[target]} observé{target === "drop_10" ? "e" : ""}
              </b>
              <span data-part={row.eligible ? row.split : "excluded"}>
                {row.eligible ? splits[row.split] : "Écartée"}
              </span>
            </div>
            <strong>{displayTarget(data, row)}</strong>
            <small>
              {target !== "yield_ha" &&
                row.outcomes.yield_ha != null &&
                number(row.outcomes.yield_ha) + " " + data.yield_unit + " · "}
              {row.outcomes.reference != null
                ? "Moy. " +
                  (year - 5) +
                  "–" +
                  (year - 1) +
                  " · " +
                  number(row.outcomes.reference) +
                  " " +
                  data.yield_unit
                : "Référence sur cinq ans absente"}
              {row.outcomes.change_pct != null &&
                " (" + percent(row.outcomes.change_pct) + ")"}
            </small>
          </div>
          {!row.eligible && (
            <p className="trWarn">
              {row.reasons
                .map((reason) => data.reason_labels[reason])
                .join(" · ")}
            </p>
          )}
          {row.small_area && (
            <p className="trWarn">
              Seulement {number(row.outcomes.area, 4)} ha déclarés. Rendement à
              interpréter avec précaution.
            </p>
          )}
          <div className="atLine trVars">
            <b>{data.features.length} variables explicatives</b>
            <small>Couverture min.</small>
          </div>
          <small>
            De janvier au{" "}
            {new Date(row.observed_through + "T12:00:00").toLocaleDateString(
              "fr-FR",
              { day: "numeric", month: "long", year: "numeric" },
            )}{" "}
            · simulation au 1er {months[as_of - 1]}
          </small>
          {(Object.keys(row.coverage) as Group[]).map((g) => {
            const coverage = row.coverage[g];
            return (
              <section key={g}>
                <div className="atLine">
                  <b>{groups[g]}</b>
                  <span>
                    {coverage == null ? "—" : number(coverage, 1) + " %"}
                  </span>
                </div>
                {data.features
                  .filter((f) => f.group === g)
                  .map((f) => (
                    <div className="atLine" data-feature={f.key} key={f.key}>
                      <span>{f.label}</span>
                      <b>
                        {row.x[f.key] == null
                          ? "—"
                          : number(row.x[f.key], g === "ndvi" ? 3 : 2) +
                            " " +
                            f.unit}
                      </b>
                    </div>
                  ))}
              </section>
            );
          })}
          <a
            className="trHarvest"
            href={data.sources.harvest[row.harvest_source].url}
            target="_blank"
            rel="noreferrer"
          >
            Fichier de récolte · {crop === "wine" ? "Douanes" : "Agreste"}{" "}
            <ArrowUpRight size={14} />
          </a>
        </>
      )}
      {late > 0 && (
        <p className="trWarn">
          {late} lignes d’apprentissage ou de validation ont une notice de
          récolte postérieure au début du test simulé.
        </p>
      )}
      <Method data={data} />
    </aside>
  );
}

const fold = (s: string) =>
  s
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .trim();

function Explorer({
  data,
  code,
  select,
  picked,
  choose,
}: { data: Dataset } & Selection) {
  const [search, filter] = useState("");
  const [status, only] = useState("all");
  const year = data.years.includes(picked) ? picked : data.years.at(-1)!;
  const rows = new Map(
    data.rows.filter((r) => r.year === year).map((r) => [r.department, r]),
  );
  const list = departments.filter((d) => {
    const row = rows.get(d.code);
    return (
      fold(d.code + " " + d.name).includes(fold(search)) &&
      (status === "all" ||
        (status === "missing"
          ? !row
          : row && row.eligible === (status === "kept")))
    );
  });
  const table = useRef<HTMLDivElement>(null);
  const current = list.find((d) => d.code === code)?.code ?? list[0]?.code;
  useEffect(() => {
    const el = table.current,
      item = el?.querySelector<HTMLElement>("tr[data-selected=true]");
    if (el && item) {
      el.scrollTop +=
        item.getBoundingClientRect().top -
        el.getBoundingClientRect().top -
        (el.clientHeight - item.clientHeight) / 2;
    }
  }, [data, year, search, status]);
  const { counts, options } = data;
  return (
    <div className="trBody">
      <div className="trLeft">
        <div className="trSummary">
          <div className="atLine">
            <h3>
              <Database size={18} /> Base d’entraînement
            </h3>
            <span>
              {number(counts.eligible)} sur {number(counts.total)} observations
              retenues
            </span>
          </div>
          <div className="trLegend">
            {(Object.keys(splits) as (keyof typeof splits)[]).map((k) => (
              <span key={k} data-part={k}>
                <i />
                {splits[k]} <b>{number(counts[k])}</b>
              </span>
            ))}
          </div>
          <Years data={data} year={year} choose={choose} />
        </div>
        <div className="trSearch">
          <b>Campagne {year}</b>
          <label>
            <Search size={15} />
            <input
              aria-label="Rechercher un département"
              placeholder="Département"
              value={search}
              onChange={(e) => filter(e.target.value)}
            />
          </label>
          <select
            aria-label="Disponibilité"
            value={status}
            onChange={(e) => only(e.target.value)}
          >
            <option value="all">Tous les statuts</option>
            <option value="kept">Retenues</option>
            <option value="excluded">Écartées</option>
            <option value="missing">Non publiées</option>
          </select>
        </div>
        <div ref={table} className="trTable">
          <table>
            <thead>
              <tr>
                <th>Département</th>
                <th>Pluie (mm)</th>
                <th>Temp. (°C)</th>
                {data.sources.ndvi && <th>NDVI</th>}
                <th>
                  {options.target === "yield_ha"
                    ? "Rendement"
                    : options.target === "drop_10"
                      ? "Baisse ≥ 10 %"
                      : "Écart"}
                </th>
                <th>Statut</th>
              </tr>
            </thead>
            <tbody>
              {list.map((d) => {
                const row = rows.get(d.code);
                return (
                  <tr
                    key={d.code}
                    data-selected={current === d.code}
                    onClick={() => select(d.code)}
                  >
                    <td>
                      <button
                        aria-pressed={current === d.code}
                        onClick={() => select(d.code)}
                      >
                        <small>{d.code}</small>
                        {d.name}
                      </button>
                    </td>
                    <td>{number(row?.x.rain_mm ?? null, 1)}</td>
                    <td>{number(row?.x.temp_c ?? null, 1)}</td>
                    {data.sources.ndvi && (
                      <td>{number(row?.x.ndvi ?? null, 3)}</td>
                    )}
                    <td>
                      <b>{displayTarget(data, row)}</b>
                    </td>
                    <td>
                      <span
                        data-part={
                          !row ? "none" : row.eligible ? row.split : "excluded"
                        }
                      >
                        {!row
                          ? "Absente"
                          : row.eligible
                            ? "Retenue"
                            : "Écartée"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {!list.length && (
            <p>Aucun département ne correspond à ces filtres.</p>
          )}
        </div>
        <div className="trCaution">
          Données rétrospectives à l’échelle du département. La disponibilité
          des données à la date simulée reste à vérifier.
        </div>
      </div>
      {current ? (
        <Detail
          data={data}
          year={year}
          code={current}
          row={rows.get(current)}
        />
      ) : (
        <aside className="trDetail">
          <Method data={data} />
        </aside>
      )}
    </div>
  );
}

export function Training({ token }: { token: string }) {
  const params = new URLSearchParams(location.search);
  const stations = params.get("view") === "stations";
  const fusion = params.get("view") === "fusion";
  const network = params.get("view") === "reseau-vigne";
  const initialMode = stations
    ? "gel"
    : fusion || network
      ? "multirisque"
      : params.get("view");
  const [active, changeMode] = useState(
    () => modes.find(([id]) => id === initialMode) ?? modes[0],
  );
  const [mode, , description] = active;
  const modeling = mode === "modeles",
    replay = mode === "backtests";
  const Analysis = {
    entrainement: null,
    modeles: null,
    backtests: null,
    comparateur: CropComparison,
    parcelles: CropScenes,
    saison: Season,
    alertes: Alerts,
    fiabilite: Reliability,
    signaux: Signals,
    selection: ModelSelection,
    calendrier: Phenology,
    cultures: Fields,
    adate: Dated,
    printemps: Spring,
    reseau: Coverage,
    vignes: Vineyards,
    echeances: WineCalendar,
    seuils: WineModels,
    calibration: WineCalibration,
    voisins: WineLocal,
    gel: stations ? WineStations : WineFrost,
    multirisque: network ? WineNetwork : fusion ? WineFusion : WineRisks,
  }[mode];
  const specialized = Analysis != null;
  const wineOnly = wineView(mode);
  const [options, set] = useState<Options>(() => {
    const initial = defaults();
    if (replay || specialized) {
      if (wineOnly) initial.crop = "wine";
      else if (
        !params.has("crop") &&
        mode !== "printemps" &&
        mode !== "comparateur"
      )
        initial.crop = "wheat";
      if (!params.has("target")) initial.target = "drop_10";
    }
    return initial;
  });
  const [picked, choose] = useState(
    Number(params.get("year")) ||
      (network || mode === "comparateur"
        ? 2024
        : mode === "gel" || mode === "multirisque"
          ? 2021
          : 2025),
  );
  const [selected, select] = useState(
    () => departments.find((d) => d.code === params.get("zone"))?.code,
  );
  const code =
    selected ??
    (specialized && !wineOnly && options.crop !== "wine" ? "28" : "33");
  const [result, store] = useState<Dataset | Report>();
  const [error, warn] = useState("");
  const [busy, downloading] = useState(false);
  const [retry, reload] = useState(0);
  const query = new URLSearchParams(
    Object.entries(options).map(([k, v]) => [k, String(v)]),
  ).toString();
  useEffect(() => {
    if (replay || specialized) return;
    const ctrl = new AbortController();
    warn("");
    api<Dataset | Report>(
      token,
      (modeling ? "forecast?" : "training?") + query,
      ctrl.signal,
      {},
      "atlas",
    )
      .then((data) => {
        if (!ctrl.signal.aborted) store(data);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [token, query, retry, modeling, replay, specialized]);
  const ready =
    result &&
    "scores" in result === modeling &&
    Object.entries(options).every(
      ([k, v]) => result.options[k as keyof Options] === v,
    );
  async function save() {
    if (!ready || !result) return;
    warn("");
    downloading(true);
    try {
      await download(token, query, result, modeling ? "forecast" : "training");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  function openMode(tab: (typeof modes)[number]) {
    if (tab[0] === "comparateur") select(code);
    if (wineView(tab[0])) {
      select(code);
      set({ ...options, crop: "wine" });
    }
    changeMode(tab);
  }
  return (
    <div className="atWorkspace trWorkspace">
      <div className="fcNav">
        {(Analysis === WineNetwork || Analysis === CropComparison) && (
          <label className="wnCompactNav">
            Entraînement
            <select
              aria-label="Outil agricole"
              value={mode}
              onChange={(event) => {
                const next = modes.find(([id]) => id === event.target.value);
                if (next) openMode(next);
              }}
            >
              {modes.map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
        <div
          className="atSwitch"
          role="group"
          aria-label="Entraînement agricole"
        >
          {modes.map((tab) => (
            <button
              key={tab[0]}
              aria-pressed={mode === tab[0]}
              onClick={() => openMode(tab)}
            >
              {tab[1]}
            </button>
          ))}
        </div>
        <span>{description} · France métropolitaine</span>
      </div>
      {Analysis ? (
        <Analysis
          token={token}
          crop={options.crop}
          changeCrop={(crop) => set({ ...options, crop })}
          code={code}
          select={select}
          picked={picked}
          choose={choose}
        />
      ) : replay ? (
        <Backtests
          token={token}
          options={options}
          set={set}
          code={code}
          select={select}
          picked={picked}
          choose={choose}
        />
      ) : (
        <>
          <div className="trControls">
            <Choice
              label="Culture"
              choices={crops}
              value={options.crop}
              onChange={(crop) => set({ ...options, crop })}
            />
            <Choice
              label="Cible"
              choices={targets}
              value={options.target}
              onChange={(target) => set({ ...options, target })}
            />
            <Choice
              label="Variables"
              choices={packs}
              value={options.features}
              onChange={(features) => set({ ...options, features })}
            />
            <label>
              Date simulée
              <select
                aria-label="Date simulée"
                value={options.as_of}
                onChange={(e) =>
                  set({ ...options, as_of: Number(e.target.value) })
                }
              >
                {[4, 5, 6, 7, 8].map((m) => (
                  <option value={m} key={m}>
                    1er {months[m - 1]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Début du test
              <select
                aria-label="Début du test"
                value={options.test_from}
                onChange={(e) =>
                  set({ ...options, test_from: Number(e.target.value) })
                }
              >
                {[2019, 2020, 2021, 2022, 2023, 2024, 2025].map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <button
              className="atPrimary"
              disabled={!ready || busy}
              onClick={save}
            >
              <Download size={16} /> {busy ? "Préparation…" : "Télécharger ZIP"}
            </button>
          </div>
          {error && (
            <p role="alert">
              {error}{" "}
              <button onClick={() => reload(retry + 1)}>Réessayer</button>
            </p>
          )}
          {!ready && !error && (
            <div className="trLoading" role="status">
              {modeling
                ? "Entraînement des modèles et calcul des erreurs…"
                : "Assemblage des données…"}
            </div>
          )}
          {result && "scores" in result === modeling && (
            <div className="trResult" hidden={!ready}>
              {"scores" in result ? (
                <Forecast
                  data={result}
                  token={token}
                  query={query}
                  code={code}
                  select={select}
                  picked={picked}
                  choose={choose}
                />
              ) : (
                <Explorer
                  data={result}
                  code={code}
                  select={select}
                  picked={picked}
                  choose={choose}
                />
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
