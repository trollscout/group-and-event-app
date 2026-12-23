import {
  type Answers,
  ApiError,
  api,
  Button,
  Card,
  FormAnswers,
  FormFields,
  type FormProblem,
  formProblems,
  Notice,
  Page,
  ParticipantsIcon,
  Row,
  read,
  rootRoute,
  shownAnswers,
  useMe,
} from "@core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { Camps } from "./Camps";
import { useFoodHealthForm } from "./form";

const ADDRESS_FIELDS = {
  guardian_1: "vårdnadshavare 1:s adress",
  guardian_2: "vårdnadshavare 2:s adress",
  own: "medlemmens egen adress",
};

export const myAnswersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/food_health",
  // The tab shown, so that a reload keeps it. A section id, or the first section if it is no such id.
  validateSearch: (search: Record<string, unknown>): { del?: string } =>
    typeof search.del === "string" ? { del: search.del } : {},
  component: MyAnswers,
});

/** What was written since the form was opened. */
type Draft = {
  answers: Answers;
  /** `updated_at` of the saved answer the member has seen, or null if there was none. Kept here because the
   * page can fetch a newer one by itself, such as when the connection comes back. */
  based_on: string | null;
  /** Someone else changed the saved answer, so it is shown beside what was written here. */
  overtaken: boolean;
};

const changedSince = (error: unknown) => error instanceof ApiError && error.status === 409;

/** The form where someone fills in their own food and health information, and for a leader the troops and
 * camps they may read. */
