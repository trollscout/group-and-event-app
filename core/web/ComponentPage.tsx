/** Every shared component in its states, with the code to copy, at `/ui` in development. A new component gets
 * an example here: a function that takes nothing, added to `examples`. */

import { useQuery } from "@tanstack/react-query";
import { type ComponentType, useState } from "react";
import source from "./ComponentPage.tsx?raw";
import {
  type Answers,
  Button,
  Callout,
  Card,
  Choice,
  ChoiceGroup,
  ConfirmDialog,
  Empty,
  type Form,
  FormAnswers,
  FormFields,
  FormMarks,
  HealthIcon,
  HomeIcon,
  Initials,
  Loaded,
  MailIcon,
  Notice,
  Page,
  ParticipantsIcon,
  PersonIcon,
  Row,
  SearchIcon,
  SearchList,
  Tabs,
  Tag,
} from "./index";
import "./component-page.css";

function Buttons() {
  return (
    <div className="actions">
      <Button label="Spara" onPress={() => {}} />
      <Button variant="secondary" label="Byt läger" onPress={() => {}} />
      <Button variant="plain" label="Avbryt" onPress={() => {}} />
      <Button label="Sparar" disabled onPress={() => {}} />
    </div>
  );
}

function CardWithRows() {
  return (
    <Card title="Deltagare" aside={3}>
      <Row leading={<Initials name="Alva Ek" />} to="/ui" trailing={<Tag tone="positive">Har svarat</Tag>}>
        <strong>Alva Ek</strong>
        <small>Spårarna</small>
      </Row>
      <Row
        leading={<Initials name="Bo Lind" />}
        onPress={() => {}}
        trailing={<Tag tone="caution">Saknas</Tag>}
      >
        <strong>Bo Lind</strong>
        <small>Upptäckarna</small>
      </Row>
      <Row leading={<Initials name="Cilla Berg" />}>
        <strong>Cilla Berg</strong>
        <small>En rad som inte leder någonstans</small>
      </Row>
    </Card>
  );
}

function FoldedRows() {
  const [all, setAll] = useState(false);
  const names = ["Alva Ek", "Bo Lind", "Cilla Berg", "Dan Alm", "Eva Dahl", "Filip Å", "Gun Ö", "Hedda Ny"];
  return (
    <SearchList label="Sök på namn" items={[...names, "Ivar Ask", "Jon Ström"]} textOf={(name) => name}>
      {(found) => (
        <Card
          title="Deltagare"
          aside={
            <Button variant="plain" label={all ? "Stäng alla" : "Öppna alla"} onPress={() => setAll(!all)} />
          }
        >
          {found.map((name) => (
            <Row key={name} leading={<Initials name={name} />} details="Äter allt." open={all}>
              <strong>{name}</strong>
            </Row>
          ))}
        </Card>
      )}
    </SearchList>
  );
}

function WhatTheBackEndAnswers() {
  // In a module the function is `() => read(api.GET("/api/..."))`.
  const waiting = useQuery({
    queryKey: ["example", "waiting"],
    queryFn: () => new Promise<string[]>(() => {}),
  });
  const failing = useQuery({
    queryKey: ["example", "failing"],
    queryFn: () => Promise.reject<string[]>(new Error("No")),
    retry: false,
  });
  const list = (names: string[]) => (names.length ? names.join(", ") : <Empty>Ingen är anmäld än.</Empty>);
  return (
    <>
      <Loaded query={waiting} failed="Deltagarna gick inte att hämta.">
        {list}
      </Loaded>
      <Loaded query={failing} failed="Deltagarna gick inte att hämta.">
        {list}
      </Loaded>
      {list([])}
    </>
  );
}

function Notices() {
  return (
    <>
      <Notice>Listan uppdateras inom en kvart.</Notice>
      <Notice tone="caution">En deltagare finns inte i Scoutnet.</Notice>
      <Notice tone="danger">Det gick inte att spara. Försök igen.</Notice>
    </>
  );
}

function OneFact() {
  return (
    <Callout icon={<ParticipantsIcon />} title="Din patrull">
      Järven
    </Callout>
  );
}

