import { useMutation } from "@tanstack/react-query";
import { Link, Outlet, useLocation, useRouter } from "@tanstack/react-router";
import { type ReactNode, useEffect, useState } from "react";
import { ApiError, api, read } from "./backend/client";
import { EmailLogin } from "./EmailLogin";
import { type Entry, useMenu } from "./menu";
import type { WebModule } from "./module";
import { NotFound, SignOut, signedInWith } from "./Profile";
import type { RouterContext } from "./routes";
import {
  type Installation,
  type Me,
  MeContext,
  useInstallation,
  useScoutIdLink,
  useSignedIn,
} from "./session";
import { Button, Notice } from "./ui/components";
import { appDescription, appName, usePageTitle } from "./ui/title";

/** Every shared component, for those who build pages. In development only (core/web/routes.tsx). */
export const COMPONENT_PAGE = "/ui";

/** The page around every other. */
export function Shell() {
  const { pathname } = useLocation();
  // Asks the back-end nothing, so it can be read without the group's keys.
  if (import.meta.env.DEV && pathname === COMPONENT_PAGE)
    return (
      <div className="page">
        <main>
          <Outlet />
        </main>
      </div>
    );
  return <App pathname={pathname} />;
}

/** Nothing of a module is drawn before the back-end has said who is signed in and which modules they see. */
function App({ pathname }: { pathname: string }) {
  const installation = useInstallation();
  const me = useSignedIn();

  // Nothing at all while asking, so a signed-in member never sees the sign-in page flash by.
  if (installation.isPending || me.isPending) return null;
  if (installation.isError)
    return (
      <SignInFrame>
        <Problem />
      </SignInFrame>
    );
  const { demo } = installation.data;

  let page: ReactNode;
  if (pathname === "/email-link") {
    // Whoever follows a link signs in anew, whether or not someone is already signed in.
    page = (
      <SignInFrame installation={installation.data}>
        <Outlet />
      </SignInFrame>
    );
  } else if (!me.data) {
    page = (
      <SignInFrame installation={installation.data}>
        <NotSignedIn error={me.error} installation={installation.data} />
      </SignInFrame>
    );
  } else {
    page = (
      <MeContext value={me.data}>
        <SignedIn me={me.data} installation={installation.data} />
      </MeContext>
    );
  }
  return (
    <div className="app">
      {installation.data.logo && <link rel="icon" href={LOGO} />}
      {demo && (
        <p className="demo">
          <span>Testversion. Skriv inga riktiga uppgifter här.</span>
        </p>
      )}
      {page}
    </div>
  );
}

function SignedIn({ me, installation }: { me: Me; installation: Installation }) {
  const { pathname } = useLocation();
  const { modules } = useRouter().options.context as RouterContext;
  const menu = useMenu();
  const title = usePageTitle();
  // A module's deeper pages, such as a troop, light up the module's entry.
  const isCurrent = ({ path }: Entry) => pathname === path || pathname.startsWith(`${path}/`);
  const current = menu.entries.find(isCurrent)?.path;
  // What is behind "Mer" lights that up.
  const currentTab = menu.rest.some(isCurrent) ? "/more" : menu.tabs.find(isCurrent)?.path;

  let content: ReactNode;
  if (menu.isPending) content = null;
  // The profile holds the way out, so it stays when the menu cannot be read.
  else if (menu.isError && pathname !== "/profile") content = <Problem />;
  else if (isHidden(pathname, modules, menu.names)) content = <NotFound />;
  else content = <Outlet />;

  return (
    <div className="shell">
      <aside className="sidemenu">
        <Link to="/" className="wordmark">
          {installation.logo && <Logo className="wordmark-logo" />}
          <span>
            {installation.group_name}
            {appName !== installation.group_name && <small>{appName}</small>}
          </span>
        </Link>
        {menu.entries.length > 0 && (
          <nav className="sidemenu-items" aria-label="Meny">
            {menu.entries.map((entry) => (
              <MenuLink key={entry.path} entry={entry} current={current} />
            ))}
          </nav>
        )}
        <div className="sidemenu-footer">
          <ProfilePill me={me} pathname={pathname} />
        </div>
      </aside>
      <div className="page">
        <TopBar title={title ?? installation.group_name} logo={installation.logo}>
          <ProfilePill me={me} pathname={pathname} compact />
        </TopBar>
        <main>
          <Banners me={me} />
          {content}
        </main>
      </div>
      {/* A bar with one tab is no choice, so the side menu alone carries a single entry, and the profile
          leads back to it on a phone. */}
      {menu.tabs.length > 1 && (
        <nav className="tabstrip" aria-label="Meny">
          {menu.tabs.map((entry) => (
            <MenuLink key={entry.path} entry={entry} current={currentTab} />
          ))}
        </nav>
      )}
    </div>
  );
}

