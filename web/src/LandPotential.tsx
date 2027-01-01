import { useMemo, useState } from "react";
import { Droplets, Satellite, Sprout } from "lucide-react";
import { WorldGrid } from "./EarthShift";
import { coordinates, fit, indexCells, world } from "./earthShiftData";
import { number } from "./harvestData";
import {
  climateProfiles,
  keyOf,
  lookup,
  sign,
  type Props,
} from "./observatoryData";
import {
  layers,
  meanGap,
  paint,
  percent,
  period,
  type Land,
  type Layer,
} from "./landData";
import { LandReplay } from "./LandReplay";
import "./land.css";

function WaterHistory({
  years,
  gaps,
  cap,
  end,
}: {
  years: number[];
  gaps: number[];
  cap: number;
  end: number;
}) {
  const max = Math.ceil(Math.max(cap, ...gaps) / 100) * 100;
  const y = (n: number) => 114 - (104 * n) / max;
  const dx = 402 / gaps.length;
  return (
    <svg
      className="obLines lpWater"
      viewBox="0 0 450 140"
      role="img"
      aria-label="Déficit saisonnier par année en millimètres"
    >
      {[max, 0, cap]
        .filter((n, i, arr) => arr.lastIndexOf(n) === i)
        .map((n) => (
          <g key={n}>
            <text x="32" y={y(n) + 4} textAnchor="end">
              {n}
            </text>
            <line x1="38" x2="440" y1={y(n)} y2={y(n)} />
          </g>
        ))}
      {gaps.map((v, i) => (
        <g key={i}>
          <rect
            x={38 + dx * i}
            width={dx - 1.6}
            y={y(v)}
            height={114 - y(v)}
            fill={v > cap ? "#c56230" : "#27899c"}
            opacity={years[i] > end - 10 && years[i] <= end ? 1 : 0.43}
          >
            <title>
              {years[i]} · {number(v)} mm
            </title>
          </rect>
          {(i === 0 || years[i] % 10 === 0 || i === years.length - 1) && (
            <text x={38 + dx * (i + 0.5)} y={135} textAnchor="middle">
              {years[i]}
            </text>
          )}
        </g>
      ))}
      <line className="obGuide" x1="38" x2="440" y1={y(cap)} y2={y(cap)} />
    </svg>
  );
}
function Bar({ label, value }: { label: string; value: number }) {
  return (
    <div className="lpBar">
      <span>{label}</span>
      <b>{percent(value)}</b>
      <div>
        <i style={{ width: value + "%" }} />
      </div>
    </div>
  );
}
const range = (limits: number[]) => limits.map((v) => number(v)).join("–");

