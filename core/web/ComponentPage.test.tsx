import { cleanup, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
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
