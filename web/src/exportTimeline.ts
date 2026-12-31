import { GIFEncoder, applyPalette, quantize } from "gifenc";
import {
  credits,
  drawMap,
  geometry,
  indicators,
  modes,
  isLand,
  isWeather,
  overlayLabel,
  reading,
  unit,
  type Dataset,
  type Settings,
} from "./annualMap";
import { number as n } from "./data";

export async function exportTimeline(
  d: Dataset,
  s: Settings,
  years: number[],
  delay: number,
  signal: AbortSignal,
  progress: (frame: number) => void,
) {
  const canvas = document.createElement("canvas");
  const w = 960,
    h = 800;
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const shapes = geometry(d);
  const gif = GIFEncoder();
  for (const [i, year] of years.entries()) {
    signal.throwIfAborted();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, w, h);
    ctx.save();
    ctx.translate(0, 84);
    drawMap(ctx, w, h - 152, d, shapes, s, year);
    ctx.restore();
    ctx.fillStyle = "#182e50";
    ctx.font = '700 25px "Inter Variable", sans-serif';
    ctx.fillText(
      "Gironde  /  " + indicators[s.key] + "  ·  " + modes[s.mode],
      24,
      37,
    );
    ctx.font = '600 16px "Inter Variable", sans-serif';
    const v = reading(d, s.town, s.key, year);
    ctx.fillText(
      s.town.name +
        " · " +
        year +
        "   " +
        (v == null ? "Sans donnée" : n(v, 2) + " " + unit(s.key)),
      24,
      65,
    );
    ctx.textAlign = "right";
    ctx.fillText("OrbitRisk", w - 24, 36);
    if (s.overlay) {
      ctx.fillStyle = "#5729bf";
      ctx.beginPath();
      ctx.arc(w - 318, 55, !isLand(s.overlay) ? 17 : 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillText(overlayLabel(s.overlay), w - 24, 62);
    }
    ctx.textAlign = "left";
    ctx.fillStyle = "#d6dfe8";
    ctx.fillRect(0, h - 67, w, 5);
    ctx.fillStyle = "#2c57cc";
    ctx.fillRect(0, h - 67, (w * (i + 1)) / years.length, 5);
    ctx.font = '500 14px "Inter Variable", sans-serif';
    ctx.fillStyle = "#405574";
    const note =
      s.mode === "grid"
        ? "Carrés de 2 km · surface classée différemment depuis " + s.start
        : s.key === "dry"
          ? "Stock d’eau du sol sous le 20ᵉ percentile mensuel de 1991–2020"
          : s.key === "pool"
            ? "Détections brutes sur photos, deux relevés"
            : s.mode === "delta"
              ? "Variation depuis " + s.start
              : "Valeurs annuelles par commune";
    const weather = isWeather(s.key) || (s.overlay && isWeather(s.overlay));
    ctx.fillText(
      note +
        (weather ? "   ·   ERA5 à 0,25°" : "") +
        "   ·   Gris = sans donnée",
      24,
      h - 37,
    );
    ctx.fillText(credits(s.key, s.overlay), 24, h - 14);
    const pixels = ctx.getImageData(0, 0, w, h).data;
    const palette = quantize(pixels, 192);
    gif.writeFrame(applyPalette(pixels, palette), w, h, {
      palette,
      delay,
      repeat: 0,
    });
    progress(i + 1);
    await new Promise((resolve) => setTimeout(resolve, 0));
  }
  signal.throwIfAborted();
  gif.finish();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([gif.bytes()], { type: "image/gif" }));
  a.download =
    ["gironde", s.key, s.overlay, s.mode, years[0], years.at(-1)]
      .filter(Boolean)
      .join("-") + ".gif";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
