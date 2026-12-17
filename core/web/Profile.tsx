import { Navigate } from "@tanstack/react-router";
import { type Me, useMe, useShownModules } from "./session";
import { Button, Callout, Card, Initials, Page } from "./ui/components";
import { PersonIcon } from "./ui/icons";

const ADDRESS_FIELDS = {
  guardian_1: "vårdnadshavare 1:s adress",
  guardian_2: "vårdnadshavare 2:s adress",
  own: "din egen adress",
};

export const signedInWith = (me: Me) =>
  me.signed_in_with === "email" ? "Inloggad med e-post" : "Inloggad med ScoutID";

/** Who is signed in, and how, with the way out. */
export function Profile() {
  const me = useMe();
  const shown = useShownModules(true).data ?? [];
  // With one entry a phone has no menu bar, so this is the way back. With more, the bar is there.
  const only = shown.length === 1 ? shown[0] : undefined;
  return (
    <Page title="Profil" back={only && { label: only.label, to: only.path }}>
      <Card>
        <div className="stack">
          <div className="profile-card">
            <Initials name={me.name} />
            <div>
              <strong>{me.name}</strong>
              <span className="hint">
                {signedInWith(me)}
                {me.address_field && `, ${ADDRESS_FIELDS[me.address_field]}`}
              </span>
            </div>
          </div>
          {me.impersonated && (
            <Callout icon={<PersonIcon />} title="Du ser appen som">
              {me.name}
            </Callout>
          )}
        </div>
      </Card>
      <div className="actions">
        {me.may_impersonate && (
          <Button variant="secondary" to="/impersonation" label="Visa som någon annan" />
        )}
        <SignOut />
      </div>
    </Page>
  );
}

/** Sign out. A form, because the back-end ends the session on a POST. */
export const SignOut = () => (
  <form method="post" action="/auth/logout">
    <Button submit label="Logga ut" />
  </form>
);

/** The start page leads to the first thing in the menu, since every page so far belongs to a module. */
export function Home() {
  const shown = useShownModules(true);
  const first = shown.data?.[0];
  if (first) return <Navigate to={first.path} replace />;
  return (
    <Page title="Välkommen">
      <p>Här finns inget för dig än.</p>
    </Page>
  );
}

export const NotFound = () => (
  <Page title="Sidan finns inte">
    <p>Adressen leder ingenstans, eller till något du inte har tillgång till.</p>
    <div className="actions">
      <Button to="/" label="Till startsidan" />
    </div>
  </Page>
);
