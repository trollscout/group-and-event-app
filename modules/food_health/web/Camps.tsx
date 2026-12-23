import { api, Card, Notice, Page, ParticipantsIcon, Row, read, rootRoute } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { AnswerList } from "./AnswerList";
import { refused, useFoodHealthForm } from "./form";

export const campRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/food_health/camps/$campId",
  component: CampAnswers,
});

const back = { label: "Mat och hälsa", to: "/food_health" };

const day = (date: string) => new Date(`${date}T12:00`).toLocaleDateString("sv-SE", { dateStyle: "long" });
const period = ({ starts_on, ends_on }: { starts_on: string; ends_on: string }) =>
  starts_on === ends_on ? day(starts_on) : `${day(starts_on)} – ${day(ends_on)}`;

/** The way to each camp the member may read. Nothing at all for everyone else. */
export function Camps() {
  const camps = useQuery({
    queryKey: ["food_health", "camps"],
    queryFn: () => read(api.GET("/api/food_health/camps")),
  });
  if (!camps.data?.length) return null;
  return (
    <Card title="Läger">
      {camps.data.map((camp) => (
        <Row key={camp.camp_id} leading={<ParticipantsIcon />} to={`/food_health/camps/${camp.camp_id}`}>
          <strong>{camp.name}</strong>
          <small>{period(camp)}</small>
        </Row>
      ))}
    </Card>
  );
}

/** What those who take part in a camp have answered, for the camp roles. */
function CampAnswers() {
  const camp_id = Number(campRoute.useParams().campId);
  const form = useFoodHealthForm();
  const camp = useQuery({
    queryKey: ["food_health", "camp", camp_id],
    queryFn: () => read(api.GET("/api/food_health/camps/{camp_id}", { params: { path: { camp_id } } })),
    // Every read is recorded, so coming back to the window should not count as another one.
    refetchOnWindowFocus: false,
  });
  if (camp.isPending || form.isPending)
    return (
      <Page title="Läger" back={back}>
        {null}
      </Page>
    );
  if (refused(camp.error) || !camp.data || !form.data)
    return (
      <Page title="Läger" back={back}>
        <Notice tone="danger" alert>
          {refused(camp.error)
            ? "Lägret finns inte, är avslutat eller kräver en lägerroll."
            : "Deltagarna gick inte att hämta just nu. Lägeransvarig ser varför under Läger."}
        </Notice>
      </Page>
    );
  const { participants, unknown, unknown_in, only_food } = camp.data;
  return (
    <Page title={camp.data.camp.name} back={back}>
      <p>
        {period(camp.data.camp)}. Svaren går att läsa till och med {day(camp.data.camp.readable_until)}.
      </p>
      {only_food && <Notice>Du ser bara svaren om mat.</Notice>}
      {unknown.length > 0 && (
        <Notice tone="caution">
          Alla anmälda visas inte, för några finns inte i Scoutnet.{" "}
          {unknown_in === "sheet" ? "Rad i arket: " : "Medlemsnummer: "}
          {unknown.join(", ")}.
        </Notice>
      )}
      {participants.length ? (
        <AnswerList form={form.data} people={participants} />
      ) : (
        <Notice>Lägret har inga deltagare än.</Notice>
      )}
    </Page>
  );
}
