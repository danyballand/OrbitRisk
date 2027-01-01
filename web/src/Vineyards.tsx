import { useEffect, useState } from "react";
import { ArrowUpRight, CloudSun, Download, Satellite } from "lucide-react";
import { PilotImage, PilotLegend, PilotOutcome } from "./PilotControls";
import { archive } from "./cropSceneData";
import { number, percent } from "./harvestData";
import { api, dateLabel } from "./worldData";
import { months, type Selection } from "./trainingData";
import type { Index } from "./fieldsData";
import {
  methods,
  variables,
  defaultShot,
  type Imagery,
  type Month,
  type Panel,
  type Report,
  type Season,
  type Site,
  type Variable,
} from "./vineyardData";
import "./vineyards.css";

type Props = Selection & { token: string };
type StudyProps = Props & { data: Report };
type Current = { site: Site; row: Season };
type Slot = { month: number; half: number };
const footprints = { zone: "Zone entière", vineyard: "Vignes de 2018" };
const panels = { weather: "Météo", vineyard: "Météo et vignes" };
const monthLabel = (m: number) =>
  months[m - 1][0].toUpperCase() + months[m - 1].slice(1);
const rate = (v?: number | null) =>
  v == null ? "—" : number(100 * v, 1) + " %";
const signed = (v: number | null, digits: number) =>
  v == null ? "—" : (v > 0 ? "+" : "") + number(v, digits);
const getKeys = <T extends object>(v: T) => Object.keys(v) as (keyof T)[];

