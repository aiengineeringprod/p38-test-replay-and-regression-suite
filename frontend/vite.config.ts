import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API target is configurable so the UI can run against a local API on any free port.
const upstream = process.env.P38_API_UPSTREAM || "http://127.0.0.1:8238";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(
      ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/redoc"].map(
        (path) => [path, upstream],
      ),
    ),
  },
});
