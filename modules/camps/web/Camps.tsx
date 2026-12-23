import {
  ApiError,
  api,
  Button,
  Card,
  Initials,
  Notice,
  Page,
  ParticipantsIcon,
  Row,
  read,
  rootRoute,
} from "@core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createRoute } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";

export const campsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/camps",
  component: Camps,
});

export const newCampRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/camps/new",
  component: NewCamp,
});

export const campRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/camps/$campId",
  component: CampPage,
});

const back = { label: "Läger", to: "/camps" };
const campsKey = ["camps", "all"];
const participantsKey = (camp_id: number) => ["camps", "participants", camp_id];

type Sheet = { kind: "sheet"; sheet_id: string; tab: string; column: string };
type Project = { kind: "project"; project_id: number };
type Camp = {
  camp_id: number;
  name: string;
  starts_on: string;
  ends_on: string;
  source: Sheet | Project;
  may_change: boolean;
};
type NewCampBody = Pick<Camp, "name" | "starts_on" | "ends_on" | "source"> & { key: string | null };

/** What the back-end's codes for a source that cannot be used mean, and what to do about it. */
const PROBLEMS: Record<string, string> = {
  refused:
    "Källan släppte inte in appen. Kontrollera projektets API-nyckel, eller att arket är delat med appen.",
  not_found: "Källan finns inte. Kontrollera länken till arket eller projektets nummer.",
  no_such_tab: "Arket har ingen flik med det namnet.",
  no_such_column: "Fliken har ingen kolumn med den rubriken på första raden.",
  several_columns: "Fliken har flera kolumner med den rubriken. Byt namn på en av dem.",
  google_account: "Appen kan inte logga in hos Google. Den som sköter appen behöver se över Google-kontot.",
  key_needed: "Fyll i projektets API-nyckel.",
};

/** The code in a refusal, if it is one of those above. */
const problem = (error: unknown) =>
  error instanceof ApiError && typeof error.detail === "string" ? PROBLEMS[error.detail] : undefined;

const useCamps = () => useQuery({ queryKey: campsKey, queryFn: () => read(api.GET("/api/camps")) });

const Failed = () => (
  <Notice tone="danger" alert>
    Lägren gick inte att hämta. Försök igen om en stund.
  </Notice>
);

/** Every camp, for lägeransvarig. */
function Camps() {
  const camps = useCamps();
  return (
    <Page title="Läger">
      {camps.data ? (
        <>
          {camps.data.camps.length ? (
            <Card>
              {camps.data.camps.map((camp) => (
                <Row key={camp.camp_id} leading={<ParticipantsIcon />} to={`/camps/${camp.camp_id}`}>
                  <strong>{camp.name}</strong>
                  <small>
                    {camp.starts_on} – {camp.ends_on}
                  </small>
                </Row>
              ))}
            </Card>
          ) : (
            <p>Det finns inget läger än.</p>
          )}
          <div className="actions">
            <Button label="Nytt läger" to="/camps/new" />
          </div>
        </>
      ) : (
        camps.isError && <Failed />
      )}
    </Page>
  );
}

function NewCamp() {
  const camps = useCamps();
  const navigate = newCampRoute.useNavigate();
  const queries = useQueryClient();
  const save = useMutation({
    mutationFn: (body: NewCampBody) => read(api.POST("/api/camps", { body })),
    onSuccess: async ({ camp_id }) => {
      await queries.invalidateQueries({ queryKey: campsKey });
      await navigate({ to: "/camps/$campId", params: { campId: String(camp_id) }, replace: true });
    },
  });
  return (
    <Page title="Nytt läger" back={back}>
      {camps.data ? (
        <CampForm
          google={camps.data.google_address}
          onSave={save.mutate}
          busy={save.isPending}
          error={save.error}
        />
      ) : (
        camps.isError && <Failed />
      )}
    </Page>
  );
}

