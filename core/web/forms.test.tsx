import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, expect, test, vi } from "vitest";
import {
  type Answers,
  type Form,
  FormAnswers,
  FormFields,
  FormMarks,
  type FormProblem,
  shownAnswers,
} from "./forms";

afterEach(cleanup);

const question = { help: null, required: false, show_if: null };
const option = (id: string, label: string, mark: string | null = null) => ({ id, label, help: null, mark });
const ifDiet = { question: "diet", is: "ja" };

const form: Form = {
  format: 1,
  id: "camp",
  title: "Läger",
  sections: [
    {
      id: "food",
      title: "Mat",
      help: null,
      items: [
        { type: "info", text: "Bara kocken ser det här.", show_if: null },
        {
          ...question,
          type: "choice",
          id: "diet",
          label: "Specialkost?",
          required: true,
          multiple: false,
          options: [option("nej", "Nej"), option("ja", "Ja")],
        },
        {
          ...question,
          type: "choice",
          id: "allergies",
          label: "Allergier",
          multiple: true,
          show_if: ifDiet,
          options: [option("nuts", "Nötter", "Nötter"), option("gluten", "Gluten", "Allergi")],
        },
        {
          ...question,
          type: "long_text",
          id: "details",
          label: "Berätta mer",
          max_length: 2000,
          show_if: ifDiet,
          mark: "Allergi",
        },
      ],
    },
    {
      id: "other",
      title: "Annat",
      help: null,
      items: [
        { ...question, type: "checkbox", id: "swims", label: "Kan simma", mark: "Simmar" },
        {
          ...question,
          type: "number",
          id: "shoe_size",
          label: "Skostorlek",
          integer: true,
          min: 20,
          max: 50,
        },
        { ...question, type: "date", id: "tetanus", label: "Stelkramp", min: null, max: null },
      ],
    },
  ],
};

/** The form in a page of its own, which shows what would be sent. */
function Filling({ problems }: { problems?: FormProblem[] }) {
  const [value, setValue] = useState<Answers>({});
  return (
    <form>
      <FormFields form={form} value={value} onChange={setValue} problems={problems} />
      <output>{JSON.stringify(shownAnswers(form, value))}</output>
    </form>
  );
}

const sent = () => JSON.parse(screen.getByRole("status").textContent ?? "");
const tab = (name: string) => userEvent.click(screen.getByRole("tab", { name: new RegExp(`^${name}`) }));

test("a question appears with the answer it depends on, and goes with it", async () => {
  render(<Filling />);
  expect(screen.getByText("Bara kocken ser det här.")).toBeTruthy();
  expect(screen.queryByLabelText("Berätta mer")).toBeNull();
  await userEvent.click(screen.getByLabelText("Ja"));
  await userEvent.type(screen.getByLabelText("Berätta mer"), "Inga nötter");
  await userEvent.click(screen.getByLabelText("Nötter"));
  expect(sent()).toEqual({ diet: "ja", allergies: ["nuts"], details: "Inga nötter" });

  await userEvent.click(screen.getByLabelText("Nej"));
  expect(screen.queryByLabelText("Berätta mer")).toBeNull();
  expect(sent()).toEqual({ diet: "nej" });
});

test("answers keep their types, and an emptied answer is no answer", async () => {
  render(<Filling />);
  await tab("Annat");
  await userEvent.type(screen.getByLabelText("Skostorlek"), "38");
  await userEvent.click(screen.getByLabelText("Kan simma"));
  expect(sent()).toEqual({ shoe_size: 38, swims: true });
  await userEvent.clear(screen.getByLabelText("Skostorlek"));
  await userEvent.click(screen.getByLabelText("Kan simma"));
  expect(sent()).toEqual({});
});

test("required questions are marked, for the eye and for the browser", async () => {
  render(<Filling />);
  expect(screen.getByText("Frågor med * måste besvaras.")).toBeTruthy();
  expect(screen.getAllByRole("radio").every((radio) => (radio as HTMLInputElement).required)).toBe(true);
  await tab("Annat");
  expect((screen.getByLabelText("Kan simma") as HTMLInputElement).required).toBe(false);
});

test("the back-end's problems show beside their questions, in words, on the tab they are on", () => {
  render(<Filling problems={[{ question: "shoe_size", problem: "too_large" }]} />);
  const marked = screen.getByRole("tab", { selected: true });
  expect(marked.textContent).toBe("AnnatRätta");
  const field = screen.getByLabelText("Skostorlek");
  expect(field.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText("Högst 50.").id).toBe(field.getAttribute("aria-describedby"));
});

