"""An event's people: those registered on a project in Scoutnet, instead of a scout group's member list.

Those who are confirmed and have not cancelled are the app's members. What they may do comes from their
registration, and only the app knows what its questions mean. So the app has a file `people.py` of its own beside
its `index.html`, which names the questions it uses (`QUESTIONS`) and makes roles of the answers (`roles`).
docs/architecture.md shows one.

Those with a role of Scoutnet's own on the project get in too, but they are not among these members, see
`auth.RoleHolder`.

Scoutnet sends every answer there is, health included. Those to other questions than the ones `people.py` names are
dropped here, before anything is kept.
"""

import asyncio
import json
import logging
import re
import traceback
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from importlib import import_module
from pathlib import Path
from typing import Any

import httpx2

from .config import Settings
from .members import Answered, KeptReading, Member, MemberList

log = logging.getLogger(__name__)

# One odd registration must not keep everyone else out. When more than this fail, the cause is something they
# share, and the last good reading is better than what is left.
MOST_LEFT_OUT = 10


# ---- What an app's people.py works with ----


@dataclass(frozen=True)
class Registration:
    """What one person's registration says, for `roles` in the app's `people.py`."""

    # By the names in `QUESTIONS`: the text, or the texts of the choices made. None if not answered.
    answers: dict[str, Answered]
    # By the same names: the ids of the choices made, which stay the same when someone rewords a choice.
    chosen: dict[str, frozenset[str]]
    fee_id: int | None
    fee: str | None
    # The scout group they are a member of.
    home_group_id: int | None
    home_group: str | None


def slug(text: Answered) -> str:
    """An answer as one part of a role: "Mat & Hälsa" becomes "mat-halsa". Without it, an answer with a colon in
    it could make a role that the app never meant to give. No answer becomes "", and a role with an empty part is
    never given, so those who did not answer do not match each other.

    Answers that differ only in accents, case or punctuation become the same part: "Åby" and "Aby" do. Where an
    event has two such names, go by the choices' ids instead.
    """
    if not isinstance(text, str):
        text = " ".join(text or [])
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


@dataclass(frozen=True)
class EventPeople:
    """What the app's `people.py` says."""

    questions: dict[str, str]
    roles: Callable[[Registration], Iterable[str]]


def load_people() -> EventPeople:
    try:
        people = import_module("people")
    except ModuleNotFoundError as error:
        if error.name != "people":
            raise
        raise ValueError("SCOUTNET_PROJECT_ID needs a people.py in the app's folder, and there is none") from None
    questions, roles = getattr(people, "QUESTIONS", None), getattr(people, "roles", None)
    if not isinstance(questions, dict) or not all(
        isinstance(name, str) and isinstance(number, str) for name, number in questions.items()
    ):
        raise ValueError('people.py needs QUESTIONS, such as {"patrol": "1234"}, with the numbers as text')
    if not callable(roles):
        raise ValueError("people.py needs a function roles(registration)")
    return EventPeople(questions, roles)


# ---- From Scoutnet's answer to what is kept ----


def _flag(value: object) -> bool:
    """Anything but a plain yes or no is an error, since "0" would otherwise let someone in."""
    if value is None:
        return False
    if value not in (True, False):
        raise ValueError("not a yes or no")
    return bool(value)


def _takes_part(fields: dict[str, Any]) -> bool:
    return _flag(fields["confirmed"]) and not _flag(fields["cancelled"])


def _where(error: Exception) -> str:
    """What went wrong and on which line, but not the message, which can quote an answer."""
    last = traceback.extract_tb(error.__traceback__)[-1]
    return f"{type(error).__name__} at {Path(last.filename).name}:{last.lineno}"


def _choices(question: dict[str, Any]) -> dict[str, str] | None:
    """The text of each choice by its id, or None for a question without choices."""
    choices = question.get("choices") or {}
    if not choices and question.get("type") != "choice":
        return None
    return {
        str(choice.get("value") or number): str(choice.get("option") or "") for number, choice in choices.items()
    }


def condense(answer: dict[str, Any], forms: list[dict[str, Any]], questions: dict[str, str]) -> dict[str, Any]:
    """The little that is kept of what Scoutnet sends, also in the cache file: nobody who is not coming, and no
    answer that the app did not ask for.
    """
    # Scoutnet writes an empty object as [], or null.
    asked = set(questions.values())
    defined = {number: question for form in forms for number, question in (form.get("questions") or {}).items()}
    participants = []
    for fields in (answer["participants"] or {}).values():
        try:
            if not _takes_part(fields):
                continue
            group = fields.get("primary_membership_info") or {}
            participants.append(
                {name: fields[name] for name in ("member_no", "first_name", "last_name", "date_of_birth")}
                | {
                    "fee_id": fields.get("fee_id"),
                    "group_id": group.get("group_id"),
                    "group_name": group.get("group_name"),
                    "answers": {n: given for n, given in (fields["questions"] or {}).items() if n in asked},
                }
            )
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            participants.append({"unreadable": _where(error)})
    return {
        "questions": questions,
        "choices": {number: _choices(defined[number]) for number in asked if number in defined},
        "fees": (answer.get("labels") or {}).get("project_fee") or {},
        "participants": participants,
    }


