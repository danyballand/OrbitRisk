import type { Profile, Report } from "./atlasData";

export const soilKeys = ["ph", "clay", "sand", "silt", "soc"] as const;
export const terrainKeys = ["elevation", "slope", "exposure"] as const;
export const fixedKeys = [...soilKeys, ...terrainKeys];
export type Fixed = (typeof fixedKeys)[number];
export const fixedMetric = (k: string): k is Fixed =>
  fixedKeys.some((key) => key === k);
export const provider = (k: Fixed) =>
  soilKeys.some((key) => key === k) ? "soil" : "terrain";
export const completeSite = (r: Report) =>
  !!(r.site?.solar && r.site.soil && r.site.terrain);

export const criteria = [
  "score",
  "ph",
  "clay",
  "slope",
  "solar",
  "elevation",
  "exposure",
] as const;
export type Factor = (typeof criteria)[number];
type Rule = { min: number; max: number; weight: number; tolerance: number };
export type Rules = Record<Exclude<Factor, "score">, Rule> & {
  score: { weight: number };
};
export const labels: Record<Factor, string> = {
  score: "Climat",
  ph: "pH",
  clay: "Argile",
  slope: "Pente",
  solar: "Soleil",
  elevation: "Altitude",
  exposure: "Versants",
};

export function rules(p: Profile): Rules {
  if (p.rules) return p.rules;
  const vine = p.eco === 2160,
    potato = p.eco === 1971;
  // Only the pH ranges follow EcoCrop. Other site settings are editable hypotheses.
  return {
    score: { weight: 60 },
    ph: {
      min: vine ? 5.5 : potato ? 5 : 5.8,
      max: vine ? 7.5 : potato ? 6.2 : 6.8,
      weight: 15,
      tolerance: 1.5,
    },
    clay: {
      min: vine ? 10 : 5,
      max: vine ? 35 : potato ? 25 : 20,
      weight: 10,
      tolerance: 20,
    },
    slope: { min: 0, max: vine ? 12 : 5, weight: 5, tolerance: 15 },
    solar: { min: vine ? 4 : 3, max: 7, weight: 10, tolerance: 2 },
    elevation: { min: 0, max: vine ? 800 : 1200, weight: 0, tolerance: 1000 },
    exposure: { min: 30, max: 100, weight: 0, tolerance: 30 },
  };
}

export function readRules(inputs: FormData, p: Profile): Rules | null {
  const values = structuredClone(rules(p));
  for (const k of criteria) {
    values[k].weight = Number(inputs.get(k + "_weight"));
    if (k === "score") continue;
    const r = values[k];
    r.min = Number(inputs.get(k + "_min"));
    r.max = Number(inputs.get(k + "_max"));
    if (r.min > r.max) return null;
  }
  // An annual index must include at least one time-dependent variable.
  return values.score.weight + values.solar.weight > 0 ? values : null;
}

type Value = number | null;
export function affinity(key: Factor, value: Value, settings: Rules): Value {
  if (value == null || key === "score") return value;
  const r = settings[key];
  const distance = Math.max(0, r.min - value, value - r.max);
  return 100 * Math.max(0, 1 - distance / r.tolerance);
}

export const weightSum = (settings: Rules) =>
  criteria.reduce((sum, k) => sum + settings[k].weight, 0);

// Compute fixed terms just once per cell. A missing active factor invalidates
// the result, regardless of the other scores. Never renormalize across gaps.
export function combine(r: Report, profile: Profile, climate: Value[][]) {
  const settings = rules(profile),
    total = weightSum(settings);
  const fixed = r.cells.map((_, j) => {
    let sum = 0;
    for (const k of criteria) {
      if (k === "score" || k === "solar" || !settings[k].weight) continue;
      const points = affinity(k, r.site!.values[k][j], settings);
      if (points == null) return null;
      sum += points * settings[k].weight;
    }
    return sum;
  });
  const solar = r.layers["solar_" + profile.season];
  return climate.map((line, i) =>
    line.map((base, j) => {
      const constant = fixed[j];
      const sun = affinity("solar", solar[i][j], settings);
      if (
        constant == null ||
        (settings.score.weight && base == null) ||
        (settings.solar.weight && sun == null)
      )
        return null;
      return (
        (constant +
          settings.score.weight * (base ?? 0) +
          settings.solar.weight * (sun ?? 0)) /
        total
      );
    }),
  );
}