/** A page of a module this person may not see: the back-end refuses its data anyway, and this way the
 * address answers as one that does not exist, as the back-end does. */
function isHidden(pathname: string, modules: WebModule[], shown: string[]) {
  const name = pathname.split("/")[1];
  return modules.some((module) => module.name === name) && !shown.includes(name ?? "");
}

const MenuLink = ({ entry, current }: { entry: Entry; current: string | undefined }) => (
  // Exact, so that the router leaves the marking to `current`.
  <Link
    to={entry.path}
    activeOptions={{ exact: true }}
    aria-current={entry.path === current ? "page" : undefined}
  >
    {entry.icon}
    <span>{entry.label}</span>
  </Link>
);

/** What a signed-in member should keep in mind on every page. */
function Banners({ me }: { me: Me }) {
  const scoutIdLink = useScoutIdLink();
  if (!me.impersonated && !me.more_with_scoutid) return null;
  return (
    <div className="banners">
      {me.impersonated && <Impersonated me={me} />}
      {me.more_with_scoutid && (
        <Notice>
          <p>
            Du har loggat in med e-post och ser bara dina egna uppgifter.{" "}
            <a className="text-link" href={scoutIdLink}>
              Logga in med ScoutID
            </a>{" "}
            för att se allt du har tillgång till, till exempel en avdelning du leder.
          </p>
        </Notice>
      )}
    </div>
  );
}

/** Says whose eyes we see with, and offers the way back. */
function Impersonated({ me }: { me: Me }) {
  const stop = useMutation({
    mutationFn: () => read(api.DELETE("/api/impersonation")),
    // Loads the page anew, because everything on it was read as the person we were before.
    onSuccess: () => window.location.assign("/"),
  });
  return (
    <Notice tone="caution">
      <span>
        Du ser appen som {me.name}
        {me.signed_in_with === "email" && ", inloggad med e-post"}.
      </span>
      <div className="actions">
        <Button
          variant="secondary"
          label="Tillbaka till mig själv"
          disabled={stop.isPending}
          onPress={() => stop.mutate()}
        />
      </div>
      {stop.isError && <span role="alert">Det gick inte. Försök igen eller logga ut.</span>}
    </Notice>
  );
}

/** Who is signed in, as the way to their own page: a pill in the side menu, the initials alone in the top
 * bar on a phone. */
function ProfilePill({ me, pathname, compact }: { me: Me; pathname: string; compact?: boolean }) {
  const isCurrent = pathname === "/profile" || pathname === "/impersonation";
  return (
    <Link
      to="/profile"
      className={compact ? "profile-compact" : "profile"}
      aria-label={`Profil för ${me.name}`}
      aria-current={isCurrent ? "page" : undefined}
    >
      <span className="profile-avatar" aria-hidden="true">
        {initialsOf(me.name)}
      </span>
      {!compact && (
        <span className="profile-person">
          <strong>{me.name}</strong>
          <small>{signedInWith(me)}</small>
        </span>
      )}
    </Link>
  );
}

