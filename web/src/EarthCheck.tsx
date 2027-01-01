import { useState } from "react";
import { type Profile, sign } from "./observatoryData";
import { type Earth } from "./earthShiftData";
import { number } from "./harvestData";
import "./earthCheck.css";

type Check = {
  name: string;
  cell: number | null;
  coverage: number;
  scores: Record<Profile, { grid: number; detail: number }> | null;
};
export type Checks = { points: Check[]; regions: Check[] };

export function EarthCheck({
  data,
  profile,
  onSelect,
}: {
  data: Earth;
  profile: Profile;
  onSelect: (id: number) => void;
}) {
  const [local, setLocal] = useState(true);
  const all = local ? data.checks.regions : data.checks.points;
  if (!all.length) return null;
  const matches = all.flatMap((row) =>
    row.scores ? [row.scores[profile]] : [],
  );
  const source = local ? "TerraClimate" : "NASA POWER";
  const average = matches.length
    ? matches.reduce((s, p) => s + Math.abs(p.grid - p.detail), 0) /
      matches.length
    : null;
  return (
    <section className="earthCheck" aria-label="Comparaison des sources">
      <header>
        <h3>Le résultat dépend-il de l’échelle ?</h3>
        <select
          aria-label="Source de comparaison"
          value={local ? "regions" : "points"}
          onChange={(e) => setLocal(e.target.value === "regions")}
        >
          <option value="regions">4 territoires · TerraClimate</option>
          <option value="points">28 points · NASA POWER</option>
        </select>
      </header>
      <div>
        <div>
          <p>
            {data.profiles[profile].title} · évolution du score entre 1982–1991
            et 2016–2025. Les valeurs sont exprimées en points sur 100.
          </p>
          <p>
            <strong>
              {matches.length} sur {all.length}
            </strong>{" "}
            {local ? "territoires" : "points"} comparables
            {average != null
              ? " · écart absolu moyen de " + number(average, 2) + " pt"
              : ""}
            .
          </p>
          <p>
            {local
              ? "Chaque comparaison porte sur la même surface. On pondère les scores de l’Atlas et ceux de la grille mondiale par la surface commune. Le pourcentage indique la part du territoire retenue."
              : "Le point NASA POWER et la maille CRU de 2° qui le contient décrivent des surfaces différentes. Un point écarté par le filtre de stations reste sans comparaison."}
          </p>
          <p>
            Les écarts reflètent à la fois la source et la résolution. Ils ne
            mesurent pas une erreur de prévision. Choisir un nom pour afficher
            la maille{" "}
            {local
              ? "qui représente la plus grande surface commune."
              : "correspondante."}
          </p>
        </div>
        <div className="ecRows">
          <table>
            <thead>
              <tr>
                <th>{local ? "Territoire" : "Point"}</th>
                {local && <th>Part</th>}
                <th>CRU</th>
                <th>{source}</th>
              </tr>
            </thead>
            <tbody>
              {all.map((row) => (
                <tr key={row.name}>
                  <th scope="row">
                    {row.cell != null ? (
                      <button onClick={() => onSelect(row.cell!)}>
                        {row.name}
                      </button>
                    ) : (
                      row.name
                    )}
                  </th>
                  {local && <td>{number(row.coverage, 1)} %</td>}
                  <td>{sign(row.scores?.[profile].grid ?? null, 2)}</td>
                  <td>{sign(row.scores?.[profile].detail ?? null, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
