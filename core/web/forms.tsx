/** A form a module wrote in the form definition language (docs/forms.md), to fill in or to read. The back-end
 * checks every answer again, so the checks here are only there to help. */

import { type KeyboardEvent, type ReactElement, type ReactNode, useEffect, useState } from "react";
import { ApiError } from "./backend/client";
import type { components } from "./backend/schema";
import { Button, Card } from "./ui";

type Schemas = components["schemas"];
export type Form = Schemas["Form"];
export type FormItem = Form["sections"][number]["items"][number];
export type FormProblem = Schemas["FormProblem"];
export type Answers = Schemas["Answers"];
type AnswerValue = Schemas["AnswerValue"];
type Question = Exclude<FormItem, { type: "info" }>;
type Condition = Schemas["FormShowIf"];

/** Whether a condition holds. Mirrors `shown` in core/server/forms.py: an empty checkbox is false. */
function holds(condition: Condition | null, answers: Answers): boolean {
  if (condition === null) return true;
  const answer = answers[condition.question];
  if (typeof condition.is === "boolean") return Boolean(answer) === condition.is;
  return answer === condition.is || (Array.isArray(answer) && answer.includes(condition.is));
}

/** The items shown, in order. A question that is hidden counts as unanswered for the conditions after it. */
function shownItems(form: Form, answers: Answers): FormItem[] {
  const kept: Answers = {};
  const shown: FormItem[] = [];
  for (const item of form.sections.flatMap((section) => section.items)) {
    if (!holds(item.show_if, kept)) continue;
    shown.push(item);
    const answer = item.type === "info" ? undefined : answers[item.id];
    if (item.type !== "info" && answer !== undefined) kept[item.id] = answer;
  }
  return shown;
}

/** The answers to the questions that are shown, which is what is sent. */
export function shownAnswers(form: Form, answers: Answers): Answers {
  return Object.fromEntries(answered(form, answers).map(({ item, answer }) => [item.id, answer]));
}

function answered(form: Form, answers: Answers): { item: Question; answer: AnswerValue }[] {
  return shownItems(form, answers).flatMap((item) => {
    const answer = item.type === "info" ? undefined : answers[item.id];
    return item.type === "info" || answer === undefined ? [] : [{ item, answer }];
  });
}

/** The back-end's reasons for refusing answers, or none if `error` is not such a refusal. */
export function formProblems(error: unknown): FormProblem[] {
  if (!(error instanceof ApiError) || error.status !== 422 || !Array.isArray(error.detail)) return [];
  return error.detail.filter(
    (problem): problem is FormProblem =>
      typeof problem?.question === "string" && typeof problem.problem === "string",
  );
}

function problemText(item: Question, problem: string): string {
  switch (problem) {
    case "required":
      return item.type === "checkbox" ? "Måste kryssas i." : "Måste fyllas i.";
    case "too_long":
      return "max_length" in item ? `Högst ${item.max_length} tecken.` : "För långt.";
    case "too_small":
      return item.type === "number" ? `Minst ${item.min}.` : "För litet.";
    case "too_large":
      return item.type === "number" ? `Högst ${item.max}.` : "För stort.";
    case "not_a_whole_number":
      return "Skriv ett heltal.";
    case "not_a_date":
      return "Skriv ett datum.";
    case "too_early":
      return item.type === "date" && item.min ? `Tidigast ${longDate(item.min)}.` : "För tidigt.";
    case "too_late":
      return item.type === "date" && item.max ? `Senast ${longDate(item.max)}.` : "För sent.";
    case "not_an_option":
      return "Välj bland alternativen.";
    default:
      return "Svaret går inte att spara.";
  }
}

const longDate = (day: string) => new Date(`${day}T00:00`).toLocaleDateString("sv-SE", { dateStyle: "long" });

type Props<T extends FormItem> = {
  item: T;
  value: AnswerValue | undefined;
  /** Undefined, an empty text or list, or an empty checkbox, removes the answer. */
  set: (value: AnswerValue | undefined) => void;
  problem: string | undefined;
};

