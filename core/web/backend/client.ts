import createClient from "openapi-fetch";
import type { paths as CorePaths } from "./schema";

/** An app adds the paths of its whole back-end here, its modules included, in its web/api.d.ts. */
// biome-ignore lint/suspicious/noEmptyInterface: an app fills it in
export interface Registered {}
type Paths = Registered extends { paths: infer P extends object } ? P : CorePaths;

/** Calls to the back-end. Addresses and answers are typed from the API description it generates. */
export const api = createClient<Paths>({
  baseUrl: window.location.origin,
  // Looked up on each call rather than once, so that a test can put its own in place.
  fetch: (request) => fetch(request),
});

/** A refusal or a failure from the back-end, with the reason it gave. */
export class ApiError extends Error {
  readonly status: number;
  readonly reason: string;
  /** All the back-end said, such as the problems with a form's answers. */
  readonly detail: unknown;

  constructor(status: number, reason: string, detail?: unknown) {
    super(`${status} ${reason}`);
    this.status = status;
    this.reason = reason;
    this.detail = detail;
  }
}

/** Unwrap a call, so that a failed one throws and React Query sees it as failed. */
export async function read<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await call;
  if (!response.ok) {
    const detail = (error as { detail?: unknown } | undefined)?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : "unknown", detail);
  }
  return data as T;
}
