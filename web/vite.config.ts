import path from "node:path";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The app calls /api/*; in development Vite forwards that to the FastAPI
// server (YAKHACK_API, default http://localhost:8000) without the /api prefix.
const api = process.env.YAKHACK_API ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: api,
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
        // When the API is not running, say so instead of an empty 500.
        configure: (proxy) => {
          proxy.on("error", (err, _req, res) => {
            const code = (err as NodeJS.ErrnoException).code ?? err.message;
            const out = res as import("node:http").ServerResponse;
            if (out.headersSent || typeof out.writeHead !== "function") return;
            out.writeHead(502, { "Content-Type": "application/json" });
            out.end(
              JSON.stringify({
                detail: `The YakHack API at ${api} did not answer (${code}). Start it with "python api_server.py", or point YAKHACK_API at it.`,
              }),
            );
          });
        },
      },
    },
  },
  test: { environment: "node" },
});
