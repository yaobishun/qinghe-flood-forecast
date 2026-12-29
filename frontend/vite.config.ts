import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
export default defineConfig({
  plugins: [vue()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          if (id.includes("/zrender/")) return "renderer";
          if (id.includes("/echarts/")) return "charts";
        },
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});
