import type { paths } from "./schema";

// Gives `api` from "@core" the types of the whole back-end, this app's modules included.
declare module "@core" {
  interface Registered {
    paths: paths;
  }
}
