import { useState } from "react";
import { Download } from "lucide-react";
import { number } from "./data";
const choices = {
  visible: "Bassin visible",
  covered: "Bassin couvert",
  partial: "Partiellement visible",
  absent: "Pas de bassin",
  unsure: "Indéterminé",
};
type Label = keyof typeof choices;
type Pair = [Label | null, Label | null];
type Notes = Record<string, Pair>;
export type Check = {
  model_id: string;
  threshold: number;
  scores: Record<string, [number, number]>;
};
type Props = {
  survey: string;
  code: string;
  track: string;
  years: number[];
  model?: Check;
};
export function PoolReviews({ survey, code, track, years, model }: Props) {
  const storage = "orbitrisk:labels:v1:" + survey;
  const [warning, setWarning] = useState(false);
  const [notes, setNotes] = useState<Notes>(() => {
    try {
      return JSON.parse(localStorage.getItem(storage) ?? "{}") ?? {};
    } catch {
      return {};
    }
  });
  const [reveal, setReveal] = useState(false);
  const pair = notes[track] ?? [null, null];
  function annotate(side: number, value: string) {
    const update: Pair = [...pair];
    update[side] = value ? (value as Label) : null;
    const next = { ...notes, [track]: update };
    if (!update.some(Boolean)) delete next[track];
    setNotes(next);
    try {
      localStorage.setItem(storage, JSON.stringify(next));
      setWarning(false);
    } catch {
      setWarning(true);
    }
  }
  function download() {
    const data = {
      schema: "orbitrisk.review.v1",
      target: "pool",
      sha256: survey,
      labels: notes,
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    a.download = "annotations-" + code + "-" + survey.slice(0, 8) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  const scores = model?.scores[track];
  const count = Object.values(notes).flat().filter(Boolean).length;
  return (
    <div className="poolReviews">
      <b>Que vois-tu au centre de chaque photo ?</b>
      <div className="poolLabels">
        {years.map((year, i) => (
          <label key={year}>
            {year}
            <select
              aria-label={"Annotation " + year}
              value={pair[i] ?? ""}
              onChange={(e) => annotate(i, e.target.value)}
            >
              <option value="">À annoter</option>
              {Object.entries(choices).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
            {reveal && scores && model && (
              <small>
                {scores[i] >= model.threshold
                  ? "Présence suggérée"
                  : "Présence non confirmée"}{" "}
                · {number(scores[i], 2)}
              </small>
            )}
          </label>
        ))}
      </div>
      <div className="surveyBar">
        {model && scores && (
          <button aria-pressed={reveal} onClick={() => setReveal(!reveal)}>
            {reveal ? "Masquer" : "Afficher"} le second avis IA
          </button>
        )}
        <button disabled={!count} onClick={download}>
          <Download />
          Annotations ({count}) · JSON
        </button>
      </div>
      {reveal && model && (
        <small>
          Seuil {number(model.threshold, 2)} · Score expérimental, modèle{" "}
          {model.model_id.slice(0, 8)}. Les comptages restent inchangés.
        </small>
      )}
      <small>
        {warning
          ? "Stockage indisponible. Exportez avant de quitter."
          : "Avis enregistrés dans ce navigateur pour cette analyse. Exportez-les pour le réentraînement."}
      </small>
    </div>
  );
}
