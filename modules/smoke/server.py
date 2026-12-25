"""For the core's own checks only: that a module is found by its folder, with its routes, table, page and types.

Not an example to copy. The demo, https://github.com/trollscout/group-and-event-app-demo, shows how a
module is made.
"""

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from core.server import Database, Member, MemberList, MenuEntry, Module, Viewer

router = APIRouter()


class Rows(BaseModel):
    rows: int


@router.get("")
async def count_rows(viewer: Viewer, database: Database) -> Rows:
    async with database.connection() as db:
        (rows,) = await (await db.execute("SELECT count(*) FROM smoke_row")).fetchone()
    return Rows(rows=rows)


async def menu(viewer: Member, members: MemberList) -> MenuEntry:
    return MenuEntry(path="/smoke", label="Test")


module = Module(name="smoke", router=router, menu=menu, migrations=Path(__file__).parent / "migrations")
