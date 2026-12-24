import { openApp, refuse } from "@core/testing";
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const shown = [{ name: "stations", path: "/stations", label: "Stationer" }];
const paddling = { name: "Paddling", place: "Badbryggan" };
const programme = {
  stations: [paddling, { name: "Klättring", place: "Norra berget" }],
  rounds: ["09.00", "10.30"],
  village: "Norrbyn",
  visits: [{ starts: "09.00", station: paddling }],
  leads_a_station: false,
};
const visit = (turn: number, station: string, village: string, names: string[]) => ({
  turn,
  station,
  village,
  leader: "Omar Skogsmo",
  participants: names.map((name, at) => ({
    member_no: turn * 10 + at,
    name,
    group: "Testkåren",
    here: false,
  })),
});
const atPaddling = [visit(0, "Paddling", "Norrbyn", ["Alva Ek", "Femi Tall"])];

/** A back-end with these answers and no others. Returns the changes it was sent. */
function open(
  path: string,
  {
    arrivals = [] as object[] | Response,
    save = (_path: string): Response | Promise<Response> => new Response(null, { status: 204 }),
  },
) {
  const sent: string[] = [];
  openApp(path, {
    shown,
    answer: async (request) => {
      const { pathname } = new URL(request.url);
      if (request.method === "PUT") {
        sent.push(`${pathname} ${await request.text()}`);
        return save(pathname);
      }
      if (pathname === "/api/stations") return Response.json(programme);
      if (pathname === "/api/stations/arrivals")
        return arrivals instanceof Response ? arrivals.clone() : Response.json(arrivals);
      throw new Error(`Unexpected request: ${pathname}`);
    },
  });
  return sent;
}

test("a participant sees where their village goes, and no way to the names", async () => {
  open("/stations", {});
  expect(await screen.findByText("Norrbyn på lördag")).toBeTruthy();
  expect(screen.getByText("Börjar 09.00, 10.30")).toBeTruthy();
  expect(screen.getAllByText("Badbryggan")).toHaveLength(2);
  expect(screen.queryByText("Vilka som har kommit")).toBeNull();
});

test("a station leader ticks off who has come", async () => {
  const sent = open("/stations/arrivals", { arrivals: atPaddling });
  await userEvent.click(await screen.findByRole("checkbox", { name: /Alva Ek/ }));
  expect(await screen.findByText("1 av 2")).toBeTruthy();
  expect(sent).toEqual(['/api/stations/arrivals/0/0 {"here":true}']);
  await userEvent.click(screen.getByRole("tab", { name: "10.30" }));
  expect(screen.getByText("Ingen by kommer den här gången.")).toBeTruthy();
});

test("nobody is ticked off when it could not be saved", async () => {
  open("/stations/arrivals", { arrivals: atPaddling, save: () => refuse(500, "x") });
  await userEvent.click(await screen.findByRole("checkbox", { name: /Alva Ek/ }));
  expect((await screen.findByRole("alert")).textContent).toContain("gick inte att spara");
  expect(screen.getByRole<HTMLInputElement>("checkbox", { name: /Alva Ek/ }).checked).toBe(false);
  expect(screen.getByText("0 av 2")).toBeTruthy();
});

test("one that could not be saved is still told of when the next one was", async () => {
  let answerAlva = (_: Response) => {};
  let refused = false;
  open("/stations/arrivals", {
    arrivals: atPaddling,
    save: (path) =>
      path.endsWith("/0/0") && !refused
        ? new Promise((resolve) => {
            answerAlva = resolve;
          })
        : new Response(null, { status: 204 }),
  });
  await userEvent.click(await screen.findByRole("checkbox", { name: /Alva Ek/ }));
  await userEvent.click(screen.getByRole("checkbox", { name: /Femi Tall/ }));
  expect(await screen.findByText("1 av 2")).toBeTruthy();
  refused = true;
  answerAlva(refuse(500, "x"));
  expect((await screen.findByRole("alert")).textContent).toContain("spara Alva Ek (09.00)");
  await userEvent.click(screen.getByRole("checkbox", { name: /Alva Ek/ }));
  expect(await screen.findByText("2 av 2")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("the camp management gets a folded row for each station", async () => {
  open("/stations/arrivals", { arrivals: [...atPaddling, visit(0, "Klättring", "Söderbyn", ["Bo Gran"])] });
  expect(await screen.findByText("Klättring")).toBeTruthy();
  expect([...document.querySelectorAll("details")].map((row) => row.open)).toEqual([false, false]);
});

test("someone who leads no station is told so", async () => {
  open("/stations/arrivals", { arrivals: refuse(404, "Not Found") });
  expect((await screen.findByRole("alert")).textContent).toContain("leder du ingen station");
});
