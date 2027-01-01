/** For tests only: draw the whole app at an address, with a stand-in for the back-end. */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import { vi } from "vitest";
import { createAppRouter } from "./router";

export const testkåren = {
  group_name: "Testkåren",
  logo: false,
  demo: true,
  modules: [] as string[],
  people_from: "group" as "group" | "project",
  email_login: false,
  contact_email: null as string | null,
};

export const lina = {
  member_no: 1,
  name: "Lina Ledarsson",
  impersonated: false,
  may_impersonate: false,
  signed_in_with: "scoutid",
  address_field: null,
  more_with_scoutid: false,
} as const;

export type Shown = { name: string; path: string; label: string }[];

type Backend = {
  /** The answer to who is signed in: a member, or a refusal. */
  me?: Response | object;
  /** The modules the back-end shows, each with its menu entry, or a refusal. */
  shown?: Shown | Response;
  installation?: typeof testkåren;
  /** Everything else the page asks for. */
  answer?: (request: Request) => Response | Promise<Response>;
};

/** Open the app at `path`. `fetch` answers the core's own questions from `backend`, and the rest with
 * `backend.answer`. */
export function openApp(
  path: string,
  { me = lina, shown = [], installation = testkåren, answer = () => Response.json({}) }: Backend = {},
) {
  // The router scrolls the window and the page's column, and jsdom knows neither call.
  vi.stubGlobal("scrollTo", vi.fn());
  Element.prototype.scrollTo = function (this: Element, to?: ScrollToOptions | number) {
    if (typeof to === "object") this.scrollTop = to.top ?? this.scrollTop;
  } as Element["scrollTo"];
  // Nor can it show a dialog.
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
    this.open = false;
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const { pathname } = new URL(request.url);
      if (pathname === "/api/me") return me instanceof Response ? me.clone() : Response.json(me);
      if (pathname === "/api/menu") return shown instanceof Response ? shown.clone() : Response.json(shown);
      if (pathname === "/api/installation") return Response.json(installation);
      return answer(request);
    }),
  );
  const router = createAppRouter(createMemoryHistory({ initialEntries: [path] }));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

export const refuse = (status: number, detail: string) => Response.json({ detail }, { status });
