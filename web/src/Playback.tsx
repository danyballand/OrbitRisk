import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, Pause, Play } from "lucide-react";
import { number as n } from "./data";
import {
  drawMap,
  inspect,
  credits,
  geometry,
  hit,
  indicators,
  isLand,
  isWeather,
  modes,
  overlayLabel,
  reading,
  transitions,
  unit,
  type Dataset,
  type Key,
  type Mode,
  type Settings,
} from "./annualMap";
import "./playback.css";

export function Playback({
  token,
  initial,
}: {
  token: string;
  initial: string;
}) {
  const [data, setData] = useState<Dataset>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    fetch("/v2/phenomena/timeline", {
      headers: { "X-API-Key": token },
      signal: c.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((d) => {
        if (!c.signal.aborted) setData(d);
      })
      .catch(() => {
        if (!c.signal.aborted) fail(true);
      });
    return () => c.abort();
  }, [token]);
  if (!data)
    return (
      <p role="status">
        {failed
          ? "Chargement impossible. Vérifiez les données communales."
          : "Préparation des séries annuelles…"}
      </p>
    );
  if (!Object.keys(data.years).length)
    return <p role="status">Aucune série à animer.</p>;
  return <Player d={data} initial={initial} />;
}

function Player({ d, initial }: { d: Dataset; initial: string }) {
  const keys = (Object.keys(indicators) as Key[]).filter(
    (k) => d.years[k]?.length,
  );
  const [key, setKey] = useState(keys[0]);
  const [overlay, setOverlay] = useState<Key | "">("");
  const [mode, setMode] = useState<Mode>(isLand(key) ? "delta" : "value");
  const [code, select] = useState(initial);
  const [split, move] = useState(50);
  const [speed, rate] = useState(1000);
  const [playing, play] = useState(false);
  const [frame, seek] = useState<number>();
  const [range, period] = useState<number[]>([]);
  const [progress, setProgress] = useState<number>();
  const [error, setError] = useState(false);
  const exporting = progress != null;
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const dates = (k: Key, extra: Key | "") =>
    d.years[k]!.filter((y) => !extra || d.years[extra]!.includes(y));
  const available = dates(key, overlay);
  const start =
    range[0] ??
    (isWeather(key) && available.length > 10
      ? available.at(-10)!
      : available[0]);
  const end = range[1] ?? available.at(-1)!;
  const years = available.filter((y) => y >= start && y <= end);
  const year = frame ?? end;
  const idx = years.indexOf(year);
  const towns = useMemo(
    () =>
      d.rows
        .filter((t) => reading(d, t, key, start) != null)
        .sort((a, b) => a.name.localeCompare(b.name, "fr")),
    [key, d, start],
  );
  const town = towns.find((t) => t.code === code) ?? towns[0];
  const settings: Settings = { key, overlay, mode, start, town, split };
  const next = years[idx + 1];
  useEffect(() => {
    if (!playing) return;
    if (!next) {
      play(false);
      return;
    }
    const timer = setTimeout(() => seek(next), speed);
    return () => clearTimeout(timer);
  }, [playing, next, speed]);
  function jump(y?: number) {
    play(false);
    seek(y);
  }
  function changeRange(r: number[] = []) {
    period(r);
    jump();
  }
  function togglePlay() {
    if (!playing && year === end) seek(start);
    play(!playing);
  }
  async function save() {
    play(false);
    const c = new AbortController();
    controller.current = c;
    setError(false);
    setProgress(0);
    try {
      const { exportTimeline } = await import("./exportTimeline");
      await exportTimeline(d, settings, years, speed, c.signal, setProgress);
    } catch {
      if (!c.signal.aborted) setError(true);
    } finally {
      setProgress(undefined);
    }
  }
  const gridOK = d.grid?.changes[key] != null;
  const values = years.map((y) => reading(d, town, key, y));
  const first = values[0],
    current = values[idx];
  const diff = first != null && current != null ? current - first : null;
  const max = Math.max(...values.map((v) => v ?? 0), 1);
  const second = overlay ? reading(d, town, overlay, year) : undefined;
  const changes =
    mode === "grid" && d.grid
      ? transitions(d.grid, key, start, year)
      : undefined;
  return (
    <>
      <fieldset className="phControls tmControls" disabled={exporting}>
        <label>
          Indicateur
          <select
            value={key}
            onChange={(e) => {
              const k = e.target.value as Key;
              setKey(k);
              setOverlay("");
              changeRange();
              setMode(isLand(k) ? "delta" : "value");
            }}
          >
            {keys.map((k) => (
              <option key={k} value={k}>
                {indicators[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Superposer
          <select
            value={overlay}
            onChange={(e) => {
              const k = e.target.value as Key | "";
              const allowed = dates(key, k);
              setOverlay(k);
              if (
                range.length &&
                allowed.includes(start) &&
                allowed.includes(end)
              ) {
                jump(allowed.includes(year) ? year : end);
              } else changeRange();
            }}
          >
            <option value="">Aucune couche</option>
            {keys
              .filter((k) => k !== key)
              .map((k) => (
                <option key={k} value={k} disabled={dates(key, k).length < 2}>
                  {indicators[k]}
                </option>
              ))}
          </select>
        </label>
        <label>
          Début
          <select
            value={start}
            onChange={(e) => {
              const y = +e.target.value;
              changeRange([y, y < end ? end : available.at(-1)!]);
            }}
          >
            {available.slice(0, -1).map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <label>
          Fin
          <select
            value={end}
            onChange={(e) => changeRange([start, +e.target.value])}
          >
            {available
              .filter((y) => y > start)
              .map((y) => (
                <option key={y}>{y}</option>
              ))}
          </select>
        </label>
      </fieldset>
      <div className="tmGrid">
        <div className="tmMain">
          <div className="tmModes">
            {(Object.keys(modes) as Mode[])
              .filter((k) => k !== "grid" || gridOK)
              .map((k) => (
                <button
                  key={k}
                  disabled={exporting}
                  onClick={() => {
                    setMode(k);
                    play(false);
                  }}
                  aria-pressed={mode === k}
                >
                  {modes[k]}
                </button>
              ))}
          </div>
          <MapFrame
            data={d}
            settings={settings}
            year={year}
            select={select}
            move={move}
            locked={exporting}
          />
          <div className="tmPlayer">
            <button
              className="tmPlay"
              disabled={exporting}
              aria-label={playing ? "Pause" : "Lire la série"}
              onClick={togglePlay}
            >
              {playing ? <Pause /> : <Play />}
            </button>
            <button
              aria-label="Année précédente"
              disabled={exporting || idx === 0}
              onClick={() => jump(years[idx - 1])}
            >
              <ChevronLeft />
            </button>
            <output>{year}</output>
            <button
              aria-label="Année suivante"
              disabled={exporting || year === end}
              onClick={() => jump(next)}
            >
              <ChevronRight />
            </button>
            <div className="tmTrack">
              <input
                aria-label="Année affichée"
                type="range"
                min={0}
                max={years.length - 1}
                value={idx}
                aria-valuetext={String(year)}
                onChange={(e) => jump(years[+e.target.value])}
                disabled={exporting}
              />
              <div>
                {years
                  .filter((y, i) => i === 0 || y === end || years.length <= 7)
                  .map((y) => (
                    <span key={y}>{y}</span>
                  ))}
              </div>
            </div>
            <select
              aria-label="Vitesse"
              value={speed}
              onChange={(e) => rate(+e.target.value)}
              disabled={exporting}
            >
              <option value="2000">0,5×</option>
              <option value="1000">1×</option>
              <option value="500">2×</option>
              <option value="250">4×</option>
            </select>
          </div>
        </div>
        <section className="tmSide">
          <div className="tmTop">
            <b>Gironde</b>
            <span>{towns.length} communes</span>
          </div>
          <select
            aria-label="Commune observée"
            disabled={exporting}
            value={town.code}
            onChange={(e) => select(e.target.value)}
          >
            {towns.map((t) => (
              <option key={t.code} value={t.code}>
                {t.name}
              </option>
            ))}
          </select>
          <h3>
            {indicators[key]} · {year}
          </h3>
          <div className="tmValue">
            {current == null ? "—" : n(current, 2)} <span>{unit(key)}</span>
          </div>
          <div className="tmDelta">
            {diff == null
              ? "Indisponible"
              : (diff > 0 ? "+" : "") +
                n(diff, 2) +
                " " +
                unit(key, true) +
                " depuis " +
                start}
          </div>
          <div className="tmBars">
            {years.map((y, i) => (
              <button
                key={y}
                disabled={exporting}
                aria-pressed={year === y}
                onClick={() => jump(y)}
                aria-label={"Afficher " + y}
                title={
                  y +
                  " · " +
                  (values[i] == null ? "—" : n(values[i]!, 2) + " " + unit(key))
                }
              >
                <i
                  style={{
                    height:
                      values[i] == null
                        ? 0
                        : Math.max(3, (values[i]! / max) * 100) + "%",
                  }}
                />
              </button>
            ))}
          </div>
          <div className="tmEnds">
            <span>{start}</span>
            <span>{end}</span>
          </div>
          <button
            className="tmExport"
            onClick={() => (exporting ? controller.current?.abort() : save())}
          >
            <Download />
            {exporting
              ? "Annuler · " + progress + "/" + years.length
              : "Exporter le GIF"}
          </button>
          {error && (
            <p role="alert">
              Export impossible. Réessayez avec une période plus courte.
            </p>
          )}
          {overlay && (
            <p className="tmExtra">
              <b>
                {indicators[overlay]} ·{" "}
                {second == null
                  ? "Sans donnée"
                  : n(second, 2) + " " + unit(overlay)}
              </b>
              <br />
              Cercles violets proportionnels à la valeur annuelle{" "}
              {isWeather(overlay)
                ? "au centre de chaque maille"
                : "par commune"}
              . Les valeurs nulles et absentes ne sont pas dessinées.
            </p>
          )}
          <div className="tmHelp">
            {mode === "split" && (
              <label>
                Gauche · {start} &nbsp; / &nbsp; Droite · {year}
                <input
                  aria-label="Séparateur avant et après"
                  type="range"
                  min="5"
                  max="95"
                  value={split}
                  disabled={exporting}
                  onChange={(e) => move(+e.target.value)}
                />
              </label>
            )}
            {changes && (
              <p>
                <b>
                  {n(changes.filter((v) => v > 0).length)} carrés avec
                  changement
                </b>
                <br />
                Gains et pertes additionnés par carré de 2 km depuis {start}.
                Seuls les carrés couverts à 50 % ou plus sont retenus. Survolez
                ou touchez un carré pour consulter sa surface modifiée.
              </p>
            )}
            {mode === "delta" && (
              <p>
                La carte montre la variation depuis {start}
                {isLand(key) ? " en points de pourcentage" : ""}. Le graphique
                montre les valeurs annuelles.
              </p>
            )}
            {isLand(key) && (
              <p>
                Surface comparable · {n(town.area!, 2)} ha. Les variations de
                classe restent à vérifier sur photo.
              </p>
            )}
            {(isWeather(key) || (overlay && isWeather(overlay))) && (
              <p>
                ERA5 · {Object.keys(d.cells).length} mailles de 0,25°. Plusieurs
                communes partagent la même série.{" "}
                {key === "dry" || overlay === "dry"
                  ? "Un mois sec se situe sous le 20ᵉ percentile mensuel du stock d’eau du sol en 1991–2020."
                  : ""}
              </p>
            )}
            {(key === "pool" || overlay === "pool") && (
              <p>
                Deux relevés IGN de candidats à vérifier sur photo. Aucune
                interpolation.
              </p>
            )}
            <p>
              Les zones grises sont sans donnée. La lecture utilise uniquement
              les dates communes aux couches.
            </p>
          </div>
          <small>{credits(key, overlay)}</small>
        </section>
      </div>
    </>
  );
}

function MapFrame({
  data,
  settings,
  year,
  select,
  move,
  locked,
}: {
  data: Dataset;
  settings: Settings;
  year: number;
  select: (code: string) => void;
  move: (pct: number) => void;
  locked: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const shapes = useMemo(() => geometry(data), [data]);
  const [size, resize] = useState([0, 0]);
  useEffect(() => {
    const obs = new ResizeObserver(([e]) =>
      resize([e.target.clientWidth, e.target.clientHeight]),
    );
    obs.observe(ref.current!);
    return () => obs.disconnect();
  }, []);
  const [width, height] = size;
  const ratio = Math.min(devicePixelRatio, 2);
  const [pointer, pointAt] = useState<
    ReturnType<typeof hit> & { x: number; y: number }
  >();
  const tooltip = pointer && inspect(data, settings, year, pointer);
  useEffect(() => {
    if (!width || !height) return;
    const ctx = ref.current!.getContext("2d")!;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawMap(ctx, width, height, data, shapes, settings, year);
  }, [width, height, ratio, data, shapes, settings, year]);
  const split = settings.mode === "split";
  function drag(x: number) {
    move(Math.min(95, Math.max(5, Math.round((100 * x) / width))));
  }
  return (
    <div className="tmStage">
      <canvas
        ref={ref}
        width={width * ratio}
        height={height * ratio}
        aria-label={"Gironde · " + indicators[settings.key] + " · " + year}
        style={{
          cursor: split ? "ew-resize" : "pointer",
          touchAction: split ? "pan-y" : "auto",
        }}
        onPointerDown={(e) => {
          if (locked || !split) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag(e.nativeEvent.offsetX);
        }}
        onPointerLeave={() => pointAt(undefined)}
        onPointerMove={(e) => {
          if (!locked && !split && e.pointerType === "mouse") {
            const { offsetX: x, offsetY: y } = e.nativeEvent;
            pointAt({ ...hit(e.currentTarget, shapes, x, y), x, y });
          }
          if (
            !locked &&
            split &&
            e.currentTarget.hasPointerCapture(e.pointerId)
          )
            drag(e.nativeEvent.offsetX);
        }}
        onClick={(e) => {
          if (locked || split) return;
          const result = hit(
            e.currentTarget,
            shapes,
            e.nativeEvent.offsetX,
            e.nativeEvent.offsetY,
          );
          pointAt({
            ...result,
            x: e.nativeEvent.offsetX,
            y: e.nativeEvent.offsetY,
          });
          const t = data.rows[result.i];
          if (t && reading(data, t, settings.key, year) != null) select(t.code);
        }}
      />
      {pointer && tooltip && !split && !locked && (
        <div
          className="tmTip"
          style={{
            left: Math.max(4, Math.min(width - 235, pointer.x + 12)),
            top: pointer.y > 90 ? pointer.y - 84 : pointer.y + 10,
          }}
        >
          <b>{tooltip.head}</b>
          <br />
          {tooltip.detail}
        </div>
      )}
      {settings.overlay && (
        <small className="tmSymbol">
          <i
            style={{
              width: isLand(settings.overlay) ? 10 : 34,
              height: isLand(settings.overlay) ? 10 : 34,
            }}
          />
          {overlayLabel(settings.overlay)}
        </small>
      )}
    </div>
  );
}
