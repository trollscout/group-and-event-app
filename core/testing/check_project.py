"""Checks an event's real project in Scoutnet against the app's `people.py`, without showing anyone.

Run as `python -m core.testing.check_project` in the app's folder, it prints how many have each field, question and
role. It never prints a name or what anyone answered, so the output can be shown to others.
"""

import asyncio
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any

import httpx2

from core.server.config import Settings
from core.server.project import EventPeople, ProjectReader, condense, load_people, parse_project


def count(answer: dict[str, Any], forms: list[dict[str, Any]], people: EventPeople) -> list[str]:
    """Lines that say how many have what. Only names of fields, questions and roles, and numbers."""
    everyone = list((answer["participants"] or {}).values())
    states = Counter(
        f"confirmed {type(p.get('confirmed')).__name__} {bool(p.get('confirmed'))}, "
        f"cancelled {type(p.get('cancelled')).__name__} {bool(p.get('cancelled'))}"
        for p in everyone
    )
    payload = condense(answer, forms, people.questions)
    members = parse_project(payload, people).everyone()
    lines = [f"{len(everyone)} registered, {len(members)} may sign in", *_counted("Registrations", states)]
    lines += _counted("Fields that are filled in", Counter(name for p in everyone for name in p if p[name]))
    lengths = Counter(f"{len(str(p['ssno']))} characters" for p in everyone if p.get("ssno"))
    lines += _counted("Length of ssno", lengths)
    kinds = (answer.get("labels") or {}).get("contact_type") or {}
    contacts = Counter(
        f"{number} {kinds.get(number, '')}".strip() for p in everyone for number in p.get("contact_info") or {}
    )
    lines += _counted("Contact information", contacts)
    answered = Counter({f"{name} ({number})": 0 for name, number in people.questions.items()})
    for member in members:
        answered.update(f"{name} ({people.questions[name]})" for name, given in member.answers.items() if given)
    lines += _counted("Answers to the questions in people.py", answered)
    # Only the first part, and only when people.py spells it out, since the rest can be made of an answer.
    code = Path(people.roles.__code__.co_filename).read_text()
    kinds_of_roles = Counter(
        kind if re.search(rf"""["']{re.escape(kind)}\b""", code) else "(made of an answer)"
        for member in members
        for kind in {role.split(":")[0] for role in member.roles}
    )
    kinds_of_roles["(no role)"] = sum(1 for member in members if not member.roles)
    lines += _counted("Roles, by their first part", kinds_of_roles)
    return lines


def _counted(heading: str, counter: Counter) -> list[str]:
    return ["", heading, *(f"  {number:6} {what}" for what, number in sorted(counter.items()))]


async def _check() -> None:
    settings = Settings()
    if not settings.from_project:
        raise SystemExit("This app has no project: SCOUTNET_PROJECT_ID is not set.")
    people = load_people()
    async with httpx2.AsyncClient() as http:
        print("\n".join(count(*await ProjectReader(http, settings, people).ask(), people)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    asyncio.run(_check())
