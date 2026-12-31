import { completeSite } from "./siteData";
import { useCallback, useEffect, useRef, useState } from "react";
import { Globe2, LoaderCircle, Mountain, Plus, Undo2 } from "lucide-react";
import { api, type Job } from "./worldData";
import { AtlasSetup } from "./AtlasSetup";
import { AtlasResults } from "./AtlasResults";
import type { Area } from "./data";
import type { Study, Summary, Report } from "./atlasData";
import "./atlas.css";

export function Atlas({ token, initial }: { token: string; initial?: Area }) {
  const [history, list] = useState<Summary[]>([]);
  const [id, identify] = useState("");
  const [report, display] = useState<Report>();
  const [previous, remember] = useState<Study>();
  const [busy, wait] = useState(true);
  const [job, update] = useState<Job>();
  const [error, warn] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const ctrl = useRef(new AbortController());
  const request = useCallback(
    <T,>(path: string, init?: RequestInit) =>
      api<T>(token, path, ctrl.current.signal, init, "atlas"),
    [token],
  );
  function fail(e: unknown) {
    if (e instanceof Error && e.name === "AbortError") return;
    warn(e instanceof Error ? e.message : "Erreur de lecture.");
    wait(false);
  }
  const open = useCallback(
    async (key: string) => {
      wait(true);
      warn("");
      const data = await request<Report>("reports/" + key);
      remember(data.query);
      identify(key);
      display(data);
      update(undefined);
      wait(false);
    },
    [request],
  );
  const poll = useCallback(
    async function check(resume = false) {
      window.clearTimeout(timer.current);
      try {
        const state = await request<Job>("job");
        if (state.state === "running" || state.state === "saving") {
          update(state);
          wait(false);
          timer.current = window.setTimeout(() => void check(), 2500);
          return;
        }
        update(undefined);
        const items = await request<Summary[]>("reports");
        list(items);
        const selected = new URLSearchParams(location.search).get("report");
        const key = resume
          ? (items.find((r) => r.id === selected) ?? items[0])?.id
          : state.report;
        if (key) await open(key);
        else {
          if (state.state === "error" || state.state === "cancelled")
            warn(state.detail);
          wait(false);
        }
      } catch (e) {
        fail(e);
      }
    },
    [open, request],
  );
  useEffect(() => {
    const c = new AbortController();
    ctrl.current = c;
    void poll(true);
    return () => {
      c.abort();
      window.clearTimeout(timer.current);
    };
  }, [poll]);
  async function launch(study: Study) {
    warn("");
    wait(true);
    remember(study);
    try {
      update(
        await request<Job>("job", {
          method: "POST",
          body: JSON.stringify(study),
        }),
      );
      await poll();
    } catch (e) {
      fail(e);
    }
  }
  return (
    <div className="atWorkspace">
      <div className="atBar">
        <h3>
          <Globe2 />
          Atlas agricole
        </h3>
        <select
          aria-label="Historique régional"
          value={report ? id : ""}
          disabled={!!job || busy || !history.length}
          onChange={(e) => void open(e.target.value).catch(fail)}
        >
          <option value="" disabled>
            Historique local · {history.length}
          </option>
          {history.map((h) => (
            <option key={h.id} value={h.id}>
              {h.name} · {h.site ? "Enrichie" : "Standard"} · {h.start}–{h.end}{" "}
              · {h.count.toLocaleString("fr-FR")} mailles
              {h.land ? " · Satellite" : ""}
            </option>
          ))}
        </select>
        {report && !completeSite(report) && !job && (
          <button
            disabled={busy}
            title="Créer une nouvelle version sur la même grille et la même période, avec les données de sol, de relief et de rayonnement solaire. Le rapport d’origine sera conservé."
            onClick={() => void launch({ ...report.query, site: true })}
          >
            <Mountain />
            {report.query.site
              ? "Réessayer l’enrichissement"
              : "Ajouter sol et relief"}
          </button>
        )}
        {report ? (
          <button
            className="atPrimary"
            disabled={busy || !!job}
            onClick={() => {
              display(undefined);
              warn("");
            }}
          >
            <Plus />
            Nouvelle étude
          </button>
        ) : (
          !job &&
          id && (
            <button disabled={busy} onClick={() => void open(id).catch(fail)}>
              <Undo2 />
              Résultats
            </button>
          )
        )}
      </div>
      {error && (
        <div role="alert" className="anError">
          {error}{" "}
          {job && (
            <button
              onClick={() => {
                warn("");
                void poll();
              }}
            >
              Reprendre le suivi
            </button>
          )}
        </div>
      )}
      {job ? (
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
                fail(e);
              }
            }}
          >
            Arrêter
          </button>
        </div>
      ) : busy ? (
        <p role="status">Ouverture de l’atlas…</p>
      ) : report ? (
        <AtlasResults report={report} key={id} />
      ) : (
        <div className="atScroll">
          <AtlasSetup
            initial={initial}
            previous={previous}
            launch={launch}
            disabled={busy}
          />
        </div>
      )}
    </div>
  );
}
