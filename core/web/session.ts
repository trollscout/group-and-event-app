import { useQuery } from "@tanstack/react-query";
import { useLocation } from "@tanstack/react-router";
import { createContext, useContext } from "react";
import { api, read } from "./backend/client";
import type { components } from "./backend/schema";

export type Me = components["schemas"]["Me"];
export type Installation = components["schemas"]["Installation"];

export const MeContext = createContext<Me | null>(null);

/** The signed-in person. Nothing of a module is drawn before someone is signed in. */
export function useMe(): Me {
  const me = useContext(MeContext);
  if (me === null) throw new Error("useMe needs someone to be signed in");
  return me;
}

export const useInstallation = () =>
  useQuery({ queryKey: ["installation"], queryFn: () => read(api.GET("/api/installation")) });

/** The address of the page someone is on, to come back to after signing in. */
export function useThisPage(): string {
  const url = new URL(useLocation({ select: (location) => location.href }), window.location.origin);
  // Says that the last try failed, which the next one should not repeat.
  url.searchParams.delete("login");
  return url.pathname + url.search + url.hash;
}

/** Where to sign in with ScoutID and come back to the same page. */
export function useScoutIdLink(): string {
  const page = useThisPage();
  return page === "/" ? "/auth/login" : `/auth/login?to=${encodeURIComponent(page)}`;
}

/** The modules this person sees, each with its menu entry. Asked for only once someone is signed in. */
export const useShownModules = (signedIn: boolean) =>
  useQuery({
    queryKey: ["menu"],
    queryFn: () => read(api.GET("/api/menu")),
    enabled: signedIn,
    // The profile is drawn also when the menu failed. Asking again as it opens would set the menu back to
    // pending, which takes the profile away, which ends the asking, and so on.
    retryOnMount: false,
  });

export const useSignedIn = () => useQuery({ queryKey: ["me"], queryFn: () => read(api.GET("/api/me")) });
