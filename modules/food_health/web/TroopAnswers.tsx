import { api, Notice, Page, read, rootRoute } from "@core";
import { useQuery } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { AnswerList } from "./AnswerList";
import { refused, useFoodHealthForm } from "./form";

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
  if (refused(troop.error) || !troop.data || !form.data)
    return (
      <Page title="Avdelning" back={back}>
        <Notice tone="danger" alert>
          Avdelningen gick inte att hämta, eller så leder du den inte.
        </Notice>
      </Page>
    );
  const { name, scouts } = troop.data;
  return (
    <Page title={name} back={back}>
      <AnswerList form={form.data} people={scouts} />
    </Page>
  );
}
