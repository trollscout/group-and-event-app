import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { openApp } from "../../../core/web/testing";

const shown = [{ name: "food_health", path: "/food_health", label: "Mat och hälsa" }];

const form = {
  format: 1,
  id: "food_health",
  title: "Mat och hälsa",
  sections: [
    {
      id: "food",
      title: "Mat och allergier",
      help: null,
      items: [
        {
          type: "choice",
          id: "special_diet",
          label: "Specialkost?",
          help: null,
          required: true,
          show_if: null,
          multiple: false,
          options: [
            { id: "nej", label: "Nej", help: null },
            { id: "ja", label: "Ja", help: null },
          ],
        },
        {
          type: "long_text",
          id: "diet_details",
          label: "Berätta mer",
          help: null,
          required: false,
          show_if: { question: "special_diet", is: "ja" },
          max_length: 2000,
        },
      ],
    },
    {
      id: "swimming",
      title: "Simkunnighet",
      help: null,
      items: [
        {
          type: "checkbox",
          id: "swims",
          label: "Kan simma 200 meter",
          help: null,
          required: false,
          show_if: null,
        },
      ],
    },
  ],
};

/** Open one of the module's pages as Lina, with `answer` standing in for the module's back-end. The form is
 * always the one above. */
const open = (path: string, answer: (request: Request) => Response) =>
  openApp(path, {
    shown,
    answer: (request) =>
      new URL(request.url).pathname === "/api/food_health/form" ? Response.json(form) : answer(request),
  });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("saving sends what was written", async () => {
  const sent: unknown[] = [];
  open("/food_health", (request) => {
    if (request.method === "GET") return Response.json({ member_no: 1, name: "Lina", answer: null });
    request.json().then((body) => sent.push(body));
    return new Response(null, { status: 204 });
  });
  expect(await screen.findByText("Du har inte svarat än.")).toBeTruthy();
  await userEvent.click(screen.getByLabelText("Ja"));
  await userEvent.type(screen.getByLabelText("Berätta mer"), "Inga nötter");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  expect(await screen.findByText("Sparat.")).toBeTruthy();
  expect(sent).toEqual([{ answers: { special_diet: "ja", diet_details: "Inga nötter" }, based_on: null }]);
});

test("the tab shown is kept in the address", async () => {
  const router = open("/food_health?del=swimming", () =>
    Response.json({ member_no: 1, name: "Lina", answer: null }),
  );
  expect(await screen.findByLabelText("Kan simma 200 meter")).toBeTruthy();
  await userEvent.click(screen.getByRole("tab", { name: "Mat och allergier" }));
  expect(router.state.location.search).toEqual({ del: "food" });
  expect(screen.getByLabelText("Ja")).toBeTruthy();
});

test("what the back-end refuses is marked beside its question", async () => {
  open("/food_health", (request) =>
    request.method === "GET"
      ? Response.json({ member_no: 1, name: "Lina", answer: null })
      : Response.json({ detail: [{ question: "diet_details", problem: "too_long" }] }, { status: 422 }),
  );
  await userEvent.click(await screen.findByLabelText("Ja"));
  await userEvent.type(screen.getByLabelText("Berätta mer"), "Inga nötter");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  expect(await screen.findByText("Högst 2000 tecken.")).toBeTruthy();
  expect(screen.getByText("Rätta det som är markerat och spara igen.")).toBeTruthy();
});

test("when someone else saved meanwhile, both answers are shown and the next save is based on theirs", async () => {
  const theirs = {
    answers: { special_diet: "ja", diet_details: "Ingen fisk" },
    updated_at: "2027-01-01T12:00:00.123456Z",
    updated_with: "email",
    updated_address_field: "guardian_2",
  };
  let saved = false;
  const sent: unknown[] = [];
  open("/food_health", (request) => {
    if (request.method === "GET")
      return Response.json({ member_no: 1, name: "Lina", answer: saved ? theirs : null });
    request.json().then((body) => sent.push(body));
    saved = true;
    return Response.json({ detail: "changed_since" }, { status: 409 });
  });
  await userEvent.click(await screen.findByLabelText("Ja"));
  const field = screen.getByLabelText("Berätta mer") as HTMLTextAreaElement;
  await userEvent.type(field, "Inga nötter");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));

  const alert = (await screen.findByRole("alert")).textContent;
  expect(alert).toContain("Någon annan sparade");
  expect(alert).toContain("via e-post, vårdnadshavare 2:s adress");
  expect(alert).toContain("Ingen fisk");
  expect(field.value).toBe("Inga nötter");

  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  await vi.waitFor(() => expect(sent).toHaveLength(2));
  expect(sent[1]).toEqual({
    answers: { special_diet: "ja", diet_details: "Inga nötter" },
    based_on: theirs.updated_at,
  });
});

