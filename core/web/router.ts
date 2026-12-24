import { createRouter, type RouterHistory } from "@tanstack/react-router";
import { webModules } from "./module";
import { coreRoutes, rootRoute } from "./routes";

/** Every page of every module in the repository. Which modules someone may open is the back-end's to say,
 * and the shell asks it before drawing a module's page. A test passes a history of its own. */
export function createAppRouter(history?: RouterHistory) {
  const routeTree = rootRoute.addChildren([...coreRoutes, ...webModules.flatMap((module) => module.routes)]);
  // The page behind each step in the browser's history, as far as this visit knows. A reload forgets them.
  const steps: string[] = [];
  const router = createRouter({
    routeTree,
    history,
    context: {
      modules: webModules,
      previousPath: () => steps[router.history.location.state.__TSR_index - 1],
    },
    // A new page starts at its top, and going back finds the place one left. On a wide screen it is the page's
    // column that scrolls, not the window.
    scrollRestoration: true,
    scrollToTopSelectors: [".page"],
  });
  router.subscribe("onResolved", ({ toLocation }) => {
    steps[toLocation.state.__TSR_index] = toLocation.pathname;
  });
  return router;
}
