import { onlineManager } from "@tanstack/react-query";
import { act, cleanup, screen } from "@testing-library/react";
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

/** A saved answer, the `minute`th one. */
const savedAnswer = (diet_details: string, minute: number) => ({
  answers: { special_diet: "ja", diet_details },
  updated_at: `2027-01-01T12:0${minute}:00.123456Z`,
  updated_with: "scoutid",
  updated_address_field: null,
});

/** A back-end that keeps one answer and refuses a change based on another, as the real one does. */
function keeping(first: ReturnType<typeof savedAnswer> | null) {
  const kept = { answer: first, refused: 0 };
  const answer = async (request: Request) => {
    const { pathname, searchParams } = new URL(request.url);
    if (pathname === "/api/food_health/troops") return Response.json([]);
    if (request.method === "GET") return Response.json({ member_no: 1, name: "Lina", answer: kept.answer });
    const body = request.method === "PUT" ? await request.json() : null;
    const based_on = body ? body.based_on : searchParams.get("based_on");
    if (based_on !== (kept.answer?.updated_at ?? null)) {
      kept.refused += 1;
      return Response.json({ detail: "changed_since" }, { status: 409 });
    }
    kept.answer = body && { ...savedAnswer("", 9), answers: body.answers };
    return new Response(null, { status: 204 });
  };
  return { kept, answer };
}

/** Lose the connection and get it back, which makes React Query fetch again. */
const reconnect = () =>
  act(async () => {
    onlineManager.setOnline(false);
    onlineManager.setOnline(true);
  });

/** Open one of the module's pages as Lina, with `answer` standing in for the module's back-end. The form is
 * always the one above, and there are no camps unless `camps` says so. */