function PartsOfAPage() {
  const [day, setDay] = useState("friday");
  return (
    <Tabs
      label="Program"
      tabs={[
        { id: "friday", label: "Fredag" },
        { id: "saturday", label: "Lördag", mark: "Nytt" },
        { id: "sunday", label: "Söndag" },
      ]}
      current={day}
      onChoose={setDay}
    >
      <Card>{day === "friday" ? "Tälten reses klockan 18." : "Programmet kommer snart."}</Card>
    </Tabs>
  );
}

function Choices() {
  const [comes, setComes] = useState("yes");
  const [sleeps, setSleeps] = useState("tent");
  const [helps, setHelps] = useState(false);
  return (
    <Card>
      <div className="stack">
        <ChoiceGroup legend="Kommer du?" sideBySide>
          <Choice
            type="radio"
            name="comes"
            label="Ja"
            checked={comes === "yes"}
            onChange={() => setComes("yes")}
          />
          <Choice
            type="radio"
            name="comes"
            label="Nej"
            checked={comes === "no"}
            onChange={() => setComes("no")}
          />
        </ChoiceGroup>
        <ChoiceGroup legend="Var sover du?">
          <Choice
            type="radio"
            name="sleeps"
            label="I tält"
            description="Patrullen delar tält."
            checked={sleeps === "tent"}
            onChange={() => setSleeps("tent")}
          />
          <Choice
            type="radio"
            name="sleeps"
            label="Hemma"
            description="Du kommer till frukosten."
            checked={sleeps === "home"}
            onChange={() => setSleeps("home")}
          />
        </ChoiceGroup>
        <Choice
          type="checkbox"
          label="Jag kan hjälpa till i köket"
          checked={helps}
          onChange={(event) => setHelps(event.target.checked)}
        />
      </div>
    </Card>
  );
}

function AskFirst() {
  const [asking, setAsking] = useState(false);
  return (
    <div className="actions">
      <Button variant="plain" label="Ta bort lägret" onPress={() => setAsking(true)} />
      {asking && (
        <ConfirmDialog
          title="Ta bort Höstlägret?"
          description="Det går inte att ångra. Anmälan påverkas inte."
          confirmLabel="Ta bort lägret"
          onCancel={() => setAsking(false)}
          onConfirm={() => setAsking(false)}
        />
      )}
    </div>
  );
}

function FieldsOfYourOwn() {
  return (
    <form className="card stack" onSubmit={(event) => event.preventDefault()}>
      <div>
        <label htmlFor="example-name">Lägrets namn</label>
        <input id="example-name" name="name" required />
      </div>
      <div>
        <label htmlFor="example-notes">Anteckningar</label>
        <span className="hint" id="example-notes-hint">
          Bara ledarna ser dem.
        </span>
        <textarea id="example-notes" name="notes" rows={3} aria-describedby="example-notes-hint" />
      </div>
      <div className="actions">
        <Button submit label="Spara" />
      </div>
    </form>
  );
}

function FormFromAFile() {
  const [answers, setAnswers] = useState<Answers>({ diet: "yes" });
  return (
    <form className="form-sections" onSubmit={(event) => event.preventDefault()}>
      <FormFields form={exampleForm} value={answers} onChange={setAnswers} problems={noWhatProblem} />
      <div className="actions">
        <Button submit label="Spara" />
      </div>
    </form>
  );
}

function AnswersToRead() {
  return (
    <Card>
      <FormAnswers form={exampleForm} answers={{ diet: "yes", what: "Äter inte fisk", swims: true }} />
    </Card>
  );
}

function AnswersToNotice() {
  return (
    <Card title="Deltagare">
      <Row leading={<Initials name="Alva Ek" />}>
        <strong>Alva Ek</strong>
        <FormMarks form={exampleForm} answers={{ diet: "yes", what: "Äter inte fisk" }} />
      </Row>
    </Card>
  );
}

function Icons() {
  return (
    <div className="actions">
      <HomeIcon size={24} />
      <ParticipantsIcon size={24} />
      <PersonIcon size={24} />
      <HealthIcon size={24} />
      <MailIcon size={24} />
      <SearchIcon size={24} />
    </div>
  );
}

