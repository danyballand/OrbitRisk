import { defineConfig } from "vite";
export default defineConfig({
  base: "/map/",
  server: { proxy: { "/v2": "http://127.0.0.1:8000" } },
  build: { chunkSizeWarningLimit: 1500 },
});
