import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, read } from "./backend/client";
import { NotFound } from "./Profile";
import { useMe } from "./session";
import { Card, Choice, Initials, Notice, Page, Row } from "./ui/components";

/** Choose a member to see the app as. Only in test versions, and the back-end decides where that is. */
export function Impersonation() {
  const { may_impersonate } = useMe();
  if (!may_impersonate) return <NotFound />;
  return <Choose />;
}

function Choose() {
  const [search, setSearch] = useState("");
  const [byEmail, setByEmail] = useState(false);
  const targets = useQuery({
    queryKey: ["impersonation"],
    queryFn: () => read(api.GET("/api/impersonation")),
  });
  const become = useMutation({
    mutationFn: (member_no: number) =>
      read(
        api.POST("/api/impersonation", {
          body: { member_no, signed_in_with: byEmail ? "email" : "scoutid" },
        }),
      ),
    // Loads the page anew, because everything on it was read as the person we were before.
    onSuccess: () => window.location.assign("/"),
  });

  const words = search.toLowerCase().split(/\s+/);
  const found = (targets.data ?? []).filter((target) => {
    const text = [target.name, target.member_no, target.troop, ...target.roles_in].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });
  return (
    <Page title="Visa som någon annan" back={{ label: "Profil", to: "/profile" }}>
      <p className="hint">
        Du ser och kan göra precis det som personen kan, tills du går tillbaka till dig själv.
      </p>
      <div className="stack">
        <label>
          Sök på namn, medlemsnummer eller avdelning
          <input type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
        </label>
        <Choice
          type="checkbox"
          label="Som inloggad med e-post"
          description="För att se vad som finns kvar utan ScoutID."
          checked={byEmail}
          onChange={(event) => setByEmail(event.target.checked)}
        />
      </div>
      {become.isError && (
        <Notice tone="danger" alert>
          Det gick inte att byta. Försök igen.
        </Notice>
      )}
      {targets.isError ? (
        <Notice tone="danger" alert>
          Det gick inte att hämta medlemmarna. Försök igen om en stund.
        </Notice>
      ) : targets.isPending ? null : found.length === 0 ? (
        <p>Ingen medlem matchar sökningen.</p>
      ) : (
        <Card title="Medlemmar" aside={found.length}>
          {found.map((target) => (
            <Row
              key={target.member_no}
              leading={<Initials name={target.name} />}
              disabled={become.isPending}
              onPress={() => become.mutate(target.member_no)}
            >
              <strong>{target.name}</strong>
              <small>
                {target.roles_in.length > 0
                  ? `Har en roll i ${target.roles_in.join(", ")}`
                  : (target.troop ?? "Ingen avdelning")}
              </small>
            </Row>
          ))}
        </Card>
      )}
    </Page>
  );
}
