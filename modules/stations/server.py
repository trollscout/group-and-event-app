"""An example of a module, small enough to read in a minute: the stations at Distriktslägret, a made-up camp.

Everyone signed in sees the same list, and nothing is kept in the database.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from core.server import Member, MemberList, MenuEntry, Module, Viewer

router = APIRouter()


async def menu(viewer: Member, members: MemberList) -> MenuEntry:
    return MenuEntry(path="/stations", label="Stationer")


class Station(BaseModel):
    name: str
    place: str
    starts: str
    leader: str


STATIONS = [
    Station(name="Paddling", place="Badbryggan", starts="09.00", leader="Patrull Bävern"),
    Station(name="Klättring", place="Norra berget", starts="10.30", leader="Patrull Mården"),
    Station(name="Matlagning över eld", place="Eldplatsen", starts="13.00", leader="Köket"),
    Station(name="Spårning", place="Skogsbrynet", starts="14.30", leader="Patrull Räven"),
]


# Asking for the viewer is what requires someone to be signed in.
@router.get("")
async def stations(viewer: Viewer) -> list[Station]:
    return STATIONS


module = Module(name="stations", router=router, menu=menu)
