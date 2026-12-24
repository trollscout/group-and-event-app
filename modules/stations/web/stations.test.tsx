import { openApp, refuse } from "@core/testing";
import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const shown = [{ name: "stations", path: "/stations", label: "Stationer" }];

/** Answers the one question the page should ask, and nothing else. */
const stations = (answer: () => Response) => (request: Request) => {
  const asked = `${request.method} ${new URL(request.url).pathname}`;
  if (asked !== "GET /api/stations") throw new Error(`Unexpected request: ${asked}`);
  return answer();
};

test("the stations are listed with their time and place", async () => {
  const paddling = { name: "Paddling", place: "Badbryggan", starts: "09.00", leader: "Patrull Bävern" };
  openApp("/stations", { shown, answer: stations(() => Response.json([paddling])) });
  expect(await screen.findByText("Paddling")).toBeTruthy();
  expect(screen.getByText("09.00")).toBeTruthy();
  expect(screen.getByText("Badbryggan, Patrull Bävern")).toBeTruthy();
});

test("a failure is said", async () => {
  const answer = vi.fn(stations(() => refuse(404, "Not found")));
  openApp("/stations", { shown, answer });
  expect((await screen.findByRole("alert")).textContent).toBe("Stationerna gick inte att hämta.");
  // A wrong address would fail too, and look the same.
  expect(answer).toHaveReturned();
});
