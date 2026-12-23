"""What a module may use from the core. Modules import from here and nowhere else.

`Module` and `MenuEntry` say what a module is. The rest is defined elsewhere in the core and offered here.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from .auth import AccessLog, Method, SignedInMember, Viewer
from .camps import Camp, Camps, NewCamp, SheetSource
from .forms import Answers, AnswerValue, Form, FormError, FormProblem, module_form
from .members import AddressField, Member, MemberList, Members, ReadingError, today
from .storage import Database, Encryption


class MenuEntry(BaseModel):
    path: str
    label: str


@dataclass(frozen=True)
class Module:
    """A feature. Its routes answer under `/api/<name>` and its migrations are its own."""

    name: str
    router: APIRouter
    # The module's one entry in the menu, or None to hide it from the signed-in member. Pages a module has
    # beyond its entry are reached from its own pages, so the menu stays short enough for a phone's tab bar.
    # It only decides what is shown: each route still decides access for itself.
    menu: Callable[[Member, MemberList], Awaitable[MenuEntry | None]]
    # None for a module that keeps nothing in the database.
    migrations: Path | None = None
    # The module's example form, for a module that asks questions. A group replaces it with its own, so a
    # route asks for the form in use with `module_form`.
    form: Path | None = None
    # Whether a member's roles let them reach others' information here. Signed in by email, a member has no
    # roles, and the core uses this to tell them that ScoutID would show them more.
    reaches_others: Callable[[Member, MemberList], bool] | None = None


__all__ = [
    "AccessLog",
    "AddressField",
    "Answers",
    "AnswerValue",
    "Camp",
    "Camps",
    "Encryption",
    "Database",
    "Form",
    "FormError",
    "FormProblem",
    "module_form",
    "Members",
    "Member",
    "MemberList",
    "MenuEntry",
    "Method",
    "NewCamp",
    "ReadingError",
    "SheetSource",
    "Module",
    "SignedInMember",
    "today",
    "Viewer",
]
