// Compile the same observatory used by the local map into one classic script and one stylesheet.
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "vite";

const root = fileURLToPath(new URL(".", import.meta.url));
const destination = process.argv[2];
if (!destination) throw new Error("Dossier de sortie manquant.");
const result = await build({
  configFile: false,
  root,
  publicDir: false,
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  logLevel: "error",
  build: {
    write: false,
    lib: {
      entry: join(root, "src", "observatoryOffline.tsx"),
      formats: ["iife"],
      name: "OrbitRiskObservatory",
    },
  },
});
const files = [result].flat().flatMap((bundle) => bundle.output);
const code = files.find((f) => f.type === "chunk" && f.isEntry);
const style = files.find(
  (f) => f.type === "asset" && f.fileName.endsWith(".css"),
);
if (files.length !== 2 || !code || !style) {
  throw new Error(
    "La compilation exige un script et une feuille de style autonomes.",
  );
}
await writeFile(join(destination, "app.js"), code.code);
await writeFile(join(destination, "app.css"), style.source);
