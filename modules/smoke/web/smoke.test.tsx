import { openApp } from "@core/testing";
import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("a module's page is found by its folder", async () => {
  openApp("/smoke", {
    shown: [{ name: "smoke", path: "/smoke", label: "Test" }],
    answer: () => Response.json({ rows: 3 }),
  });
  expect(await screen.findByText("Rader: 3")).toBeTruthy();
});
