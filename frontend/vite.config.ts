import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Default backend target for local development.
// Docker compose exposes the API on host port 18000 by default.
// Override with HEILKOM_DEV_API_URL when needed.
const apiTarget = process.env.HEILKOM_DEV_API_URL ?? "http://localhost:18000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/v1": {
        target: apiTarget
      },
      "/health": {
        target: apiTarget
      },
      "/ws": {
        target: apiTarget,
        ws: true
      }
    }
  }
});
