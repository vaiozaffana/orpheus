import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const envDir = "../..";
  const { API_PROXY_PORT } = loadEnv(mode, envDir, "API_PROXY_PORT");

  return {
    envDir,
    plugins: [tanstackRouter({ target: "react", autoCodeSplitting: true }), react(), tailwindcss()],
    server: {
      proxy: {
        "^/api(?=/|[?]|$)": {
          target: `http://127.0.0.1:${API_PROXY_PORT || 8000}`,
          rewrite: (path) => path.replace(/^\/api/, "") || "/",
        },
      },
    },
  };
});