/** One camp: who takes part according to its source, and its settings. */
function CampPage() {
  const camp_id = Number(campRoute.useParams().campId);
  const camps = useCamps();
  const navigate = campRoute.useNavigate();
  const queries = useQueryClient();
  const params = { path: { camp_id } };
  const save = useMutation({
    mutationFn: (body: NewCampBody) => read(api.PUT("/api/camps/{camp_id}", { params, body })),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: campsKey });
      await queries.invalidateQueries({ queryKey: participantsKey(camp_id) });
    },
  });
  const remove = useMutation({
    mutationFn: () => read(api.DELETE("/api/camps/{camp_id}", { params })),
    onSuccess: async () => {
      await navigate({ to: "/camps", replace: true });
      await queries.invalidateQueries({ queryKey: campsKey });
    },
  });
  const camp = camps.data?.camps.find((one) => one.camp_id === camp_id);
  if (!camps.data || !camp)
    return (
      <Page title="Läger" back={back}>
        {camps.isError ? <Failed /> : camps.data && <Notice alert>Lägret finns inte.</Notice>}
      </Page>
    );
  const askAndRemove = () => {
    if (window.confirm(`Vill du ta bort ${camp.name}? Anmälan och deltagarnas svar påverkas inte.`))
      remove.mutate();
  };
  return (
    <Page title={camp.name} back={back}>
      <Participants camp={camp} />
      {camp.may_change ? (
        <CampForm
          camp={camp}
          google={camps.data.google_address}
          onSave={save.mutate}
          busy={save.isPending}
          saved={save.isSuccess}
          error={save.error}
        />
      ) : (
        <Notice>Lägret är slut och kan inte ändras.</Notice>
      )}
      <div className="actions">
        <Button variant="plain" label="Ta bort lägret" onPress={askAndRemove} disabled={remove.isPending} />
      </div>
      {remove.isError && (
        <Notice tone="danger" alert>
          Det gick inte att ta bort lägret. Försök igen.
        </Notice>
      )}
    </Page>
  );
}

/** Only shown, since they are changed at the source. */
function Participants({ camp: { camp_id, source } }: { camp: Camp }) {
  const found = useQuery({
    queryKey: participantsKey(camp_id),
    queryFn: () => read(api.GET("/api/camps/{camp_id}/participants", { params: { path: { camp_id } } })),
  });
  if (found.isPending) return <p role="status">Hämtar deltagarna…</p>;
  if (found.isError)
    return (
      <Notice tone="danger" alert>
        <p>Deltagarna gick inte att hämta.</p>
        <p>{problem(found.error) ?? "Källan svarar inte. Försök igen om en stund."}</p>
      </Notice>
    );
  const { participants, unknown } = found.data;
  return (
    <>
      {unknown.length > 0 && (
        <Notice tone="caution">
          Finns inte i Scoutnet, så deras uppgifter kan inte visas.{" "}
          {source.kind === "sheet" ? "Rad i arket: " : "Medlemsnummer: "}
          {unknown.join(", ")}.
        </Notice>
      )}
      <Card title="Deltagare" aside={participants.length}>
        {participants.map(({ member_no, name }) => (
          <Row key={member_no} leading={<Initials name={name} />}>
            <strong>{name}</strong>
          </Row>
        ))}
        {!participants.length && <p>Ingen är anmäld än.</p>}
      </Card>
      <p className="hint">
        Listan läses från {source.kind === "sheet" ? "Google-arket" : "projektet i Scoutnet"} och uppdateras
        inom en kvart. Ändra den där.
      </p>
    </>
  );
}

