import {
  createRootRouteWithContext,
  createRoute,
  lazyRouteComponent,
  type RouteComponent,
} from "@tanstack/react-router";
import { EmailLink } from "./EmailLogin";
import { Impersonation } from "./Impersonation";
import { Home, More } from "./menu";
import type { WebModule } from "./module";
import { NotFound, Profile } from "./Profile";
import { COMPONENT_PAGE, Shell } from "./Shell";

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

const page = (path: string, component: RouteComponent) =>
  createRoute({ getParentRoute: () => rootRoute, path, component });

/** The core's own pages. */
export const coreRoutes = [
  page("/", Home),
  page("/more", More),
  page("/profile", Profile),
  page("/impersonation", Impersonation),
  page("/email-link", EmailLink),
  // Loaded only when opened and left out of a build, where `DEV` is false.
  ...(import.meta.env.DEV
    ? [
        page(
          COMPONENT_PAGE,
          lazyRouteComponent(() => import("./ComponentPage"), "ComponentPage"),
        ),
      ]
    : []),
];
