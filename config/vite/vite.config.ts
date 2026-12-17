import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const repo = (path: string) => fileURLToPath(new URL(`../../${path}`, import.meta.url));

export default defineConfig({
  plugins: [react()],
  // The page lives with the core it starts. The build lands in dist/, where the back-end serves it from.
  root: repo("core/web"),
  build: { outDir: repo("dist"), emptyOutDir: true },
  resolve: { alias: { "@core": repo("core/web/index.ts") } },
  test: {
    // From the root, or the modules' tests would not be found.
    dir: repo(""),
    environment: "jsdom",
    environmentOptions: { jsdom: { url: "http://localhost" } },
  },
  server: {
    port: 5173,
    strictPort: true,
    // One address for everything, as in production. `pnpm dev` starts what answers on these ports.
    // The page is served from core/web, so no file or folder there may start with these paths.
    proxy: {
      "/api": "http://localhost:8100",
      "/auth": "http://localhost:8100",
      "/fake-inbox": "http://localhost:8101",
    },
  },
});
