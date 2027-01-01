import { Phenomena } from "./Phenomena";
import { Layers } from "lucide-react";
import { Catalog, type Dataset } from "./Catalog";
import { ObjectHistory, type Anchor, example } from "./History";
import { History } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowDownRight,
  ArrowUpRight,
  ArrowRight,
  Building2,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Download,
  FileText,
  CalendarDays,
  ExternalLink,
  Eye,
  EyeOff,
  FileJson,
  LandPlot,
  MapPin,
  Orbit,
  X,
  Database,
  Info,
  LoaderCircle,
} from "lucide-react";
import {
  api,
  cities,
  dates,
  labels,
  defaultKey,
  number,
  sign,
  type Change,
  type Layer,
  type Mode,
  type Report,
  type Selection,
} from "./data";
import { MapView } from "./Map";
import "@fontsource-variable/inter";
import "./style.css";

function Timeline({
  range,
  set,
}: {
  range: number[];
  set: (r: number[]) => void;
}) {
  const [a, b] = range;
  const choose = (i: number) => {
    if (i === a || i === b) return;
    set(i < a || (i < b && i - a < b - i) ? [i, b] : [a, i]);
  };
  return (
    <div className="timeline floating">
      <div className="row">
        <strong>
          <CalendarDays />
          Période d’analyse
        </strong>
        <span>
          {labels[a]}
          <ArrowRight />
          {labels[b]}
        </span>
      </div>
      <div className="track">
        <div
          className="fill"
          style={{
            left: (a * 100) / 3 + "%",
            width: ((b - a) * 100) / 3 + "%",
          }}
        />
        {dates.map((d, i) => (
          <button
            key={d}
            onClick={() => choose(i)}
            className={
              "tick " +
              (i >= a && i <= b ? "on " : "") +
              (i === a || i === b ? "end" : "")
            }
            style={{ left: (i * 100) / 3 + "%" }}
            aria-label={"Choisir " + labels[i]}
          >
            <i />
            {d.slice(0, 4)}
          </button>
        ))}
        {[a, b].map((v, index) => (
          <input
            key={index}
            aria-label={index === 0 ? "Date de début" : "Date de fin"}
            type="range"
            min="0"
            max="3"
            step="1"
            value={v}
            aria-valuetext={labels[v]}
            onChange={(e) => {
              const n = Number(e.target.value);
              if (index === 0 && n < b) set([n, b]);
              if (index === 1 && n > a) set([a, n]);
            }}
          />
        ))}
      </div>
    </div>
  );
}
function App() {
  const [basemap, setBase] = useState<"plan" | "photo" | "none">("plan");
  const [city, setCity] = useState(cities[0]);
  const [range, setRange] = useState([0, 3]);
  const [mode, setMode] = useState<Mode>("changes");
  const [layer, setLayer] = useState<Layer>("batiments");
  const [selection, setSelection] = useState<Selection | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [focus, setFocus] = useState<Change | null>(null);
  const [menu, setMenu] = useState("");
  const [anchor, setAnchor] = useState<Anchor | null>(null);
  const [overlays, setOverlays] = useState<Dataset[]>([]);
  function toggle(d: Dataset) {
    setOverlays((prev) =>
      prev.some((item) => item.key === d.key)
        ? prev.filter((item) => item.key !== d.key)
        : [...prev, d],
    );
  }
  const [phenomena, setPhenomena] = useState<
    | "local"
    | "analogues"
    | "atlas"
    | "recoltes"
    | "entrainement"
    | "observatoire"
    | null
  >(() => {
    const view = new URLSearchParams(location.search).get("view");
    if (
      view === "modeles" ||
      view === "backtests" ||
      view === "comparateur" ||
      view === "parcelles" ||
      view === "saison" ||
      view === "alertes" ||
      view === "fiabilite" ||
      view === "signaux" ||
      view === "selection" ||
      view === "calendrier" ||
      view === "cultures" ||
      view === "adate" ||
      view === "printemps" ||
      view === "reseau" ||
      view === "vignes" ||
      view === "echeances" ||
      view === "seuils" ||
      view === "calibration" ||
      view === "voisins" ||
      view === "gel" ||
      view === "stations" ||
      view === "fusion" ||
      view === "reseau-vigne" ||
      view === "multirisque"
    )
      return "entrainement";
    if (
      view === "observatoire" ||
      view === "atlas" ||
      view === "recoltes" ||
      view === "entrainement"
    )
      return view;
    return view === "analogues" || view === "monde" ? "analogues" : null;
  });
  const [catalog, setCatalog] = useState(false);
  const [modal, setModal] = useState("");
  const [token, setToken] = useState(
    sessionStorage.getItem("orbit-key") ?? defaultKey,
  );
  const [show, setShow] = useState({ gain: true, loss: true });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ key: string; data: Report }>();
  const [expanded, setExpanded] = useState(false);
  const [retry, setRetry] = useState(0);
  const [a, b] = range;
  const query = useMemo(
    () => ({
      commune: city.code,
      layer,
      before: dates[a],
      after: dates[b],
      area: selection?.area,
    }),
    [city, layer, a, b, selection],
  );
  const key = JSON.stringify(query);
  const data = result?.key === key && !error ? result.data : undefined;
  const meta = data?.metadata;
  const delta = meta?.net_m2 || 0;
  const pct = meta?.before_m2 ? (delta / meta.before_m2) * 100 : null;
  const select = (s: Selection | null) => {
    setSelection(s);
    setFocus(null);
    setMode("changes");
    setExpanded(false);
    setShow({ gain: true, loss: true });
  };
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api("compare", token, controller.signal, query)
      .then((r) => r.json())
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, data });
      })
      .catch((e) => {
        if (!controller.signal.aborted) {
          setError(e.message);
          if (e.message.includes("API")) setModal("Clé API");
        }
      });
    return () => controller.abort();
  }, [key, token, retry]);
  useEffect(() => {
    function close(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setModal("");
        setMenu("");
        setFocus(null);
      }
    }
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  const changes = useMemo(
    () =>
      data?.features
        .filter(
          (f) => f.properties.kind !== "excluded" && show[f.properties.kind],
        )
        .sort((a, b) => b.properties.area_m2 - a.properties.area_m2) ?? [],
    [data, show],
  );
  const step = (direction: number) => {
    if (!changes.length) return;
    const i = focus ? changes.indexOf(focus) : direction === 1 ? -1 : 0;
    setMode("changes");
    setFocus(changes[(i + direction + changes.length) % changes.length]);
  };
  async function download(format: string) {
    setBusy(true);
    setMenu("");
    try {
      const blob =
        format === "geojson"
          ? new Blob([JSON.stringify(data)], { type: "application/geo+json" })
          : await (
              await api("compare?format=csv", token, undefined, query)
            ).blob();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download =
        [city.code, layer, dates[a], dates[b]].join("_") + "." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (e) {
      setModal("Erreur d’export");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="app" onClick={() => setMenu("")}>
      <header>
        <div className="brand">
          <Orbit strokeWidth={2.2} />
          OrbitRisk
        </div>
        <div className="picker" onClick={(e) => e.stopPropagation()}>
          <button onClick={() => setMenu(menu === "city" ? "" : "city")}>
            <MapPin />
            <b>{city.name}</b>
            <span>Gironde</span>
            <ChevronDown />
          </button>
          {menu === "city" && (
            <div className="popup">
              {cities.map((c) => (
                <button
                  key={c.code}
                  onClick={() => {
                    setCity(c);
                    setMenu("");
                    select(null);
                    setDrawing(false);
                    setRange(c === cities[1] ? [0, 1] : [0, 3]);
                  }}
                >
                  {c.name}
                  {city === c && <Check />}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="spacer" />
        <button
          className="historyOpen phOpen"
          aria-label="Évolutions"
          onClick={() => setPhenomena("local")}
        >
          <Layers />
          <span>Évolutions</span>
        </button>
        <button
          className="historyOpen"
          aria-label="Historiques d’exemple"
          onClick={() => setAnchor(example)}
        >
          <History />
          <span>Historiques</span>
        </button>
        <button
          className="historyOpen"
          aria-label="Catalogue"
          onClick={() => setCatalog(true)}
        >
          <Database />
          <span>Catalogue</span>
        </button>
        <span className="status">
          <i className={error ? "bad" : ""} />
          {error ? "Analyse indisponible" : "Cadastre local"}
        </span>
        <button
          className="help"
          aria-label="Aide"
          onClick={() => setModal("Explorer la carte")}
        >
          <CircleHelp />
        </button>
        <div className="export" onClick={(e) => e.stopPropagation()}>
          <button
            className="primary"
            aria-label="Exporter"
            disabled={!data || busy}
            onClick={() => setMenu(menu === "export" ? "" : "export")}
          >
            {busy ? <LoaderCircle /> : <Download />}
            <span>Exporter</span>
            <ChevronDown />
          </button>
          {menu === "export" && (
            <div className="popup">
              <button onClick={() => download("geojson")}>
                <FileJson />
                Géométries GeoJSON
              </button>
              <button onClick={() => download("csv")}>
                <FileText />
                Mesures CSV
              </button>
            </div>
          )}
        </div>
      </header>
      <main>
        <section className="workspace">
          <MapView
            overlays={overlays}
            toggle={toggle}
            basemap={basemap}
            setBase={setBase}
            city={city}
            layer={layer}
            mode={mode}
            setMode={(m) => {
              setFocus(null);
              setMode(m);
            }}
            range={range}
            token={token}
            selection={selection}
            select={select}
            data={data}
            focus={focus}
            inspect={setFocus}
            show={show}
            drawing={drawing}
            setDrawing={setDrawing}
          />
          <Timeline
            range={range}
            set={(r) => {
              setFocus(null);
              setRange(r);
              setMode("changes");
            }}
          />
        </section>
        <aside className={expanded ? "expanded" : ""}>
          <button className="drawer" onClick={() => setExpanded(!expanded)}>
            {expanded ? "Réduire" : "Voir l’analyse"}
            <ChevronDown />
          </button>
          <div className="sidebody">
            <h1>Analyse temporelle</h1>
            <div className="tabs">
              {(["batiments", "parcelles"] as const).map((l, i) => (
                <button
                  key={l}
                  className={layer === l ? "active" : ""}
                  onClick={() => {
                    setLayer(l);
                    select(null);
                    setDrawing(false);
                  }}
                >
                  {i ? <LandPlot /> : <Building2 />}
                  {i ? "Parcelles" : "Bâtiments"}
                </button>
              ))}
            </div>
            {selection && (
              <div className="selected" aria-live="polite">
                <div>
                  <b>{selection.label}</b>
                  <small>{selection.detail}</small>
                </div>
                <button
                  title="Revenir à la commune"
                  onClick={() => select(null)}
                >
                  <X />
                </button>
              </div>
            )}
            {selection?.area.properties?.ordinal && (
              <button
                className="historyAction"
                onClick={() =>
                  setAnchor({
                    commune: city.code,
                    layer,
                    edition: selection.area.properties!.edition,
                    ordinal: selection.area.properties!.ordinal,
                  })
                }
              >
                <History />
                Suivre cet objet
              </button>
            )}
            {error ? (
              <div className="error">
                {error}
                <button
                  onClick={() => {
                    select(null);
                    setLayer("batiments");
                    setRange([0, 3]);
                    setRetry((v) => v + 1);
                  }}
                >
                  Réinitialiser
                </button>
              </div>
            ) : !meta ? (
              <div className="waiting">
                <LoaderCircle />
                Calcul des surfaces…
              </div>
            ) : (
              <>
                <section className="metrics">
                  <div className="row muted">
                    <span>
                      Variation nette{" "}
                      <button
                        title="Méthode"
                        onClick={() => setModal("Méthode de calcul")}
                      >
                        <Info />
                      </button>
                    </span>
                    <small>{selection ? "Sélection" : "Commune entière"}</small>
                  </div>
                  <div className="total">
                    {sign(delta)}
                    {number(Math.abs(delta), Math.abs(delta) < 10 ? 2 : 0)}{" "}
                    <span>m²</span>
                    {pct !== null && (
                      <em
                        className={
                          delta < 0 ? "negative" : delta > 0 ? "positive" : ""
                        }
                      >
                        {delta > 0 ? (
                          <ArrowUpRight />
                        ) : delta < 0 ? (
                          <ArrowDownRight />
                        ) : null}
                        {sign(pct)}
                        {number(Math.abs(pct), 2)} %
                      </em>
                    )}
                  </div>
                  <div className="distribution">
                    <i
                      style={{
                        width:
                          (100 * meta.gain_m2) /
                            (meta.gain_m2 + meta.loss_m2 || 1) +
                          "%",
                      }}
                    />
                    <i
                      style={{
                        width:
                          (100 * meta.loss_m2) /
                            (meta.gain_m2 + meta.loss_m2 || 1) +
                          "%",
                      }}
                    />
                  </div>
                  {(["gain", "loss"] as const).map((k, i) => (
                    <button
                      key={k}
                      className={"legend " + (show[k] ? "" : "off")}
                      aria-pressed={show[k]}
                      title="Afficher ou masquer sur la carte"
                      onClick={() => {
                        setShow({ ...show, [k]: !show[k] });
                        setFocus(null);
                        setMode("changes");
                      }}
                    >
                      <i className={k} />
                      {i ? "Pertes" : "Gains"}
                      <b>
                        {i ? "−" : "+"}
                        {number(
                          i ? meta.loss_m2 : meta.gain_m2,
                          selection ? 2 : 0,
                        )}{" "}
                        m²
                      </b>
                      {show[k] ? <Eye /> : <EyeOff />}
                    </button>
                  ))}
                  {meta.excluded_m2 > 0.01 && (
                    <p className="caption">
                      Gris · {number(meta.excluded_m2, 1)} m² hors couverture
                      commune
                    </p>
                  )}
                </section>
                <section className="bars">
                  <h2>
                    {layer === "batiments"
                      ? "Surface bâtie"
                      : "Surface parcellaire"}
                  </h2>
                  {[meta.before_m2, meta.after_m2].map((v, i) => (
                    <div key={i}>
                      <div className="row">
                        <span>{labels[range[i]]}</span>
                        <b>{number(v, selection ? 2 : 0)} m²</b>
                      </div>
                      <div className="bar">
                        <i
                          style={{
                            width:
                              (100 * v) /
                                Math.max(meta.before_m2, meta.after_m2, 1) +
                              "%",
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </section>
                <section className="explore">
                  <div className="row">
                    <h2>Changements</h2>
                    <span className="count">{number(changes.length)}</span>
                  </div>
                  {changes.length || focus ? (
                    <>
                      <div className="row changeNav">
                        <button onClick={() => step(-1)} title="Précédent">
                          <ChevronLeft />
                        </button>
                        <button onClick={() => step(1)}>
                          {focus ? (
                            <>
                              <i className={focus.properties.kind} />
                              {focus.properties.kind === "gain"
                                ? "Gain"
                                : focus.properties.kind === "loss"
                                  ? "Perte"
                                  : "Hors zone"}{" "}
                              · {number(focus.properties.area_m2, 1)} m²
                            </>
                          ) : (
                            <>Localiser sur la carte</>
                          )}
                        </button>
                        <button title="Suivant" onClick={() => step(1)}>
                          <ChevronRight />
                        </button>
                      </div>
                      {focus && (
                        <div className="row caption">
                          <span>
                            {changes.indexOf(focus) >= 0
                              ? changes.indexOf(focus) +
                                1 +
                                " / " +
                                changes.length
                              : ""}{" "}
                            · {dates[a].slice(0, 4)} → {dates[b].slice(0, 4)}
                          </span>
                          <button onClick={() => setFocus(null)}>Fermer</button>
                        </div>
                      )}
                    </>
                  ) : (
                    <p className="caption">
                      {data?.features.length
                        ? "Changements masqués"
                        : "Aucune différence de couverture."}
                    </p>
                  )}
                </section>
                <button
                  className="source"
                  onClick={() => setModal("Sources des données")}
                >
                  <Database />
                  Sources et méthode
                  <ChevronRight />
                </button>
              </>
            )}
          </div>
        </aside>
      </main>
      {phenomena && (
        <Phenomena
          initialView={phenomena}
          initial={city.code}
          plan={basemap !== "none"}
          token={token}
          area={selection?.area}
          close={() => setPhenomena(null)}
        />
      )}
      {catalog && (
        <Catalog
          plan={basemap !== "none"}
          area={selection?.area}
          layers={overlays}
          toggle={toggle}
          token={token}
          close={() => setCatalog(false)}
        />
      )}
      {anchor && (
        <ObjectHistory
          plan={basemap !== "none"}
          initial={anchor}
          token={token}
          close={() => setAnchor(null)}
        />
      )}
      {modal && (
        <div className="backdrop" onClick={() => setModal("")}>
          <section
            className="dialog"
            role="dialog"
            aria-modal="true"
            aria-label={modal}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row">
              <h2>{modal}</h2>
              <button title="Fermer" onClick={() => setModal("")}>
                <X />
              </button>
            </div>
            {modal === "Clé API" ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const k = String(new FormData(e.currentTarget).get("key"));
                  sessionStorage.setItem("orbit-key", k);
                  setToken(k);
                  setRetry((v) => v + 1);
                  setModal("");
                }}
              >
                <p>
                  Saisissez la clé configurée sur ce serveur. Elle reste dans
                  cet onglet.
                </p>
                <input type="password" name="key" required />
                <button className="primary">Se connecter</button>
              </form>
            ) : modal === "Explorer la carte" ? (
              <>
                <p>
                  Choisissez une commune puis déplacez les deux curseurs pour
                  comparer les millésimes.
                </p>
                <p>
                  Cliquez sur une zone hachurée pour inspecter un changement.
                  Pour sélectionner le bâtiment ou la parcelle d’origine,
                  affichez une seule date et cliquez sur son contour.
                </p>
                <p>
                  Dessinez une zone avec trois sommets minimum puis cliquez sur
                  Terminer. La sélection conserve son emprise quand les dates
                  changent.
                </p>
                <p>
                  Le fond IGN est actuel. Les contours cadastraux sont datés.
                </p>
                <button className="link" onClick={() => setModal("Clé API")}>
                  Configurer la clé API
                </button>
              </>
            ) : modal === "Erreur d’export" ? (
              <p>
                Le fichier n’a pas pu être téléchargé. Vérifiez la connexion au
                serveur.
              </p>
            ) : (
              <>
                <p>
                  Les surfaces sont mesurées en Lambert-93 sur la zone couverte
                  aux deux dates ({number(meta?.compared_m2 || 0)} m²). La
                  variation nette correspond aux gains moins les pertes.
                </p>
                <p>
                  Les hachures indiquent une différence de couverture
                  cadastrale. Les dates ne permettent pas de dater les travaux.
                  Le nombre de changements correspond à des polygones, pas à des
                  bâtiments.
                </p>
                <p>
                  En mode Parcelles, les divisions internes ne changent pas la
                  surface totale. La sélection d’un objet suit un périmètre
                  fixe.
                </p>
                <strong>DGFiP · Cadastre Etalab — Licence Ouverte 2.0</strong>
                {meta?.sources.map((s) => (
                  <a key={s.source_url} href={s.source_url}>
                    {s.edition} · {s.layer}
                    {s.repaired ? " · " + s.repaired + " réparations" : ""}
                    <ExternalLink />
                  </a>
                ))}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
