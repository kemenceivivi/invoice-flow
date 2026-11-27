import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // Local development: forward API calls to the backend started with uvicorn.
    proxy: { "/api": "http://localhost:8000" },
  },
});
