import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [sveltekit()],
  server: {
    port: 3000,
    host: true,
    proxy: {
      // API endpoints (with WebSocket support)
      "/api": {
        target: "http://backend:8080",
        changeOrigin: true,
        ws: true,
        secure: false,
        configure: (proxy) => {
          proxy.on("proxyRes", (proxyRes, req) => {
            // Fix redirect locations to use relative URLs instead of backend:8080
            const location = proxyRes.headers["location"];
            if (location && location.includes("backend:8080")) {
              proxyRes.headers["location"] = location.replace(
                /http:\/\/backend:8080/g,
                "",
              );
            }
          });
        },
      },
      // WebSocket dedicated endpoint
      "/api/ws": {
        target: "ws://backend:8080",
        ws: true,
        changeOrigin: true,
      },
      // MinIO object storage (presigned URLs)
      "/minio": {
        target: "http://minio:9000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/minio/, ""),
        headers: {
          Host: "minio:9000",
        },
      },
      // Health check endpoints
      "/health": {
        target: "http://backend:8080",
        changeOrigin: true,
      },
      // Audio outputs from backend
      "/outputs": {
        target: "http://backend:8080",
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 3000,
  },
  optimizeDeps: {
    exclude: ["wavesurfer.js", "@ffmpeg/ffmpeg", "@ffmpeg/util"],
  },
  worker: {
    format: "es",
  },
});
