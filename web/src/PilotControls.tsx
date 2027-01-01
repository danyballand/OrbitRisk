import { type ReactNode, useEffect, useState } from "react";
import { ArrowUpRight, Download } from "lucide-react";
import { type Crop, crops, place, number, percent } from "./harvestData";
import type { Selection } from "./trainingData";
import { archive, pilotImage, type Site } from "./cropSceneData";
import "./cropScenes.css";

const parcelCrops: Record<Crop, string> = {
  ...crops,
  wine: "Vigne",
  maize: "Maïs (grain et ensilage)",
  potato: "Pomme de terre",
};

export type PilotProps = Selection & {
  token: string;
  crop: Crop;
  changeCrop: (crop: Crop) => void;
};

type Location = Pick<Site, "department" | "name">;

export function PilotControls({
  token,
  changeCrop,
  select,
  choose,
  view,
  data,
  choices,
  site,
  sites,
  code,
  years,
  year,
  children,
}: Pick<PilotProps, "token" | "changeCrop" | "select" | "choose" | "code"> & {
  view:
    "parcelles" | "saison" | "cultures" | "adate" | "printemps" | "comparateur";
  data: { crop: Crop; version: string };
  choices: Crop[];
  site: Location;
  sites: Location[];
  year: number;
  years: number[];
  children?: ReactNode;
}) {
  const [busy, downloading] = useState(false);
  const [error, warn] = useState("");
  const dated = view === "adate" || view === "printemps";
  const labels = dated || view === "comparateur" ? crops : parcelCrops;
  async function save() {
    warn("");
    downloading(true);
    try {
      await archive(token, data, view);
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
          {dated ? "Récolte à vérifier" : "Culture"}
          <select
            aria-label="Culture"
            value={data.crop}
            onChange={(e) => changeCrop(e.target.value as Crop)}
          >
            {choices.map((c) => (
              <option key={c} value={c}>
                {labels[c]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {view === "comparateur"
            ? "Département"
            : dated
              ? "Département · site central"
              : "Département · zone pilote"}
          <select
            aria-label="Département étudié"
            value={site.department}
            onChange={(e) => select(e.target.value)}
          >
            {sites.map((s) => (
              <option key={s.department} value={s.department}>
                {s.department} · {place(s.department)}
                {s.name !== place(s.department) && " · " + s.name}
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
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </label>
        {children}
        <button
          className="atPrimary"
          onClick={save}
          disabled={busy}
          title={
            view !== "parcelles"
              ? "Séries et résultats pour cette culture"
              : "Toutes les zones de cette culture · GeoTIFF, CSV et sources"
          }
        >
          <Download />
          {busy ? "Préparation…" : "Télécharger ZIP"}
        </button>
      </div>
      {site.department !== code && (
        <p className="csNotice">
          Aucun site pilote pour cette culture dans le département {code}. La
          zone affichée est {site.name} ({site.department}).
        </p>
      )}
      {error && (
        <p className="csNotice" role="alert">
          {error}
        </p>
      )}
    </>
  );
}

export function PilotImage({
  token,
  path,
  alt,
}: {
  token: string;
  path: string;
  alt: string;
}) {
  const [url, setUrl] = useState("");
  const [error, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let src = "";
    setUrl("");
    fail(false);
    pilotImage(token, path, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        src = URL.createObjectURL(blob);
        setUrl(src);
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      });
    return () => {
      controller.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [token, path, attempt]);
  if (error)
    return (
      <div role="alert">
        Image indisponible.{" "}
        <button onClick={() => retry(attempt + 1)}>Réessayer</button>
      </div>
    );
  if (!url) return <span role="status">Chargement de l’image…</span>;
  return <img alt={alt} src={url} onError={() => fail(true)} />;
}

export function PilotLegend({
  index,
  colors,
}: {
  index: "ndvi" | "ndmi";
  colors: { value: number; color: string }[];
}) {
  const low = colors[0]?.value;
  const high = colors.at(-1)?.value;
  const stops = colors.map(
    (s) =>
      s.color +
      " " +
      (100 * (s.value - low)) / ((high ?? low) - low || 1) +
      "%",
  );
  return (
    <div className="csLegend">
      <b>{index.toUpperCase()}</b>
      {colors.length > 1 && (
        <>
          <span>{number(low)}</span>
          <i
            style={{
              background: "linear-gradient(90deg, " + stops.join(",") + ")",
            }}
          />
          <span>{number(high ?? null)}</span>
        </>
      )}
      <span className="csInvalid">Invalide</span>
    </div>
  );
}

type Harvest = {
  year: number;
  actual: 0 | 1 | null;
  change_pct: number | null;
};

export function PilotOutcome({
  children,
  season,
  site,
  crop,
  choose,
}: {
  children?: ReactNode;
  season: Harvest;
  site: { code: string; seasons: Harvest[] };
  crop: Crop;
  choose: (year: number) => void;
}) {
  const { year, actual, change_pct } = season;
  const href =
    "?" +
    new URLSearchParams({
      view: "recoltes",
      crop,
      year: String(year),
      zone: site.code,
    });
  return (
    <section className="dtOutcome">
      <div className="atLine">
        <h3>Après la récolte</h3>
        <a href={href}>
          Récoltes <ArrowUpRight />
        </a>
      </div>
      <div className="dtObserved" data-drop={actual === 1}>
        <div>
          <b>
            {crops[crop]} · {year}
          </b>
          <span>
            {actual == null
              ? "Récolte non vérifiable"
              : actual === 1
                ? "Baisse d’au moins 10 %"
                : "Pas de baisse de 10 % ou plus"}
          </span>
        </div>
        <strong>{percent(change_pct)}</strong>
      </div>
      <p>
        Rendement départemental comparé à la moyenne des cinq récoltes
        précédentes.
      </p>
      <div
        className="dtYears"
        role="group"
        aria-label="Écart de rendement par campagne"
      >
        {site.seasons.map((s) => (
          <button
            key={s.year}
            onClick={() => choose(s.year)}
            aria-pressed={year === s.year}
            data-drop={s.actual === 1}
          >
            {s.year}
            <b>{percent(s.change_pct)}</b>
          </button>
        ))}
      </div>
      {children}
    </section>
  );
}
