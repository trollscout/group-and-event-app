import type { AnyRoute } from "@tanstack/react-router";
import type { ComponentType, ReactElement } from "react";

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
  /** The module's card on the start page, for what a member needs to know or do now. Usually a `Card` with a few
   * rows that lead on. The start page is there when a member sees two or more such cards, and opens often: so
   * leave out what is recorded each time someone reads it. */
  startCard?: ComponentType;
};

const found = import.meta.glob<WebModule>("/modules/*/web/index.tsx", {
  eager: true,
  import: "default",
});

/** Every module in the app's folder. The installation decides which of them are used. */
export const webModules = Object.values(found);
