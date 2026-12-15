import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Porta fixa 1420 (template Tauri 2): combina com `devUrl` do tauri.conf.json.
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    watch: {
      ignored: ["**/src-tauri/**"],
    },
  },
});
