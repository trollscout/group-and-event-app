"""Food and health information: members fill it in, and the leaders who need it can read it.

Every member answers the food questions. The health questions are answered only by those asked to, such
as when they enrol for a camp. Who may see and change whose answers is decided under "Access rules", and
only there. The rules follow the table in docs/project-brief.md. Guardians sign in as the member, so they
are the member here. Someone signed in by email comes with no roles, which keeps them
to their own.
"""

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.server import (
    AccessLog,
    AddressField,
    Answers,
    Camp,
    Camps,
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
    today,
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


# Scoutnet's roles in the group for its camps: Lägeransvarig and Lägerkommitté. They let someone read about
# those on a camp's list of participants, leaders included, and about nobody else.
CAMP_LEADER = "group_camp_leader"
CAMP_COMMITTEE = "group_camp_committee"
# The only section of the form Lägerkommitté reads. A group's form must give its food questions this id.
FOOD_SECTION = "food"
# How long after a camp its answers can still be read, for what has to be followed up.
DAYS_AFTER_CAMP = 7


def can_read_camps(viewer: Member) -> bool:
    return not viewer.group_roles.isdisjoint({CAMP_LEADER, CAMP_COMMITTEE})


def reads_only_food(viewer: Member) -> bool:
    """At a camp. Whoever has both roles reads everything."""
    return CAMP_LEADER not in viewer.group_roles


def readable_until(camp: Camp) -> date:
    return camp.ends_on + timedelta(days=DAYS_AFTER_CAMP)


# ---- The menu ----


async def menu(viewer: Member, members: MemberList) -> MenuEntry:
    """Every member fills in their own. A leader finds the troops they may read on the same page."""
    return MenuEntry(path="/food_health", label="Mat och hälsa")


def reaches_others(member: Member, members: MemberList) -> bool:
    return bool(troops_led(member)) or can_read_camps(member)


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


async def _read(
    db, encryption, access_log, viewer: SignedInMember, subjects, questions: set[str] | None = None
) -> list[MemberAnswer]:
    """Read and record. Members without an answer are not recorded, since there was nothing to read. With
    `questions`, the answers to all others are left out.
    """
    rows = await db.execute(
        """
        SELECT member_no, answers_encrypted, updated_at, updated_with, updated_address_field
        FROM food_health_answer WHERE member_no = ANY(%s)
        """,
        ([subject.member_no for subject in subjects],),
    )
    answers = {
        member_no: Answer(
            answers={
                question: answer
                for question, answer in json.loads(encryption.decrypt(stored)).items()
                if questions is None or question in questions
            },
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


# ---- Camps. The core knows them and who takes part ----


class CampInfo(BaseModel):
    camp_id: int
    name: str
    starts_on: date
    ends_on: date
    readable_until: date


class CampAnswers(BaseModel):
    camp: CampInfo
    participants: list[MemberAnswer]
    # Rows in the camp's sheet, or member numbers in its project, that are nobody in Scoutnet's lists. Shown so
    # that nobody is missed unnoticed.
    unknown: list[int]
    unknown_in: Literal["sheet", "project"]
    only_food: bool


async def _readable_camps(db, viewer: Member, camps) -> list[Camp]:
    if not can_read_camps(viewer):
        return []
    return [camp for camp in await camps.all(db) if today() <= readable_until(camp)]


def _info(camp: Camp) -> CampInfo:
    return CampInfo(
        camp_id=camp.camp_id,
        name=camp.name,
        starts_on=camp.starts_on,
        ends_on=camp.ends_on,
        readable_until=readable_until(camp),
    )


@router.get("/camps")
async def list_camps(viewer: Viewer, camps: Camps, database: Database) -> list[CampInfo]:
    """The camps the viewer may read. Says nothing about who takes part."""
    async with database.connection() as db:
        return [_info(camp) for camp in await _readable_camps(db, viewer, camps)]


@router.get("/camps/{camp_id}")
async def read_camp(
    camp_id: int,
    form: FoodHealthForm,
    viewer: Viewer,
    camps: Camps,
    members: Members,
    database: Database,
    encryption: Encryption,
    access_log: AccessLog,
) -> CampAnswers:
    async with database.connection() as db:
        camp = next((c for c in await _readable_camps(db, viewer, camps) if c.camp_id == camp_id), None)
    if camp is None:
        raise HTTPException(404)
    questions = None
    if reads_only_food(viewer):
        food = [section for section in form.sections if section.id == FOOD_SECTION]
        questions = {item.id for section in food for item in section.items if item.type != "info"}
    # Without a database connection in hand, since the source can take its time.
    there = await camps.participants(camp, members)
    async with database.connection() as db:
        return CampAnswers(
            camp=_info(camp),
            participants=await _read(db, encryption, access_log, viewer, there.members, questions),
            unknown=there.unknown,
            unknown_in=camp.source.kind,
            only_food=questions is not None,
        )


module = Module(
    name="food_health",
    router=router,
    menu=menu,
    migrations=Path(__file__).parent / "migrations",
    form=Path(__file__).parent / "forms" / "food_health.yaml",
    reaches_others=reaches_others,
)
