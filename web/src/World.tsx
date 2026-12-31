import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  LoaderCircle,
  MapPin,
  Plus,
  Satellite,
  X,
} from "lucide-react";
import { WorldPicker } from "./WorldPicker";
import { WorldResults } from "./WorldResults";
import {
  api,
  initial,
  months,
  type Study,
  type Job,
  type Report,
  type Dataset,
  type Summary,
} from "./worldData";
import "./world.css";

type Props = {
  token: string;
  current?: Report;
  remember: (r: Report) => void;
  close: () => void;
  compare: (r: Report, d: Dataset) => void;
};
const running = (job?: Job) =>
  job?.state === "running" || job?.state === "saving";
const years = Array.from({ length: 45 }, (_, i) => 1981 + i);

// A cell link only prepares a local form. Acquisition always needs an explicit click.
function fromAtlas(): Study | undefined {
  const search = new URLSearchParams(location.search);
  if (!search.get("lat") || !search.get("lon") || !search.get("year")) return;
  const [lat, lon, year] = ["lat", "lon", "year"].map((k) =>
    Number(search.get(k)),
  );
  if (
    ![lat, lon].every(Number.isFinite) ||
    Math.abs(lat) > 90 ||
    Math.abs(lon) > 180 ||
    !years.includes(year)
  )
    return;
  const site = {
    name: "Point de l’atlas",
    lat: +lat.toFixed(4),
    lon: +lon.toFixed(4),
  };
  return {
    sites: [site],
    start: Math.max(year >= 2018 ? 2018 : 1981, year - 4),
    end: year,
    month: year >= 2018 ? 7 : null,
  };
}

