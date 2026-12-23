import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { openApp } from "../../../core/web/testing";

const google = "health-app@example.org";
const sheet = { kind: "sheet", sheet_id: "made-up-sheet-id-1234567890", tab: "Svar", column: "Nummer" };
const camp = {
  camp_id: 7,
  name: "Kopparbo",
  starts_on: "2027-07-04",
  ends_on: "2027-07-11",
  source: sheet as object,
  may_change: true,
};

/** Open a page as lägeransvarig. What is sent ends up in the list that is returned, and a new camp gets number
 * 8 and is then among the camps. Only those have participants. */
function open(
  path: string,
  {
    camps = [camp],
    google_address = google as string | null,
    participants = () => Response.json({ participants: [{ member_no: 2, name: "Alva Ek" }], unknown: [] }),
    change = () => new Response(null, { status: 204 }),
  } = {},
) {
  const sent: [string, unknown][] = [];
  const kept = [...camps];
  const router = openApp(path, {
    shown: [{ name: "camps", path: "/camps", label: "Läger" }],
    answer: async (request) => {
      const { pathname } = new URL(request.url);
      if (request.method === "GET") {
        if (pathname === "/api/camps") return Response.json({ camps: kept, google_address });
        return kept.some(({ camp_id }) => pathname === `/api/camps/${camp_id}/participants`)
          ? participants()
          : Response.json({ detail: "Not Found" }, { status: 404 });
      }
      const body = request.method === "DELETE" ? null : await request.json();
      sent.push([request.method, body]);
      if (request.method !== "POST") return change();
      kept.push({ ...body, camp_id: 8, may_change: true });
      return Response.json({ camp_id: 8 }, { status: 201 });
    },
  });
  return { sent, router };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function nameAndDates() {
  await userEvent.type(await screen.findByLabelText("Lägrets namn"), "Kopparbo");
  await userEvent.type(screen.getByLabelText("Första dagen"), "2027-07-04");
  await userEvent.type(screen.getByLabelText("Sista dagen"), "2027-07-11");
}
const save = () => userEvent.click(screen.getByRole("button", { name: "Spara" }));
const address = "https://docs.google.com/spreadsheets/d/made-up-sheet-id-1234567890/edit";
const dates = { name: "Kopparbo", starts_on: "2027-07-04", ends_on: "2027-07-11" };

test("a new camp can read its participants from a sheet", async () => {
  const { sent, router } = open("/camps/new", { camps: [] });
  await nameAndDates();
  expect(screen.getByText(google)).toBeTruthy();
  await userEvent.type(screen.getByLabelText("Länk till arket"), address);
  await userEvent.type(screen.getByLabelText(/Rubriken på kolumnen/), "Nummer");
  await save();
  expect(await screen.findByText("Alva Ek")).toBeTruthy();
  const source = { ...sheet, sheet_id: address, tab: "Formulärsvar 1" };
  expect(sent).toEqual([["POST", { ...dates, source, key: null }]]);
  expect(router.state.location.pathname).toBe("/camps/8");
  expect((screen.getByLabelText("Länk till arket") as HTMLInputElement).value).toBe(address);
});

test("a new camp can read them from a project in Scoutnet instead", async () => {
  const { sent } = open("/camps/new", { camps: [] });
  await nameAndDates();
  await userEvent.click(screen.getByLabelText("Projekt i Scoutnet"));
  await userEvent.type(screen.getByLabelText("Projektets nummer"), "4711");
  await userEvent.type(screen.getByLabelText(/API-nyckel/), "hemlig");
  await save();
  await screen.findByText("Alva Ek");
  expect((screen.getByLabelText("Projektets nummer") as HTMLInputElement).value).toBe("4711");
  expect(sent).toEqual([
    ["POST", { ...dates, source: { kind: "project", project_id: 4711 }, key: "hemlig" }],
  ]);
});

test("without a Google account only a project can be chosen", async () => {
  open("/camps/new", { camps: [], google_address: null });
  expect(await screen.findByLabelText("Projektets nummer")).toBeTruthy();
  expect(screen.queryByLabelText("Google-ark")).toBeNull();
});

test("a saved key is not asked for again", async () => {
  const project = { ...camp, source: { kind: "project", project_id: 4711 } };
  const { sent } = open("/camps/7", { camps: [project] });
  await userEvent.type(await screen.findByLabelText("Lägrets namn"), " 27");
  await save();
  expect(await screen.findByText("Sparat.")).toBeTruthy();
  expect(sent[0]?.[1]).toMatchObject({ name: "Kopparbo 27", key: null });
});

test("what is wrong with the source is told, and who is not in Scoutnet", async () => {
  const refuse = () => Response.json({ detail: "no_such_column" }, { status: 503 });
  open("/camps/7", { participants: refuse });
  expect((await screen.findByRole("alert")).textContent).toContain("ingen kolumn med den rubriken");
  cleanup();
  open("/camps/7", { participants: () => Response.json({ participants: [], unknown: [4, 9] }) });
  expect(await screen.findByText(/Rad i arket: 4, 9/)).toBeTruthy();
});

test("a refused save keeps what was written", async () => {
  open("/camps/7", { change: () => Response.json({ detail: [] }, { status: 422 }) });
  const name = (await screen.findByLabelText("Lägrets namn")) as HTMLInputElement;
  await userEvent.type(name, " 27");
  await save();
  expect((await screen.findByRole("alert")).textContent).toContain("Kontrollera länken och datumen");
  expect(name.value).toBe("Kopparbo 27");
});

test("a camp that is over can only be removed, after a yes", async () => {
  vi.stubGlobal("confirm", () => true);
  const { sent, router } = open("/camps/7", { camps: [{ ...camp, may_change: false }] });
  await screen.findByText("Lägret är slut och kan inte ändras.");
  expect(screen.queryByRole("button", { name: "Spara" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Ta bort lägret" }));
  await vi.waitFor(() => expect(router.state.location.pathname).toBe("/camps"));
  expect(sent).toEqual([["DELETE", null]]);
});
