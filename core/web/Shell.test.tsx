import { act, cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { openApp, refuse, testkåren } from "./testing";

/** Open the app, and collect what the page sends to addresses other than the core's own. */
function open(path: string, options: Parameters<typeof openApp>[1] & { other?: Response } = {}) {
  const sent: { url: string; body: unknown }[] = [];
  const { other = new Response(null, { status: 204 }) } = options;
  openApp(path, {
    ...options,
    answer: async (request) => {
      if (request.method === "GET") return Response.json({});
      sent.push({ url: new URL(request.url).pathname, body: await request.json().catch(() => null) });
      return other.clone();
    },
  });
  return sent;
}

const signedOut = refuse(401, "not_signed_in");

// The core is tested without the modules in modules/, so it gets a made-up one with a page and a deeper page.
vi.mock("./module", async () => {
  // Imported here, since a mock runs before the file's own imports. No JSX for the same reason.
  const { createElement } = await import("react");
  const { createRoute } = await import("@tanstack/react-router");
  const { rootRoute } = await import("./routes");
  const { Page } = await import("./ui/components");
  const page = (path: string, title: string, back?: { label: string; to: string }) =>
    createRoute({
      getParentRoute: () => rootRoute,
      path,
      component: () => createElement(Page, { title, back, children: null }),
    });
  const routes = [
    page("/packing", "Packlista"),
    page("/packing/days/1", "Dag 1", { label: "Packlista", to: "/packing" }),
  ];
  const icon = createElement("span");
  const withCard = (name: string) => ({
    name,
    routes: [page(`/${name}`, `Om ${name}`)],
    icon,
    startCard: () => createElement("p", null, `Kort från ${name}`),
  });
  return { webModules: [{ name: "packing", routes, icon }, withCard("news"), withCard("weather")] };
});

// What the app's own index.html says, which is there before any of the app has loaded.
vi.hoisted(() => {
  document.title = "Testappen";
  document.head.innerHTML += '<meta name="description" content="För dig som provar." />';
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("someone signed out is asked to sign in", async () => {
  open("/", { me: signedOut });
  const scoutid = await screen.findByRole("link", { name: "Logga in med ScoutID" });
  expect(scoutid.getAttribute("href")).toBe("/auth/login");
  expect(screen.queryByRole("button", { name: "Logga ut" })).toBeNull();
  expect(screen.queryByLabelText("E-postadress")).toBeNull();
});

test("signing in leads back to the page one was on its way to", async () => {
  const installation = { ...testkåren, email_login: true };
  const sent = open("/packing/days/1?login=failed&show=all#top", { me: signedOut, installation });
  const scoutid = await screen.findByRole("link", { name: "Logga in med ScoutID" });
  const wanted = "/packing/days/1?show=all#top";
  expect(scoutid.getAttribute("href")).toBe(`/auth/login?to=${encodeURIComponent(wanted)}`);
  await userEvent.type(screen.getByLabelText(/personnummer eller medlemsnummer/), "9011");
  await userEvent.type(screen.getByLabelText("E-postadress"), "maria.ek@example.org");
  await userEvent.click(screen.getByRole("button", { name: "Skicka länk" }));
  await screen.findByRole("status");
  expect(sent[0]?.body).toMatchObject({ to: wanted });
});

test("a failed sign-in says so", async () => {
  open("/?login=failed", { me: signedOut });
  expect((await screen.findByRole("alert")).textContent).toContain("Inloggningen gick inte igenom");
});

test("where email sign-in is on, a link can be asked for", async () => {
  const installation = { ...testkåren, email_login: true, contact_email: "it@example.org" };
  const sent = open("/", { me: signedOut, installation, other: new Response(null, { status: 202 }) });
  await userEvent.type(await screen.findByLabelText(/personnummer eller medlemsnummer/), "20150517-7898");
  await userEvent.type(screen.getByLabelText("E-postadress"), "maria.ek@example.org");
  await userEvent.click(screen.getByRole("button", { name: "Skicka länk" }));
  expect((await screen.findByRole("status")).textContent).toContain("Om uppgifterna stämmer");
  expect(screen.getByText(/Kontakta it@example.org/)).toBeTruthy();
  expect(sent).toEqual([
    { url: "/api/email-login", body: { number: "20150517-7898", email: "maria.ek@example.org", to: "/" } },
  ]);
});

test("a sign-in link signs in only when its button is pressed", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign, hash: "#the-secret-from-the-mail" });
  const sent = open("/email-link", { me: signedOut });
  const button = await screen.findByRole("button", { name: "Logga in" });
  expect(sent).toEqual([]);
  await userEvent.click(button);
  await vi.waitFor(() => expect(assign).toHaveBeenCalledWith(`${window.location.origin}/`));
  expect(sent).toEqual([{ url: "/api/email-login/redeem", body: { secret: "the-secret-from-the-mail" } }]);
});

