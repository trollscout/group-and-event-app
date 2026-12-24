/** What a module may use from the core. Modules import from "@core" and nowhere else. */

export { ApiError, api, type Registered, read } from "./backend/client";
export {
  type Answers,
  type Form,
  FormAnswers,
  FormFields,
  FormMarks,
  type FormProblem,
  formProblems,
  shownAnswers,
} from "./forms";
export type { WebModule } from "./module";
export { rootRoute } from "./routes";
export { type Me, useMe } from "./session";
export * from "./ui";
