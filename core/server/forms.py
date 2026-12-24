"""Forms that a module writes as a YAML file, and the answers to them.

docs/forms.md describes the language. The models below are its definition: a new kind of item is one more
model here, one renderer in core/web/forms.tsx and one row in the docs.

scripts/generate-api writes the JSON Schema of the language to docs/form-definition.schema.json, which
editors use to check a form file as it is written.
"""

import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from fastapi import Depends, Request
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)
from pydantic.json_schema import models_json_schema

# Answers are kept under these, so an id must never be given to another question, even after the first is gone.
Id = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)]
Text = Annotated[str, StringConstraints(min_length=1)]
# A word or two, since a row may hold several beside each other on a phone.
Mark = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]

type AnswerValue = str | bool | int | float | list[str]
type Answers = dict[str, AnswerValue]


class _Part(BaseModel):
    # A misspelt field fails at start rather than being ignored. A field with a default is always sent, so the
    # front-end's types need not allow for it to be missing.
    model_config = ConfigDict(extra="forbid", frozen=True, json_schema_serialization_defaults_required=True)


class FormShowIf(_Part):
    """Show an item only when an earlier question has this answer. For a multiple choice, when it is among them."""

    question: Id
    is_: str | bool = Field(alias="is")


class _Wrong(Exception):
    """An answer that does not fit its question. Carries a code, never the answer."""


class _Question(_Part):
    id: Id
    label: Text
    help: str | None = None
    required: bool = False
    show_if: FormShowIf | None = None

    def tidy(self, value: Any) -> AnswerValue | None:
        """The answer as it is kept, None when unanswered. Raises `_Wrong` when it does not fit."""
        raise NotImplementedError


class FormInfo(_Part):
    """Text to read, with nothing to answer."""

    type: Literal["info"]
    text: Text
    show_if: FormShowIf | None = None


def _text(value: Any, max_length: int) -> str | None:
    if not isinstance(value, str):
        raise _Wrong("wrong_type")
    value = value.strip()
    if len(value) > max_length:
        raise _Wrong("too_long")
    return value or None


class _MarkedQuestion(_Question):
    """A question that can call for the reader's attention when it is answered, whatever the answer says."""

    mark: Mark | None = None


class FormText(_MarkedQuestion):
    type: Literal["text"]
    max_length: int = Field(200, gt=0, le=10_000)

    def tidy(self, value: Any) -> str | None:
        return _text(value, self.max_length)


class FormLongText(_MarkedQuestion):
    type: Literal["long_text"]
    max_length: int = Field(2000, gt=0, le=10_000)

    def tidy(self, value: Any) -> str | None:
        return _text(value, self.max_length)


class FormNumber(_Question):
    type: Literal["number"]
    min: float | None = None
    max: float | None = None
    integer: bool = False

    @model_validator(mode="after")
    def _range(self):
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"{self.id}: min is larger than max")
        return self

    def tidy(self, value: Any) -> int | float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise _Wrong("wrong_type")
        # Only a float is checked as one, since a large enough int cannot be made a float.
        if isinstance(value, float):
            if not math.isfinite(value):
                raise _Wrong("wrong_type")
            if self.integer:
                if not value.is_integer():
                    raise _Wrong("not_a_whole_number")
                value = int(value)
        if self.min is not None and value < self.min:
            raise _Wrong("too_small")
        if self.max is not None and value > self.max:
            raise _Wrong("too_large")
        return value


class FormCheckbox(_MarkedQuestion):
    """Answered when ticked. An empty box is kept as no answer, so `required` means it must be ticked."""

    type: Literal["checkbox"]

    def tidy(self, value: Any) -> bool | None:
        if not isinstance(value, bool):
            raise _Wrong("wrong_type")
        return value or None


class FormOption(_Part):
    id: Id
    label: Text
    help: str | None = None
    mark: Mark | None = None


class FormChoice(_Question):
    type: Literal["choice"]
    multiple: bool = False
    options: list[FormOption] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_options(self):
        ids = [option.id for option in self.options]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{self.id}: two options have the same id")
        return self

    def tidy(self, value: Any) -> str | list[str] | None:
        ids = {option.id for option in self.options}
        if not self.multiple:
            if not isinstance(value, str):
                raise _Wrong("wrong_type")
            if value not in ids:
                raise _Wrong("not_an_option")
            return value
        if not isinstance(value, list) or not all(isinstance(chosen, str) for chosen in value):
            raise _Wrong("wrong_type")
        if not set(value) <= ids:
            raise _Wrong("not_an_option")
        return list(dict.fromkeys(value)) or None


DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FormDate(_Question):
    type: Literal["date"]
    min: date | None = None
    max: date | None = None

    @model_validator(mode="after")
    def _range(self):
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"{self.id}: min is later than max")
        return self

    def tidy(self, value: Any) -> str:
        if not isinstance(value, str) or not DATE.match(value):
            raise _Wrong("not_a_date")
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise _Wrong("not_a_date") from None
        if self.min is not None and day < self.min:
            raise _Wrong("too_early")
        if self.max is not None and day > self.max:
            raise _Wrong("too_late")
        return value


Question = FormText | FormLongText | FormNumber | FormCheckbox | FormChoice | FormDate
FormItem = Annotated[FormInfo | Question, Field(discriminator="type")]


class FormSection(_Part):
    id: Id
    title: Text
    help: str | None = None
    items: list[FormItem] = Field(min_length=1)


class FormProblem(BaseModel):
    """Why one answer was refused, as a code the front-end puts into words."""

    question: str
    problem: str


