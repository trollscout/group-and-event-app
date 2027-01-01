import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { lina, openApp, testkåren } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const inGroup = { home_group: null, roles: [] };

const members = [
  { member_no: 9001, name: "Lina Ledarsson", troop: "Bävrarna", roles_in: ["Bävrarna"], ...inGroup },
  { member_no: 9011, name: "Alva Ek", troop: "Bävrarna", roles_in: [], ...inGroup },
  { member_no: 9021, name: "Disa Lönn", troop: "Uggleflocken", roles_in: [], ...inGroup },
  // Enough for a list one can search.
  ...Array.from({ length: 8 }, (_, i) => ({
    member_no: 9100 + i,
    name: `Scout ${i}`,
    troop: "Uggleflocken",
    roles_in: [],
    ...inGroup,
  })),
];

const atEvent = [
  ["Ture Främling", "Exempelkåren", ["leader:norrbyn"]],
  ["Moa Påhittad", "Exempelkåren", []],
  ["Nils Provdal", null, []],
  ...Array.from({ length: 8 }, (_, i) => [`Deltagare ${i}`, "Påhittskåren", []]),
].map(([name, home_group, roles], i) => ({
  member_no: 9200 + i,
  name,
  troop: null,
  roles_in: [],
  home_group,
  roles,
}));

/** Open the page, and collect who we asked to become. The back-end refuses, so the page stays. */
function open({
  email_login = false,
  people_from = testkåren.people_from,
  people = members as unknown[],
} = {}) {
  const sent: unknown[] = [];
  openApp("/impersonation", {
    me: { ...lina, may_impersonate: true },
    installation: { ...testkåren, email_login, people_from },
    answer: async (request) => {
      if (request.method !== "POST") return Response.json(people);
      sent.push(await request.json());
      return Response.json({ detail: "Not Found" }, { status: 404 });
    },
  });
  return sent;
}

const people = () => screen.getAllByRole("button").filter((button) => button.classList.contains("row"));

test("search for a member and become them", async () => {
  const sent = open();
  fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "bävrarna alva" } });
  expect(people().map((button) => button.querySelector("strong")?.textContent)).toEqual(["Alva Ek"]);

  fireEvent.click(people()[0] as HTMLElement);
  expect((await screen.findByRole("alert")).textContent).toContain("gick inte att byta");
  expect(sent).toEqual([{ member_no: 9011, signed_in_with: "scoutid" }]);
});

test("at an event, people are found by scout group and role", async () => {
  open({ people_from: "project", people: atEvent });
  const search = await screen.findByRole("searchbox", { name: /kår eller roll/ });
  const shown = () => people().map((button) => button.querySelector("small")?.textContent);
  expect(shown().slice(0, 3)).toEqual(["Exempelkåren, leader:norrbyn", "Exempelkåren", "Ingen kår"]);
  fireEvent.change(search, { target: { value: "leader:norrbyn" } });
  expect(shown()).toEqual(["Exempelkåren, leader:norrbyn"]);
});

test("become someone as signed in by email", async () => {
  const sent = open({ email_login: true });
  fireEvent.click(await screen.findByRole("checkbox", { name: /^Visa som inloggad med e-post/ }));
  fireEvent.click(await screen.findByRole("button", { name: /^Lina Ledarsson/ }));
  await screen.findByRole("alert");
  expect(sent).toEqual([{ member_no: 9001, signed_in_with: "email" }]);
});

test("email is no choice where nobody can sign in with it", async () => {
  open();
  await screen.findByRole("button", { name: /^Lina Ledarsson/ });
  expect(screen.queryByRole("checkbox")).toBeNull();
});