function Climate({ site, row }: Current) {
  const c = row.climate;
  return (
    <section className="vyClimate dtSignals">
      <div className="atLine fdHead">
        <h3>
          <CloudSun />
          Météo locale · mars à mai {row.year}
        </h3>
        <a
          href={
            "?view=reseau&crop=wine&zone=" + site.code + "&year=" + row.year
          }
        >
          Réseau <ArrowUpRight />
        </a>
      </div>
      <p>
        Station {site.station_name} à {number(site.distance_km, 1)} km du site.
      </p>
      <table aria-label="Écarts à la médiane locale">
        <thead>
          <tr>
            <th>Mesure</th>
            <th>{row.year}</th>
            <th>Médiane</th>
            <th>Écart</th>
          </tr>
        </thead>
        <tbody>
          {getKeys(variables).map((k) => {
            const [name, unit] = variables[k];
            const value = (v: number | undefined, delta = false) =>
              v == null
                ? "—"
                : (delta ? signed(v, 1) : number(v, 1)) + " " + unit;
            return (
              <tr key={k} data-variable={k}>
                <th scope="row">{name}</th>
                <td>{value(c.x[k])}</td>
                <td>{value(c.reference[k])}</td>
                <td>{value(c.delta[k], true)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p>
        Référence locale ·{" "}
        {c.years.length ? c.years.join(", ") : "aucun printemps valide"}. Il
        faut au moins trois printemps complets parmi les cinq précédents.
      </p>
      {c.reason && <p className="dtReason">{c.reason}</p>}
    </section>
  );
}

function AnomalyHistory({
  site,
  row,
  choose,
}: Current & Pick<Selection, "choose">) {
  return (
    <div className="dtSignals vyHistory">
      <div className="atLine">
        <h3>Écarts au fil des campagnes</h3>
      </div>
      <table aria-label="Écarts aux médianes de chaque campagne">
        <thead>
          <tr>
            <th>Année</th>
            <th>Mai °C</th>
            <th>Pluie mm</th>
            <th>Gel j</th>
            <th>Chaleur j</th>
            <th>Série j</th>
          </tr>
        </thead>
        <tbody>
          {site.seasons.map((y) => (
            <tr key={y.year} data-current={y.year === row.year}>
              <th scope="row">
                <button
                  onClick={() => choose(y.year)}
                  aria-pressed={y.year === row.year}
                >
                  {y.year}
                </button>
              </th>
              {getKeys(variables).map((k: Variable) => (
                <td key={k}>{signed(y.climate.delta[k] ?? null, 1)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        La période de référence se décale d’un an à chaque campagne. Le signe
        indique un écart au-dessus ou en dessous de la médiane.
      </p>
    </div>
  );
}

function Pair({
  site,
  row,
  index,
  month,
  half,
  token,
  select,
}: Current & {
  index: Index;
  month: Month;
  half: number;
  token: string;
  select: (half: number) => void;
}) {
  const shot = month.shots.find((s) => s.half === half)!;
  return (
    <>
      <div className="fdDates" role="group" aria-label="Acquisition Sentinel-2">
        {month.shots.map((s) => (
          <button
            key={s.half}
            data-paired={s.paired}
            aria-pressed={s.half === half}
            onClick={() => select(s.half)}
          >
            <i aria-hidden="true" />
            <b>
              {s.date
                ? dateLabel(s.date)
                : (s.half === 1 ? "1ʳᵉ" : "2ᵉ") + " quinzaine"}
            </b>
            <span>
              {s.paired ? "Retenue" : s.visible ? "Écartée" : "Indisponible"}
            </span>
          </button>
        ))}
      </div>
      {shot.visible && (
        <div className="fdPair">
          {getKeys(footprints).map((scope) => {
            const value = shot[scope];
            const path = [
              "vineyards",
              "wine",
              "image",
              site.code,
              row.year,
              month.month,
              shot.half,
              index,
              scope + ".png",
            ].join("/");
            return (
              <figure key={scope}>
                <figcaption>
                  {footprints[scope]} <b>{number(value[index], 3)}</b>
                </figcaption>
                <div className="fdImage">
                  <PilotImage
                    token={token}
                    key={path}
                    path={path}
                    alt={
                      footprints[scope] +
                      ", " +
                      index.toUpperCase() +
                      " du " +
                      shot.date +
                      " à " +
                      site.anchor
                    }
                  />
                </div>
                <div className="fdCount">
                  <span>
                    {value.coverage_pct == null
                      ? "Couverture inconnue"
                      : number(value.coverage_pct, 1) + " % de pixels valides"}
                  </span>
                </div>
              </figure>
            );
          })}
        </div>
      )}
      {shot.reason && (
        <p className="dtMissing" role="status">
          {shot.reason}
        </p>
      )}
      {shot.visible && (
        <div className="fdCaption">
          <span>
            Copernicus Sentinel modifié · Édition du{" "}
            {shot.available && dateLabel(shot.available)}
          </span>
          {shot.url && shot.date && (
            <a href={shot.url} target="_blank" rel="noreferrer">
              Scène du {dateLabel(shot.date)} <ArrowUpRight />
            </a>
          )}
        </div>
      )}
    </>
  );
}

function DeclarationMap({
  site,
  row,
  imagery,
  token,
}: Current & { imagery: Imagery; token: string }) {
  const [expanded, show] = useState(false);
  const path = "vineyards/wine/overlap/" + site.code + "/" + row.year + ".png";
  const overlap = imagery.intersection_pixels;
  const classes = [
    { label: "Les deux années", color: "#087c69", count: overlap },
    {
      label: "En 2018 uniquement",
      color: "#c15f24",
      count: imagery.pixels - overlap,
    },
    {
      label: "En " + row.year + " uniquement",
      color: "#4764bb",
      count: imagery.current_pixels - overlap,
    },
  ];
  return (
    <details onToggle={(e) => show(e.currentTarget.open)}>
      <summary>Comparer les parcelles de 2018 et {row.year}</summary>
      {expanded && (
        <figure className="vyParcels">
          <div className="fdImage">
            <PilotImage
              token={token}
              key={path}
              path={path}
              alt={
                "Vignes déclarées en 2018 et " + row.year + " à " + site.anchor
              }
            />
          </div>
          <figcaption>
            <b>Vignes déclarées · {site.anchor}</b>
            <ul>
              {classes.map((c) => (
                <li key={c.label}>
                  <i style={{ backgroundColor: c.color }} aria-hidden="true" />
                  <div>
                    {c.label}
                    <small>
                      {number(c.count)} cellules · {number(c.count * 0.04)} ha
                    </small>
                  </div>
                </li>
              ))}
            </ul>
            <p>
              Même carré de 2,56 km de côté. Chaque cellule complète couvre 0,04
              ha. Une différence de déclaration ne prouve ni une plantation ni
              un arrachage.
            </p>
          </figcaption>
        </figure>
      )}
    </details>
  );
}

function Scenes({
  data,
  site,
  row,
  imagery,
  index,
  slot,
  token,
  setIndex,
  setSlot,
}: Current & {
  data: Report;
  imagery: Imagery;
  index: Index;
  slot: Slot;
  token: string;
  setIndex: (v: Index) => void;
  setSlot: (v: Slot) => void;
}) {
  const month = imagery.months.find((m) => m.month === slot.month)!;
  const slope = index === "ndvi" ? "ndvi_slope" : "ndmi_slope";
  const match = imagery.pixels
    ? imagery.intersection_pixels / imagery.pixels
    : null;
  return (
    <section className="vyScenes">
      <div className="atLine fdHead">
        <h3>
          <Satellite />
          Sentinel-2 · {site.anchor}
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((k) => (
            <button
              key={k}
              aria-pressed={index === k}
              onClick={() => setIndex(k)}
            >
              {k.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <p>
        {index === "ndvi" ? "Végétation" : "Humidité"} sur un carré de 2,56 km
        de côté. Même image, avec et sans le découpage des vignes déclarées en
        2018.
      </p>
      <div className="fdMonths" role="group" aria-label="Mois de l’image">
        {imagery.months.map((m) => (
          <button
            key={m.month}
            aria-pressed={m.month === month.month}
            onClick={() =>
              setSlot({ month: m.month, half: defaultShot([m]).half })
            }
          >
            <b>{monthLabel(m.month)}</b>
            <small>
              {m.count} / 2 retenue{m.count > 1 ? "s" : ""}
            </small>
          </button>
        ))}
      </div>
      <Pair
        {...{ site, row, index, month, token }}
        half={slot.half}
        select={(half) => setSlot({ ...slot, half })}
      />
      {month.shots.some((s) => s.half === slot.half && s.visible) && (
        <PilotLegend index={index} colors={data.legends[index]} />
      )}
      <div className="dtSignals vyTrend">
        <table aria-label="Moyennes mensuelles aux mêmes dates">
          <thead>
            <tr>
              <th>{index.toUpperCase()} moyen</th>
              {imagery.months.map((m) => (
                <th key={m.month}>{monthLabel(m.month)}</th>
              ))}
              <th>Par 30 j</th>
            </tr>
          </thead>
          <tbody>
            {getKeys(footprints).map((k) => (
              <tr key={k}>
                <th scope="row">{footprints[k]}</th>
                {imagery.months.map((m) => (
                  <td key={m.month}>{number(m[k][index], 3)}</td>
                ))}
                <td>{signed(imagery[k][slope], 3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Moyennes sur les prises de vue retenues en commun. La pente exige mai
          et au moins un autre mois.
        </p>
      </div>
      <div className="vyOverlap">
        <b>Après coup · déclarations de vignes en {row.year}</b>
        <p>
          {rate(match)} des {number(imagery.pixels)} cellules de 20 m de 2018
          restent déclarées en vigne en {row.year}. Cette comparaison ne sert
          pas au calcul du risque.
        </p>
        <DeclarationMap {...{ site, row, imagery, token }} />
      </div>
    </section>
  );
}

function Results({
  site,
  row,
  data,
  panel,
  setPanel,
}: Current & { data: Report; panel: Panel; setPanel: (v: Panel) => void }) {
  const [annual, restrict] = useState(false);
  const stats = annual ? data.annual[row.year][panel] : data.summary[panel];
  const vineyard = panel === "vineyard";
  const forecast = row.forecasts[panel];
  const p = forecast.probabilities;
  const main = vineyard ? "vineyard" : "both";
  const comparison = vineyard ? "zone" : "raw";
  const m = stats.methods[main];
  const base = stats.methods[comparison];
  const gain =
    m?.brier != null && base?.brier != null ? base.brier - m.brier : null;
  return (
    <section className="fdComparison vyResults">
      <div className="atLine">
        <h3>Risque de baisse · {site.name}</h3>
        <div className="atSwitch" role="group" aria-label="Modèles comparés">
          {getKeys(panels).map((k) => (
            <button
              key={k}
              aria-pressed={panel === k}
              onClick={() => setPanel(k)}
            >
              {panels[k]}
            </button>
          ))}
        </div>
      </div>
      <p>
        Rendement départemental en baisse d’au moins 10 % par rapport aux cinq
        campagnes précédentes.
      </p>
      {vineyard && (
        <p className="vyNotice">
          <b>Étude rétrospective.</b> La disponibilité des contours RPG de 2018
          à chaque échéance reste inconnue.
        </p>
      )}
      {p ? (
        <>
          <div className="dtProb">
            {([main, comparison] as const).map((k) => (
              <span key={k}>
                {methods[k]}
                <b>{rate(p[k])}</b>
              </span>
            ))}
            <span data-observed={row.actual === 1}>
              Rendement observé<b>{percent(row.change_pct)}</b>
            </span>
          </div>
          <p>
            {forecast.train_n} récoltes hors région jusqu’en{" "}
            {forecast.last_year} · Simulation au 1er juillet {row.year}.
          </p>
        </>
      ) : (
        <p className="dtMissing" role="status">
          <b>Sans prévision.</b> {forecast.reason}
        </p>
      )}
      <div className="atLine vyScope">
        <h3>Bilan des modèles</h3>
        <select
          aria-label="Périmètre du bilan"
          value={annual ? "year" : "all"}
          onChange={(e) => restrict(e.target.value === "year")}
        >
          <option value="all">
            {data.years[0]}–{data.years.at(-1)}
          </option>
          <option value="year">{row.year}</option>
        </select>
      </div>
      <p>
        {stats.predicted} prévision{stats.predicted > 1 ? "s" : ""} sur{" "}
        {stats.total} cas · {stats.n} récolte{stats.n > 1 ? "s" : ""} vérifiable
        {stats.n > 1 ? "s" : ""} · {stats.positives} baisse
        {stats.positives > 1 ? "s" : ""}.
      </p>
      {stats.n || p ? (
        <table aria-label="Risque départemental et bilan des modèles">
          <thead>
            <tr>
              <th>Modèle</th>
              <th>Risque {row.year}</th>
              <th>Brier ↓</th>
              <th>Repérées</th>
              <th>Fausses alertes</th>
            </tr>
          </thead>
          <tbody>
            {getKeys(methods)
              .filter((k) => stats.methods[k])
              .map((k) => {
                const score = stats.methods[k];
                return (
                  <tr key={k} data-model={k} data-focus={main === k}>
                    <th scope="row">{methods[k]}</th>
                    <td>{rate(p?.[k])}</td>
                    <td>{number(score.brier, 4)}</td>
                    <td>
                      {stats.positives
                        ? score.tp + " / " + stats.positives
                        : "—"}
                    </td>
                    <td>{stats.n ? score.fp : "—"}</td>
                  </tr>
                );
              })}
          </tbody>
        </table>
      ) : (
        <p className="dtMissing">
          Aucune récolte vérifiable sur cette période.
        </p>
      )}
      {gain != null && (
        <div className="fdGain" data-direction={Math.sign(gain)}>
          <b>
            {vineyard
              ? "Vignes de 2018 ou zone entière"
              : "Apport des écarts locaux"}{" "}
            · Gain de Brier {signed(gain, 4)}
          </b>
          <span>
            {vineyard
              ? "On compare les deux découpages aux mêmes dates avec la même météo. L’échantillon est limité aux sites pilotes."
              : "On compare la météo avec et sans écarts locaux, sur les mêmes récoltes."}{" "}
            Un gain positif indique une erreur plus faible.
          </span>
          {stats.positives > 0 && (
            <strong>
              Au seuil de 50 %, {m.fn} baisse{m.fn > 1 ? "s" : ""} manquée
              {m.fn > 1 ? "s" : ""} sur {stats.positives}.
            </strong>
          )}
        </div>
      )}
      <p>
        Le risque concerne le département en {row.year}. Le bilan couvre{" "}
        {vineyard ? "les sites viticoles pilotes" : "la France métropolitaine"}.
        Plus le Brier est faible, plus les probabilités se rapprochent des
        résultats observés.
      </p>
    </section>
  );
}

function Study({ data, code, select, picked, choose, token }: StudyProps) {
  const query = new URLSearchParams(location.search);
  const link = query.get("view") === "vignes";
  const site = data.sites.find((s) => s.code === code) ?? data.sites[0];
  const row =
    site.seasons.find((r) => r.year === picked) ?? site.seasons.at(-1)!;
  const [index, setIndex] = useState<Index>(
    link && query.get("index") === "ndmi" ? "ndmi" : "ndvi",
  );
  const [pickedSlot, setSlot] = useState<Slot | null>(() => {
    const month = Number(query.get("month")),
      half = Number(query.get("half"));
    return link && [3, 4, 5].includes(month) && [1, 2].includes(half)
      ? { month, half }
      : null;
  });
  const [chosen, setPanel] = useState<Panel | null>(() =>
    link && query.get("panel") === "weather"
      ? "weather"
      : link && query.get("panel") === "vineyard"
        ? "vineyard"
        : null,
  );
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const imagery = row.imagery;
  const slot = imagery ? (pickedSlot ?? defaultShot(imagery.months)) : null;
  const panel = chosen ?? (site.vineyard ? "vineyard" : "weather");
  const chooseYear = (y: number) => {
    choose(y);
    setSlot(null);
  };
  const switchSite = (code: string) => {
    select(code);
    setSlot(null);
    setPanel(null);
  };
  const search = new URLSearchParams({
    view: "vignes",
    crop: "wine",
    zone: site.code,
    year: String(row.year),
  });
  if (chosen) search.set("panel", chosen);
  if (slot) {
    search.set("index", index);
    search.set("month", String(slot.month));
    search.set("half", String(slot.half));
  }
  const path = "?" + search;
  useEffect(() => {
    const original = location.href;
    history.replaceState(history.state, "", path);
    return () => history.replaceState(history.state, "", original);
  }, [path]);
  async function save() {
    downloading(true);
    warn("");
    try {
      await archive(token, data, "vignes");
    } catch (e) {
      warn((e as Error).message);
    } finally {
      downloading(false);
    }
  }
  return (
    <>
      <div className="csControls">
        <label>
          Département · site de référence
          <select
            aria-label="Département étudié"
            value={site.code}
            onChange={(e) => switchSite(e.target.value)}
          >
            {[true, false].map((active) => (
              <optgroup
                key={String(active)}
                label={active ? "Vignes et météo" : "Météo seule"}
              >
                {data.sites
                  .filter((s) => s.vineyard === active)
                  .map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.code} · {s.name}
                      {s.vineyard ? " · " + s.anchor : ""}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label>
          Campagne
          <select
            aria-label="Campagne étudiée"
            value={row.year}
            onChange={(e) => chooseYear(Number(e.target.value))}
          >
            {data.years.map((y) => (
              <option key={y} value={y}>
                {y}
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
        <p className="csNotice" role="alert">
          {error}
        </p>
      )}
      {row.year !== picked && (
        <p className="csNotice">
          La campagne {picked} est hors période. Affichage de {row.year}.
        </p>
      )}
      <div className="fdWorkspace fdBody dtBody">
        <div className="fdViewer">
          {imagery && slot ? (
            <Scenes
              {...{
                data,
                site,
                row,
                imagery,
                index,
                slot,
                token,
                setIndex,
                setSlot,
              }}
            />
          ) : (
            <div className="vyNone">
              <b>Suivi météo uniquement · {site.name}</b>
              <p>
                La comparaison satellite est disponible sur{" "}
                {data.sites.filter((s) => s.vineyard).length} sites viticoles.
                Choisis un site du groupe « Vignes et météo » pour voir ses
                images.
              </p>
              <button onClick={() => switchSite("33")}>
                Voir les vignes de Gironde
              </button>
            </div>
          )}
          <Climate {...{ site, row }} />
          {!imagery && (
            <AnomalyHistory {...{ site, row }} choose={chooseYear} />
          )}
        </div>
        <div className="fdResults">
          <Results {...{ data, site, row, panel, setPanel }} />
          <PilotOutcome
            site={site}
            crop="wine"
            season={row}
            choose={chooseYear}
          />
          <section className="fdNotes">
            <details>
              <summary>Méthode et limites</summary>
              <p>
                Les modèles utilisent la température moyenne de mai et quatre
                mesures du printemps. La station renseigne la pluie mesurée, les
                jours sous 0 °C, les jours atteignant 25 °C et la plus longue
                série de ces derniers. Les écarts se calculent à la station par
                rapport à chaque médiane.
              </p>
              <p>
                La comparaison satellite ajoute à la météo et aux écarts les
                indices de mai et les pentes du printemps. On garde les images
                datées avant le 1er juillet, avec au moins 25 cellules valides
                et 60 % de couverture sur les deux emprises.
              </p>
              <p>
                Les modèles excluent la région évaluée et les deux campagnes les
                plus récentes, année du test comprise. La fréquence des baisses
                dans l’apprentissage varie selon le groupe. Une station et
                quelques parcelles peuvent mal représenter le département. Ce
                bilan historique reste expérimental.
              </p>
            </details>
          </section>
        </div>
      </div>
    </>
  );
}

export function Vineyards(props: Props) {
  const [report, store] = useState<Report>();
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    warn("");
    api<Report>(props.token, "wine", ctrl.signal, {}, "vineyards")
      .then((d) => {
        if (!ctrl.signal.aborted) store(d);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [props.token, attempt]);
  return (
    <div className="csWorkspace dtWorkspace vyWorkspace">
      {error ? (
        <div className="trLoading" role="alert">
          {error} <button onClick={() => retry(attempt + 1)}>Réessayer</button>
        </div>
      ) : report ? (
        <Study {...props} data={report} />
      ) : (
        <div className="trLoading" role="status">
          Chargement des vignes et de la météo locale…
        </div>
      )}
    </div>
  );
}
