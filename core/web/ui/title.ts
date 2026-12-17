import { useLayoutEffect, useSyncExternalStore } from "react";

// What the page showing now is called. Kept outside React's tree, because the page that names itself and
// the top bar that shows the name sit on opposite sides of the router's outlet.
let current: string | undefined;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function set(title: string | undefined) {
  current = title;
  document.title = title ?? "Hälsoappen";
  for (const listener of listeners) listener();
}

/** Name the page, for the top bar and the browser tab. Before paint, so the bar never shows the old name. */
export function useDeclareTitle(title: string) {
  useLayoutEffect(() => {
    set(title);
    return () => set(undefined);
  }, [title]);
}

export const usePageTitle = () => useSyncExternalStore(subscribe, () => current);
