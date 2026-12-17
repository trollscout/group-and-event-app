import type { AnyRoute } from "@tanstack/react-router";
import type { ReactElement } from "react";

/**
 * The front-end half of a feature. `modules/<name>/web/index.tsx` exports one as its default.
 * Its one menu entry comes from the back-end half, which also decides whether the module is shown at all.
 */
export type WebModule = {
  /** The name of the module's folder, which is also its name in the back-end. */
  name: string;
  /** The module's pages, made with `createRoute` under `rootRoute` from "@core". Every address starts with
   * the module's name, which is how the core knows whose page an address is. */
  routes: AnyRoute[];
  /** The icon beside the module's menu entry. */
  icon: ReactElement;
};

const found = import.meta.glob<WebModule>("../../modules/*/web/index.tsx", {
  eager: true,
  import: "default",
});

/** Every module in the repository. The installation decides which of them are used. */
export const webModules = Object.values(found);