const fieldId = (item: Question) => `form-${item.id}`;

/** The label, the help and the problem around one question's field. A choice is a group of fields, so its
 * label is a legend. A checkbox has its label beside it. */
function Frame({
  item,
  problem,
  kind = "field",
  children,
}: {
  item: Question;
  problem: string | undefined;
  kind?: "field" | "group" | "check";
  children: ReactNode;
}): ReactElement {
  const label = (
    <>
      {item.label}
      {item.required && (
        <span className="form-required" aria-hidden="true">
          {" *"}
        </span>
      )}
    </>
  );
  const notes = (
    <>
      {item.help && (
        <span className="hint" id={`${fieldId(item)}-help`}>
          {item.help}
        </span>
      )}
      {problem && (
        <span className="form-problem" id={`${fieldId(item)}-problem`}>
          {problem}
        </span>
      )}
    </>
  );
  if (kind === "check")
    return (
      <div className="form-question">
        <label className="check" htmlFor={fieldId(item)}>
          {children}
          <span>{label}</span>
        </label>
        {notes}
      </div>
    );
  if (kind === "group")
    return (
      <fieldset className="form-question" aria-describedby={describedBy(item, problem)}>
        <legend>{label}</legend>
        {notes}
        {children}
      </fieldset>
    );
  return (
    <div className="form-question">
      <label htmlFor={fieldId(item)}>{label}</label>
      {notes}
      {children}
    </div>
  );
}

function describedBy(item: Question, problem: string | undefined): string | undefined {
  const ids = [item.help && `${fieldId(item)}-help`, problem && `${fieldId(item)}-problem`].filter(Boolean);
  return ids.length ? ids.join(" ") : undefined;
}

/** What every field gets: its id, its notes, and whether it must be filled in. */
const common = (item: Question, problem: string | undefined) => ({
  id: fieldId(item),
  "aria-describedby": describedBy(item, problem),
  "aria-invalid": problem ? true : undefined,
  required: item.required,
});

/** How each type of item is drawn. A new type in core/server/forms.py needs one here too, or this fails to
 * compile. */
const renderers: { [T in FormItem["type"]]: (props: Props<Extract<FormItem, { type: T }>>) => ReactElement } =
  {
    info: ({ item }) => <p className="form-info">{item.text}</p>,
    text: ({ item, value, set, problem }) => (
      <Frame item={item} problem={problem}>
        <input
          {...common(item, problem)}
          type="text"
          maxLength={item.max_length}
          value={typeof value === "string" ? value : ""}
          onChange={(event) => set(event.target.value)}
        />
      </Frame>
    ),
    long_text: ({ item, value, set, problem }) => (
      <Frame item={item} problem={problem}>
        <textarea
          {...common(item, problem)}
          rows={4}
          maxLength={item.max_length}
          value={typeof value === "string" ? value : ""}
          onChange={(event) => set(event.target.value)}
        />
      </Frame>
    ),
    number: ({ item, value, set, problem }) => (
      <Frame item={item} problem={problem}>
        <input
          {...common(item, problem)}
          type="number"
          inputMode={item.integer ? "numeric" : "decimal"}
          step={item.integer ? 1 : "any"}
          min={item.min ?? undefined}
          max={item.max ?? undefined}
          value={typeof value === "number" ? value : ""}
          onChange={(event) => set(event.target.value === "" ? undefined : Number(event.target.value))}
        />
      </Frame>
    ),
    date: ({ item, value, set, problem }) => (
      <Frame item={item} problem={problem}>
        <input
          {...common(item, problem)}
          type="date"
          min={item.min ?? undefined}
          max={item.max ?? undefined}
          value={typeof value === "string" ? value : ""}
          onChange={(event) => set(event.target.value)}
        />
      </Frame>
    ),
    checkbox: ({ item, value, set, problem }) => (
      <Frame item={item} problem={problem} kind="check">
        <input
          {...common(item, problem)}
          type="checkbox"
          checked={value === true}
          onChange={(event) => set(event.target.checked)}
        />
      </Frame>
    ),
    choice: ({ item, value, set, problem }) => {
      const chosen = Array.isArray(value) ? value : typeof value === "string" ? [value] : [];
      const choose = (id: string, on: boolean) => {
        if (!item.multiple) return set(id);
        set(item.options.map((option) => option.id).filter((o) => (o === id ? on : chosen.includes(o))));
      };
      return (
        <Frame item={item} problem={problem} kind="group">
          <div className="form-options">
            {item.options.map((option) => (
              <label className="check" key={option.id}>
                <input
                  type={item.multiple ? "checkbox" : "radio"}
                  name={fieldId(item)}
                  value={option.id}
                  // A browser can demand a radio button, but not one box of several.
                  required={item.required && !item.multiple}
                  checked={chosen.includes(option.id)}
                  onChange={(event) => choose(option.id, event.target.checked)}
                />
                <span>
                  {option.label}
                  {option.help && <span className="hint">{option.help}</span>}
                </span>
              </label>
            ))}
          </div>
        </Frame>
      );
    },
  };

