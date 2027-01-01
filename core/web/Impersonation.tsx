import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, read } from "./backend/client";
import type { components } from "./backend/schema";
import { NotFound } from "./Profile";
import { useInstallation, useMe } from "./session";
import { Card, Choice, Initials, Loaded, Notice, Page, Row, SearchList } from "./ui/components";

type Target = components["schemas"]["Target"];

const inTheGroup = ({ roles_in, troop }: Target) =>
  roles_in.length > 0 ? `Har en roll i ${roles_in.join(", ")}` : (troop ?? "Ingen avdelning");

const atTheEvent = ({ home_group, roles }: Target) => [home_group ?? "Ingen kår", ...roles].join(", ");

/** Choose a member to see the app as. Only in test versions, and the back-end decides where that is. */
export function Impersonation() {
  const { may_impersonate } = useMe();
  if (!may_impersonate) return <NotFound />;
  return <Choose />;
}

function Choose() {
  const installation = useInstallation();
  const atEvent = installation.data?.people_from === "project";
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

  return (
    <Page title="Visa som någon annan" back={{ label: "Profil", to: "/profile" }}>
      <p className="hint">
        Du ser och kan göra precis det som personen kan, tills du går tillbaka till dig själv.
      </p>
      {installation.data?.email_login && (
        <Choice
          type="checkbox"
          label="Visa som inloggad med e-post i stället för med ScoutID"
          description="Detta kan ge lägre behörighet."
          checked={byEmail}
          onChange={(event) => setByEmail(event.target.checked)}
        />
      )}
      {become.isError && (
        <Notice tone="danger" alert>
          Det gick inte att byta. Försök igen.
        </Notice>
      )}
      <Loaded query={targets} failed="Listan gick inte att hämta.">
        {(members) => (
          <SearchList
            label={`Sök på namn, medlemsnummer${atEvent ? ", kår eller roll" : " eller avdelning"}`}
            items={members}
            textOf={({ name, member_no, troop, roles_in, home_group, roles }) =>
              [name, member_no, troop, ...roles_in, home_group, ...roles].join(" ")
            }
          >
            {(found) => (
              <Card title={atEvent ? "Deltagare" : "Medlemmar"} aside={found.length}>
                {found.map((target) => (
                  <Row
                    key={target.member_no}
                    leading={<Initials name={target.name} />}
                    disabled={become.isPending}
                    onPress={() => become.mutate(target.member_no)}
                  >
                    <strong>{target.name}</strong>
                    <small>{atEvent ? atTheEvent(target) : inTheGroup(target)}</small>
                  </Row>
                ))}
              </Card>
            )}
          </SearchList>
        )}
      </Loaded>
    </Page>
  );
}
