export type Period = { start: number; end: number };
export type Rule = {
  key: string;
  weight: number;
  tolerance: number;
  low: number | null;
  high: number | null;
};
export type Model = {
  reference: string | null;
  baseline: Period;
  period: Period;
  criteria: Rule[];
};
export type Site = { id: string; name: string; lat: number; lon: number };
export type Metric = { label: string; unit: string };
export type Row = Site & {
  rank: number;
  score: number;
  series: { year: number; values: Record<string, number> }[];
  details: Record<
    string,
    {
      mean: number;
      delta: number;
      points: number;
      loss: number;
      at_least: number;
      within: number;
      rank_without?: number;
    }
  >;
};
export type Result = {
  version: number;
  catalog: Period & {
    source: string;
    url?: string;
    sha256: string;
    sites: (Site & Period)[];
    metrics: Record<string, Metric>;
  };
  targets: Record<string, [number, number]>;
  model: Model;
  rows: Row[];
  excluded: (Site & { missing: number[] })[];
};
export type RequestData = { csv_data?: string; model?: Model; sha256?: string };

export async function readFile(file: File): Promise<RequestData> {
  if (file.size > 6_000_000) throw Error("Fichier trop volumineux.");
  const raw = new TextDecoder("utf-8", { fatal: true }).decode(
    await file.arrayBuffer(),
  );
  if (file.name.toLowerCase().endsWith(".csv")) return { csv_data: raw };
  const data = JSON.parse(raw);
  if (data?.version !== 1 || !data.model || typeof data.sha256 !== "string")
    throw Error("Modèle OrbitRisk v1 attendu.");
  return { model: data.model, sha256: data.sha256, csv_data: data.csv_data };
}

export async function run(
  token: string,
  body: RequestData,
  signal: AbortSignal,
): Promise<Result> {
  const res = await fetch("/v2/analogues", {
    method: "POST",
    headers: { "X-API-Key": token, "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    if (res.status === 429)
      throw Error("Trop de requêtes. Réessayez dans une minute.");
    const data = await res.json().catch(() => ({}));
    if (typeof data.detail === "string") throw Error(data.detail);
    const message = data.detail?.[0]?.msg;
    if (message?.startsWith("Value error, ")) throw Error(message.slice(13));
    throw Error("Vérifiez les périodes et les valeurs des critères.");
  }
  return res.json();
}

export function save(text: string, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([text], {
      type: name.endsWith(".geojson")
        ? "application/geo+json"
        : name.endsWith(".json")
          ? "application/json"
          : "text/csv;charset=utf-8",
    }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function cell(value: string | number | undefined | null) {
  if (value == null) return "";
  if (typeof value === "number") return String(value);
  return '"' + value.replace(/^\s*[=+@-]/, "'$&").replaceAll('"', '""') + '"';
}

export function exportScores(result: Result) {
  const { model: m, catalog: c, targets } = result;
  const base = [
    m.reference,
    m.reference ? m.baseline.start : null,
    m.reference ? m.baseline.end : null,
    m.period.start,
    m.period.end,
    c.sha256,
  ];
  const lines = [
    "reference,ref_start,ref_end,start,end,source_sha256,id,name,lat,lon,rank,score,missing_years,metric,unit,weight,tolerance,target_low,target_high,mean,delta,points,loss,rank_without",
  ];
  for (const row of result.rows) {
    for (const rule of m.criteria.filter((r) => r.weight > 0)) {
      const d = row.details[rule.key];
      lines.push(
        [
          ...base,
          row.id,
          row.name,
          row.lat,
          row.lon,
          row.rank,
          row.score,
          null,
          rule.key,
          c.metrics[rule.key].unit,
          rule.weight,
          rule.tolerance,
          ...targets[rule.key],
          d.mean,
          d.delta,
          d.points,
          d.loss,
          d.rank_without,
        ]
          .map(cell)
          .join(","),
      );
    }
  }
  for (const site of result.excluded) {
    lines.push(
      [
        ...base,
        site.id,
        site.name,
        site.lat,
        site.lon,
        null,
        null,
        site.missing.join(" "),
        ...Array(11).fill(null),
      ]
        .map(cell)
        .join(","),
    );
  }
  save(lines.join("\r\n"), "orbitrisk-analogues.csv");
}
