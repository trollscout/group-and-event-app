"""The form definition language (docs/forms.md): reading a form file, and checking answers against it."""

import pytest

from core.server.app import create_api
from core.server.forms import Form, FormDefinitionError, FormError, load_form

FORM = """
format: 1
id: camp
title: Läger
sections:
  - id: food
    title: Mat
    items:
      - type: info
        text: Bara kocken ser det här.
      - type: choice
        id: diet
        label: Specialkost?
        required: true
        options:
          - { id: "nej", label: Nej }
          - { id: "ja", label: Ja }
      - type: choice
        id: allergies
        label: Allergier
        multiple: true
        show_if: { question: diet, is: "ja" }
        options: [{ id: nuts, label: Nötter }, { id: gluten, label: Gluten }]
      - type: long_text
        id: details
        label: Berätta mer
        max_length: 20
        show_if: { question: diet, is: "ja" }
  - id: other
    title: Annat
    items:
      - type: text
        id: nickname
        label: Smeknamn
      - type: number
        id: shoe_size
        label: Skostorlek
        integer: true
        min: 20
        max: 50
      - type: checkbox
        id: swims
        label: Kan simma 200 meter
      - type: date
        id: tetanus
        label: Stelkramp
        min: 1990-01-01
        max: 2030-12-31
"""


@pytest.fixture
def write(tmp_path):
    def write(text: str):
        path = tmp_path / "form.yaml"
        path.write_text(text)
        return path

    return write


@pytest.fixture
def form(write) -> Form:
    return load_form(write(FORM))


def broken(write, old: str, new: str) -> str:
    assert old in FORM
    with pytest.raises(FormDefinitionError) as error:
        load_form(write(FORM.replace(old, new, 1)))
    return str(error.value)


def test_a_form_is_read(form):
    assert [section.id for section in form.sections] == ["food", "other"]
    assert [getattr(item, "id", None) for item in form.items()][:3] == [None, "diet", "allergies"]


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        pytest.param("id: nickname", "id: diet", "two questions have the id diet", id="duplicate id"),
        pytest.param("type: date", "type: colour", "colour", id="unknown type"),
        pytest.param("integer: true", "integr: true", "integr", id="misspelt field"),
        pytest.param("id: nickname", "id: Nick-name", "(Nick-name)", id="id not lower case"),
        pytest.param('is: "ja" }\n        options', 'is: "maybe" }\n        options', "allergies", id="no option"),
        pytest.param(
            'question: diet, is: "ja" }\n        options',
            "question: details, is: x }\n        options",
            "details, which is not an earlier question",
            id="points forward",
        ),
        pytest.param("min: 20", "min: 60", "shoe_size: min is larger than max", id="range backwards"),
        pytest.param("format: 1", "format: 2", "format", id="unknown format"),
        pytest.param("integer: true", "mark: Skor", "mark", id="mark on a number"),
        pytest.param("multiple: true", "mark: Allergi", "mark", id="mark on a choice, not an option"),
        pytest.param("id: swims\n", f"id: swims\n        mark: {'x' * 25}\n", "mark", id="mark too long"),
    ],
)
def test_a_broken_form_is_refused_and_the_error_says_where(write, old, new, said):
    message = broken(write, old, new)
    assert said in message
    assert "form.yaml" in message


def test_options_texts_and_checkboxes_can_have_a_mark(write):
    marked = FORM.replace("label: Nötter }", "label: Nötter, mark: Nötter }")
    marked = marked.replace("id: details\n", "id: details\n        mark: Kommentar om kost\n")
    marked = marked.replace("id: swims\n", "id: swims\n        mark: Simmar\n")
    _, _, allergies, details, _, _, swims, _ = load_form(write(marked)).items()
    assert [option.mark for option in allergies.options] == ["Nötter", None]
    assert (details.mark, swims.mark) == ("Kommentar om kost", "Simmar")


def test_unquoted_yes_and_no_get_a_hint(write):
    message = broken(write, '{ id: "nej", label: Nej }', "{ id: no, label: Nej }")
    assert "sections[0] (food).items[1] (diet)" in message
    assert "quotes" in message


def test_show_if_on_a_checkbox_needs_true_or_false(write):
    message = broken(write, "label: Stelkramp", 'label: Stelkramp\n        show_if: { question: swims, is: "ja" }')
    assert "is: true or false" in message


def test_answers_are_tidied(form):
    kept = form.check({"diet": "ja", "allergies": ["nuts", "nuts"], "nickname": "  Kalle ", "shoe_size": 38.0})
    assert kept == {"diet": "ja", "allergies": ["nuts"], "nickname": "Kalle", "shoe_size": 38}


def test_empty_answers_are_no_answers(form):
    assert form.check({"diet": "ja", "allergies": [], "nickname": " ", "swims": False}) == {"diet": "ja"}


def test_answers_to_hidden_questions_are_dropped(form):
    assert form.check({"diet": "nej", "allergies": ["nuts"], "details": "x"}) == {"diet": "nej"}


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        pytest.param({}, ("diet", "required"), id="required"),
        pytest.param({"diet": "kanske"}, ("diet", "not_an_option"), id="not an option"),
        pytest.param({"diet": ["ja"]}, ("diet", "wrong_type"), id="a list for a single choice"),
        pytest.param({"diet": "ja", "allergies": ["fish"]}, ("allergies", "not_an_option"), id="multiple"),
        pytest.param({"diet": "ja", "details": "x" * 21}, ("details", "too_long"), id="too long"),
        pytest.param({"diet": "nej", "shoe_size": 51}, ("shoe_size", "too_large"), id="too large"),
        pytest.param({"diet": "nej", "shoe_size": 10**309}, ("shoe_size", "too_large"), id="larger than a float"),
        pytest.param({"diet": "nej", "shoe_size": 19}, ("shoe_size", "too_small"), id="too small"),
        pytest.param({"diet": "nej", "shoe_size": 38.5}, ("shoe_size", "not_a_whole_number"), id="not whole"),
        pytest.param({"diet": "nej", "shoe_size": True}, ("shoe_size", "wrong_type"), id="true is no number"),
        pytest.param({"diet": "nej", "swims": "ja"}, ("swims", "wrong_type"), id="checkbox"),
        pytest.param({"diet": "nej", "tetanus": "2027-02-30"}, ("tetanus", "not_a_date"), id="no such day"),
        pytest.param({"diet": "nej", "tetanus": "1.1.2027"}, ("tetanus", "not_a_date"), id="not a date"),
        pytest.param({"diet": "nej", "tetanus": "1989-12-31"}, ("tetanus", "too_early"), id="too early"),
        pytest.param({"diet": "nej", "colour": "blå"}, ("colour", "unknown_question"), id="unknown question"),
    ],
)
def test_answers_that_do_not_fit_are_refused(form, answers, problem):
    with pytest.raises(FormError) as error:
        form.check(answers)
    assert [(p.question, p.problem) for p in error.value.problems] == [problem]


def test_a_refusal_never_quotes_the_answer(form):
    with pytest.raises(FormError) as error:
        form.check({"diet": "Allergisk mot jordnötter"})
    assert "jordnötter" not in str(error.value)


def test_the_core_describes_forms_without_any_module():
    schemas = create_api([], allow_impersonation=False, allow_email_login=False).openapi()["components"]["schemas"]
    assert {"Form", "FormSection", "FormChoice", "Answers", "AnswerValue", "FormProblem"} <= set(schemas)