const open = (
  path: string,
  answer: (request: Request) => Response | Promise<Response>,
  camps: object[] = [],
) =>
  openApp(path, {
    shown,
    answer: (request) => {
      const { pathname } = new URL(request.url);
      if (pathname === "/api/food_health/form") return Response.json(form);
      if (pathname === "/api/food_health/camps" && request.method === "GET") return Response.json(camps);
      return answer(request);
    },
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

test("a refused removal shows the newer answers beside what was written, before they can be removed", async () => {
  vi.stubGlobal("confirm", () => true);
  const { kept, answer } = keeping(savedAnswer("Inga nötter", 1));
  open("/food_health", answer);
  const field = (await screen.findByLabelText("Berätta mer")) as HTMLTextAreaElement;
  await userEvent.type(field, " alls");
  kept.answer = savedAnswer("Ingen fisk", 2);

  await userEvent.click(screen.getByRole("button", { name: "Ta bort alla svar" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Ingen fisk");
  expect(field.value).toBe("Inga nötter alls");
  expect(kept.answer).not.toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "Ta bort alla svar" }));
  expect(await screen.findByText("Alla svar är borttagna.")).toBeTruthy();
  expect(kept.answer).toBeNull();
});

test("a newer answer fetched in the background is not overwritten or removed unseen", async () => {
  vi.stubGlobal("confirm", () => true);
  for (const button of ["Spara", "Ta bort alla svar"]) {
    const { kept, answer } = keeping(savedAnswer("Inga nötter", 1));
    open("/food_health", answer);
    await userEvent.type(await screen.findByLabelText("Berätta mer"), " alls");
    kept.answer = savedAnswer("Ingen fisk", 2);
    const before = vi.mocked(fetch).mock.calls.length;
    await reconnect();
    await vi.waitFor(() => expect(vi.mocked(fetch).mock.calls.length).toBeGreaterThan(before));

    await userEvent.click(screen.getByRole("button", { name: button }));
    expect((await screen.findByRole("alert")).textContent).toContain("Ingen fisk");
    expect(kept.refused).toBe(1);
    expect(kept.answer?.answers.diet_details).toBe("Ingen fisk");
    cleanup();
  }
});

test("a save made offline does not overwrite an answer that came meanwhile", async () => {
  const { kept, answer } = keeping(savedAnswer("Inga nötter", 1));
  open("/food_health", answer);
  await screen.findByLabelText("Berätta mer");
  await act(async () => onlineManager.setOnline(false));
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  kept.answer = savedAnswer("Ingen fisk", 2);
  await act(async () => onlineManager.setOnline(true));
  expect((await screen.findByRole("alert")).textContent).toContain("Ingen fisk");
  expect(kept.answer.answers.diet_details).toBe("Ingen fisk");
});

test("when someone else removed the answers meanwhile, what was written can still be saved", async () => {
  const { kept, answer } = keeping(savedAnswer("Inga nötter", 1));
  open("/food_health", answer);
  await userEvent.type(await screen.findByLabelText("Berätta mer"), " alls");
  kept.answer = null;
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Någon annan tog bort svaren");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  expect(await screen.findByText("Sparat.")).toBeTruthy();
  expect((kept.answer as ReturnType<typeof savedAnswer> | null)?.answers.diet_details).toBe(
    "Inga nötter alls",
  );
});

test("nothing can be written while a save is on its way", async () => {
  const { answer } = keeping(null);
  let finish = () => {};
  const held = new Promise<void>((resolve) => {
    finish = resolve;
  });
  open("/food_health", async (request) => {
    if (request.method === "PUT") await held;
    return answer(request);
  });
  await userEvent.click(await screen.findByLabelText("Ja"));
  const field = screen.getByLabelText("Berätta mer") as HTMLTextAreaElement;
  await userEvent.type(field, "Inga nötter");
  await userEvent.click(screen.getByRole("button", { name: "Spara" }));
  await vi.waitFor(() => expect(field.matches(":disabled")).toBe(true));
  await userEvent.type(field, " alls");
  expect(field.value).toBe("Inga nötter");
  finish();
  expect(await screen.findByText("Sparat.")).toBeTruthy();
  expect(field.matches(":disabled")).toBe(false);
  expect(field.value).toBe("Inga nötter");
});

test("a leader who is refused after reading a troop no longer sees it, but a lost connection hides nothing", async () => {
  let status = 200;
  open("/food_health/troops/101", () =>
    status === 200
      ? Response.json({
          name: "Bävrarna",
          scouts: [{ member_no: 2, name: "Alva Ek", answer: savedAnswer("Inga nötter", 1) }],
        })
      : Response.json({ detail: "x" }, { status }),
  );
  expect(await screen.findByText("Inga nötter")).toBeTruthy();
  const refetch = async (next: number) => {
    status = next;
    const before = vi.mocked(fetch).mock.calls.length;
    await reconnect();
    await vi.waitFor(() => expect(vi.mocked(fetch).mock.calls.length).toBeGreaterThan(before));
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
  };
  await refetch(503);
  expect(screen.getByText("Inga nötter")).toBeTruthy();
  await refetch(404);
  expect(screen.queryByText("Inga nötter")).toBeNull();
  expect(screen.getByRole("alert").textContent).toContain("gick inte att hämta");
});

const camp = {
  camp_id: 7,
  name: "Kopparbo",
  starts_on: "2027-07-04",
  ends_on: "2027-07-11",
  readable_until: "2027-07-18",
};
const nothingElse = (request: Request) =>
  new URL(request.url).pathname === "/api/food_health/troops"
    ? Response.json([])
    : Response.json({ member_no: 1, name: "Lina", answer: null });

test("only those the back-end gives camps find them", async () => {
  open("/food_health", nothingElse, [camp]);
  const link = await screen.findByRole("link", { name: /Kopparbo/ });
  expect(link.getAttribute("href")).toBe("/food_health/camps/7");
  cleanup();
  open("/food_health", nothingElse);
  await screen.findByText("Du har inte svarat än.");
  expect(screen.queryByText("Läger")).toBeNull();
});

test("a camp shows its participants, who is unknown, and when only the food is shown", async () => {
  open("/food_health/camps/7", () =>
    Response.json({
      camp,
      participants: [
        { member_no: 2, name: "Alva Ek", answer: savedAnswer("Inga nötter", 1) },
        { member_no: 3, name: "Bo Gran", answer: null },
      ],
      unknown: [4, 9],
      unknown_in: "sheet",
      only_food: true,
    }),
  );
  expect(await screen.findByText("1 av 2 har svarat")).toBeTruthy();
  expect(screen.getByText("Inga nötter")).toBeTruthy();
  expect(screen.getByText("Du ser bara svaren om mat.")).toBeTruthy();
  expect(screen.getByText(/Rad i arket: 4, 9/)).toBeTruthy();
});

test("a camp that is refused is told from one whose source does not answer", async () => {
  open("/food_health/camps/7", () => Response.json({ detail: "Not Found" }, { status: 404 }));
  expect((await screen.findByRole("alert")).textContent).toContain("kräver en lägerroll");
  cleanup();
  open("/food_health/camps/7", () => Response.json({ detail: "refused" }, { status: 503 }));
  expect((await screen.findByRole("alert")).textContent).toContain("gick inte att hämta just nu");
});
