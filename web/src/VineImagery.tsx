import { Satellite } from "lucide-react";
import { PilotImage, PilotLegend } from "./PilotControls";
import type { Index } from "./fieldsData";
import { number } from "./harvestData";
import { months } from "./trainingData";
import type { Report, Sentinel } from "./wineFusionData";
import { dateLabel } from "./worldData";

export function VineImagery({
  token,
  name,
  year,
  month,
  path,
  sentinel,
  legends,
  index,
  setIndex,
}: {
  token: string;
  name: string;
  year: number;
  month: number;
  path: string;
  sentinel: Sentinel;
  legends: Report["legends"];
  index: Index;
  setIndex: (i: Index) => void;
}) {
  const { x, preview, dates, windows, mask_year } = sentinel;
  return (
    <section className="fuImagery">
      <div className="wrHeading">
        <h3>
          <Satellite /> Vignes · Sentinel-2
        </h3>
        <div className="atSwitch" role="group" aria-label="Indice satellite">
          {(["ndvi", "ndmi"] as const).map((i) => (
            <button
              key={i}
              aria-pressed={index === i}
              onClick={() => setIndex(i)}
            >
              {i.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
      <div className="fuShot">
        <div className="fdImage">
          <PilotImage
            key={path}
            token={token}
            path={path}
            alt={
              index.toUpperCase() +
              " des vignes · " +
              name +
              " · " +
              dateLabel(preview.date)
            }
          />
        </div>
        <div>
          <b>
            {months[month - 1]} {year} · {windows}{" "}
            {windows > 1 ? "carrés" : "carré"} · {dates.length}{" "}
            {dates.length > 1 ? "dates" : "date"}
          </b>
          <p>
            Végétation (NDVI) <b>{number(x.s2_ndvi, 3)}</b>
            <br />
            Humidité du couvert (NDMI) <b>{number(x.s2_ndmi, 3)}</b>
          </p>
          <p>
            Extrait du {dateLabel(preview.date)} · {preview.valid_pixels}{" "}
            cellules de vigne exploitables ({number(preview.coverage_pct, 1)}{" "}
            %). {index.toUpperCase()} de cet extrait{" "}
            <b>{number(preview[index], 3)}</b>.
          </p>
        </div>
      </div>
      <PilotLegend index={index} colors={legends[index]} />
      <details>
        <summary>Images et dates de publication</summary>
        <p>
          Prises du mois · {dates.map(dateLabel).join(", ")}. Dernière édition
          retenue le {dateLabel(sentinel.available)}. L’extrait montre un carré
          de 2,56 km de côté. Le NDMI renseigne sur le couvert végétal. Il ne
          mesure pas directement l’eau du sol.
        </p>
        <p>
          Masque des vignes déclarées en {mask_year}. Sa date exacte de
          publication n’est pas garantie. Les carrés observés ne représentent
          qu’une partie du vignoble.
        </p>
        <p>
          Scène {preview.scene_id} · édition du {dateLabel(preview.available)}.
        </p>
      </details>
    </section>
  );
}
