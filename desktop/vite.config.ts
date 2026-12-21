import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// @ts-expect-error type error without @types/node package
import process from "node:process";

const host = process.env.TAURI_DEV_HOST;

export default defineConfig(() => ({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    host: host || false,
    hmr: host
      ? {
          protocol: "ws",
          host,
          port: 1421,
        }
      : undefined,
    watch: {
      ignored: ["**/src-tauri/**"],
    },
    proxy: {
      "/rpc": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
      "^/cv/.+\\.pdf$": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
      "^/letter/.+\\.pdf$": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
    },
  },
}));