function CampForm({
  camp,
  google,
  onSave,
  busy,
  saved,
  error,
}: {
  camp?: Camp;
  /** The address to share a sheet with, or null if the app cannot read sheets. */
  google: string | null;
  onSave: (body: NewCampBody) => void;
  busy: boolean;
  saved?: boolean;
  error: Error | null;
}) {
  const [kind, setKind] = useState(camp?.source.kind ?? (google ? "sheet" : "project"));
  const sheet = camp?.source.kind === "sheet" ? camp.source : undefined;
  const project = camp?.source.kind === "project" ? camp.source : undefined;
  // Not a form action, because React empties the form after one, also when saving failed.
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const text = (name: string) => String(fields.get(name) ?? "");
    onSave({
      name: text("name"),
      starts_on: text("starts_on"),
      ends_on: text("ends_on"),
      source:
        kind === "sheet"
          ? { kind, sheet_id: text("sheet_id"), tab: text("tab"), column: text("column") }
          : { kind, project_id: Number(text("project_id")) },
      key: text("key") || null,
    });
  };
  const choice = (value: "sheet" | "project", label: string) => (
    <label className="check">
      <input
        type="radio"
        name="kind"
        value={value}
        checked={kind === value}
        onChange={() => setKind(value)}
      />
      <span>{label}</span>
    </label>
  );
  return (
    <form className="card stack" onSubmit={submit}>
      <div>
        <label htmlFor="name">Lägrets namn</label>
        <input id="name" name="name" required maxLength={200} defaultValue={camp?.name} autoComplete="off" />
      </div>
      <div>
        <label htmlFor="starts_on">Första dagen</label>
        <input id="starts_on" name="starts_on" type="date" required defaultValue={camp?.starts_on} />
      </div>
      <div>
        <label htmlFor="ends_on">Sista dagen</label>
        <input id="ends_on" name="ends_on" type="date" required defaultValue={camp?.ends_on} />
      </div>
      <fieldset>
        <legend>Var finns anmälan?</legend>
        <div className="form-options">
          {(google || kind === "sheet") && choice("sheet", "Google-ark")}
          {choice("project", "Projekt i Scoutnet")}
        </div>
      </fieldset>
      {kind === "sheet" ? (
        <>
          {google && (
            <p className="hint">
              Dela arket med <strong>{google}</strong>. Läsbehörighet räcker.
            </p>
          )}
          <div>
            <label htmlFor="sheet_id">Länk till arket</label>
            <input id="sheet_id" name="sheet_id" required defaultValue={sheet?.sheet_id} autoComplete="off" />
          </div>
          <div>
            <label htmlFor="tab">Flikens namn</label>
            <input
              id="tab"
              name="tab"
              required
              maxLength={200}
              defaultValue={sheet?.tab ?? "Formulärsvar 1"}
            />
          </div>
          <div>
            <label htmlFor="column">Rubriken på kolumnen med personnummer eller medlemsnummer</label>
            <span className="hint" id="column-hint">
              Precis som den står på första raden. Appen läser ingen annan kolumn.
            </span>
            <input
              id="column"
              name="column"
              required
              maxLength={200}
              defaultValue={sheet?.column}
              aria-describedby="column-hint"
            />
          </div>
        </>
      ) : (
        <>
          <div>
            <label htmlFor="project_id">Projektets nummer</label>
            <input
              id="project_id"
              name="project_id"
              type="number"
              min={1}
              required
              defaultValue={project?.project_id}
            />
          </div>
          <div>
            <label htmlFor="key">API-nyckel för projektets deltagare</label>
            <span className="hint" id="key-hint">
              Finns under Webbkoppling i projektet.
              {project && " Lämna tomt för att behålla den som är sparad."}
            </span>
            <input
              id="key"
              name="key"
              type="password"
              required={!project}
              maxLength={200}
              autoComplete="off"
              aria-describedby="key-hint"
            />
          </div>
        </>
      )}
      <div className="actions">
        <Button submit label="Spara" disabled={busy} />
        <p role="status" className="hint">
          {saved && !busy && "Sparat."}
        </p>
      </div>
      {error && (
        <Notice tone="danger" alert>
          {problem(error) ??
            (error instanceof ApiError && error.status === 422
              ? "Lägret gick inte att spara. Kontrollera länken och datumen: sista dagen får inte vara före den första, och ska vara idag eller senare och inom två år."
              : "Det gick inte att spara. Försök igen.")}
        </Notice>
      )}
    </form>
  );
}
