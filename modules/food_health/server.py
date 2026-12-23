"""Food and health information: members fill it in, and the leaders who need it can read it.

Every member answers the food questions. The health questions are answered only by those asked to, such
as when they enrol for a camp. Who may see and change whose answers is decided under "Access rules", and
only there. The rules follow the table in docs/project-brief.md. Events are not built yet. Guardians sign in
as the member, so they are the member here. Someone signed in by email comes with no roles, which keeps them
to their own.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.server import (
    AccessLog,
    AddressField,
    Answers,
    Database,
    Encryption,
    Form,
    FormError,
    Member,
    MemberList,
    Members,
    MenuEntry,
    Method,
    Module,
    SignedInMember,
    Viewer,
    module_form,
)

router = APIRouter()
# The questions are the group's own, so nothing here may depend on which they are.
FoodHealthForm = Annotated[Form, module_form("food_health")]


# ---- Access rules ----

# Avdelningsledare (2), ledare (3) and vice avdelningsledare (4). Troops have other roles too, such as
# assisterande ledare (5), who are often under 18 and should not read about other children, and
# medlemsregistrerare (96). Those give no right to read about the scouts.
READER_ROLES = frozenset({"2", "3", "4"})


def troops_led(member: Member) -> set[int]:
    """The troops whose scouts `member` may read about."""
    return {troop for troop, roles in member.troop_roles.items() if roles & READER_ROLES}


def can_read(viewer: Member, subject: Member) -> bool:
    """Yourself, and the scouts in a troop you lead. Leaders do not see each other."""
    if viewer.member_no == subject.member_no:
        return True
    return subject.troop_id in troops_led(viewer) and subject.troop_id not in troops_led(subject)


def can_change(viewer: Member, subject: Member) -> bool:
    return viewer.member_no == subject.member_no


# ---- The menu ----


async def menu(viewer: Member, members: MemberList) -> MenuEntry:
    """Every member fills in their own. A leader finds the troops they may read on the same page."""
    return MenuEntry(path="/food_health", label="Mat och hälsa")


def reaches_others(member: Member, members: MemberList) -> bool:
    return bool(troops_led(member))


# ---- Answers ----


@router.get("/form")
async def read_form(viewer: Viewer, form: FoodHealthForm) -> Form:
    """The questions. They say nothing about anyone, so reading them is not recorded."""
    return form


class NewAnswer(BaseModel):
    """What someone fills in, checked against the form. No answers at all is an answer too, if the form allows."""

    answers: Answers
    # `updated_at` of the answer the form was opened with, or None if there was none. A save is refused if
    # the answer changed since, so that one guardian cannot silently undo what the other just wrote.
    based_on: datetime | None


class Answer(BaseModel):
    answers: Answers
    updated_at: datetime
    updated_with: Method
    updated_address_field: AddressField | None


class MemberAnswer(BaseModel):
    member_no: int
    name: str
    answer: Answer | None


class TroopAnswers(BaseModel):
    name: str
    scouts: list[MemberAnswer]


async def _read(db, encryption, access_log, viewer: SignedInMember, subjects) -> list[MemberAnswer]:
    """Read and record. Members without an answer are not recorded, since there was nothing to read."""
    rows = await db.execute(
        """
        SELECT member_no, answers_encrypted, updated_at, updated_with, updated_address_field
        FROM food_health_answer WHERE member_no = ANY(%s)
        """,
        ([subject.member_no for subject in subjects],),
    )
    answers = {
        member_no: Answer(
            answers=json.loads(encryption.decrypt(stored)),
            updated_at=at,
            updated_with=method,
            updated_address_field=field,
        )
        for member_no, stored, at, method, field in await rows.fetchall()
    }
    await access_log.record(db, viewer=viewer, action="read", module="food_health", subjects=answers)
    return [MemberAnswer(member_no=s.member_no, name=s.name, answer=answers.get(s.member_no)) for s in subjects]


@router.get("/members/{member_no}")
async def read_member(
    member_no: int,
    viewer: Viewer,
    members: Members,
    database: Database,
    encryption: Encryption,
    access_log: AccessLog,
) -> MemberAnswer:
    subject = members.get(member_no)
    # The same answer for "no such member" and "not yours to see", so nobody can find out who is a member.
    if subject is None or not can_read(viewer, subject):
        raise HTTPException(404)
    async with database.connection() as db:
        return (await _read(db, encryption, access_log, viewer, [subject]))[0]


@router.put(
    "/members/{member_no}",
    status_code=204,
    responses={409: {"description": "The answer changed after the form was opened"}},
)
async def change_member(
    member_no: int,
    new: NewAnswer,
    form: FoodHealthForm,
    viewer: Viewer,
    members: Members,
    database: Database,
    encryption: Encryption,
    access_log: AccessLog,
) -> None:
    subject = members.get(member_no)
    if subject is None or not can_read(viewer, subject):
        raise HTTPException(404)
    if not can_change(viewer, subject):
        raise HTTPException(403, "read_only")
    try:
        answers = form.check(new.answers)
    except FormError as error:
        raise HTTPException(422, [problem.model_dump() for problem in error.problems]) from None
    values = (
        encryption.encrypt(json.dumps(answers)),
        viewer.member_no,
        viewer.signed_in_with,
        viewer.address_field,
    )
    async with database.connection() as db:
        if new.based_on is None:
            saved = await db.execute(
                """
                INSERT INTO food_health_answer
                    (answers_encrypted, updated_by, updated_with, updated_address_field, member_no)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (member_no) DO NOTHING
                """,
                (*values, member_no),
            )
        else:
            saved = await db.execute(
                """
                UPDATE food_health_answer
                SET answers_encrypted = %s, updated_by = %s, updated_with = %s, updated_address_field = %s,
                    updated_at = now()
                WHERE member_no = %s AND updated_at = %s
                """,
                (*values, member_no, new.based_on),
            )
        if saved.rowcount == 0:
            raise HTTPException(409, "changed_since")
        await access_log.record(db, viewer=viewer, action="change", module="food_health", subjects=[member_no])


@router.delete(
    "/members/{member_no}",
    status_code=204,
    responses={409: {"description": "The answer changed after the form was opened"}},
)
async def remove_member(
    member_no: int,
    based_on: datetime,
    viewer: Viewer,
    members: Members,
    database: Database,
    access_log: AccessLog,
) -> None:
    """Remove all of a member's answers. `based_on` is the `updated_at` of the answer the page showed."""
    subject = members.get(member_no)
    if subject is None or not can_read(viewer, subject):
        raise HTTPException(404)
    if not can_change(viewer, subject):
        raise HTTPException(403, "read_only")
    async with database.connection() as db:
        removed = await db.execute(
            "DELETE FROM food_health_answer WHERE member_no = %s AND updated_at = %s", (member_no, based_on)
        )
        if removed.rowcount == 0:
            raise HTTPException(409, "changed_since")
        # The access log has no action for removing, and a removal is a change.
        await access_log.record(db, viewer=viewer, action="change", module="food_health", subjects=[member_no])