function Setup({
  study,
  set,
  launch,
  disabled,
}: {
  study: Study;
  set: (s: Study) => void;
  launch: () => void;
  disabled: boolean;
}) {
  const [name, rename] = useState("");
  const [lat, latitude] = useState("");
  const [lon, longitude] = useState("");
  const [error, warn] = useState("");
  const [example, resetMap] = useState(0);
  const points = study.sites;
  const pick = useCallback((lat: number, lon: number) => {
    latitude(String(lat));
    longitude(String(lon));
    warn("");
  }, []);
  function add() {
    const a = Number(lat),
      b = Number(lon);
    if (
      !lat ||
      !lon ||
      !Number.isFinite(a) ||
      !Number.isFinite(b) ||
      Math.abs(a) > 90 ||
      Math.abs(b) > 180
    ) {
      warn("Choisissez un point ou entrez des coordonnées valides.");
      return;
    }
    let number = 1;
    while (points.some((p) => p.name.toLowerCase() === "site " + number))
      number++;
    const site = {
      name: name.trim() || "Site " + number,
      lat: Number(a.toFixed(4)),
      lon: Number(b.toFixed(4)),
    };
    if (
      points.some(
        (p) =>
          p.name.toLowerCase() === site.name.toLowerCase() ||
          (p.lat === site.lat && p.lon === site.lon),
      )
    ) {
      warn("Ce nom ou ce point existe déjà.");
      return;
    }
    if (points.length >= 6) return;
    set({ ...study, sites: [...points, site] });
    warn("");
    latitude("");
    longitude("");
    rename("");
  }
  const mixed = study.month !== null;
  const pending = !!(lat || lon || name.trim());
  return (
    <div className="woSetup">
      <div>
        <h3>Choisir les sites</h3>
        <p>
          Clique sur la carte ou saisis les coordonnées. Le premier site complet
          servira de référence.
        </p>
        <div className="woPicker">
          <WorldPicker
            key={example}
            points={points}
            onPick={pick}
            marker={
              lat && lon
                ? {
                    name:
                      name.trim() ||
                      Number(lat).toFixed(4) + " · " + Number(lon).toFixed(4),
                    lat: Number(lat),
                    lon: Number(lon),
                  }
                : undefined
            }
          />
        </div>
        <form
          className="woCoordinates"
          onSubmit={(e) => {
            e.preventDefault();
            add();
          }}
        >
          <label>
            Nom du site
            <input
              placeholder="Mon site"
              value={name}
              onChange={(e) => rename(e.target.value)}
              maxLength={60}
            />
          </label>
          <label>
            Latitude
            <input
              placeholder="44,85"
              value={lat}
              onChange={(e) => latitude(e.target.value)}
              type="number"
              step="any"
              min={-90}
              max={90}
            />
          </label>
          <label>
            Longitude
            <input
              placeholder="−0,08"
              value={lon}
              onChange={(e) => longitude(e.target.value)}
              type="number"
              step="any"
              min={-180}
              max={180}
            />
          </label>
          <button disabled={points.length >= 6}>
            <Plus />
            Ajouter
          </button>
        </form>
        {pending && (
          <div className="woRow">
            <small>
              {points.length >= 6
                ? "Maximum de six sites atteint."
                : "Ajoute le point avant de lancer le calcul."}
            </small>
            <button
              onClick={() => {
                rename("");
                latitude("");
                longitude("");
                warn("");
              }}
            >
              Effacer la saisie
            </button>
          </div>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="woRow woSelection">
          <strong>Sites choisis · {points.length}/6</strong>
          <button
            disabled={!points.length}
            onClick={() => set({ ...study, sites: [] })}
          >
            Vider la liste
          </button>
          <button
            onClick={() => {
              set(initial);
              resetMap((n) => n + 1);
              rename("");
              latitude("");
              longitude("");
              warn("");
            }}
          >
            Exemple
          </button>
        </div>
        <div className="woTags">
          {points.map((p, i) => (
            <div key={p.name}>
              <MapPin />
              <div>
                <b>{p.name}</b>
                <small>
                  {p.lat}, {p.lon}
                </small>
              </div>
              <button
                aria-label={"Retirer " + p.name}
                onClick={() =>
                  set({ ...study, sites: points.filter((_, idx) => i !== idx) })
                }
              >
                <X />
              </button>
            </div>
          ))}
        </div>
      </div>
      <div className="woParameters">
        <h3>Observations</h3>
        <label>
          Sources
          <select
            value={mixed ? "both" : "annual"}
            onChange={(e) =>
              set({
                ...study,
                month: e.target.value === "both" ? 7 : null,
                end:
                  e.target.value === "both"
                    ? Math.max(2018, study.end)
                    : study.end,
              })
            }
          >
            <option value="both">Satellite + météo</option>
            <option value="annual">Météo annuelle seule</option>
          </select>
        </label>
        <div className="woYears">
          <label>
            Première année
            <select
              value={study.start}
              onChange={(e) => {
                const start = Number(e.target.value);
                set({ ...study, start, end: Math.max(start, study.end) });
              }}
            >
              {years.map((y) => (
                <option key={y}>{y}</option>
              ))}
            </select>
          </label>
          <label>
            Dernière année
            <select
              value={study.end}
              onChange={(e) => {
                const end = Number(e.target.value);
                set({ ...study, end, start: Math.min(end, study.start) });
              }}
            >
              {years
                .filter((y) => !mixed || y >= 2018)
                .map((y) => (
                  <option key={y}>{y}</option>
                ))}
            </select>
          </label>
        </div>
        {mixed && (
          <label>
            Mois observé chaque année
            <select
              value={study.month ?? 7}
              onChange={(e) => set({ ...study, month: Number(e.target.value) })}
            >
              {months.slice(1).map((m, i) => (
                <option key={m} value={i + 1}>
                  {m}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="woNotes">
          {mixed && (
            <>
              <b>Sentinel-2 · 2018–2025</b>
              <p>
                Une scène par mois choisi et par an, sur 1,28 km de côté.
                Indices de végétation et d’humidité calculés à 20 m.
              </p>
              {study.start < 2018 && (
                <p>Avant 2018, seule la météo sera disponible.</p>
              )}
              {points.some((s) => s.lat < -80 || s.lat > 84) && (
                <p role="status">
                  Au-delà de 80° S ou 84° N, seule la météo sera recherchée.
                </p>
              )}
            </>
          )}
          <b>NASA POWER · 1981–2025</b>
          <p>
            Température, précipitations, chaleur et saturation du sol sur une
            maille de 0,5° × 0,625°.
          </p>
        </div>
        <button
          className="woPrimary woRun"
          disabled={disabled || pending || !points.length}
          onClick={launch}
        >
          Lancer l’analyse <ArrowRight />
        </button>
        <small>
          Les fournisseurs reçoivent les coordonnées demandées. Les résultats
          restent sur cet ordinateur. Le premier chargement peut prendre
          plusieurs minutes.
        </small>
      </div>
    </div>
  );
}

export function World({ token, current, remember, close, compare }: Props) {
  const [report, display] = useState(current);
  const [study, set] = useState<Study>(
    () => current?.query ?? fromAtlas() ?? initial,
  );
  const [history, archive] = useState<Summary[]>([]);
  const [job, update] = useState<Job>();
  const [busy, wait] = useState(true);
  const [error, fail] = useState("");
  const controller = useRef(new AbortController());
  const polling = useRef<number | undefined>(undefined);
  const loaded = useRef(!!current || !!fromAtlas());
  const request = useCallback(
    <T,>(path: string, init?: RequestInit) =>
      api<T>(token, path, controller.current.signal, init),
    [token],
  );
  function showError(e: unknown) {
    if (e instanceof Error && e.name === "AbortError") return;
    fail(e instanceof Error ? e.message : "Erreur de chargement.");
    wait(false);
  }
  const open = useCallback(
    async (id: string) => {
      wait(true);
      fail("");
      const data = await request<Report>("reports/" + id);
      display(data);
      remember(data);
      set(data.query);
      wait(false);
    },
    [request, remember],
  );
  const poll = useCallback(
    async function check(resume = false) {
      window.clearTimeout(polling.current);
      try {
        const state = await request<Job>("job");
        update(state);
        if (running(state)) {
          wait(false);
          polling.current = window.setTimeout(() => check(), 2400);
          return;
        }
        const items = await request<Summary[]>("reports");
        archive(items);
        const id = resume
          ? !loaded.current
            ? items[0]?.id
            : undefined
          : state.report;
        if (id) await open(id);
        else wait(false);
      } catch (e) {
        showError(e);
      }
    },
    [open, request],
  );
  useEffect(() => {
    const c = new AbortController();
    controller.current = c;
    void poll(true);
    return () => {
      c.abort();
      window.clearTimeout(polling.current);
    };
  }, [poll]);
  async function launch() {
    fail("");
    wait(true);
    try {
      const j = await request<Job>("job", {
        method: "POST",
        body: JSON.stringify(study),
      });
      update(j);
      await poll();
    } catch (e) {
      showError(e);
    }
  }
  const locked = busy || running(job);
  return (
    <div className="woWorkspace">
      <div className="woHead">
        <button onClick={close}>
          <ArrowLeft />
          Classement
        </button>
        <h3>
          <Satellite />
          Satellite et météo
        </h3>
        <select
          aria-label="Historique mondial"
          disabled={locked || !history.length}
          value={report?.id ?? ""}
          onChange={(e) => void open(e.target.value).catch(showError)}
        >
          <option value="" disabled>
            Historique local · {history.length}
          </option>
          {history.map((h) => (
            <option value={h.id} key={h.id}>
              {months[h.query.month ?? 0]} {h.query.start}–{h.query.end} ·{" "}
              {h.query.sites.map((s) => s.name).join(" / ")}
            </option>
          ))}
        </select>
        {report && (
          <button
            disabled={locked}
            onClick={() => {
              display(undefined);
              update(undefined);
              fail("");
            }}
          >
            Modifier les sites
          </button>
        )}
      </div>
      {error && (
        <div className="anError" role="alert">
          {error}{" "}
          {running(job) && (
            <button
              onClick={() => {
                fail("");
                void poll();
              }}
            >
              Reprendre le suivi
            </button>
          )}
        </div>
      )}
      {running(job) && job ? (
        <div className="woBusy" role="status">
          <LoaderCircle />
          <h3>{job.detail}</h3>
          <progress max={job.total} value={Math.max(0, job.step - 1)} />
          <p>
            Étape {job.step} sur {job.total} · Tu peux revenir dans cet onglet
            pendant le calcul.
          </p>
          <button
            disabled={job.stopping || job.state === "saving"}
            onClick={async () => {
              try {
                update(
                  await request<Job>("job/" + job.id, { method: "DELETE" }),
                );
              } catch (e) {
                showError(e);
              }
            }}
          >
            Arrêter
          </button>
        </div>
      ) : busy ? (
        <p role="status">Ouverture des observations…</p>
      ) : (
        <div className="woScroll">
          {(job?.state === "error" || job?.state === "cancelled") && (
            <p role="status">{job.detail}</p>
          )}
          {report ? (
            <WorldResults key={report.id} report={report} compare={compare} />
          ) : (
            <Setup study={study} set={set} launch={launch} disabled={locked} />
          )}
        </div>
      )}
    </div>
  );
}
