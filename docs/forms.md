# Forms

A module describes the questions it asks in a YAML file, written in the form definition language below. The module's file is an example: a scout group puts its own beside the app, as [A group's own form](#a-groups-own-form) says. The app reads the file at start, checks it, and builds a form to fill in and a view to read the answers. The back-end checks every answer against the same file.

The language is meant to outgrow this first version, and to be written one day by a form builder as well as by hand. [`form-definition.schema.json`](form-definition.schema.json) is its JSON Schema, generated from the models in [`core/server/forms.py`](../core/server/forms.py).

## An example

```yaml
# yaml-language-server: $schema=../../../node_modules/group-and-event-app/docs/form-definition.schema.json
format: 1
id: health
title: Hälsa
sections:
  - id: food
    title: Mat och allergier
    items:
      - type: info
        text: Det här läser ledarna för att kunna planera maten.
      - type: choice
        id: special_diet
        label: Äter du specialkost eller har du någon allergi?
        required: true
        options:
          - { id: "nej", label: Nej }
          - { id: "ja", label: Ja }
      - type: long_text
        id: diet_details
        label: Berätta mer
        help: Till exempel hur allvarlig allergin är.
        show_if: { question: special_diet, is: "ja" }
```

The first line lets VS Code check the file and suggest fields as you write, with the extension `redhat.vscode-yaml`. Write the path from the form file to `docs/`.

## A group's own form

1. Copy the module's example, `modules/<name>/forms/<name>.yaml`, to a folder of the group's own. Keep the file's name, which is the module's name.
2. Change the questions. Remove the first line, or change its path so that it leads to `docs/form-definition.schema.json`.
3. Name the folder in `CONTENT_DIR`, and restart the app. It also has to be restarted after each later change.

The app refuses to start if a form is wrong, and says where, or if no module in use has the file's name. The folder may hold other files too, such as the group's logo.

Keep the file under version control. Its ids are the group's to look after: see **An id is for ever** below.

## The form

| Field | |
|---|---|
| `format` | `1`. See [Format](#format) |
| `id` | The form's id |
| `title` | Its title |
| `sections` | One or more sections, each with an `id`, a `title`, an optional `help` and its `items` |

Each section is drawn as a card. A form with more than one section shows one at a time, with a tab for each, and one save sends them all. A module can keep the tab in the page's address, as the section's id. A section's id is how a module can, in its own code, give one group of people one section and not another, such as the kitchen seeing only the food. The file never says who may see what.

## Items

Every item has a `type`. A question also has these:

| Field | |
|---|---|
| `id` | Lower case letters, digits and `_`, starting with a letter. Unique in the form |
| `label` | The question |
| `help` | A line under the question, optional |
| `required` | `true` if it must be answered. For a checkbox: must be ticked |
| `show_if` | Show it only when an earlier answer is given. See [Conditions](#conditions) |

| `type` | The answer | Its own fields |
|---|---|---|
| `text` | A line of text | `max_length`, 200 if left out, and `mark` |
| `long_text` | Text over several lines | `max_length`, 2000 if left out, and `mark` |
| `number` | A number | `min`, `max`, and `integer: true` for whole numbers |
| `checkbox` | Ticked, or not answered | `mark` |
| `choice` | One option's id, or a list of them with `multiple: true` | `options`, each with an `id`, a `label`, and an optional `help` and `mark` |
| `date` | A date, `YYYY-MM-DD` | `min`, `max` |
| `info` | No answer: text to read | `text`, and `show_if`. No `id` |

**Make a yes/no question required.** Unanswered reads like "Nej" otherwise, and the reader cannot tell "no allergy" from "did not say". Leave it optional only when it decides whether other questions apply to the member at all, such as a consent that someone not going to a camp may skip. A question with `show_if` is required only while it is shown.

**An id is for ever.** Answers are kept under the ids of the questions and options. Change a label as you like, but never give an id that has been used to a question or option that means something else, even after the first one is gone. An answer to a question that is no longer in the form is not shown, and is dropped the next time the member saves.

## Answers

The answers to a form are one JSON object, from question id to answer:

```json
{ "special_diet": "ja", "diet_details": "Nötallergi", "tetanus": "2024-05-01" }
```

A question that is not answered has no key. The back-end trims text, and drops an empty text, an empty list and an unticked box, so "not answered" looks the same whatever the field. It also drops the answer to a question that is not shown, and refuses the whole save with a list of `{question, problem}` if any answer does not fit.

## Conditions

`show_if: { question: <id>, is: <answer> }` shows an item only when that question has that answer. The question must come earlier in the form and be a `choice` or a `checkbox`. For a choice, `is` names one of its options, and for a multiple choice the option must be among those chosen. For a checkbox, `is` is `true` or `false`. A question that is hidden counts as unanswered for the conditions after it.

Conditions that combine others, such as `all`, `any` and `not`, can be added beside `question` and `is` later without changing the files already written.

## Marks

A list of people shows each one's answers folded away. `mark` is a word or two, at most 24 characters, that shows under the name without opening the row:

```yaml
- type: choice
  id: allergies
  label: Allergier
  multiple: true
  options:
    - { id: nuts, label: Nötter och jordnötter, mark: Nötter och jordnötter }
    - { id: gluten, label: Gluten, mark: Gluten }
- type: long_text
  id: diet_details
  label: Annan relevant kostinformation
  mark: Kommentar om kost
```

On an option it shows when the option is chosen. On a `text`, a `long_text` or a `checkbox` it shows when the question is answered or ticked. The row shows the mark, never what the person wrote. Marks come in the form's order, and answers with the same mark show it once. A change applies at once to answers already given.

- **Mark only what the reader has to act on.** If everything is marked, nobody looks at the marks.
- **Think of who else sees the screen.** The folded list may be open on a phone among others. Let several health questions share one word, such as "Hälsa", rather than say what each is about.
- **Say no more than you know.** Some write "Nej" in a text field, so "Kommentar om bad" is true where "Får inte bada" may not be.

No mark does not mean that there is nothing to know. A question may have been skipped, or the answer written in another field. A module that shows marks says so beside them. It neither searches nor counts by mark, because the result would look complete without being so.

Marks come from the answers the reader has been given, so they never show more than the reader may see.

## The YAML trap

YAML reads `yes`, `no`, `on` and `off` without quotes as true and false. An option `{ id: no }` is then not a text, and the app refuses to start. Put such words in quotes: `{ id: "nej" }` is safe, and so is `"no"`. The error message says so.

## Format

`format: 1` is the language described here. Additions, such as a new item type or a new optional field, keep the number. Only a change that would break a form already written raises it, and the app should then read both.

## Adding a type of item

1. A model in `core/server/forms.py`, with a `tidy` that checks one answer and returns what is kept. Add it to `Question` (or `FormItem`, for an item with no answer).
2. A renderer in `renderers` in `core/web/forms.tsx`. TypeScript fails until there is one. If it needs words for a new problem, add them to `problemText`, and to `answerText` how its answer reads.
3. A row in the table above, and tests in `tests/test_forms.py` and `core/web/forms.test.tsx`.
4. Run `./scripts/generate-api`.

## From Scoutnet

Scoutnet's form builder has the same parts: a form, tabs, sections, and questions with a text, a description and a type. Its types map to these:

| Scoutnet | Here |
|---|---|
| `text` | `text` or `long_text` |
| `number` | `number` |
| `boolean` (a checkbox, answered 1 or 0) | `checkbox` |
| `choice`, single or multiple, options `{value, option, description}` | `choice`, options `{id, label, help}` |
| `other_unsupported_by_api` (such as phone and email) | not yet |

Tabs, default values, phone, email, file uploads, repeating groups (such as one row per medicine) and pages are not in format 1.
