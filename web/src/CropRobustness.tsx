import { number, place } from "./harvestData";
import {
  keyOf,
  lookup,
  sign,
  methods,
  statusLabels,
  type Props,
  type Reliability,
  type Method,
} from "./observatoryData";

const keys = Object.keys(methods) as Method[];
const pct = (v: number) => number(100 * v, 1) + " %";
const score = (v: number) => number(v, 5);
const gain = (v: number) => sign(v, 5);

export function CropRobustness({
  data,
  query,
  update,
  controls,
  download,
}: Props<Reliability>) {
  const dated = !!data.panels.dated && query.panel === "dated";
  const sample = dated ? data.panels.dated! : data.panels.retrospective;
  const { annual, models, years, exclusions } = sample;
  const method = keyOf(keys, query.model, dated ? "calibrated" : "boosting");
  const m = models[method];
  const row = lookup(
    annual,
    (a) => a.year,
    query.year,
    annual.find((a) => a.year === 2024),
  );
  const max = Math.max(0.001, ...annual.map((a) => Math.abs(a.gain[method])));
  const dimension = query.remove === "region" ? "region" : "year";
  const omitted = exclusions
    .filter((r) => r.dimension === dimension)
    .sort((a, b) => a.gain[method] - b.gain[method]);
  const label = (v: string | number) =>
    dimension === "year" ? String(v) : place("r" + v);

  return (
    <>
      <div className="obTools obAuditTools">
        {controls}
        {data.panels.dated && (
          <label>
            Échantillon
            <select
              value={dated ? "dated" : "retrospective"}
              onChange={(e) =>
                update({
                  panel: e.target.value,
                  year: "",
                  model: e.target.value === "dated" ? "calibrated" : "boosting",
                })
              }
            >
              <option value="retrospective">Départements · rétrospectif</option>
              <option value="dated">Vignes · Sentinel-2 daté</option>
            </select>
          </label>
        )}
        <label>
          Méthode étudiée
          <select
            value={method}
            onChange={(e) => update({ model: e.target.value })}
          >
            {keys.map((k) => (
              <option key={k} value={k}>
                {methods[k]}
              </option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid">
        <div className="obCol">
          <article>
            <header>
              <h3>Risque de baisse du rendement</h3>
              <span>
                {years[0]}–{years.at(-1)}
              </span>
            </header>
            <p>
              Au 1er juillet, risque d’une baisse d’au moins 10 % par rapport à
              la moyenne des cinq récoltes précédentes.{" "}
              {dated
                ? "Images de vigne et météo antérieures au test externe. Les éditions des masques restent incertaines."
                : "Étude rétrospective sur données départementales potentiellement révisées."}
            </p>
            <div className="obMetrics">
              <div>
                Cas vérifiés<strong>{sample.n}</strong>
              </div>
              <div>
                Baisses observées
                <strong>{pct(sample.positives / sample.n)}</strong>
              </div>
              <div>
                Risque moyen<strong>{pct(m.mean)}</strong>
              </div>
            </div>
            <table className="obMethods">
              <thead>
                <tr>
                  <th>Méthode</th>
                  <th>Brier ↓</th>
                  <th>Gain ↑</th>
                  <th>Années gagnées</th>
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => (
                  <tr key={k} data-active={k === method}>
                    <th>
                      <button
                        onClick={() => update({ model: k })}
                        aria-pressed={k === method}
                      >
                        {methods[k]}
                      </button>
                    </th>
                    <td>{score(models[k].brier)}</td>
                    <td>{k === "frequency" ? "Réf." : gain(models[k].gain)}</td>
                    <td>
                      {k === "frequency"
                        ? "—"
                        : models[k].wins + " / " + years.length}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              Le score de Brier mesure l’erreur des probabilités. Plus il est
              bas, mieux c’est. Un gain positif indique une erreur plus faible
              que la fréquence historique.
            </p>
            <details>
              <summary>Que fait la sélection sur le passé ?</summary>
              <p>
                On prend la méthode au score moyen le plus faible sur au moins
                deux campagnes nationales, jusqu’à deux ans avant l’année
                évaluée. Chaque campagne compte autant. Sans recul suffisant, la
                règle garde la fréquence. Les scores nationaux antérieurs
                peuvent inclure la région évaluée.
              </p>
              <p>
                Sur les {sample.n} cas vérifiés, la logistique recalibrée garde
                le signal local dans {sample.signal_n} cas, corrige seulement la
                fréquence dans {sample.calibrated_n - sample.signal_n} cas et
                reprend la fréquence historique dans{" "}
                {sample.n - sample.calibrated_n} cas.
              </p>
            </details>
          </article>
          <article>
            <header>
              <h3>Gain face à la fréquence par année</h3>
            </header>
            <div
              className="obTimeline obGains"
              role="group"
              aria-label="Gain par campagne"
            >
              {annual.map((a) => {
                const v = a.gain[method];
                return (
                  <button
                    key={a.year}
                    aria-pressed={a === row}
                    onClick={() => update({ year: String(a.year) })}
                  >
                    <b>{a.year}</b>
                    <span>
                      <i
                        style={{
                          height: (Math.abs(v) / max) * 50 + "%",
                          bottom: v >= 0 ? "50%" : "auto",
                          top: v < 0 ? "50%" : "auto",
                          background: v < 0 ? "#bd522f" : undefined,
                        }}
                      />
                    </span>
                    {sign(v, 3)}
                  </button>
                );
              })}
            </div>
            <p>
              <b>
                {row.year} · {row.positives} baisses sur {row.n} cas.
              </b>{" "}
              Risque moyen de {pct(row.mean[method])} pour{" "}
              {pct(row.positives / row.n)} de baisses constatées. La sélection
              sur le passé retient {methods[row.chosen]}
              {row.history.length > 1
                ? " d’après les campagnes " + row.history.join(", ")
                : " par manque de recul"}
              .
            </p>
          </article>
        </div>
        <div className="obCol">
          <article>
            <header>
              <h3>{methods[method]}</h3>
              <span className="obBadge" data-status={m.status}>
                {statusLabels[m.status]}
              </span>
            </header>
            <div className="obMetrics">
              <div>
                Gain de Brier<strong>{gain(m.gain)}</strong>
              </div>
              <div>
                Biais du risque<strong>{sign(100 * m.bias)} pt</strong>
              </div>
            </div>
            <p>
              {m.bias < 0
                ? "Le risque moyen est inférieur"
                : "Le risque moyen est supérieur ou égal"}{" "}
              à la fréquence des baisses observées.{" "}
              {dated ? "Le contrôle couvre seulement trois campagnes. " : ""}Une
              estimation constante de 50 % donne toujours un Brier de 0,25.
            </p>
            <table>
              <caption>Plage des gains selon le contrôle</caption>
              <thead>
                <tr>
                  <th>Contrôle</th>
                  <th>Bas</th>
                  <th>Haut</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th>Années rééchantillonnées</th>
                  <td>{gain(m.low)}</td>
                  <td>{gain(m.high)}</td>
                </tr>
                <tr>
                  <th>Sans une campagne</th>
                  <td>{gain(m.year_min)}</td>
                  <td>{gain(m.year_max)}</td>
                </tr>
                <tr>
                  <th>Sans une région</th>
                  <td>{gain(m.region_min)}</td>
                  <td>{gain(m.region_max)}</td>
                </tr>
              </tbody>
            </table>
            <details>
              <summary>Comment interpréter ces contrôles ?</summary>
              <p>
                Les {number(sample.resamples, 0)} tirages combinent{" "}
                {years.length} années entières avec remise, pour garder ensemble
                les départements touchés la même année. Les bornes du premier
                contrôle sont les 5ᵉ et 95ᵉ centiles de ces gains. Les deux
                autres lignes donnent les extrêmes obtenus par retrait, sans
                réentraînement.
              </p>
              <p>
                Le gain est maintenu si les trois bornes basses et le gain
                global sont positifs. Ces contrôles décrivent la sensibilité de
                l’échantillon. Ils ne garantissent pas la précision future et ne
                déclenchent aucune alerte.
              </p>
            </details>
          </article>
          <article>
            <header>
              <h3>Effet du retrait sur le gain</h3>
            </header>
            <label>
              Recalcul du bilan
              <select
                value={dimension}
                onChange={(e) => update({ remove: e.target.value })}
              >
                <option value="year">Retirer une campagne</option>
                <option value="region">Retirer une région</option>
              </select>
            </label>
            <p>
              Le gain le plus faible est de{" "}
              <b>{gain(omitted[0].gain[method])}</b> après retrait de{" "}
              {dimension === "year" ? "la campagne" : "la région"}{" "}
              {label(omitted[0].omitted)}.
            </p>
            <table>
              <thead>
                <tr>
                  <th>
                    {dimension === "year"
                      ? "Campagne retirée"
                      : "Région retirée"}
                  </th>
                  <th>Gain restant</th>
                </tr>
              </thead>
              <tbody>
                {omitted.map((o) => (
                  <tr key={o.omitted}>
                    <th>{label(o.omitted)}</th>
                    <td>{gain(o.gain[method])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </article>
        </div>
      </div>
    </>
  );
}
