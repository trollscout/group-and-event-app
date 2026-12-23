import { ApiError, api, Card, FormAnswers, Initials, Notice, Page, Row, read, rootRoute, Tag } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { useFoodHealthForm } from "./form";

export const troopAnswersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/food_health/troops/$troopId",
  component: TroopAnswers,
});

const back = { label: "Mat och hälsa", to: "/food_health" };

/** What the scouts in a troop have answered, for the troop's leaders. */
function TroopAnswers() {
  const troop_id = Number(troopAnswersRoute.useParams().troopId);
  const form = useFoodHealthForm();
  const troop = useQuery({
    queryKey: ["food_health", "troop", troop_id],
    queryFn: () => read(api.GET("/api/food_health/troops/{troop_id}", { params: { path: { troop_id } } })),
    // Every read is recorded, so coming back to the window should not count as another one.
    refetchOnWindowFocus: false,
  });

  if (troop.isPending || form.isPending)
    return (
      <Page title="Avdelning" back={back}>
        {null}
      </Page>
    );
  // React Query keeps what it fetched before when a new fetch fails. That helps where the connection is bad,
  // but someone who is refused now, such as a former leader, should not go on reading.
  const refused = troop.error instanceof ApiError && troop.error.status < 500;
  if (refused || !troop.data || !form.data)
    return (
      <Page title="Avdelning" back={back}>
        <Notice tone="danger" alert>
          Avdelningen gick inte att hämta, eller så leder du den inte.
        </Notice>
      </Page>
    );
  const { name, scouts } = troop.data;
  const answered = scouts.filter((scout) => scout.answer !== null).length;
  return (
    <Page title={name} back={back}>
      <Card title={form.data.title} aside={`${answered} av ${scouts.length} har svarat`}>
        {scouts.map(({ member_no, name, answer }) => (
          <Row
            key={member_no}
            leading={<Initials name={name} />}
            trailing={answer === null && <Tag tone="caution">Har inte svarat</Tag>}
          >
            <strong>{name}</strong>
            {answer !== null && <FormAnswers form={form.data} answers={answer.answers} />}
          </Row>
        ))}
      </Card>
    </Page>
  );
}
