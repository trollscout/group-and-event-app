import { createRouter, type RouterHistory } from "@tanstack/react-router";
import { webModules } from "./module";
import { coreRoutes, rootRoute } from "./routes";

/** Every page of every module in the repository. Which modules someone may open is the back-end's to say,
 * and the shell asks it before drawing a module's page. A test passes a history of its own. */
export function createAppRouter(history?: RouterHistory) {
  const routeTree = rootRoute.addChildren([...coreRoutes, ...webModules.flatMap((module) => module.routes)]);
  return createRouter({ routeTree, context: { modules: webModules }, history });
}