test("what was written stays when saving fails", async () => {
  open("/food_health", (request) =>
    request.method === "GET"
      ? Response.json({ member_no: 1, name: "Lina", answer: null })
      : Response.json({ detail: "x" }, { status: 500 }),
  );
  await userEvent.click(await screen.findByLabelText("Ja"));
  const field = screen.getByLabelText("Berätta mer") as HTMLTextAreaElement;
  await userEvent.type(field, "Inga nötter");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  expect(await screen.findByText(/gick inte att spara/)).toBeTruthy();
  expect(field.value).toBe("Inga nötter");
});

test("a leader finds their troops below their own form, and only a leader", async () => {
  const troops = [{ troop_id: 101, name: "Bävrarna" }];
  open("/food_health", (request) =>
    new URL(request.url).pathname === "/api/food_health/troops"
      ? Response.json(troops)
      : Response.json({ member_no: 1, name: "Lina", answer: null }),
  );
  const troop = await screen.findByRole("link", { name: "Bävrarna" });
  expect(troop.getAttribute("href")).toBe("/food_health/troops/101");
  cleanup();
  open("/food_health", (request) =>
    new URL(request.url).pathname === "/api/food_health/troops"
      ? Response.json([])
      : Response.json({ member_no: 1, name: "Lina", answer: null }),
  );
  expect(await screen.findByText("Du har inte svarat än.")).toBeTruthy();
  expect(screen.queryByText("Avdelningar du leder")).toBeNull();
});

test("each scout's answers are shown, and who has not answered", async () => {
  const answered = {
    answers: { special_diet: "nej" },
    updated_at: "2027-01-01T12:00:00Z",
    updated_with: "scoutid",
    updated_address_field: null,
  };
  open("/food_health/troops/101", () =>
    Response.json({
      name: "Bävrarna",
      scouts: [
        { member_no: 2, name: "Alva Ek", answer: answered },
        { member_no: 3, name: "Bo Gran", answer: null },
      ],
    }),
  );
  expect(await screen.findByText("1 av 2 har svarat")).toBeTruthy();
  expect(screen.getByText("Specialkost?").nextSibling?.textContent).toBe("Nej");
  expect(screen.getByText("Har inte svarat")).toBeTruthy();
});

test("a troop the back-end refuses shows nothing but a message", async () => {
  open("/food_health/troops/102", () => Response.json({ detail: "Not Found" }, { status: 404 }));
  expect((await screen.findByRole("alert")).textContent).toContain("gick inte att hämta");
});

test("all answers can be removed, after the member says yes", async () => {
  const answer = {
    answers: { special_diet: "nej" },
    updated_at: "2027-01-01T12:00:00.123456Z",
    updated_with: "scoutid",
    updated_address_field: null,
  };
  let removed = false;
  const asked: string[] = [];
  vi.stubGlobal("confirm", (question: string) => {
    asked.push(question);
    return asked.length > 1;
  });
  open("/food_health", (request) => {
    if (request.method === "GET")
      return Response.json({ member_no: 1, name: "Lina", answer: removed ? null : answer });
    expect(request.method).toBe("DELETE");
    expect(new URL(request.url).searchParams.get("based_on")).toBe(answer.updated_at);
    removed = true;
    return new Response(null, { status: 204 });
  });
  await userEvent.click(await screen.findByRole("button", { name: "Ta bort alla svar" }));
  expect(removed).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Ta bort alla svar" }));
  expect(await screen.findByText("Alla svar är borttagna.")).toBeTruthy();
  expect(asked[0]).toContain("Det går inte att ångra");
  expect(screen.queryByRole("button", { name: "Ta bort alla svar" })).toBeNull();
});
