import { ChartNoAxesCombined } from "lucide-react";
import { number } from "./harvestData";
import { methods, type Land, type Method } from "./landData";
import { keyOf, sign, type Props, type Profile } from "./observatoryData";

const keys = Object.keys(methods) as Method[];

export function LandReplay({
  data,
  profile,
  query,
  update,
}: Pick<Props<Land>, "data" | "query" | "update"> & { profile: Profile }) {
  const { unit, backtest, crop } = data.results[profile];
  const { summary, annual, rows } = backtest;
  const season = annual.find((r) => String(r.year) === query.campaign);
  const score = season ?? summary;
  const names = new Map(
    rows
      .filter((r) => !season || r.year === season.year)
      .map((r) => [r.code, r.name]),
  );
  const codes = [...names.keys()].sort();
  const code = keyOf(
    codes,
    query.department,
    codes.includes("33") ? "33" : codes[0],
  );
  const local = rows.filter((r) => r.code === code);
  const method = keyOf(keys, query.method, "water");
  const best = Math.min(...keys.map((k) => score[k]));
  const record = local.find((r) => r.year === season?.year) ?? local.at(-1)!;
  return (
    <>
      <article>
        <header>
          <h3>
            <ChartNoAxesCombined />
            Écart aux récoltes françaises
          </h3>
          <span>
            {data.profiles[profile].title} · {unit}
          </span>
        </header>
        <label>
          Campagne testée
          <select
            aria-label="Campagne testée"
            value={season?.year ?? "all"}
            onChange={(e) => update({ campaign: e.target.value })}
          >
            <option value="all">Ensemble · 2020–2025</option>
            {annual.map((r) => (
              <option key={r.year}>{r.year}</option>
            ))}
          </select>
        </label>
        <p>
          {number(score.n)} observations · {score.departments} départements.
          Plus l’erreur absolue moyenne est faible, plus le modèle est proche
          des rendements observés.
        </p>
        <table className="obMethods" aria-label="Erreurs de rendement">
          <thead>
            <tr>
              <th>Modèle</th>
              <th>Erreur ({unit})</th>
              <th>Gain</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((k) => {
              const gain = (100 * (score.baseline - score[k])) / score.baseline;
              return (
                <tr key={k} data-active={k === method}>
                  <th>
                    <button
                      aria-pressed={k === method}
                      onClick={() => update({ method: k })}
                    >
                      {methods[k]}
                    </button>
                  </th>
                  <td>
                    {score[k] === best ? (
                      <strong>{number(score[k], 3)}</strong>
                    ) : (
                      number(score[k], 3)
                    )}
                  </td>
                  <td
                    data-status={
                      gain > 0 ? "rise" : gain < 0 ? "drop" : undefined
                    }
                  >
                    {k === "baseline" ? "—" : sign(gain, 2) + " %"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <p>
          Le gain mesure la réduction d’erreur par rapport à la moyenne des cinq
          années précédentes. Sélectionnez un modèle pour voir ses résultats par
          département.
        </p>
        <p className="obNote">
          Test rétrospectif. La pluie annuelle peut inclure des mois après la
          récolte.{" "}
          {crop === "wine"
            ? "Les rendements regroupent tous les vins, sans distinction de cépage."
            : ""}
        </p>
      </article>
      <article>
        <header>
          <h3>Campagne par campagne</h3>
          <span>{methods[method]}</span>
        </header>
        <label>
          Département de récolte
          <select
            aria-label="Département de récolte"
            value={code}
            onChange={(e) => update({ department: e.target.value })}
          >
            {codes.map((k) => (
              <option value={k} key={k}>
                {k} · {names.get(k)}
              </option>
            ))}
          </select>
        </label>
        <table aria-label="Rendements du département">
          <caption>
            Rendements en {unit} · {number(record.coverage, 1)} % du territoire
            couvert
          </caption>
          <thead>
            <tr>
              <th>Année</th>
              <th>Observé</th>
              <th>Moy. 5 ans</th>
              <th>Modèle</th>
              <th>Écart¹</th>
            </tr>
          </thead>
          <tbody>
            {local.map((r) => (
              <tr data-active={r.year === season?.year} key={r.year}>
                <th>{r.year}</th>
                <td>
                  <strong>{number(r.actual)}</strong>
                </td>
                <td>{number(r.baseline)}</td>
                <td>{number(r[method])}</td>
                <td>{sign(r[method] - r.actual, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          ¹ Estimation moins rendement observé. En {record.year}, le score
          climatique atteint {number(record.score, 1)}/100 et le déficit
          saisonnier {number(record.gap, 0)} mm sur la zone couverte.
        </p>
        <details>
          <summary>Comment les résultats sont-ils calculés ?</summary>
          <p>
            Chaque campagne est testée après apprentissage sur les seules
            campagnes précédentes depuis 2015. Les modèles estiment l’écart à la
            moyenne des cinq années précédentes. Ils ajoutent au score
            climatique le déficit en eau, puis leurs interactions avec le sol et
            la pente.
          </p>
          <p>
            Les pixels sont pondérés par leur surface dans le département,
            toutes occupations confondues. Il faut au moins 70 % de couverture
            et cinq années de rendements antérieurs. Le plafond de la carte ne
            change pas ces tests. Sources des rendements ·{" "}
            {crop === "wine" ? "DGDDI" : "Agreste"}.
          </p>
        </details>
      </article>
    </>
  );
}
