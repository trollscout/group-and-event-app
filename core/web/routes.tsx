import { createRootRouteWithContext, createRoute } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { EmailLink } from "./EmailLogin";
import { Impersonation } from "./Impersonation";
import type { WebModule } from "./module";
import { Home, NotFound, Profile } from "./Profile";
import { Shell } from "./Shell";

/** What every page can reach through the router. */
export type RouterContext = {
  /** The modules in the app's folder, for their icons. */
  modules: WebModule[];
  /** The page the browser's back button leads to, if it was opened in this visit. */
  previousPath: () => string | undefined;
};

/** The page around every other. A module's routes are made under it. */
export const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: Shell,
  notFoundComponent: NotFound,
});

const page = (path: string, component: () => ReactNode) =>
  createRoute({ getParentRoute: () => rootRoute, path, component });

/** The core's own pages. */
export const coreRoutes = [
  page("/", Home),
  page("/profile", Profile),
  page("/impersonation", Impersonation),
  page("/email-link", EmailLink),
];
