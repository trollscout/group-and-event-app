// The core's styles first, so the layer order is named before a module's stylesheet arrives with the router.
import "./ui/layers.css";
import "./ui/tokens.css";
import "./ui/base.css";
import "./ui/components.css";
import "./shell.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiError } from "./backend/client";
import { createAppRouter } from "./router";

const queries = new QueryClient({
  defaultOptions: {
    // A refusal stays a refusal, so only try again when the back-end itself had trouble.
    queries: {
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status < 500),
    },
  },
});

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <RouterProvider router={createAppRouter()} />
    </QueryClientProvider>
  </StrictMode>,
);
