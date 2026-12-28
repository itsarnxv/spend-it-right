import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const target = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";
// FastAPI compares the browser Origin to Host for cookie-authenticated requests.
const proxy = {
  "/api": { target, changeOrigin: false },
  "/t/": target,
  "/docs": target,
  "/openapi.json": target,
};

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        onlyExplicitManualChunks: true,
        manualChunks(id) {
          if (id.includes("/node_modules/recharts/")) return "charts";
        },
      },
    },
  },
  server: { port: 5173, strictPort: true, proxy },
  preview: { proxy },
  test: { environment: "jsdom" },
});
