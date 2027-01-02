import { useEffect, useState } from "react";
import {
  ChartNoAxesCombined,
  Wheat,
  Globe2,
  Download,
  Earth,
  Grape,
  Grid2X2,
  Scan,
  Sprout,
} from "lucide-react";
import { crops, type Crop } from "./harvestData";
import { api } from "./worldData";
import {
  keyOf,
  tabs,
  type Offline,
  type Query,
  type Tab,
  type Study,
} from "./observatoryData";
import { ClimateShift } from "./ClimateShift";
import { EarthShift } from "./EarthShift";
import { International } from "./International";
import { globalCrops, type GlobalCrop } from "./internationalData";
import { SeasonYields } from "./SeasonYields";
import { Preharvest } from "./Preharvest";
import { LandPotential } from "./LandPotential";
import { ParcelChange } from "./ParcelChange";
import { CropRobustness } from "./CropRobustness";
import "./observatory.css";

const icons = {
  climat: Earth,
  territoires: Grid2X2,
  potentiel: Sprout,
  avant: Grape,
  rendements: Wheat,
  monde: Globe2,
  parcelles: Scan,
  fiabilite: ChartNoAxesCombined,
};
const paths = {
  rendements: "yields",
  monde: "international",
  parcelles: "parcels",
  fiabilite: "reliability",
};
const keys = Object.keys(tabs) as Tab[];

function DownloadReport({
  token,
  data,
  path,
  offline,
}: {
  token: string;
  data: Study;
  path: string;
  offline?: Offline;
}) {
  const [busy, wait] = useState(false);
  const [error, warn] = useState(false);
  const filename =
    "orbitrisk-" +
    path.replace("/", "-") +
    "-" +
    data.version.slice(0, 10) +
    ".zip";
  async function save() {
    wait(true);
    warn(false);
    try {
      const response = await fetch("/v2/observatory/" + path + "/export", {
        headers: { "X-API-Key": token },
      });
      if (
        !response.ok ||
        !response.headers.get("content-type")?.startsWith("application/zip")
      )
        throw Error();
      const a = document.createElement("a");
      const url = URL.createObjectURL(await response.blob());
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 15000);
    } catch {
      warn(true);
    } finally {
      wait(false);
    }
  }
  return offline ? (
    <a className="obDownload" href={offline.archives[path]} download={filename}>
      <Download /> Télécharger ZIP
    </a>
  ) : (
    <button className="obDownload" onClick={save} disabled={busy}>
      <Download />
      {error ? "Réessayer le ZIP" : busy ? "Préparation…" : "Télécharger ZIP"}
    </button>
  );
}

function StudyView({
  tab,
  token,
  offline,
  path,
  crop,
  query,
  update,
}: {
  tab: Tab;
  token: string;
  offline?: Offline;
  path: string;
  crop: Crop | GlobalCrop;
  query: Query;
  update: (args: Query) => void;
}) {
  const [data, store] = useState<Study | undefined>(offline?.reports[path]);
  const [error, warn] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (offline) return;
    const ctrl = new AbortController();
    warn("");
    api<Study>(token, path, ctrl.signal, {}, "observatory")
      .then((d) => {
        if (!ctrl.signal.aborted) store(d);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) warn(e.message);
      });
    return () => ctrl.abort();
  }, [path, token, attempt, offline]);
  if (error)
    return (
      <div className="obMessage" role="alert">
        {error}
        <button onClick={() => retry(attempt + 1)}>Réessayer</button>
      </div>
    );
  if (!data)
    return (
      <div className="obMessage" role="status">
        Lecture des données de l’observatoire…
      </div>
    );
  const controls =
    tab !== "fiabilite" && tab !== "parcelles" ? null : (
      <label>
        Culture {tab === "parcelles" ? "de référence · 2025" : ""}
        <select
          aria-label="Culture"
          value={crop}
          onChange={(e) =>
            update({
              crop: e.target.value,
              zone: "",
              parcel: "",
              panel: "retrospective",
            })
          }
        >
          {Object.entries(crops).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </select>
      </label>
    );
  const props = {
    query,
    update,
    controls,
    download: <DownloadReport {...{ data, path, token, offline }} />,
  };
  return "international_sha256" in data ? (
    <International data={data} {...props} />
  ) : "seasons_sha256" in data ? (
    <SeasonYields data={data} {...props} />
  ) : "issued_sha256" in data ? (
    <Preharvest data={data} {...props} />
  ) : "caps" in data ? (
    <LandPotential data={data} {...props} />
  ) : "grid" in data ? (
    <EarthShift data={data} {...props} />
  ) : "profiles" in data ? (
    <ClimateShift data={data} {...props} />
  ) : "panels" in data ? (
    <CropRobustness data={data} {...props} />
  ) : (
    <ParcelChange data={data} {...props} token={token} offline={offline} />
  );
}

export function Observatory({
  token,
  offline,
}: {
  token: string;
  offline?: Offline;
}) {
  const [original] = useState(() => location.href);
  const [initial] = useState(() =>
    Object.fromEntries(
      (offline
        ? new URLSearchParams(location.hash.slice(1))
        : new URL(original).searchParams
      ).entries(),
    ),
  );
  const [tab, open] = useState<Tab>(() =>
    keyOf(
      keys,
      initial.tab,
      offline?.reports["international/maize"]
        ? "monde"
        : offline?.reports["yields/wheat"]
          ? "rendements"
          : offline?.reports.preharvest
            ? "avant"
            : offline?.reports.land
              ? "potentiel"
              : offline?.reports.earth
                ? "territoires"
                : "climat",
    ),
  );
  const [selections, set] = useState<Record<Tab, Query>>(() => ({
    climat: {},
    territoires: {},
    potentiel: {},
    avant: {},
    rendements: {},
    monde: {},
    parcelles: {},
    fiabilite: {},
    [tab]: initial,
  }));
  const query = selections[tab];
  const crop =
    tab === "monde"
      ? keyOf(Object.keys(globalCrops) as GlobalCrop[], query.crop, "maize")
      : keyOf(
          Object.keys(crops) as Crop[],
          query.crop,
          tab === "parcelles" ? "wine" : "wheat",
        );
  const path =
    tab === "climat"
      ? "climate"
      : tab === "territoires"
        ? "earth"
        : tab === "potentiel"
          ? "land"
          : tab === "avant"
            ? "preharvest"
            : paths[tab] + "/" + crop;
  function update(values: Query) {
    set((prev) => ({ ...prev, [tab]: { ...prev[tab], ...values } }));
  }
  useEffect(() => {
    const url = new URL(original);
    url.search = "";
    const params = new URLSearchParams({ view: "observatoire", tab });
    for (const [k, v] of Object.entries(query))
      if (k !== "view" && k !== "tab" && v) params.set(k, v);
    if (tab in paths) params.set("crop", crop);
    if (offline) url.hash = params.toString();
    else url.search = params.toString();
    history.replaceState(history.state, "", url);
  }, [tab, crop, query, original, offline]);
  useEffect(
    () => () => history.replaceState(history.state, "", original),
    [original],
  );
  return (
    <section className="atWorkspace obRoot" aria-label="Observatoire agricole">
      <div className="obNav" role="group" aria-label="Études de l’observatoire">
        {keys.map((k) => {
          const Icon = icons[k];
          return (
            <button key={k} aria-pressed={tab === k} onClick={() => open(k)}>
              <Icon />
              {tabs[k]}
            </button>
          );
        })}
      </div>
      <div className="obScroll" key={path}>
        <StudyView {...{ tab, crop, path, query, update, token, offline }} />
      </div>
    </section>
  );
}
