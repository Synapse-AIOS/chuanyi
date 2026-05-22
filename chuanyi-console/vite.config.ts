import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// https://vite.dev/config/
export default defineConfig(({ mode }) => ({
  plugins: [vue()],

  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },

  server: {
    port: 5173,
    strictPort: false,
    proxy: {
      // 后端 Chat API
      "/v1": {
        target: "http://localhost:8000",
        changeOrigin: true,
        ws: false,
      },
      // 后端 Admin API（与 Chat API 同进程）
      "/admin": {
        target: "http://localhost:8000",
        changeOrigin: true,
        ws: true, // 日志流 WebSocket
      },
      // 健康检查
      "/healthz": "http://localhost:8000",
      "/readyz": "http://localhost:8000",
    },
  },

  build: {
    target: "es2022",
    sourcemap: mode === "development",
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        manualChunks: {
          "vue-vendor": ["vue", "vue-router", "pinia"],
          "ui-vendor": ["naive-ui"],
          "echarts": ["echarts", "vue-echarts"],
          "monaco": ["monaco-editor", "monaco-yaml"],
        },
      },
    },
  },

  optimizeDeps: {
    exclude: ["monaco-editor"],
  },
}));