class Troop(BaseModel):
    troop_id: int
    name: str


@router.get("/troops")
async def list_troops(viewer: Viewer, members: Members) -> list[Troop]:
    """The troops the viewer may read, by name. Says nothing about the scouts in them."""
    troops = [Troop(troop_id=troop, name=members.troop_name(troop)) for troop in troops_led(viewer)]
    return sorted(troops, key=lambda troop: troop.name)


@router.get("/troops/{troop_id}")
async def read_troop(
    troop_id: int,
    viewer: Viewer,
    members: Members,
    database: Database,
    encryption: Encryption,
    access_log: AccessLog,
) -> TroopAnswers:
    if troop_id not in troops_led(viewer):
        raise HTTPException(404)
    # The viewer has their own page, and `can_read` would let them in here too.
    others = (member for member in members.in_troop(troop_id) if member.member_no != viewer.member_no)
    scouts = [scout for scout in others if can_read(viewer, scout)]
    async with database.connection() as db:
        scouts = await _read(db, encryption, access_log, viewer, scouts)
        return TroopAnswers(name=members.troop_name(troop_id), scouts=scouts)


module = Module(
    name="food_health",
    router=router,
    menu=menu,
    migrations=Path(__file__).parent / "migrations",
    form=Path(__file__).parent / "forms" / "food_health.yaml",
    reaches_others=reaches_others,
)
