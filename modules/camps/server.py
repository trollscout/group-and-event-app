"""Where Lägeransvarig says which camps there are, and where to read who takes part.

The core keeps the camps, so that other modules can use them. The participants are shown here to check that the
source is right, but they can only be changed at the source.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.server import (
    Camp,
    Camps,
    Database,
    Member,
    MemberList,
    Members,
    MenuEntry,
    Module,
    NewCamp,
    ReadingError,
    SheetSource,
    Viewer,
    today,
)

# Lägeransvarig, a role in the group in Scoutnet.
CAMP_LEADER = "group_camp_leader"


def manages_camps(viewer: Member) -> bool:
    return CAMP_LEADER in viewer.group_roles


def _camp_leader(viewer: Viewer) -> Member:
    if not manages_camps(viewer):
        raise HTTPException(403, "not_camp_leader")
    return viewer


# On the router, so that no route can forget the check.
router = APIRouter(dependencies=[Depends(_camp_leader)])


async def menu(viewer: Member, members: MemberList) -> MenuEntry | None:
    return MenuEntry(path="/camps", label="Läger") if manages_camps(viewer) else None


class SheetShown(BaseModel):
    kind: Literal["sheet"] = "sheet"
    sheet_id: str
    tab: str
    column: str


class ProjectShown(BaseModel):
    """Without the key, which is never shown again once saved."""

    kind: Literal["project"] = "project"
    project_id: int


class CampShown(BaseModel):
    camp_id: int
    name: str
    starts_on: date
    ends_on: date
    source: SheetShown | ProjectShown
    may_change: bool


class AllCamps(BaseModel):
    camps: list[CampShown]
    # The address to share a sheet with, or None if this installation cannot read sheets.
    google_address: str | None


class Participant(BaseModel):
    member_no: int
    name: str


class CampParticipants(BaseModel):
    participants: list[Participant]
    # Rows in the sheet, or member numbers in the project, that are nobody in Scoutnet's lists.
    unknown: list[int]


def may_change(camp: Camp) -> bool:
    """Not once it is over, since a later end would open its participants' information again."""
    return today() <= camp.ends_on


def _shown(camp: Camp) -> CampShown:
    kind = SheetShown if isinstance(camp.source, SheetSource) else ProjectShown
    return CampShown(
        camp_id=camp.camp_id,
        name=camp.name,
        starts_on=camp.starts_on,
        ends_on=camp.ends_on,
        source=kind(**camp.source.model_dump()),
        may_change=may_change(camp),
    )


async def _find(db, camps, camp_id: int) -> Camp:
    camp = await camps.get(db, camp_id)
    if camp is None:
        raise HTTPException(404)
    return camp


async def _save(db, camps, new: NewCamp, old: Camp | None = None) -> int:
    try:
        return await camps.save(db, new, old)
    except ReadingError as error:
        raise HTTPException(422, str(error)) from None


@router.get("")
async def list_camps(camps: Camps, database: Database) -> AllCamps:
    async with database.connection() as db:
        return AllCamps(camps=[_shown(camp) for camp in await camps.all(db)], google_address=camps.google_address)


class Saved(BaseModel):
    camp_id: int


@router.post("", status_code=201)
async def add_camp(new: NewCamp, camps: Camps, database: Database) -> Saved:
    async with database.connection() as db:
        return Saved(camp_id=await _save(db, camps, new))


@router.put("/{camp_id}", status_code=204)
async def change_camp(camp_id: int, new: NewCamp, camps: Camps, database: Database) -> None:
    async with database.connection() as db:
        old = await _find(db, camps, camp_id)
        if not may_change(old):
            raise HTTPException(409, "camp_is_over")
        await _save(db, camps, new, old)


@router.delete("/{camp_id}", status_code=204)
async def remove_camp(camp_id: int, camps: Camps, database: Database) -> None:
    """Removes the camp here. The source is left as it is, and so is what the participants have answered."""
    async with database.connection() as db:
        await camps.remove(db, await _find(db, camps, camp_id))


@router.get("/{camp_id}/participants")
async def read_participants(camp_id: int, camps: Camps, members: Members, database: Database) -> CampParticipants:
    async with database.connection() as db:
        camp = await _find(db, camps, camp_id)
    found = await camps.participants(camp, members)
    return CampParticipants(
        participants=[Participant(member_no=member.member_no, name=member.name) for member in found.members],
        unknown=found.unknown,
    )


module = Module(name="camps", router=router, menu=menu)