/** What the back-end reads from a form file (docs/forms.md). */
const exampleForm: Form = {
  format: 1,
  id: "example",
  title: "Mat och vatten",
  sections: [
    {
      id: "food",
      title: "Mat",
      help: "Köket läser det här.",
      items: [
        {
          type: "choice",
          id: "diet",
          label: "Behöver du specialkost?",
          help: null,
          required: true,
          show_if: null,
          multiple: false,
          options: [
            { id: "yes", label: "Ja", help: null, mark: "Specialkost" },
            { id: "no", label: "Nej", help: null, mark: null },
          ],
        },
        {
          type: "text",
          id: "what",
          label: "Vad ska köket tänka på?",
          help: null,
          required: true,
          show_if: { question: "diet", is: "yes" },
          max_length: 200,
          mark: "Till köket",
        },
      ],
    },
    {
      id: "water",
      title: "Vatten",
      help: null,
      items: [
        {
          type: "checkbox",
          id: "swims",
          label: "Jag kan simma",
          help: null,
          required: false,
          show_if: null,
          mark: null,
        },
      ],
    },
  ],
};
/** What the back-end answers when a required question is left out. */
const noWhatProblem = [{ question: "what", problem: "required" }];

const examples: { title: string; about: string; Example: ComponentType }[] = [
  {
    title: "Button",
    about: "The first is for what the page is for. One is enough on most pages.",
    Example: Buttons,
  },
  {
    title: "Card, Row, Initials and Tag",
    about: "A list. A row that leads somewhere or does something ends in an arrow.",
    Example: CardWithRows,
  },
  {
    title: "SearchList and rows that fold out",
    about: "For many people. The search field is there from ten and up. Press a row to read more.",
    Example: FoldedRows,
  },
  {
    title: "Loaded and Empty",
    about: "What is shown while waiting, when it failed, and when there is nothing.",
    Example: WhatTheBackEndAnswers,
  },
  {
    title: "Notice",
    about:
      "Something to know before going on. As an alert, a screen reader says it at once, for what just went wrong.",
    Example: Notices,
  },
  { title: "Callout", about: "The one fact somebody came for.", Example: OneFact },
  {
    title: "Tabs",
    about:
      "A few parts of the same thing, one seen at a time. A form with several sections has them already.",
    Example: PartsOfAPage,
  },
  {
    title: "Choice and ChoiceGroup",
    about: "One of several, any of several, or a yes on its own. Side by side only when they are short.",
    Example: Choices,
  },
  {
    title: "ConfirmDialog",
    about: "Before something that cannot be undone. The button says what it does, never just yes.",
    Example: AskFirst,
  },
  {
    title: "Fields of your own",
    about: "For a page that is not about a form file. Plain HTML fields already look right.",
    Example: FieldsOfYourOwn,
  },
  {
    title: "FormFields",
    about: "A form from a form file, here with a problem the back-end found.",
    Example: FormFromAFile,
  },
  { title: "FormAnswers", about: "The answers to such a form, to read.", Example: AnswersToRead },
  {
    title: "FormMarks",
    about: "What the form file wants noticed. No mark does not mean that there is nothing to know.",
    Example: AnswersToNotice,
  },
  { title: "Icons", about: "They always stand beside words that say the same.", Example: Icons },
];

/** The function as it is written above, so the code shown is the code drawn, after the form it uses if any. */
function codeOf(Example: ComponentType) {
  const code = source.match(new RegExp(`^function ${Example.name}\\(.*?^}`, "ms"))?.[0] ?? "";
  const used = ["exampleForm", "noWhatProblem"]
    .filter((name) => code.includes(name))
    .map((name) => source.match(new RegExp(`^const ${name}\\b.*?;$`, "ms"))?.[0]);
  return [...used, code].join("\n\n");
}

export function ComponentPage() {
  return (
    <Page title="Components">
      <p>
        What the app's pages are built from. Import them from <code>@core</code>. This page is only here in
        development.
      </p>
      {examples.map(({ title, about, Example }) => (
        <section className="stack" key={title}>
          <div>
            <h2 className="card-title">{title}</h2>
            <p className="hint">{about}</p>
          </div>
          <Example />
          <details>
            <summary>Code</summary>
            <pre className="card">{codeOf(Example)}</pre>
          </details>
        </section>
      ))}
    </Page>
  );
}
