import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ApiError, Loaded } from "./index";
import { openApp, refuse } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("every example is drawn with its code, without asking the back-end anything", async () => {
  openApp("/ui", { me: refuse(401, "Not signed in") });
  await screen.findByRole("heading", { level: 1, name: "Components" });
  const code = [...document.querySelectorAll("pre")].map((pre) => pre.textContent);
  expect(code).toHaveLength(screen.getAllByText("Code").length);
  for (const text of code) expect(text).toMatch(/^function \w+\(\) \{\n.*\n\}$/ms);
  const form = code.find((text) => text.includes("<FormFields"));
  expect(form).toMatch(/^const exampleForm: Form = \{\n.*^\};$.*^const noWhatProblem = .*;$/ms);
  expect(fetch).not.toHaveBeenCalled();
});

test("a dialog asks first, and is gone after either answer", async () => {
  openApp("/ui");
  const open = await screen.findByRole("button", { name: "Ta bort lägret" });
  for (const answer of ["Avbryt", "Ta bort lägret"]) {
    await userEvent.click(open);
    const dialog = screen.getByRole("dialog", { name: "Ta bort Höstlägret?" });
    await userEvent.click(within(dialog).getByRole("button", { name: answer }));
    expect(screen.queryByRole("dialog")).toBeNull();
  }
});

test("tabs show the chosen part, and the arrow keys go round", async () => {
  openApp("/ui");
  await userEvent.click(await screen.findByRole("tab", { name: "Fredag" }));
  expect(screen.getByRole("tabpanel", { name: "Fredag" }).textContent).toContain("klockan 18");
  await userEvent.keyboard("{ArrowLeft}");
  expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Söndag", selected: true }));
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Fredag", selected: true })).toBeTruthy();
});

test("a long list can be searched, and its rows fold out one by one or all at once", async () => {
  openApp("/ui");
  const field = await screen.findByRole("searchbox", { name: "Sök på namn" });
  const rows = () => [...document.querySelectorAll<HTMLDetailsElement>("details.fold")];
  const isOpen = () => rows().filter((row) => row.open).length;
  expect([rows().length, isOpen()]).toEqual([10, 0]);
  await userEvent.click(screen.getByText("Hedda Ny"));
  expect(rows().map((row) => row.open)).toEqual(rows().map((_, at) => at === 7));
  await userEvent.click(screen.getByRole("button", { name: "Öppna alla" }));
  expect(isOpen()).toBe(10);
  await userEvent.click(screen.getByRole("button", { name: "Stäng alla" }));
  expect(isOpen()).toBe(0);
  await userEvent.type(field, "ström JON");
  expect(rows().map((row) => row.querySelector("strong")?.textContent)).toEqual(["Jon Ström"]);
  await userEvent.type(field, "x");
  expect(screen.getByText("Inget matchar sökningen.")).toBeTruthy();
});

test("what was fetched stays when the connection fails, but not once the back-end has said no", () => {
  const loaded = (query: { data?: string; error?: Error }) => (
    <Loaded
      query={{ data: undefined, error: null, ...query, isFetching: false, refetch: vi.fn() }}
      failed="Gick inte."
    >
      {(data) => data}
    </Loaded>
  );
  const { rerender } = render(loaded({}));
  const show = (query: Parameters<typeof loaded>[0]) => {
    rerender(loaded(query));
    return document.body.textContent;
  };
  const down = new ApiError(503, "x");
  expect(show({})).toBe("Hämtar…");
  expect(show({ error: down })).toBe("Gick inte.Försök igen");
  expect(show({ data: "Svaren" })).toBe("Svaren");
  expect(show({ data: "Svaren", error: down })).toMatch(/^Gick inte\..*Försök igenSvaren$/);
  expect(show({ data: "Svaren", error: new ApiError(404, "x") })).toBe("Gick inte.");
  expect(show({ data: "Svaren", error: down })).toBe("Gick inte.Försök igen");
  expect(show({ data: "Nya svar" })).toBe("Nya svar");
});
