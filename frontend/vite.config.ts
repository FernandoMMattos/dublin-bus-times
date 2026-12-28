import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

const backend = "http://127.0.0.1:8000"

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/schedule": backend,
      "/plan": backend,
      "/status": backend,
      "/profile": backend,
      "/stops": backend,
      "/health": backend,
      "/auth": backend,
      "/ntfy": backend,
      "/inbound": backend,
    },
  },
  test: {
    env: { TZ: "Europe/Dublin" },
    // Playwright runs the browser tests in e2e/.
    include: ["src/**/*.test.ts"],
  },
})