test("answers are read with the options' labels, leaving out what is not answered or not shown", () => {
  const { container } = render(
    <FormAnswers
      form={form}
      answers={{ diet: "ja", allergies: ["gluten", "nuts"], swims: true, tetanus: "2027-01-05" }}
    />,
  );
  const read = [...container.querySelectorAll("dt")].map((dt) => [
    dt.textContent,
    dt.nextSibling?.textContent,
  ]);
  expect(read).toEqual([
    ["Specialkost?", "Ja"],
    ["Allergier", "Gluten, Nötter"],
    ["Kan simma", "Ja"],
    ["Stelkramp", "5 januari 2027"],
  ]);
  expect([...container.querySelectorAll("h3")].map((h3) => h3.textContent)).toEqual(["Mat", "Annat"]);
  cleanup();
  render(<FormAnswers form={form} answers={{ swims: true }} />);
  expect([...document.querySelectorAll("h3")].map((h3) => h3.textContent)).toEqual(["Annat"]);
  cleanup();
  render(<FormAnswers form={form} answers={{ diet: "nej", details: "Gömd" }} />);
  expect(screen.queryByText("Gömd")).toBeNull();
});

test("the answers the form wants noticed are marked, each word once and in the form's order", () => {
  const marks = (answers: Answers) => {
    const { container } = render(<FormMarks form={form} answers={answers} />);
    const words = [...container.querySelectorAll(".tag")].map((tag) => tag.textContent);
    cleanup();
    return words;
  };
  // Never what was written.
  expect(marks({ swims: true, details: "Astma", allergies: ["gluten", "nuts"], diet: "ja" })).toEqual([
    "Nötter",
    "Allergi",
    "Simmar",
  ]);
  expect(marks({ diet: "ja", details: "Astma" })).toEqual(["Allergi"]);
  expect(marks({ diet: "nej", allergies: ["nuts"], details: "Gömd" })).toEqual([]);
  expect(marks({ diet: "ja", allergies: ["removed_since"], shoe_size: 38 })).toEqual([]);
});

test("a section with answers can be emptied, and the other sections keep theirs", async () => {
  render(<Filling />);
  expect(screen.queryByRole("button", { name: "Töm avsnittet" })).toBeNull();
  await userEvent.click(screen.getByLabelText("Ja"));
  await tab("Annat");
  await userEvent.click(screen.getByLabelText("Kan simma"));
  await userEvent.click(screen.getByRole("button", { name: "Töm avsnittet" }));
  expect(sent()).toEqual({ diet: "ja" });
  expect(screen.queryByRole("button", { name: "Töm avsnittet" })).toBeNull();
  // Its first question is required, so an emptied section could not be saved.
  await tab("Mat");
  expect(screen.queryByRole("button", { name: "Töm avsnittet" })).toBeNull();
});

test("a section can be emptied when its required question then is hidden", async () => {
  const consent: Form = {
    ...form,
    sections: [
      {
        id: "health",
        title: "Hälsa",
        help: null,
        items: [
          { ...question, type: "checkbox", id: "consent", label: "Samtycker", mark: null },
          {
            ...question,
            type: "text",
            id: "illness",
            label: "Sjukdom",
            required: true,
            max_length: 200,
            show_if: { question: "consent", is: true },
            mark: null,
          },
        ],
      },
    ],
  };
  const onChange = vi.fn();
  render(<FormFields form={consent} value={{ consent: true, illness: "x" }} onChange={onChange} />);
  await userEvent.click(screen.getByRole("button", { name: "Töm avsnittet" }));
  expect(onChange).toHaveBeenCalledWith({});
});

test("a tab per section shows one at a time, and answers on another tab are kept", async () => {
  render(<Filling />);
  expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Mat", "Annat"]);
  expect(screen.getByRole("tabpanel", { name: "Mat" })).toBeTruthy();
  expect(screen.queryByLabelText("Kan simma")).toBeNull();
  await userEvent.click(screen.getByLabelText("Ja"));
  await tab("Annat");
  expect(screen.queryByLabelText("Ja")).toBeNull();
  await userEvent.click(screen.getByLabelText("Kan simma"));
  expect(sent()).toEqual({ diet: "ja", swims: true });
});

test("the arrow keys move between the tabs", async () => {
  render(<Filling />);
  await userEvent.click(screen.getByRole("tab", { name: "Mat" }));
  await userEvent.keyboard("{ArrowRight}");
  expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Annat", selected: true }));
  await userEvent.keyboard("{ArrowRight}");
  expect(screen.getByRole("tab", { name: "Mat", selected: true })).toBeTruthy();
});

test("a form with one section has no tabs", () => {
  render(
    <FormFields form={{ ...form, sections: form.sections.slice(0, 1) }} value={{}} onChange={() => {}} />,
  );
  expect(screen.queryByRole("tablist")).toBeNull();
  expect(screen.getByLabelText("Ja")).toBeTruthy();
});