def _read_answer(given: Any, choices: dict[str, str] | None) -> tuple[Answered, frozenset[str]]:
    """The answer as text, and the ids of the choices made."""
    # A question linked to the member's profile comes as JSON in a text.
    if isinstance(given, str) and given.startswith("{"):
        try:
            given = json.loads(given)["value"]
        except (ValueError, KeyError):
            pass  # someone wrote a text that looks like it
    several = isinstance(given, list)
    values = [str(value).strip() for value in (given if several else [given]) if value is not None]
    if choices is None:
        texts, chosen = [value for value in values if value], frozenset()
    else:
        # What is no choice is no answer. Scoutnet writes "1" when the question was shown and left alone.
        chosen = frozenset(value for value in values if value in choices)
        texts = [choices[value] for value in values if value in choices]
    if not texts:
        return None, chosen
    return (texts if several else texts[0]), chosen


def _member(fields: dict[str, Any], payload: dict[str, Any], people: EventPeople, dropped: Counter) -> Member:
    read = {
        name: _read_answer(fields["answers"].get(number), payload["choices"][number])
        if number in payload["choices"]
        else (None, frozenset())
        for name, number in people.questions.items()
    }
    answers = {name: answer for name, (answer, _) in read.items()}
    fee_id = fields["fee_id"]
    given = people.roles(
        Registration(
            answers=answers,
            chosen={name: chosen for name, (_, chosen) in read.items()},
            fee_id=fee_id,
            fee=payload["fees"].get(str(fee_id)),
            home_group_id=fields["group_id"],
            home_group=fields["group_name"],
        )
    )
    if not isinstance(given, set | frozenset | list | tuple):
        raise TypeError("roles must return a set of roles")
    roles = frozenset(role for role in given if all(part.strip() for part in role.split(":")))
    dropped["roles"] += len(set(given)) - len(roles)
    return Member(
        member_no=int(fields["member_no"]),
        first_name=fields["first_name"] or "",
        last_name=fields["last_name"] or "",
        troop_id=None,
        troop_roles={},
        group_roles=frozenset(),
        born=date.fromisoformat(fields["date_of_birth"][:10]),
        roles=roles,
        answers=answers,
        home_group=fields["group_name"],
    )


def parse_project(payload: dict[str, Any], people: EventPeople) -> MemberList:
    """The event's people, from what `condense` kept. Raises ValueError if too many cannot be read."""
    if gone := sorted(set(people.questions.values()) - payload["choices"].keys()):
        # Whoever edits the forms can remove a question, and roles may go with it.
        log.error("people.py names questions that no form in the project has: %s", ", ".join(gone))
    members, left_out, dropped, ageless = [], Counter(), Counter(), 0
    for fields in payload["participants"]:
        if "unreadable" in fields:
            left_out[fields["unreadable"]] += 1
        elif not fields["date_of_birth"]:
            # As in a member list: leaving them out is safer than guessing their age.
            ageless += 1
        else:
            try:
                members.append(_member(fields, payload, people, dropped))
            except Exception as error:  # the app's own code runs here, and can fail in any way
                left_out[_where(error)] += 1
    if ageless:
        log.error("%s participants were left out, since they have no birth date", ageless)
    if dropped["roles"]:
        log.warning("%s roles were not given, since a part of them was empty", dropped["roles"])
    if left_out:
        reasons = ", ".join(f"{reason} ({count})" for reason, count in left_out.most_common(3))
        log.error("%s participants could not be read and were left out: %s", left_out.total(), reasons)
    # Some may always lack a birth date, so those count only when they are more than all who could be read.
    if left_out.total() > MOST_LEFT_OUT or ageless > len(members) or (left_out and not members):
        raise ValueError("too many could not be read")
    return MemberList(members, {})


# ---- Asking Scoutnet ----


class ProjectReader(KeptReading):
    """Those who take part in a project."""

    what = "the project's participants"

    def __init__(self, http: httpx2.AsyncClient, settings: Settings, people: EventPeople):
        super().__init__(settings.SCOUTNET_CACHE_FILE)
        self._http = http
        self._settings = settings
        self._people = people

    async def ask(self) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Everything Scoutnet says about the participants, and each of the project's forms."""
        participants, index = await asyncio.gather(
            self._get("participants", self._settings.SCOUTNET_PARTICIPANTS_KEY),
            self._get("questions", self._settings.SCOUTNET_QUESTIONS_KEY),
        )
        # Each form in the index has an address too, but with the key written in it.
        forms = await asyncio.gather(
            *(
                self._get("questions", self._settings.SCOUTNET_QUESTIONS_KEY, {"form_id": form_id})
                for form_id in index["forms"] or {}
            )
        )
        return participants, forms

    async def _get(self, what: str, key: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        response = await self._http.get(
            f"{self._settings.SCOUTNET_URL}/api/project/get/{what}",
            params=params,
            auth=(self._settings.SCOUTNET_PROJECT_ID, key),
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    async def _ask_scoutnet(self) -> dict[str, Any]:
        kept = condense(*await self.ask(), self._people.questions)
        return kept | {"project": self._settings.SCOUTNET_PROJECT_ID}

    def _parse(self, payload: dict[str, Any]) -> MemberList:
        return parse_project(payload, self._people)

    def _can_use(self, kept: dict[str, Any]) -> bool:
        now = (self._settings.SCOUTNET_PROJECT_ID, self._people.questions)
        return (kept.get("project"), kept.get("questions")) == now