function MyAnswers() {
  const { member_no } = useMe();
  const params = { path: { member_no } };
  const queries = useQueryClient();
  const queryKey = ["food_health", "member", member_no];
  // Null while nothing is written, when the form shows the saved answer.
  const [draft, setDraft] = useState<Draft | null>(null);
  const [problems, setProblems] = useState<FormProblem[]>([]);
  const form = useFoodHealthForm();
  const { del } = myAnswersRoute.useSearch();
  const navigate = myAnswersRoute.useNavigate();
  // Replaced rather than pushed, so the back button leaves the page instead of going through the tabs.
  const showSection = (id: string) => navigate({ search: { del: id }, replace: true });
  const mine = useQuery({
    queryKey,
    queryFn: () => read(api.GET("/api/food_health/members/{member_no}", { params })),
    // Every read is recorded, so coming back to the window should not count as another one.
    refetchOnWindowFocus: false,
  });
  const saved = mine.data?.answer ?? null;
  const seen = draft ? draft.based_on : (saved?.updated_at ?? null);
  /** After a refusal because of a newer answer: fetch it, and show it beside the draft if there is one. Only
   * then may the next save or removal be based on it. */
  const showNewer = async (unsaved: Answers | null, based_on: string | null) => {
    await queries.invalidateQueries({ queryKey });
    const newer = queries.getQueryData<typeof mine.data>(queryKey)?.answer?.updated_at ?? null;
    // Unchanged if it could not be fetched. Then the next try is refused too.
    if (unsaved && newer !== based_on) setDraft({ answers: unsaved, based_on: newer, overtaken: true });
  };
  const save = useMutation({
    // `based_on` goes along from the click, since a save made offline is sent when the connection is back.
    mutationFn: (body: { answers: Answers; based_on: string | null }) =>
      read(
        api.PUT("/api/food_health/members/{member_no}", {
          params,
          body,
        }),
      ),
    onSuccess: async () => {
      setProblems([]);
      await queries.invalidateQueries({ queryKey });
      // The form now shows what was kept, as the back-end tidied it.
      setDraft(null);
    },
    onError: (error, sent) => {
      setProblems(formProblems(error));
      if (changedSince(error)) return showNewer(draft?.answers ?? sent.answers, sent.based_on);
    },
  });
  const remove = useMutation({
    mutationFn: (based_on: string) =>
      read(
        api.DELETE("/api/food_health/members/{member_no}", { params: { ...params, query: { based_on } } }),
      ),
    onSuccess: async () => {
      setProblems([]);
      save.reset();
      await queries.invalidateQueries({ queryKey });
      setDraft(null);
    },
    // Someone else saved meanwhile. Their answer is shown, so nothing is removed unseen.
    onError: (error, based_on) =>
      changedSince(error) ? showNewer(draft?.answers ?? null, based_on) : undefined,
  });

  if (mine.isPending || form.isPending) return <Page title="Mat och hälsa">{null}</Page>;
  if (!mine.data || !form.data)
    return (
      <Page title="Mat och hälsa">
        <Notice tone="danger" alert>
          Dina uppgifter gick inte att hämta.
        </Notice>
      </Page>
    );
  const value = draft?.answers ?? saved?.answers ?? {};
  const overtaken = draft?.overtaken ?? false;
  const busy = save.isPending || remove.isPending;
  // Not a form action, because React empties the form after one, also when saving failed.
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    remove.reset();
    save.mutate({ answers: shownAnswers(form.data, value), based_on: seen });
  };
  const edit = (answers: Answers) => {
    save.reset();
    remove.reset();
    setDraft({ answers, based_on: seen, overtaken });
  };
  const removeAll = () => {
    if (seen && window.confirm("Vill du ta bort alla svar om mat och hälsa? Det går inte att ångra."))
      remove.mutate(seen);
  };
  const status = () => {
    if (remove.isSuccess) return "Alla svar är borttagna.";
    if (remove.isError)
      return changedSince(remove.error)
        ? "Någon annan ändrade svaren nyss. Titta på dem innan du tar bort dem."
        : "Det gick inte att ta bort svaren. Försök igen.";
    if (save.isSuccess) return "Sparat.";
    if (save.isError && !overtaken)
      return problems.length
        ? "Rätta det som är markerat och spara igen."
        : "Det gick inte att spara. Försök igen.";
    if (save.isIdle || overtaken)
      return saved ? `Senast ändrat ${changed(saved)}.` : "Du har inte svarat än.";
    return null;
  };
  return (
    <Page title="Mat och hälsa">
      {overtaken && !saved && (
        <Notice tone="caution" alert>
          Någon annan tog bort svaren medan du skrev. Det du skrev finns kvar i formuläret. Spara igen om det
          ska gälla.
        </Notice>
      )}
      {overtaken && saved && (
        <Notice tone="caution" alert>
          <p>
            Någon annan sparade ett nytt svar medan du skrev. Det du skrev finns kvar i fältet. Spara igen om
            det ska gälla i stället.
          </p>
          <p>Det nya svaret, {changed(saved)}:</p>
          <FormAnswers form={form.data} answers={saved.answers} />
        </Notice>
      )}
      <form className="form-sections" onSubmit={submit}>
        {/* Locked while saving, since the form then shows what was saved and would drop anything newer. */}
        <fieldset className="form-sections" disabled={busy}>
          <FormFields
            form={form.data}
            value={value}
            onChange={edit}
            problems={problems}
            section={del}
            onSection={showSection}
          />
        </fieldset>
        <div className="actions">
          <Button submit label="Spara" disabled={busy} />
          <p role="status" className="hint">
            {status()}
          </p>
        </div>
      </form>
      {seen && (
        <div className="actions">
          <Button variant="plain" label="Ta bort alla svar" onPress={removeAll} disabled={busy} />
        </div>
      )}
      <Troops />
      <Camps />
    </Page>
  );
}

/** The way to each troop the member leads. Nothing at all for everyone else. */
function Troops() {
  const troops = useQuery({
    queryKey: ["food_health", "troops"],
    queryFn: () => read(api.GET("/api/food_health/troops")),
  });
  if (!troops.data?.length) return null;
  return (
    <Card title="Avdelningar du leder">
      {troops.data.map(({ troop_id, name }) => (
        <Row key={troop_id} leading={<ParticipantsIcon />} to={`/food_health/troops/${troop_id}`}>
          <strong>{name}</strong>
        </Row>
      ))}
    </Card>
  );
}

type Answer = {
  updated_at: string;
  updated_with: "scoutid" | "email";
  updated_address_field: keyof typeof ADDRESS_FIELDS | null;
};

/** When and how, since two guardians can both change the answer. */
function changed({ updated_at, updated_with, updated_address_field }: Answer) {
  const when = new Date(updated_at).toLocaleString("sv-SE", { dateStyle: "long", timeStyle: "short" });
  if (updated_with === "scoutid") return `${when} via ScoutID`;
  return `${when} via e-post${updated_address_field ? `, ${ADDRESS_FIELDS[updated_address_field]}` : ""}`;
}