class FormError(Exception):
    def __init__(self, problems: list[FormProblem]):
        # Ids and codes only, never an answer, so the message is safe to log.
        super().__init__(", ".join(f"{p.question}: {p.problem}" for p in problems))
        self.problems = problems


class Form(_Part):
    # Raised only by a change that breaks forms already written. Additions keep it.
    format: Literal[1]
    id: Id
    title: Text
    sections: list[FormSection] = Field(min_length=1)

    def items(self) -> list[FormInfo | Question]:
        return [item for section in self.sections for item in section.items]

    @model_validator(mode="after")
    def _ids_and_conditions(self):
        sections = [section.id for section in self.sections]
        if len(set(sections)) != len(sections):
            raise ValueError("two sections have the same id")
        earlier: dict[str, Question] = {}
        for item in self.items():
            condition = item.show_if
            # Pointing only backwards keeps conditions from going round in a circle.
            if condition is not None:
                target = earlier.get(condition.question)
                name = getattr(item, "id", "an info item")
                if target is None:
                    raise ValueError(
                        f"{name}: show_if names {condition.question}, which is not an earlier question"
                    )
                if isinstance(target, FormCheckbox):
                    if not isinstance(condition.is_, bool):
                        raise ValueError(f"{name}: show_if on the checkbox {target.id} needs is: true or false")
                elif isinstance(target, FormChoice):
                    if condition.is_ not in {option.id for option in target.options}:
                        raise ValueError(f"{name}: show_if names no option of {target.id} (quote yes and no)")
                else:
                    raise ValueError(f"{name}: show_if must name a choice or a checkbox")
            if not isinstance(item, FormInfo):
                if item.id in earlier:
                    raise ValueError(f"two questions have the id {item.id}")
                earlier[item.id] = item
        return self

    def check(self, answers: dict[str, AnswerValue]) -> Answers:
        """The answers as they are kept: tidied, and without those to questions that are not shown. Raises
        `FormError` if any does not fit, or a required one is missing."""
        known = {item.id for item in self.items() if not isinstance(item, FormInfo)}
        problems = [FormProblem(question=key, problem="unknown_question") for key in answers if key not in known]
        kept: Answers = {}
        for item in self.items():
            if not shown(item, kept) or isinstance(item, FormInfo):
                continue
            value = answers.get(item.id)
            try:
                value = None if value is None else item.tidy(value)
            except _Wrong as wrong:
                problems.append(FormProblem(question=item.id, problem=str(wrong)))
                continue
            if value is not None:
                kept[item.id] = value
            elif item.required:
                problems.append(FormProblem(question=item.id, problem="required"))
        if problems:
            raise FormError(problems)
        return kept


def shown(item: FormInfo | Question, answers: Answers) -> bool:
    """Whether `item` is shown, given the answers to the questions before it. An empty checkbox is false."""
    if item.show_if is None:
        return True
    answer, wanted = answers.get(item.show_if.question), item.show_if.is_
    if isinstance(wanted, bool):
        return bool(answer) == wanted
    return answer == wanted or (isinstance(answer, list) and wanted in answer)


class FormDefinitionError(ValueError):
    pass


def load_form(path: Path) -> Form:
    """Read and check a form file. The app does it at start, so a broken form stops it there rather than when
    someone saves."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Form.model_validate(data)
    except yaml.YAMLError as error:
        raise FormDefinitionError(f"{path}: {error}") from None
    except ValidationError as error:
        lines = [f"{path}:"] + [_explain(problem, data) for problem in error.errors()]
        raise FormDefinitionError("\n  ".join(lines)) from None


def module_form(module: str) -> Any:
    """The form in use for `module`, for its routes to ask for: `Annotated[Form, module_form("sign_up")]`."""

    def form(request: Request) -> Form:
        return request.app.state.forms[module]

    return Depends(form)


def _explain(problem, data: Any) -> str:
    """Where in the file, naming the item by its id where there is one, and what is wrong."""
    where, node = "", data
    for step in problem["loc"]:
        if isinstance(step, int):
            where += f"[{step}]"
            node = node[step] if isinstance(node, list) and step < len(node) else None
            if isinstance(node, dict) and isinstance(node.get("id"), str):
                where += f" ({node['id']})"
        elif isinstance(node, dict) and step in node:
            where += f".{step}"
            node = node[step]
        else:  # the name of an item type, which pydantic puts in the path
            where += f" {step}"
    hint = ""
    if isinstance(problem.get("input"), bool):
        hint = ". YAML reads yes, no, on and off as true or false: put them in quotes"
    return f"{where.lstrip('.') or 'the form'}: {problem['msg']}{hint}"


def openapi_schemas() -> dict[str, Any]:
    """The types of a form and its answers, for the API description. They are the core's, so the front-end has
    them even when no module has a form."""
    template = "#/components/schemas/{model}"
    _, models = models_json_schema(
        [(Form, "serialization"), (FormProblem, "serialization")], ref_template=template
    )
    answers = TypeAdapter(Answers).json_schema(ref_template=template, mode="serialization")
    return models["$defs"] | answers.pop("$defs") | {"Answers": answers}


def definition_schema() -> dict[str, Any]:
    """The JSON Schema that a form file follows."""
    return Form.model_json_schema(mode="validation") | {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Form definition, format 1 (docs/forms.md)",
    }


def print_definition_schema() -> None:
    print(json.dumps(definition_schema(), indent=2, ensure_ascii=False))