const initialsOf = (name: string) =>
  name
    .split(/\s+/u)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0))
    .join("")
    .toLocaleUpperCase("sv");

/** The bar across a phone's top edge: see-through over the page's own heading, and a frosted strip with
 * the title small once the heading has scrolled away. Its copy of the title is hidden from screen readers,
 * which already have the page's own. */
function TopBar({ title, logo, children }: { title: string; logo: boolean; children: ReactNode }) {
  const condensed = useIsCondensed();
  return (
    <header className={condensed ? "topbar is-condensed" : "topbar"}>
      {logo && <Logo className="topbar-logo" />}
      <span className="topbar-title" aria-hidden="true">
        {title}
      </span>
      <div className="topbar-trailing">{children}</div>
    </header>
  );
}

function useIsCondensed() {
  const [condensed, setCondensed] = useState(false);
  useEffect(() => {
    // Two thresholds, because condensing itself shortens the page and would otherwise flip straight back.
    const onScroll = () => setCondensed((was) => (was ? window.scrollY > 8 : window.scrollY > 28));
    onScroll();
    addEventListener("scroll", onScroll, { passive: true });
    return () => removeEventListener("scroll", onScroll);
  }, []);
  return condensed;
}

/** The page for whoever is not signed in: the group's name on a blue field, and the way in beside it. */
function SignInFrame({ installation, children }: { installation?: Installation; children: ReactNode }) {
  return (
    <div className="sign-in">
      <div className="sign-in-hero">
        {installation?.logo && <Logo className="sign-in-logo" />}
        <span className="sign-in-wordmark">{installation?.group_name}</span>
      </div>
      <div className="sign-in-body">{children}</div>
    </div>
  );
}

const LOGO = "/api/logo";

/** The group's logo. Its name always stands beside it, so it says nothing to a screen reader. */
const Logo = ({ className }: { className: string }) => <img src={LOGO} alt="" className={className} />;

const isNotMember = (error: Error | null) => error instanceof ApiError && error.reason === "not_a_member";

function NotSignedIn({ error, installation }: { error: Error | null; installation: Installation }) {
  const search = useLocation({ select: (location) => location.search as Record<string, unknown> });
  const scoutIdLink = useScoutIdLink();
  if (isNotMember(error))
    return (
      <div className="sign-in-text">
        <h1 className="sign-in-title">Du är inte med här</h1>
        <p className="sign-in-pitch">
          {installation.people_from === "project"
            ? `Du är inloggad, men appen hittar varken en bekräftad anmälan till ${installation.group_name} eller en roll i projektet i Scoutnet.`
            : `Du är inloggad, men du är inte medlem i ${installation.group_name}.`}
        </p>
        <SignOut />
      </div>
    );
  if (!(error instanceof ApiError) || error.status !== 401)
    // The session may still be there, as when the member list cannot be read, so the way out stays.
    return (
      <div className="sign-in-action stack">
        <Problem />
        <SignOut />
      </div>
    );
  return (
    <>
      <div className="sign-in-text">
        <h1 className="sign-in-title">{appName ? `Välkommen till ${appName}` : "Välkommen"}</h1>
        {appDescription && <p className="sign-in-pitch">{appDescription}</p>}
      </div>
      <div className="sign-in-action stack">
        {search.login === "failed" && (
          <Notice tone="danger" alert>
            Inloggningen gick inte igenom. Försök igen.
          </Notice>
        )}
        <Button href={scoutIdLink} label="Logga in med ScoutID" />
        <p className="hint">Samma inloggning som till Scoutnet.</p>
      </div>
      {installation.email_login && <EmailLogin contact={installation.contact_email} />}
    </>
  );
}

const Problem = () => (
  <Notice tone="danger" alert>
    Något gick fel. Försök igen om en stund.
  </Notice>
);
