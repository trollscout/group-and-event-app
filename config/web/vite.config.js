// Shared by every app: the folder the command runs in is the app, with its index.html and modules/.
// Plain JavaScript, because Node does not read TypeScript from an installed package.
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const core = (path) => fileURLToPath(new URL(`../../${path}`, import.meta.url));
const app = process.cwd();

export default defineConfig({
  plugins: [react()],
  root: app,
  // The back-end serves the front-end from there.
  build: { outDir: "dist", emptyOutDir: true },
  resolve: {
    alias: {
      "@core/testing": core("core/web/testing.tsx"),
      "@core/main": core("core/web/main.tsx"),
      "@core": core("core/web/index.ts"),
    },
    // One copy of each, also when the core is a folder with packages of its own.
    dedupe: [
      "react",
      "react-dom",
      "@tanstack/react-query",
      "@tanstack/react-router",
      "@testing-library/react",
      "@testing-library/user-event",
    ],
  },
  // The core is source, not a built library. Bundled ahead by the development server it would be loaded twice,
  // and the page would stay blank. What it needs is named here instead, since Vite then no longer finds it.
  optimizeDeps: {
    exclude: ["group-and-event-app", "@core", "@core/main", "@core/testing"],
    include: [
      "react",
      "react-dom/client",
      "react/jsx-dev-runtime",
      "@tanstack/react-query",
      "@tanstack/react-router",
      "openapi-fetch",
    ],
  },
  test: {
    environment: "jsdom",
    environmentOptions: { jsdom: { url: "http://localhost" } },
    server: { deps: { inline: [/group-and-event-app/] } },
  },
  server: {
    port: 5173,
    strictPort: true,
    fs: { allow: [app, core("")] },
    // One address for everything, as in production. `pnpm dev` starts what answers on these ports.
    // The page is served from the app's folder, so nothing at its top may start with these paths.
    proxy: {
      "/api": "http://localhost:8100",
      "/auth": "http://localhost:8100",
      "/fake-inbox": "http://localhost:8101",
      // Only there with `pnpm dev --example`.
      "/fake-scoutid": "http://localhost:8100",
    },
  },
});