function Item({ item, ...props }: Props<FormItem>): ReactElement {
  const Render = renderers[item.type] as (props: Props<FormItem>) => ReactElement;
  return <Render item={item} {...props} />;
}

const isEmpty = (value: AnswerValue | undefined) =>
  value === undefined || value === "" || value === false || (Array.isArray(value) && value.length === 0);

/** The section a question is in. */
const sectionOf = (form: Form, question: string) =>
  form.sections.find((section) => section.items.some((item) => item.type !== "info" && item.id === question));

/** The form's fields, a card per section. A form with several sections shows one at a time, under a tab for
 * each, and keeps the answers of the others. `value` holds the answers, and every change comes to
 * `onChange`, so questions appear and disappear as the answers they depend on change. Put it in a `<form>`,
 * whose one save sends every section. A section with answers has a button that empties it, which like every
 * other change is kept only when saved. */
export function FormFields({
  form,
  value,
  onChange,
  problems = [],
  section,
  onSection,
}: {
  form: Form;
  value: Answers;
  onChange: (value: Answers) => void;
  /** From `formProblems`, shown beside their questions. */
  problems?: FormProblem[];
  /** The id of the section shown, such as one kept in the address, and where a choice of another goes.
   * Without them the form keeps its own choice. */
  section?: string;
  onSection?: (id: string) => void;
}): ReactElement {
  const [ownChoice, setOwnChoice] = useState<string>();
  const choose = onSection ?? setOwnChoice;
  const current = form.sections.find(({ id }) => id === (section ?? ownChoice)) ?? form.sections[0];
  const tabs = form.sections.length > 1;
  const failing = new Set(problems.flatMap(({ question }) => sectionOf(form, question) ?? []));
  // A refused save goes to the first section with a problem, unless the one shown has one. Only when the
  // problems come, so the member can still go to another tab while they remain.
  // biome-ignore lint/correctness/useExhaustiveDependencies: on new problems only, as said above.
  useEffect(() => {
    if (!current || failing.has(current)) return;
    const first = form.sections.find((s) => failing.has(s));
    if (first) choose(first.id);
  }, [problems]);

  const shown = new Set(shownItems(form, value));
  const set = (id: string) => (answer: AnswerValue | undefined) => {
    const { [id]: _, ...rest } = value;
    onChange(isEmpty(answer) ? rest : { ...rest, [id]: answer as AnswerValue });
  };
  const required = form.sections.some((section) =>
    section.items.some((item) => "required" in item && item.required),
  );
  // Arrow keys move between the tabs, as in every other tab list.
  const move = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!current) return;
    const at = form.sections.indexOf(current);
    const last = form.sections.length - 1;
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: last }[event.key];
    const next = to === undefined ? undefined : form.sections[(to + last + 1) % (last + 1)];
    if (!next) return;
    event.preventDefault();
    choose(next.id);
    document.getElementById(tabId(next))?.focus();
  };
  const card = (section: FormSection) => {
    const ids = section.items.flatMap((item) => (item.type === "info" ? [] : [item.id]));
    const emptied = Object.fromEntries(Object.entries(value).filter(([id]) => !ids.includes(id)));
    // Not offered when a required question would remain, since the emptied section could not be saved.
    const left = shownItems(form, emptied);
    const canEmpty =
      ids.some((id) => id in value) &&
      !section.items.some((item) => "required" in item && item.required && left.includes(item));
    return (
      <Card
        key={section.id}
        title={section.title}
        aside={
          canEmpty ? <Button variant="plain" label="Töm" onPress={() => onChange(emptied)} /> : undefined
        }
      >
        <div className="stack">
          {section.help && <p className="hint">{section.help}</p>}
          {section.items
            .filter((item) => shown.has(item))
            .map((item, index) => {
              if (item.type === "info")
                return (
                  <Item
                    // biome-ignore lint/suspicious/noArrayIndexKey: an info item has no id, and the items never move.
                    key={`info-${index}`}
                    item={item}
                    value={undefined}
                    set={() => {}}
                    problem={undefined}
                  />
                );
              const problem = problems.find((p) => p.question === item.id)?.problem;
              return (
                <Item
                  key={item.id}
                  item={item}
                  value={value[item.id]}
                  set={set(item.id)}
                  problem={problem && problemText(item, problem)}
                />
              );
            })}
        </div>
      </Card>
    );
  };
  return (
    <>
      {required && <p className="hint">Frågor med * måste besvaras.</p>}
      {tabs && current ? (
        <>
          <div className="form-tabs" role="tablist" aria-label={form.title} onKeyDown={move}>
            {form.sections.map((section) => (
              <button
                key={section.id}
                type="button"
                role="tab"
                id={tabId(section)}
                className="form-tab"
                aria-selected={section === current}
                aria-controls={panelId(section)}
                tabIndex={section === current ? 0 : -1}
                onClick={() => choose(section.id)}
              >
                {section.title}
                {failing.has(section) && <span className="form-tab-problem">Rätta</span>}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={panelId(current)} aria-labelledby={tabId(current)}>
            {card(current)}
          </div>
        </>
      ) : (
        form.sections.map(card)
      )}
    </>
  );
}

type FormSection = Form["sections"][number];
const tabId = (section: FormSection) => `form-tab-${section.id}`;
const panelId = (section: FormSection) => `form-panel-${section.id}`;

function answerText(item: Question, value: AnswerValue): string {
  switch (item.type) {
    case "choice": {
      const labels = new Map(item.options.map((option) => [option.id, option.label]));
      // An option removed from the form since is shown by its id.
      return [value]
        .flat()
        .map((id) => labels.get(String(id)) ?? String(id))
        .join(", ");
    }
    case "checkbox":
      return "Ja";
    case "date":
      return typeof value === "string" ? longDate(value) : String(value);
    case "number":
      // All its digits, since the default three could show a small value as 0.
      return typeof value === "number"
        ? value.toLocaleString("sv-SE", { maximumFractionDigits: 20 })
        : String(value);
    default:
      return String(value);
  }
}

/** The answers to read, under the title of each section, leaving out those not answered and sections with
 * none. Nothing at all if none is. */
export function FormAnswers({ form, answers }: { form: Form; answers: Answers }): ReactElement | null {
  const shown = answered(form, answers);
  const sections = form.sections.flatMap((section) => {
    const here = shown.filter(({ item }) => section.items.includes(item));
    return here.length ? [{ section, here }] : [];
  });
  if (!sections.length) return null;
  return (
    <div className="form-answers">
      {sections.map(({ section, here }) => (
        <section key={section.id}>
          <h3>{section.title}</h3>
          <dl>
            {here.map(({ item, answer }) => (
              <div key={item.id}>
                <dt>{item.label}</dt>
                <dd>{answerText(item, answer)}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  );
}