export function LandPotential({ data, query, update, download }: Props<Land>) {
  const { grid, summary, periods, caps, epochs, years, cells } = data;
  const { names, places, byId, initial } = useMemo(
    () => indexCells(cells),
    [cells],
  );
  const [view, move] = useState(() => world(grid));
  const profile = keyOf(climateProfiles, query.profile, "potato");
  const p = data.profiles[profile];
  const site = data.site[profile];
  const layer = keyOf(Object.keys(layers) as Layer[], query.layer, "share");
  const cap = lookup(caps, (v) => v, query.cap, 300);
  const year = lookup(periods, (v) => v, query.period, periods.at(-1)!);
  const epoch = lookup(epochs, (v) => v, query.epoch, epochs.at(-1)!);
  const selected = lookup(
    cells,
    (v) => v.id,
    query.cell,
    cells.find((c) => c.id === initial.id)!,
  );
  const map = useMemo(
    () => paint(data, profile, layer, year, epoch, cap),
    [data, profile, layer, year, epoch, cap],
  );
  const series = data.results[profile].shares[cells.indexOf(selected)];
  const current = series[periods.indexOf(year)];
  const column = 3 + caps.indexOf(cap);
  const first = series[0][column];
  const change = current[column] - first;
  const gaps = p.season === "long" ? selected.gap_long : selected.gap_short;
  const season =
    selected.lat < 0
      ? p.season === "long"
        ? "octobre à avril"
        : "octobre à janvier"
      : p.season === "long"
        ? "avril à octobre"
        : "avril à juillet";
  const gap = meanGap(gaps, years.indexOf(year));
  const select = (id: number) => update({ cell: String(id) });
  const dated = layer === "share" || layer === "change" || layer === "gap";
  const title = layers[layer].title;
  return (
    <>
      <div className="obTools">
        <label>
          Profil agricole
          <select
            aria-label="Profil agricole"
            value={profile}
            onChange={(e) => update({ profile: e.target.value })}
          >
            {climateProfiles.map((k) => (
              <option key={k} value={k}>
                {data.profiles[k].title}
              </option>
            ))}
          </select>
        </label>
        <label>
          Indicateur cartographié
          <select
            aria-label="Indicateur cartographié"
            value={layer}
            onChange={(e) => update({ layer: e.target.value })}
          >
            {Object.entries(layers).map(([v, l]) => (
              <option key={v} value={v}>
                {l.title}
              </option>
            ))}
          </select>
        </label>
        {layer === "crop" ? (
          <label>
            Période Landsat
            <select
              aria-label="Période Landsat"
              value={epoch}
              onChange={(e) => update({ epoch: e.target.value })}
            >
              {epochs.map((v) => (
                <option key={v} value={v}>
                  {period(v, 4)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <label>
            Décennie du potentiel
            <select
              aria-label="Décennie du potentiel"
              value={year}
              onChange={(e) => update({ period: e.target.value })}
            >
              {periods.map((v) => (
                <option key={v} value={v}>
                  {period(v)}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          Déficit moyen maximal
          <select
            aria-label="Déficit moyen maximal"
            value={cap}
            onChange={(e) => update({ cap: e.target.value })}
          >
            {caps.map((v) => (
              <option key={v} value={v}>
                {v} mm par saison
              </option>
            ))}
          </select>
        </label>
        {download}
      </div>
      <div className="obGrid lpGrid">
        <article>
          <header>
            <h3>
              {title}{" "}
              <b className="obBadge">{map.values.get(selected.id)?.text}</b>
            </h3>
            <span>
              {dated
                ? period(year)
                : layer === "crop"
                  ? period(epoch, 4)
                  : "Donnée fixe"}{" "}
              · {number(summary.cells, 0)} mailles
            </span>
          </header>
          <WorldGrid
            {...{ data, selected, byId, view, move, select, title }}
            {...map}
          />
          <div className="lpChoice">
            <label>
              Pays de repère
              <select
                aria-label="Pays de repère"
                value={selected.name}
                onChange={(e) => {
                  const ids = places.get(e.target.value)!.map((r) => r.id);
                  select(ids[0]);
                  move(fit(grid, ids));
                }}
              >
                {names.map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label>
              Centre de la maille
              <select
                aria-label="Centre de la maille"
                value={selected.id}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  select(id);
                  move(fit(grid, [id]));
                }}
              >
                {places.get(selected.name)!.map((c) => (
                  <option key={c.id} value={c.id}>
                    {coordinates(c)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p>
            Les données communes couvrent{" "}
            <b>{number((100 * summary.area) / summary.land, 1)} %</b> des terres
            de la grille CRU. Chaque maille de 2° peut traverser plusieurs pays.
          </p>
          <details>
            <summary>Couverture et sources</summary>
            <p>
              {number(summary.pixels)} pixels de 0,5° sur{" "}
              {number(summary.initial)} disposant du suivi climatique, soit{" "}
              {number(summary.area, 0)} km². Seuls les pixels renseignés pour
              toutes les périodes et tous les filtres sont comparés. La capacité
              de rétention peut manquer.
            </p>
            <p>
              {data.source} · version {data.version.slice(0, 10)}. Le ZIP
              contient les séries, les cartes et leurs sources.
            </p>
          </details>
        </article>
        <article aria-label="Filtres cumulés">
          <header>
            <h3>
              <Sprout />
              {selected.name} · {coordinates(selected)}
            </h3>
            <span>{p.title}</span>
          </header>
          <p>
            Part des {number(selected.area, 0)} km² analysés qui passent les
            quatre filtres. La zone étudiée couvre {number(selected.quality, 1)}{" "}
            % des terres de cette maille.
          </p>
          <div className="obMetrics">
            <div>
              {period(periods[0])}
              <strong>{percent(first)}</strong>
            </div>
            <div>
              {period(year)}
              <strong>{percent(current[column])}</strong>
            </div>
            <div data-status={change < 0 ? "behind" : undefined}>
              Évolution<strong>{sign(change, 2)} pt</strong>
            </div>
          </div>
          <div className="lpBars">
            <Bar
              label={"Climat · score moyen ≥ " + data.minimum + "/100"}
              value={current[0]}
            />
            <Bar
              label={
                "Puis sol · pH " +
                range(site.ph) +
                " et argile " +
                range(site.clay) +
                " %"
              }
              value={current[1]}
            />
            <Bar
              label={"Puis relief · pente ≤ " + site.slope + "°"}
              value={current[2]}
            />
            <Bar
              label={"Puis eau · déficit moyen ≤ " + cap + " mm"}
              value={current[column]}
            />
          </div>
          <p>
            Chaque filtre s’applique aux pixels restants de {period(year)}. Ces
            seuils exploratoires ne donnent ni la surface plantée ni le
            rendement.
          </p>
          <dl className="lpSoil" aria-label="Moyennes de la maille">
            <div>
              <dt>pH</dt>
              <dd>{number(selected.ph)}</dd>
            </div>
            <div>
              <dt>Argile</dt>
              <dd>{percent(selected.clay)}</dd>
            </div>
            <div>
              <dt>Altitude</dt>
              <dd>{number(selected.elevation, 0)} m</dd>
            </div>
            <div>
              <dt>Pente</dt>
              <dd>{number(selected.slope)}°</dd>
            </div>
            <div>
              <dt>Rétention</dt>
              <dd>
                {selected.awc === null ? "—" : number(selected.awc, 0) + " mm"}
              </dd>
            </div>
          </dl>
          <details>
            <summary>Comment lire ces moyennes ?</summary>
            <p>
              La pente et les valeurs du sol décrivent plusieurs kilomètres de
              terrain. La capacité de rétention est indicative, sur les seuls
              pixels renseignés. Le tiret indique une valeur inconnue.
            </p>
            <p>
              La température de saison ({p.low} à {p.high} °C) compte pour{" "}
              {p.weight} % du score et la pluie annuelle ({p.dry} à {p.wet} mm)
              pour {100 - p.weight} %. Chaque pixel de 0,5° est évalué avant le
              calcul des moyennes de la maille. Un pH moyen dans la plage peut
              donc masquer des sols en dehors de cette plage.
            </p>
          </details>
        </article>
        <article>
          <header>
            <h3>
              <Droplets />
              Déficit saisonnier
            </h3>
            <span>{season} · mm</span>
          </header>
          <p>
            En moyenne <b>{number(gap, 1)} mm</b> sur {period(year)}, contre{" "}
            {number(meanGap(gaps, 9), 1)} mm en {period(periods[0])}.
          </p>
          <WaterHistory gaps={gaps} years={years} cap={cap} end={year} />
          <p>
            En orange, les saisons au-dessus de {cap} mm. La décennie
            sélectionnée apparaît en couleurs plus soutenues.
          </p>
          <details>
            <summary>Que mesure le déficit ?</summary>
            <p>
              On additionne les écarts mensuels positifs entre
              l’évapotranspiration potentielle et la pluie. Les réserves du sol
              et l’irrigation ne sont pas déduites. Le filtre porte sur la
              moyenne décennale de chaque pixel.
            </p>
          </details>
        </article>
        <article>
          <header>
            <h3>
              <Satellite />
              Cultures herbacées observées
            </h3>
            <span>GLAD · Landsat</span>
          </header>
          <p>
            Part de la surface étudiée de la maille. Choisissez une période pour
            l’afficher sur la carte.
          </p>
          <div className="lpEpochs">
            {epochs.map((v, i) => (
              <button
                key={v}
                aria-pressed={layer === "crop" && epoch === v}
                onClick={() => update({ layer: "crop", epoch: String(v) })}
              >
                <span>{period(v, 4)}</span>
                <i>
                  <i style={{ width: selected.crop[i] + "%" }} />
                </i>
                <b>{percent(selected.crop[i])}</b>
              </button>
            ))}
          </div>
          <p>
            Ces observations couvrent plusieurs cultures sans identifier
            l’espèce. Elles excluent la vigne et les autres cultures ligneuses.
            Elles ne servent pas à filtrer le potentiel.
          </p>
        </article>
        <LandReplay {...{ data, profile, query, update }} />
      </div>
    </>
  );
}
