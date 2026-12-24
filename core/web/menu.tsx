/** What the signed-in member finds in the menus, and the two pages that lead on to it: the start page and
 * the rest of a phone's menu. */

import { Navigate, useRouter } from "@tanstack/react-router";
import type { ReactElement } from "react";
import type { RouterContext } from "./routes";
import { useShownModules } from "./session";
import { Card, Empty, Page, Row } from "./ui/components";
import { HomeIcon, MoreIcon } from "./ui/icons";

/** One entry in the menus. */
export type Entry = { path: string; label: string; icon: ReactElement };

/** As many as a phone's bar has room for. */
const TABS = 5;
const MORE: Entry = { path: "/more", label: "Mer", icon: <MoreIcon /> };

/** The modules the back-end showed, in its order, each with what its front-end half brings. */
export function useMenu() {
  const shown = useShownModules(true);
  const { modules } = useRouter().options.context as RouterContext;
  const names = (shown.data ?? []).map(({ name }) => name);
  const find = (name: string) => modules.find((web) => web.name === name);
  const cards = names.flatMap((name) => {
    const startCard = find(name)?.startCard;
    return startCard ? [{ name, StartCard: startCard }] : [];
  });
  const entries: Entry[] = (shown.data ?? []).map(({ path, label, name }) => ({
    path,
    label,
    icon: find(name)?.icon ?? <HomeIcon />,
  }));
  // One card alone would only stand between the member and the module it leads to.
  const hasStart = cards.length > 1;
  if (hasStart) entries.unshift({ path: "/", label: "Start", icon: <HomeIcon /> });
  const fits = entries.length <= TABS;
  return {
    isPending: shown.isPending,
    isError: shown.isError,
    names,
    entries,
    /** The entries in a phone's bar, and those that are a press further away, behind "Mer". */
    tabs: fits ? entries : [...entries.slice(0, TABS - 1), MORE],
    rest: fits ? [] : entries.slice(TABS - 1),
    cards: hasStart ? cards : [],
  };
}

/** A card from each module that has one, or else the first module. */
export function Home() {
  const { entries, cards } = useMenu();
  const first = entries[0];
  if (cards.length)
    return (
      <Page title="Välkommen">
        {cards.map(({ name, StartCard }) => (
          <StartCard key={name} />
        ))}
      </Page>
    );
  if (first) return <Navigate to={first.path} replace />;
  return (
    <Page title="Välkommen">
      <Empty>Här finns inget för dig än.</Empty>
    </Page>
  );
}

/** What a phone's bar has no room for. */
export function More() {
  const { entries, rest } = useMenu();
  return (
    <Page title="Mer">
      <Card>
        {/* All of them when nothing is left out, such as for an address kept from before. */}
        {(rest.length ? rest : entries).map(({ path, label, icon }) => (
          <Row key={path} leading={icon} to={path}>
            <strong>{label}</strong>
          </Row>
        ))}
      </Card>
    </Page>
  );
}
