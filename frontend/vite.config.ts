import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the UI calls /api on its own origin and Vite forwards it to the API (VITE_API_URL), as nginx
// does in the compose stack.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: process.env.VITE_API_URL ?? "http://127.0.0.1:8000",
        // A hosted API routes by its own host name, not localhost's.
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: { environment: "jsdom" },
});