test.each(["/packing/days/1?show=all#top", "//example.org"])("a sign-in link opens %s here", async (to) => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign, hash: `#the-secret${to}` });
  const sent = open("/email-link", { me: signedOut });
  await userEvent.click(await screen.findByRole("button", { name: "Logga in" }));
  await vi.waitFor(() => expect(assign).toHaveBeenCalledWith(window.location.origin + to));
  expect(sent[0]?.body).toEqual({ secret: "the-secret" });
});

test("a used or old link says so", async () => {
  vi.stubGlobal("location", { ...window.location, hash: "#used" });
  open("/email-link", { me: signedOut, other: refuse(400, "link_not_valid") });
  await userEvent.click(await screen.findByRole("button", { name: "Logga in" }));
  expect((await screen.findByRole("alert")).textContent).toContain("kan bara användas en gång");
});

test("a member of another group is told so and can sign out", async () => {
  open("/", { me: refuse(403, "not_a_member") });
  expect(await screen.findByText(/inte medlem i Testkåren/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Logga ut" })).toBeTruthy();
});

test("someone with neither a registration nor a role at the event is told so", async () => {
  const installation = { ...testkåren, people_from: "project" as const };
  open("/", { me: refuse(403, "not_a_member"), installation });
  expect(
    await screen.findByText(/hittar varken en bekräftad anmälan till Testkåren eller en roll/),
  ).toBeTruthy();
});

test("trouble in the back-end is not mistaken for being signed out, and one can still sign out", async () => {
  open("/", { me: refuse(503, "members_unavailable") });
  expect(await screen.findByText(/Något gick fel/)).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Logga in med ScoutID" })).toBeNull();
  expect(screen.getByRole("button", { name: "Logga ut" })).toBeTruthy();
});

test("the test version says so", async () => {
  open("/", { me: signedOut });
  expect(await screen.findByText(/Skriv inga riktiga uppgifter/)).toBeTruthy();
});

test("the app is called what its own page says", async () => {
  open("/", { me: signedOut });
  expect(await screen.findByRole("heading", { name: "Välkommen till Testappen" })).toBeTruthy();
  expect(screen.getByText("För dig som provar.")).toBeTruthy();
  expect(document.title).toBe("Testappen");
  cleanup();
  open("/profile");
  expect(await screen.findByRole("link", { name: /^Testkåren ?Testappen$/ })).toBeTruthy();
  await screen.findByRole("heading", { name: "Profil" });
  expect(document.title).toBe("Profil – Testappen");
});

const logos = () => document.querySelectorAll('img[src="/api/logo"]');

const news = { name: "news", path: "/news", label: "Nyheter" };
const weather = { name: "weather", path: "/weather", label: "Väder" };
/** The entries in the phone's bar, with the marked one in stars. */
const bar = () =>
  [...document.querySelectorAll(".tabstrip a")].map((a) =>
    a.hasAttribute("aria-current") ? `*${a.textContent}*` : a.textContent,
  );

test("the start page holds the cards of the modules one sees, in the menu's order", async () => {
  open("/", { shown: [weather, packing, news] });
  await screen.findByRole("heading", { name: "Välkommen" });
  expect(screen.getAllByText(/^Kort från/).map((card) => card.textContent)).toEqual([
    "Kort från weather",
    "Kort från news",
  ]);
  expect(bar()).toEqual(["*Start*", "Väder", "Packlista", "Nyheter"]);
});

test("with one card there is no start page, and the first module opens", async () => {
  open("/", { shown: [packing, news] });
  expect(await screen.findByRole("heading", { name: "Packlista" })).toBeTruthy();
  expect(bar()).toEqual(["*Packlista*", "Nyheter"]);
});

test("what a phone's bar has no room for is behind Mer, and the side menu shows it all", async () => {
  const others = ["Ett", "Två", "Tre"].map((label) => ({ name: label, path: `/${label}`, label }));
  const shown = [...others, news, weather];
  open("/weather", { shown });
  await screen.findByRole("heading", { name: "Om weather" });
  expect(bar()).toEqual(["Start", "Ett", "Två", "Tre", "*Mer*"]);
  expect(document.querySelectorAll(".sidemenu-items a")).toHaveLength(6);
  await userEvent.click(screen.getByRole("link", { name: "Mer" }));
  await screen.findByRole("heading", { name: "Mer" });
  expect([...document.querySelectorAll("a.row")].map((a) => a.getAttribute("href"))).toEqual([
    "/news",
    "/weather",
  ]);
  cleanup();
  open("/weather", { shown: shown.slice(1) });
  await screen.findByRole("heading", { name: "Om weather" });
  expect(bar()).toEqual(["Start", "Två", "Tre", "Nyheter", "*Väder*"]);
});

test("the group's logo stands by its name where there is one", async () => {
  open("/", { me: signedOut, installation: { ...testkåren, logo: true } });
  await screen.findByRole("link", { name: "Logga in med ScoutID" });
  expect(logos()).toHaveLength(1);
  expect(document.querySelector('link[rel="icon"]')?.getAttribute("href")).toBe("/api/logo");
  cleanup();
  open("/", { me: signedOut });
  await screen.findByRole("link", { name: "Logga in med ScoutID" });
  expect(logos()).toHaveLength(0);
});

const alva = {
  member_no: 2,
  name: "Alva Ek",
  impersonated: false,
  may_impersonate: false,
  signed_in_with: "scoutid",
  address_field: null,
  more_with_scoutid: false,
};

const packing = { name: "packing", path: "/packing", label: "Packlista" };
const games = { name: "games", path: "/games", label: "Lekar" };

test("the menu holds what the back-end shows, and opens on its first entry", async () => {
  open("/", { me: alva, shown: [packing] });
  const links = await screen.findAllByRole("link", { name: "Packlista" });
  expect(links.map((link) => link.getAttribute("href"))).toContain("/packing");
  expect(await screen.findByRole("heading", { name: "Packlista" })).toBeTruthy();
});

test("signed in, the logo is in the side menu and the top bar", async () => {
  open("/", { me: alva, shown: [packing], installation: { ...testkåren, logo: true } });
  await screen.findByRole("heading", { name: "Packlista" });
  expect(logos()).toHaveLength(2);
});

test("a module's deeper page marks the module's entry", async () => {
  open("/packing/days/1", { me: alva, shown: [packing, games] });
  await screen.findByRole("heading", { name: "Dag 1" });
  const entries = screen.getAllByRole("link", { name: "Packlista" });
  await vi.waitFor(() =>
    expect(entries.every((link) => link.getAttribute("aria-current") === "page")).toBe(true),
  );
  const other = screen.getAllByRole("link", { name: "Lekar" });
  expect(other.some((link) => link.hasAttribute("aria-current"))).toBe(false);
});

test("a module the back-end does not show is neither in the menu nor reachable", async () => {
  open("/packing", { me: alva });
  expect(await screen.findByRole("heading", { name: "Sidan finns inte" })).toBeTruthy();
  expect(screen.queryByRole("navigation", { name: "Meny" })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Packlista" })).toBeNull();
});

test("when the menu cannot be read, the profile and its way out are still there", async () => {
  open("/packing", { me: alva, shown: refuse(503, "members_unavailable") });
  expect(await screen.findByText(/Något gick fel/)).toBeTruthy();
  cleanup();
  open("/profile", { me: alva, shown: refuse(503, "members_unavailable") });
  expect(await screen.findByRole("heading", { name: "Profil" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Logga ut" })).toBeTruthy();
});

const back = () => document.querySelector(".pageheading a")?.getAttribute("href");

test("with a single menu entry, which a phone shows no bar for, the profile leads back to it", async () => {
  open("/profile", { me: alva, shown: [packing] });
  await screen.findByRole("heading", { name: "Profil" });
  await vi.waitFor(() => expect(back()).toBe("/packing"));
  cleanup();
  open("/profile", { me: alva, shown: [packing, games] });
  await screen.findAllByRole("link", { name: "Lekar" });
  expect(back()).toBeUndefined();
});

test("the profile shows who is signed in, and how", async () => {
  open("/profile", { me: { ...alva, signed_in_with: "email", address_field: "guardian_2" } });
  expect(await screen.findByRole("heading", { name: "Profil" })).toBeTruthy();
  expect(screen.getByText("Inloggad med e-post, vårdnadshavare 2:s adress")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Logga ut" })).toBeTruthy();
});

test("becoming someone else is offered only to those who may", async () => {
  open("/profile", { me: alva });
  await screen.findByRole("heading", { name: "Profil" });
  expect(screen.queryByRole("link", { name: "Visa som någon annan" })).toBeNull();
  cleanup();
  open("/impersonation", { me: alva });
  expect(await screen.findByRole("heading", { name: "Sidan finns inte" })).toBeTruthy();
  cleanup();
  open("/profile", { me: { ...alva, may_impersonate: true } });
  expect(await screen.findByRole("link", { name: "Visa som någon annan" })).toBeTruthy();
});

test("someone who became another person is told so and can go back", async () => {
  open("/", { me: { ...alva, impersonated: true, may_impersonate: true, signed_in_with: "email" } });
  expect(await screen.findByText("Du ser appen som Alva Ek, inloggad med e-post.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Tillbaka till mig själv" }));
  await vi.waitFor(() => {
    const calls = vi.mocked(fetch).mock.calls.map(([request]) => request as Request);
    expect(calls.some((r) => r.method === "DELETE" && r.url.endsWith("/api/impersonation"))).toBe(true);
  });
});

test("a leader signed in by email is told why the troop is missing", async () => {
  open("/", { me: { ...alva, signed_in_with: "email", more_with_scoutid: true } });
  expect(await screen.findByText(/ser bara dina egna uppgifter/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Logga in med ScoutID" }).getAttribute("href")).toBe("/auth/login");
  cleanup();
  open("/", { me: { ...alva, signed_in_with: "email" } });
  await screen.findByRole("heading", { name: "Välkommen" });
  expect(screen.queryByText(/ser bara dina egna uppgifter/)).toBeNull();
});

const steps = (router: ReturnType<typeof openApp>) => router.history.location.state.__TSR_index;
const backLink = () => document.querySelector(".eyebrow") as HTMLElement;

test("the way back is a step back to the page one came from", async () => {
  const router = openApp("/packing", { shown: [packing] });
  await screen.findByRole("heading", { name: "Packlista" });
  await act(() => router.navigate({ to: "/packing/days/1" }));
  await screen.findByRole("heading", { name: "Dag 1" });
  expect(steps(router)).toBe(1);
  await userEvent.click(backLink());
  await screen.findByRole("heading", { name: "Packlista" });
  expect(steps(router)).toBe(0);
});

test("the way back opens the page it names when one came from somewhere else", async () => {
  const router = openApp("/profile", { shown: [packing] });
  await screen.findByRole("heading", { name: "Profil" });
  await act(() => router.navigate({ to: "/packing/days/1" }));
  await screen.findByRole("heading", { name: "Dag 1" });
  await userEvent.click(backLink());
  await screen.findByRole("heading", { name: "Packlista" });
  expect(steps(router)).toBe(2);
});

test("a new page starts at its top, and going back finds the place one left", async () => {
  const router = openApp("/packing", { shown: [packing] });
  await screen.findByRole("heading", { name: "Packlista" });
  const column = document.querySelector(".page") as HTMLElement;
  column.scrollTop = 300;
  fireEvent.scroll(column);
  await act(() => router.navigate({ to: "/packing/days/1" }));
  await screen.findByRole("heading", { name: "Dag 1" });
  expect(column.scrollTop).toBe(0);
  await userEvent.click(backLink());
  await screen.findByRole("heading", { name: "Packlista" });
  await waitFor(() => expect(column.scrollTop).toBe(300));
});
