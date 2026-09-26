// spec 07 1절: dev 서버 5173, server(127.0.0.1:8000)로 프록시. 테스트는 vitest node 환경(D-10).
import { defineConfig } from "vitest/config";

const SERVER = "http://127.0.0.1:8000";

export default defineConfig({
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: SERVER },
      "/ws": { target: SERVER, ws: true },
      "/models": { target: SERVER },
      "/healthz": { target: SERVER },
    },
  },
  build: {
    // three(약 600 kB)가 한 chunk에 들어가 기본 경고 기준 500 kB를 넘는다. 시연용 단일 페이지라 나누지 않는다.
    chunkSizeWarningLimit: 1000,
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
  },
});
