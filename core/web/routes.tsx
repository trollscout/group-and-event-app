import { createRootRouteWithContext, createRoute } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { EmailLink } from "./EmailLogin";
import { Impersonation } from "./Impersonation";
import type { WebModule } from "./module";
import { Home, NotFound, Profile } from "./Profile";
import { Shell } from "./Shell";

/** What every page can reach through the router: the modules in the repository, for their icons. */
export type RouterContext = { modules: WebModule[] };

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
