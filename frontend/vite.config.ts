/// <reference types="vitest/config" />
import { fileURLToPath } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // The bundle is served from loopback inside the app, so one ~1 MB chunk (mostly ECharts) loads instantly.
  build: { chunkSizeWarningLimit: 1500 },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    host: "127.0.0.1", port: 5173, strictPort: true,
    proxy: { "/api": process.env.API_ORIGIN || "http://127.0.0.1:8120" },
  },
  // Every test file starts in English, whatever language the machine running it is set to.
  test: { setupFiles: ["./src/vitest.setup.ts"] },
})
